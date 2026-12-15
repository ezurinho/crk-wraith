"""Capture -> match -> tap loop, runs in its own thread."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from .adb import AdbError
from .config import Config
from .events import EventLog
from .matcher import best_match
from .templates import TemplateStore


class FrameHub:
    """One capture at a time, cached so the dashboard stream never doubles adb load."""

    def __init__(self, device, max_age: float = 0.12) -> None:
        self.device = device
        self._max_age = max_age
        self._lock = threading.Lock()
        self._frame: np.ndarray | None = None
        self._ts = 0.0

    def frame(self, max_age: float | None = None) -> np.ndarray:
        age = self._max_age if max_age is None else max_age
        with self._lock:
            now = time.monotonic()
            if self._frame is not None and (now - self._ts) <= age:
                return self._frame
            image = self.device.capture()
            self._frame = image
            self._ts = time.monotonic()
            return image

    def tap(self, x: int, y: int) -> None:
        self.device.tap(x, y)


@dataclass
class EngineStats:
    running: bool = False
    dry: bool = False
    ticks: int = 0
    taps: int = 0
    idle: int = 0
    fps: float = 0.0
    last_action: str | None = None
    last_score: float = 0.0
    last_target: tuple[int, int] | None = None
    started_at: float = 0.0
    missing: list[str] = field(default_factory=list)

    @property
    def uptime(self) -> float:
        return max(0.0, time.time() - self.started_at) if self.started_at else 0.0

    def to_json(self) -> dict:
        return {
            "running": self.running,
            "dry": self.dry,
            "ticks": self.ticks,
            "taps": self.taps,
            "idle": self.idle,
            "fps": round(self.fps, 1),
            "last_action": self.last_action,
            "last_score": round(self.last_score, 3),
            "last_target": list(self.last_target) if self.last_target else None,
            "uptime": round(self.uptime, 1),
            "missing": list(self.missing),
        }


class Engine:
    """The autoplay loop. Reads config live, so dashboard edits apply on the next tick."""

    def __init__(
        self,
        hub: FrameHub,
        store: TemplateStore,
        log: EventLog,
        config: Callable[[], Config],
    ) -> None:
        self._hub = hub
        self._store = store
        self._log = log
        self._config = config
        self.stats = EngineStats()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._fired: dict[str, float] = {}
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    def start(self, dry: bool = False) -> bool:
        with self._lock:
            if self.running:
                return False
            self._stop.clear()
            self._fired.clear()
            self.stats = EngineStats(running=True, dry=dry, started_at=time.time())
            self._thread = threading.Thread(target=self._run, name="crk-engine", daemon=True)
            self._thread.start()
            return True

    def stop(self, timeout: float = 4.0) -> None:
        with self._lock:
            self._stop.set()
            thread = self._thread
        if thread is not None:
            thread.join(timeout)
            if thread.is_alive():
                self._log.warn("engine is mid-capture, it will stop on the next tick")

    def _run(self) -> None:
        log = self._log
        dry = self.stats.dry
        log.add("info", "engine started" + (" (dry run — matches only)" if dry else ""))
        missing_logged: set[str] = set()
        period = 0.7

        while not self._stop.is_set():
            tick_start = time.monotonic()
            try:
                cfg = self._config()
                period = cfg.tick_ms / 1000.0
                frame = self._hub.frame(max_age=0.0)
                height, width = frame.shape[:2]
                scale = width / cfg.template_width if cfg.template_width else 1.0
                templates = self._store.scaled(scale)

                enabled = [action for action in cfg.actions if action.enabled]
                missing = sorted({a.template for a in enabled if a.template not in templates})
                self.stats.missing = missing
                for name in missing:
                    if name not in missing_logged:
                        missing_logged.add(name)
                        log.warn(f"template missing: {name}.png")

                fired = False
                now = time.monotonic()
                for action in enabled:
                    template = templates.get(action.template)
                    if template is None:
                        continue
                    cooldown = action.cooldown_ms / 1000.0
                    if now - self._fired.get(action.name, 0.0) < cooldown:
                        continue
                    match = best_match(frame, template, action.threshold, action.name)
                    if match is None:
                        continue
                    if action.tap:
                        x, y = action.tap[0], action.tap[1]
                    else:
                        x = match.cx + action.offset[0]
                        y = match.cy + action.offset[1]
                    if not dry:
                        self._hub.tap(x, y)
                        self.stats.taps += 1
                    self._fired[action.name] = time.monotonic()
                    self.stats.last_action = action.name
                    self.stats.last_score = match.score
                    self.stats.last_target = (int(x), int(y))
                    log.add("tap", f"{action.name} · score {match.score:.2f} · ({int(x)}, {int(y)})"
                                   + (" · dry" if dry else ""))
                    fired = True
                    break

                if not fired:
                    self.stats.idle += 1
                self.stats.ticks += 1
                dt = time.monotonic() - tick_start
                if dt > 1e-6:
                    instant = 1.0 / dt
                    self.stats.fps = instant if self.stats.fps == 0 else 0.85 * self.stats.fps + 0.15 * instant
            except AdbError as exc:
                log.error(f"adb: {exc}")
                self._stop.wait(1.0)
                continue
            except Exception as exc:  # noqa: BLE001 — the loop must survive a bad config edit
                log.error(f"engine: {type(exc).__name__}: {exc}")
                self._stop.wait(1.0)
                continue

            elapsed = time.monotonic() - tick_start
            self._stop.wait(max(0.0, period - elapsed))

        self.stats.running = False
        log.add("info", "engine stopped")
