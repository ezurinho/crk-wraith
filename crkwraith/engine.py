"""Capture -> match -> tap loop, runs in its own thread."""
from __future__ import annotations

import json
import math
import random
import threading
import time
from dataclasses import dataclass, field
from collections.abc import Callable
from pathlib import Path

import cv2
import numpy as np

from .adb import WAKE_KEY, AdbError
from .config import ActionSpec, Config
from .events import EventLog
from .humanize import human_delay
from .matcher import all_matches, best_match, best_score, scale_roi
from .templates import TemplateStore

FOCUS_CHECK_S = 1.0          # how often the focus gate re-reads the foreground package
WAKE_CHECK_TICKS = 5         # idle ticks between screen-asleep checks (wake_on_start on)
TAP_ALL_LIMIT = 12           # ceiling on taps per tick for a tap_all action
RECENT_MAX = 12              # fire entries kept in stats.recent for the step timeline
HISTORY_MAX = 20             # finished runs kept for the run history card
HISTORY_FILE_MAX = 200       # lines kept in reports/runs.jsonl (the file is rewritten when it grows past this)
RECOVERY_LOG_MAX = 8         # recovery attempts kept in stats.recovery_log for diagnostics
RUN_TAGS: tuple[str, ...] = ("", "farm", "arena", "event", "test", "issue")
RUN_NOTE_MAX = 240           # ceiling for a run journal note
STOP_KIND_RULES: tuple[tuple[str, str], ...] = (
    ("stop template matched", "stop_template"),
    ("idle limit reached", "idle_limit"),
    ("max runtime reached", "max_runtime"),
    ("stuck recovery exhausted", "stuck_exhausted"),
    ("failure limit reached", "failure_limit"),
    ("daily tap goal reached", "daily_goal"),
)


def stop_kind(reason: str) -> str:
    """Short machine-readable kind for a stop reason: one bucket per way the loop can end."""
    text = str(reason or "")
    if not text:
        return ""
    for prefix, kind in STOP_KIND_RULES:
        if text.startswith(prefix):
            return kind
    return "other"


class FrameHub:
    """One capture at a time, shared by the engine, the probe and the MJPEG stream.

    Capture runs outside the lock; concurrent callers wait on the in-flight capture
    instead of starting their own, so adb never sees two screencaps at once.
    """

    def __init__(self, device, max_age: float = 0.12, fast: Callable[[], bool] | None = None) -> None:
        self.device = device
        self._max_age = max_age
        self._fast = fast or (lambda: False)
        self._cond = threading.Condition()
        self._capturing = False
        self._frame: np.ndarray | None = None   # shared read-only; no caller mutates a frame
        self._ts = 0.0

    def frame(self, max_age: float | None = None) -> np.ndarray:
        age = self._max_age if max_age is None else max_age
        with self._cond:
            while True:
                now = time.monotonic()
                if self._frame is not None and (now - self._ts) <= age:
                    return self._frame
                if self._capturing:
                    self._cond.wait(timeout=5.0)
                    continue
                self._capturing = True
                break

        try:
            image = self.device.capture(fast=bool(self._fast()))
        except BaseException:
            with self._cond:
                self._capturing = False
                self._cond.notify_all()
            raise

        with self._cond:
            self._frame = image
            self._ts = time.monotonic()
            self._capturing = False
            self._cond.notify_all()
            return image

    def tap(self, x: int, y: int, hold_ms: int = 0) -> None:
        """Tap through the device; `hold_ms > 0` long-presses when the device can (`AdbDevice.press`)."""
        press = getattr(self.device, "press", None)
        if hold_ms > 0 and callable(press):
            press(x, y, hold_ms)
        else:
            self.device.tap(x, y)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 300) -> None:
        """Swipe through the device; a device without swipe falls back to a tap at the start point."""
        swipe = getattr(self.device, "swipe", None)
        if callable(swipe):
            swipe(x1, y1, x2, y2, ms)
        else:
            self.device.tap(x1, y1)

    def foreground_package(self) -> str | None:
        probe = getattr(self.device, "foreground_package", None)
        return probe() if callable(probe) else None

    def wake_if_asleep(self) -> bool:
        """Wake the screen when it is asleep. True when a wake was sent."""
        probe = getattr(self.device, "screen_on", None)
        if not callable(probe):
            return False
        try:
            if probe() is not False:
                return False
            waker = getattr(self.device, "wake", None)
            if callable(waker):
                waker()
            else:
                self.device.shell("input", "keyevent", str(WAKE_KEY))
            return True
        except Exception:
            return False


@dataclass
class EngineStats:
    running: bool = False
    dry: bool = False
    paused: bool = False
    ticks: int = 0
    taps: int = 0
    idle: int = 0
    fps: float = 0.0
    last_action: str | None = None
    last_score: float = 0.0
    last_target: tuple[int, int] | None = None
    started_at: float = 0.0
    stop_reason: str = ""
    missing: list[str] = field(default_factory=list)
    action_counts: dict[str, int] = field(default_factory=dict)
    failures: int = 0            # failed ticks (adb or engine errors), cleared only on restart
    reconnects: int = 0          # device.connect() calls that succeeded mid-run
    restarts: int = 0            # auto-restarts after a stop condition (auto_restart on)
    last_error: str = ""         # text of the most recent failed tick; cleared on the next good tick
    recoveries: int = 0          # blind recovery taps fired after stuck_after_ticks idle ticks
    ended_at: float = 0.0        # wall-clock time the loop exited; 0 while running or never started
    starting_in: int = 0         # seconds left on the start delay before the first tick (0 = not waiting)
    recent: list[dict] = field(default_factory=list)   # last fires, newest last (step timeline)
    recovery_log: list[dict] = field(default_factory=list)  # bounded recovery attempts + outcome

    @property
    def uptime(self) -> float:
        return max(0.0, time.time() - self.started_at) if self.started_at else 0.0

    def to_json(self) -> dict:
        return {
            "running": self.running,
            "dry": self.dry,
            "paused": self.paused,
            "ticks": self.ticks,
            "taps": self.taps,
            "idle": self.idle,
            "fps": round(self.fps, 1),
            "last_action": self.last_action,
            "last_score": round(self.last_score, 3),
            "last_target": list(self.last_target) if self.last_target else None,
            "uptime": round(self.uptime, 1),
            "stop_reason": self.stop_reason,
            "stop_kind": (stop_kind(self.stop_reason) if self.stop_reason
                          else ("manual" if (not self.running and self.ended_at) else "")),
            "missing": list(self.missing),
            "action_counts": dict(self.action_counts),
            "failures": self.failures,
            "reconnects": self.reconnects,
            "restarts": self.restarts,
            "last_error": self.last_error,
            "recoveries": self.recoveries,
            "ended_at": self.ended_at,
            "starting_in": self.starting_in,
            "recent": [dict(item) for item in self.recent],
            "recovery_log": [dict(item) for item in self.recovery_log],
        }


class Engine:
    """The autoplay loop. Reads config live, so dashboard edits apply on the next tick."""

    def __init__(
        self,
        hub: FrameHub,
        store: TemplateStore,
        log: EventLog,
        config: Callable[[], Config],
        rng: random.Random | None = None,
        on_event: Callable[[str, str, int, float, bool], None] | None = None,
        on_stop_frame: Callable[[np.ndarray, str], None] | None = None,
        history_path: Path | None = None,
        taps_today: Callable[[], int] | None = None,
    ) -> None:
        self._hub = hub
        self._store = store
        self._log = log
        self._config = config
        self._rng = rng or random.Random()
        self._on_event = on_event              # (event, reason, taps, runtime_s, dry) for webhooks
        self._on_stop_frame = on_stop_frame    # (frame, reason) when a run stops on its own
        self._taps_today = taps_today          # today's taps (history + live run) for stop_at_daily_goal
        self.stats = EngineStats()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._pause = threading.Event()     # manual pause from the dashboard: skips ticks, keeps the run alive
        self._finish = threading.Event()    # stop after this run: no auto-restart when the run ends
        self._epoch = 0                     # bumped by reset_state(): clears per-action memory on the next tick
        self._fired: dict[str, float] = {}
        self._cooldown_for: dict[str, float] = {}   # effective cooldown chosen at the last fire (jittered)
        self._lock = threading.Lock()
        self._history: list[dict] = []      # archived finished runs, oldest first (max HISTORY_MAX)
        self._history_path = Path(history_path) if history_path else None
        self._load_history()
        self._last_fire: float | None = None  # monotonic time of the last fire or recovery tap

    @property
    def running(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    @property
    def stopping(self) -> bool:
        """True once the loop has been told to end; the thread may still be archiving the run."""
        return self._stop.is_set()

    @property
    def finishing(self) -> bool:
        """True when the user asked to stop after this run (no auto-restart once it ends)."""
        return self._finish.is_set()

    def start(self, dry: bool = False) -> bool:
        with self._lock:
            thread = self._thread
            if thread is not None and thread.is_alive():
                if not self._stop.is_set():
                    return False
                # a previous run is still unwinding: wait briefly, then start fresh
                thread.join(2.0)
                if thread.is_alive():
                    return False
            self._stop.clear()
            self._pause.clear()
            self._finish.clear()
            self._fired.clear()
            self._cooldown_for.clear()
            self._last_fire = None
            self.stats = EngineStats(running=True, dry=dry, started_at=time.time())
            self._emit("started", "dry run" if dry else "live run")
            self._thread = threading.Thread(target=self._run, name="crk-engine", daemon=True)
            self._thread.start()
            return True

    def reset_state(self) -> None:
        """Forget cooldowns and confirmation/presence memory (used when the live config is swapped)."""
        with self._lock:
            self._fired.clear()
            self._cooldown_for.clear()
            self._epoch += 1

    def _load_history(self) -> None:
        """Pick up finished runs from reports/runs.jsonl so history and today survive a restart."""
        path = self._history_path
        if path is None or not path.is_file():
            return
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            self._log.warn(f"run history unreadable ({exc}) — starting empty")
            return
        loaded: list[dict] = []
        for line in lines[-HISTORY_MAX:]:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict) and "started_at" in item:
                loaded.append(item)
        self._history = loaded

    def clear_history(self) -> int:
        """Forget every finished run and remove the history file; returns how many rows went away."""
        with self._lock:
            removed = len(self._history)
            self._history.clear()
            path = self._history_path
            if path is not None:
                try:
                    path.unlink(missing_ok=True)
                except OSError as exc:
                    self._log.warn(f"run history not cleared ({exc})")
        return removed

    def _persist_history(self) -> None:
        """Append the newest run to the history file; rewrite it trimmed when it grows past the cap."""
        path = self._history_path
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(self._history[-1], separators=(",", ":")) + "\n")
            lines = path.read_text(encoding="utf-8").splitlines()
            if len(lines) > HISTORY_FILE_MAX:
                keep = "\n".join(lines[-HISTORY_FILE_MAX:]) + "\n"
                path.write_text(keep, encoding="utf-8")
        except OSError as exc:
            self._log.warn(f"run history not saved ({exc})")

    def history(self) -> list[dict]:
        """Finished runs, newest first (bounded by HISTORY_MAX)."""
        with self._lock:
            return [{**item, "action_counts": dict(item.get("action_counts", {}))} for item in reversed(self._history)]

    @staticmethod
    def _same_run(item: dict, started: float, ended: float) -> bool:
        try:
            return (abs(float(item.get("started_at")) - started) < 1e-6
                    and abs(float(item.get("ended_at")) - ended) < 1e-6)
        except (TypeError, ValueError):
            return False

    def _annotate_history_file(self, started: float, ended: float, row: dict) -> None:
        """Rewrite the annotated line in reports/runs.jsonl, preserving older file-only rows."""
        path = self._history_path
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            existing = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
            lines: list[str] = []
            replaced = False
            for line in existing:
                text = line.strip()
                if not text:
                    continue
                try:
                    item = json.loads(text)
                except ValueError:
                    lines.append(line)
                    continue
                if isinstance(item, dict) and self._same_run(item, started, ended):
                    lines.append(json.dumps(row, separators=(",", ":")))
                    replaced = True
                elif isinstance(item, dict):
                    lines.append(json.dumps(item, separators=(",", ":")))
                else:
                    lines.append(line)
            if not replaced:
                lines = [json.dumps(item, separators=(",", ":")) for item in self._history]
            tmp = path.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(lines[-HISTORY_FILE_MAX:]) + "\n", encoding="utf-8")
            tmp.replace(path)
        except OSError as exc:
            self._log.warn(f"run journal not saved ({exc})")

    def annotate_run(self, started_at: object, ended_at: object, tag: str = "", note: str = "") -> dict | None:
        """Attach a lowercase tag and a short note to one finished run; None when no run matches."""
        try:
            started = float(started_at)
            ended = float(ended_at)
        except (TypeError, ValueError) as exc:
            raise ValueError("run key must carry numeric started_at and ended_at") from exc
        clean_tag = str(tag or "").strip().lower()
        if clean_tag not in RUN_TAGS:
            raise ValueError("unknown run tag: " + repr(clean_tag))
        clean_note = " ".join(str(note or "").replace("\r", " ").replace("\n", " ").split())
        if len(clean_note) > RUN_NOTE_MAX:
            raise ValueError(f"run note is too long (max {RUN_NOTE_MAX} characters)")
        with self._lock:
            target = None
            for item in self._history:
                if isinstance(item, dict) and self._same_run(item, started, ended):
                    target = item
                    break
            if target is None:
                return None
            if clean_tag:
                target["tag"] = clean_tag
            else:
                target.pop("tag", None)
            if clean_note:
                target["note"] = clean_note
            else:
                target.pop("note", None)
            public = {**target, "action_counts": dict(target.get("action_counts", {}))}
            self._annotate_history_file(started, ended, target)
            return public

    def _delete_history_file(self, started: float, ended: float) -> None:
        """Rewrite reports/runs.jsonl without the deleted run, preserving older file-only rows."""
        path = self._history_path
        if path is None:
            return
        try:
            existing = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
            lines: list[str] = []
            for line in existing:
                text = line.strip()
                if not text:
                    continue
                try:
                    item = json.loads(text)
                except ValueError:
                    lines.append(line)
                    continue
                if isinstance(item, dict) and self._same_run(item, started, ended):
                    continue
                if isinstance(item, dict):
                    lines.append(json.dumps(item, separators=(",", ":")))
                else:
                    lines.append(line)
            tmp = path.with_suffix(".jsonl.tmp")
            tmp.write_text(("\n".join(lines) + "\n") if lines else "", encoding="utf-8")
            tmp.replace(path)
        except OSError as exc:
            self._log.warn(f"run not deleted from history ({exc})")

    def delete_run(self, started_at: object, ended_at: object) -> dict | None:
        """Remove one finished run from memory and reports/runs.jsonl; None when no run matches."""
        try:
            started = float(started_at)
            ended = float(ended_at)
        except (TypeError, ValueError) as exc:
            raise ValueError("run key must carry numeric started_at and ended_at") from exc
        with self._lock:
            target = None
            for item in self._history:
                if isinstance(item, dict) and self._same_run(item, started, ended):
                    target = item
                    break
            if target is None:
                return None
            self._history.remove(target)
            public = {**target, "action_counts": dict(target.get("action_counts", {}))}
            self._delete_history_file(started, ended)
            return public

    def merge_history(self, rows: list[dict]) -> int:
        """Add finished runs this home has not seen yet (same start and end); trims and rewrites the file."""
        path = self._history_path
        with self._lock:
            seen = {(item.get("started_at"), item.get("ended_at")) for item in self._history}
            added = 0
            for row in rows:
                if not isinstance(row, dict) or "started_at" not in row:
                    continue
                key = (row.get("started_at"), row.get("ended_at"))
                if key in seen:
                    continue
                seen.add(key)
                self._history.append(row)
                added += 1
            if added and path is not None:
                self._history.sort(key=lambda item: item.get("started_at") or 0)
                del self._history[:-HISTORY_FILE_MAX]
                try:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(
                        "".join(json.dumps(item, separators=(",", ":")) + "\n" for item in self._history),
                        encoding="utf-8")
                except OSError as exc:
                    self._log.warn(f"run history not merged ({exc})")
            return added

    def _archive_run(self, ended_at: float | None = None) -> None:
        """Keep a small summary of a finished run; called from the loop exit and from start() for stale stats."""
        stats = self.stats
        if not stats.ticks and not stats.taps and not stats.failures:
            return
        ended = ended_at if ended_at is not None else (stats.ended_at or time.time())
        summary = {
            "started_at": stats.started_at,
            "ended_at": ended,
            "duration_s": round(max(0.0, ended - stats.started_at), 2) if stats.started_at else 0.0,
            "ticks": stats.ticks,
            "taps": stats.taps,
            "failures": stats.failures,
            "reconnects": stats.reconnects,
            "recoveries": stats.recoveries,
            "stop_reason": stats.stop_reason,
            "action_counts": dict(stats.action_counts),
        }
        with self._lock:
            self._history.append(summary)
            del self._history[:-HISTORY_MAX]
            self._persist_history()

    def _note_step(self, name: str, score: float, taps: int, dry: bool) -> None:
        """Record one fire (or recovery tap) in the step timeline."""
        now = time.monotonic()
        gap_ms = round((now - self._last_fire) * 1000) if self._last_fire is not None else 0
        self._last_fire = now
        self.stats.recent.append({
            "action": name,
            "at": round(time.time(), 3),
            "score": round(float(score), 3),
            "taps": int(taps),
            "dry": bool(dry),
            "gap_ms": gap_ms,
        })
        del self.stats.recent[:-RECENT_MAX]

    def pause(self) -> bool:
        """Hold the loop: ticks keep counting uptime, nothing is matched or tapped (fps/idle stay at their last value).

        False when the engine is not running or a stop is already unwinding. Pausing twice is a no-op.
        """
        if not self.running or self._stop.is_set():
            return False
        if self._pause.is_set():
            return True
        self._pause.set()
        self.stats.paused = True
        self._log.info("engine paused (manual)")
        return True

    def resume(self) -> bool:
        """Release a manual pause. False when the engine is not paused."""
        was_paused = self._pause.is_set()
        self._pause.clear()
        if was_paused:
            self.stats.paused = False
            self._log.info("engine resumed")
        return was_paused

    @property
    def paused(self) -> bool:
        return self._pause.is_set()

    def finish(self, on: bool = True) -> bool:
        """Stop after this run: the loop lets the run end on its own, then no auto-restart.

        Toggle back with on=False while the run is still going. False when the engine is not running.
        """
        if not self.running or self._stop.is_set():
            return False
        if on:
            if not self._finish.is_set():
                self._finish.set()
                self._log.info("finish requested — this run will stop on its own")
            return True
        if self._finish.is_set():
            self._finish.clear()
            self._log.info("finish cancelled — auto-restart stays on")
        return False

    def reset_stats(self) -> None:
        """Replace the counters without stopping: running/dry kept, uptime restarts, cooldowns and idle streak cleared.

        A stop already in flight keeps its stop_reason; a running failed-tick backoff is cut short (the
        epoch bump is seen by the sliced wait in `_failed_tick`).
        """
        with self._lock:
            dry = self.stats.dry
            reason = self.stats.stop_reason if self._stop.is_set() else ""
            self.stats = EngineStats(running=self.running, dry=dry, started_at=time.time(), stop_reason=reason,
                                     paused=self._pause.is_set())
            self._fired.clear()
            self._cooldown_for.clear()
            self._epoch += 1
        self._log.info("engine counters reset")

    def stop(self, timeout: float = 4.0) -> None:
        with self._lock:
            self._stop.set()
            self._finish.clear()
            thread = self._thread
        if thread is not None:
            thread.join(timeout)
            if thread.is_alive():
                self._log.warn("engine is mid-capture, it will stop on the next tick")

    # -- loop ----------------------------------------------------------
    def _wake_if_asleep(self, cfg: Config, dry: bool) -> bool:
        """Wake the screen when it sleeps mid-run (wake_on_start on). True when a wake was sent."""
        if dry or not getattr(cfg, "wake_on_start", True):
            return False
        if not self._hub.wake_if_asleep():
            return False
        self._log.info("screen was off — waking it")
        return True

    def _run(self) -> None:
        log = self._log
        dry = self.stats.dry
        log.add("info", "engine started" + (" (dry run — matches only)" if dry else ""))
        missing_logged: set[str] = set()
        gone_waiting: set[str] = set()      # actions fired with require_gone, still waiting for the button to leave
        streaks: dict[str, int] = {}        # consecutive matching ticks per action, for confirm_ticks
        capped: dict[str, int] = {}         # action -> max_fires value already announced as parked
        restart_streak = 0                  # consecutive auto-restarts since the last tap (log throttle)
        seen_epoch = self._epoch
        idle_streak = 0
        stuck_streak = 0                # consecutive idle ticks toward a blind recovery tap
        recover_index = 0               # next point in the recovery tap sequence
        recover_backoff_step = 0        # consecutive recoveries since the last real match
        recovery_pending = 0            # recovery taps since the last real action fire
        paused_for: str | None = None
        focus_checked = 0.0
        focus_pkg: str | None = None
        start_wait_until: float | None = None
        first_tick = True
        period = 0.7
        fail_streak = 0
        last_cfg: Config | None = None
        last_capture: np.ndarray | None = None

        while not self._stop.is_set():
            tick_start = time.monotonic()
            post_tap = 0.0
            tapped_at = 0.0
            tap_settle_ms = 0
            if self._epoch != seen_epoch:
                # config swapped or counters reset mid-run: old cooldowns/streaks/waits belong to the old run
                seen_epoch = self._epoch
                gone_waiting.clear()
                streaks.clear()
                capped.clear()
                idle_streak = 0
                stuck_streak = 0
                recover_index = 0
                recover_backoff_step = 0
                recovery_pending = 0
            try:
                cfg = self._config()
                last_cfg = cfg
                period = self._period(cfg)

                # start delay: wait a few seconds before the first tick so the game can come to the front
                if first_tick:
                    first_tick = False
                    delay_s = float(getattr(cfg, "start_delay_s", 0) or 0)
                    if delay_s > 0:
                        start_wait_until = time.monotonic() + delay_s
                        self.stats.starting_in = math.ceil(delay_s)
                        log.info(f"starting in {math.ceil(delay_s)} s — get the game in front")
                if start_wait_until is not None:
                    remaining = start_wait_until - time.monotonic()
                    if remaining > 0:
                        self.stats.starting_in = math.ceil(remaining)
                        self._stop.wait(min(0.1, remaining))
                        continue
                    start_wait_until = None
                    self.stats.starting_in = 0
                    log.info("start delay over — first tick now")

                # manual pause: keep the run alive, skip capture and taps entirely
                if self._pause.is_set():
                    self.stats.paused = True
                    self.stats.ticks += 1
                    if cfg.max_runtime_s and self.stats.uptime >= cfg.max_runtime_s:
                        self.stats.stop_reason = f"max runtime reached ({cfg.max_runtime_s}s)"
                        log.info(f"stopping — {self.stats.stop_reason}")
                        self._stop.set()
                        break
                    self._stop.wait(period)
                    continue

                # focus gate: stay idle while another app owns the screen
                if cfg.require_package:
                    if tick_start - focus_checked >= FOCUS_CHECK_S:
                        focus_checked = tick_start
                        focus_pkg = self._hub.foreground_package()
                    if focus_pkg is not None and focus_pkg != cfg.require_package:
                        if paused_for != focus_pkg:
                            paused_for = focus_pkg
                            log.warn(f"paused — foreground is {focus_pkg}, waiting for {cfg.require_package}")
                        self.stats.paused = True
                        self.stats.idle += 1
                        self.stats.ticks += 1
                        if fail_streak:
                            fail_streak = 0
                            self.stats.last_error = ""
                        if cfg.max_runtime_s and self.stats.uptime >= cfg.max_runtime_s:
                            self.stats.stop_reason = f"max runtime reached ({cfg.max_runtime_s}s)"
                            log.info(f"stopping — {self.stats.stop_reason}")
                            self._stop.set()
                            break
                        self._stop.wait(period)
                        continue
                    if paused_for is not None:
                        paused_for = None
                        log.info(f"focused on {cfg.require_package} — resuming")
                    self.stats.paused = False
                else:
                    # gate switched off mid-run: clear a sticky pause so the pill does not lie
                    paused_for = None
                    self.stats.paused = False

                frame = self._hub.frame(max_age=0.0)
                last_capture = frame            # colour copy kept for the stop-frame snapshot
                width = frame.shape[1]
                scale = width / cfg.template_width if cfg.template_width else 1.0
                templates = self._store.scaled(scale)
                if cfg.match_grayscale:
                    # luminance only: ~1.7x faster per template, blind to hue differences
                    if frame.ndim == 3:
                        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    templates = {name: (tpl if tpl.ndim == 2 else cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY))
                                 for name, tpl in templates.items()}

                enabled = [action for action in cfg.actions if action.enabled]
                enabled_names = {action.name for action in enabled}
                gone_waiting.intersection_update(enabled_names)   # disabled action's wait is void
                for stale in [name for name in streaks if name not in enabled_names]:
                    streaks.pop(stale, None)
                missing_names = {a.template for a in enabled if a.template not in templates}
                missing_names |= {a.gate_template for a in enabled
                                  if a.gate_template and a.gate_template not in templates}
                if cfg.stop_template and cfg.stop_template not in templates:
                    missing_names.add(cfg.stop_template)
                if cfg.quiet_template and cfg.quiet_template not in templates:
                    missing_names.add(cfg.quiet_template)
                missing = sorted(missing_names)
                self.stats.missing = missing
                for name in missing:
                    if name not in missing_logged:
                        missing_logged.add(name)
                        log.warn(f"template missing: {name}.png")

                # stop template: reaching it ends the run (e.g. the "tickets out" dialog)
                if cfg.stop_template:
                    stop_template = templates.get(cfg.stop_template)
                    if stop_template is None:
                        stop_key = f"stop:{cfg.stop_template}"
                        if stop_key not in missing_logged:
                            missing_logged.add(stop_key)
                            log.warn(f"stop template missing: {cfg.stop_template}.png")
                    else:
                        stop_hit = best_score(frame, stop_template, None)
                        if stop_hit is not None and stop_hit[0] >= cfg.confidence:
                            self.stats.stop_reason = (
                                f"stop template matched ({cfg.stop_template}, score {stop_hit[0]:.2f})"
                            )
                            if cfg.auto_restart:
                                restart_streak += 1
                                if self._restart_after(self.stats.stop_reason, cfg, restart_streak):
                                    continue
                            else:
                                log.info(f"stopping — {self.stats.stop_reason}")
                            self._stop.set()
                            break

                # expected idle screen (e.g. a battle in progress): no action fires, but the screen is
                # normal, so it must not count toward stuck recovery
                recover_points = cfg.recovery_points() if cfg.stuck_after_ticks else []
                quiet_hit = False
                if cfg.quiet_template:
                    quiet_tpl = templates.get(cfg.quiet_template)
                    if quiet_tpl is not None:
                        quiet_score = best_score(frame, quiet_tpl, None)
                        quiet_hit = quiet_score is not None and quiet_score[0] >= cfg.confidence

                fired = False
                matched = False
                now = time.monotonic()
                gate_cache: dict[tuple[str, float], bool] = {}   # one gate match per (gate, threshold) per tick
                for action in enabled:
                    template = templates.get(action.template)
                    if template is None:
                        gone_waiting.discard(action.name)    # cannot judge gone-ness without the template
                        streaks.pop(action.name, None)       # ...nor confirmation
                        continue
                    if action.gate_template:
                        gate_key = (action.gate_template, action.threshold)
                        gate_open = gate_cache.get(gate_key)
                        if gate_open is None:
                            gate_tpl = templates.get(action.gate_template)
                            gate_open = bool(gate_tpl is not None and best_match(
                                frame, gate_tpl, action.threshold, action.gate_template) is not None)
                            gate_cache[gate_key] = gate_open
                        if not gate_open:
                            # the gate template is not visible (or its PNG is missing): fail closed
                            gone_waiting.discard(action.name)
                            streaks.pop(action.name, None)
                            continue
                    roi = scale_roi(action.roi, scale)
                    if action.tap_all:
                        hits = all_matches(frame, template, action.threshold, action.name, roi,
                                           limit=TAP_ALL_LIMIT)
                    else:
                        one = best_match(frame, template, action.threshold, action.name, roi)
                        hits = [one] if one is not None else []
                    if not hits:
                        gone_waiting.discard(action.name)   # button left the screen, re-arm
                        streaks.pop(action.name, None)      # confirmation streak resets on a miss
                        continue
                    # max_fires caps the whole run: a parked action is not idle-making, the screen just still shows it
                    if action.max_fires and self.stats.action_counts.get(action.name, 0) >= action.max_fires:
                        if capped.get(action.name) != action.max_fires:
                            capped[action.name] = action.max_fires
                            log.info(f"{action.name} reached max_fires ({action.max_fires}) — parked")
                        continue
                    # matched but still confirming / cooling down / waiting out require_gone: not idle
                    matched = True
                    streak = streaks.get(action.name, 0) + 1
                    streaks[action.name] = streak
                    if action.require_gone and action.name in gone_waiting:
                        continue
                    if streak < action.confirm_ticks:
                        continue    # needs N consecutive matching ticks before it may fire
                    cooldown = self._cooldown_for.get(action.name, action.cooldown_ms / 1000.0)
                    if now - self._fired.get(action.name, 0.0) < cooldown:
                        continue
                    stats = self.stats              # one snapshot: a reset mid-tick must not split the counter write
                    # Book the fire before tapping: a tap_all batch that fails halfway must still
                    # start its cooldown and count as one fire instead of replaying on the next tick.
                    fired_at = time.monotonic()
                    self._fired[action.name] = fired_at
                    self._cooldown_for[action.name] = self._next_cooldown(action)
                    tap_settle_ms = action.settle_ms or cfg.post_tap_ms
                    streaks[action.name] = 0             # every repeat re-earns its confirmation
                    restart_streak = 0
                    stats.last_action = action.name
                    stats.action_counts[action.name] = stats.action_counts.get(action.name, 0) + 1
                    fired = True
                    try:
                        if action.swipe:
                            sx1, sy1, sx2, sy2 = action.swipe[:4]
                            sms = action.swipe[4] if len(action.swipe) > 4 else 300
                            if not dry:
                                self._hub.swipe(sx1, sy1, sx2, sy2, sms)
                                stats.taps += 1
                            if action.require_gone:
                                gone_waiting.add(action.name)
                            stats.last_score = hits[0].score
                            stats.last_target = (int(sx1), int(sy1))
                            mode = " · dry" if dry else ""
                            log.add("tap", f"{action.name} · score {hits[0].score:.2f} · "
                                           f"swipe ({sx1}, {sy1}) -> ({sx2}, {sy2}) · {sms} ms{mode}")
                        else:
                            for hit_index, hit in enumerate(hits):
                                if action.tap and not action.tap_all:
                                    x, y = action.tap[0], action.tap[1]
                                else:
                                    x = hit.cx + action.offset[0]
                                    y = hit.cy + action.offset[1]
                                if cfg.tap_jitter_px:
                                    jitter = cfg.tap_jitter_px
                                    x += self._rng.randint(-jitter, jitter)
                                    y += self._rng.randint(-jitter, jitter)
                                if not dry:
                                    self._hub.tap(x, y, hold_ms=action.hold_ms or cfg.tap_hold_ms)
                                    stats.taps += 1
                                if action.require_gone:
                                    gone_waiting.add(action.name)   # only once a tap (or dry fire) landed
                                stats.last_score = hit.score
                                stats.last_target = (int(x), int(y))
                                mode = " · dry" if dry else ""
                                extra = f" · x{len(hits)}" if (hit_index == 0 and len(hits) > 1) else ""
                                log.add("tap", f"{action.name} · score {hit.score:.2f} · ({int(x)}, {int(y)})"
                                               + extra + mode)
                    finally:
                        # cooldown runs from the end of the batch (or the failed attempt), not its start
                        tapped_at = time.monotonic()
                        self._fired[action.name] = tapped_at
                    step_taps = (1 if not dry else 0) if action.swipe else (len(hits) if not dry else 0)
                    self._note_step(action.name, stats.last_score, step_taps, dry)
                    break

                if fired:
                    idle_streak = 0
                    stuck_streak = 0
                    recover_backoff_step = 0
                    if recovery_pending:
                        # the screen moved on after blind taps: close the open diagnostics rows
                        for entry in reversed(self.stats.recovery_log):
                            if entry.get("resolved"):
                                break
                            entry["resolved"] = True
                        log.info(f"stuck recovery worked after {recovery_pending} tap(s)")
                        recovery_pending = 0
                elif not matched:
                    idle_streak += 1
                    due = idle_streak % WAKE_CHECK_TICKS == 0
                    if not due and not quiet_hit and cfg.stuck_after_ticks and recover_points:
                        due = stuck_streak + 1 >= cfg.stuck_after_ticks   # check before a blind recovery tap
                    woke = due and self._wake_if_asleep(cfg, dry)
                    if woke:
                        idle_streak = 0
                        stuck_streak = 0
                    elif quiet_hit:
                        stuck_streak = 0   # an expected idle scene, not stuck
                    elif cfg.stuck_after_ticks and recover_points:
                        stuck_streak += 1
                else:
                    stuck_streak = 0       # matched but confirming/cooling: not stuck
                if not matched:
                    self.stats.idle += 1
                self.stats.ticks += 1
                if fail_streak:
                    log.info(f"recovered after {fail_streak} failed tick(s)")
                    fail_streak = 0
                self.stats.last_error = ""

                # stuck recovery: nothing matched for stuck_after_ticks in a row and a blind tap point is set.
                # Bounded by recover_max per run; once the budget is gone the run stops with a clear reason.
                if (not matched and not fired and not quiet_hit and cfg.stuck_after_ticks and recover_points
                        and stuck_streak >= cfg.stuck_after_ticks
                        and not (cfg.max_runtime_s and self.stats.uptime >= cfg.max_runtime_s)):
                    if self.stats.recoveries >= cfg.recover_max:
                        stuck_exhausted = f"stuck recovery exhausted ({self.stats.recoveries} taps)"
                        self.stats.stop_reason = stuck_exhausted
                        if cfg.auto_restart:
                            restart_streak += 1
                            if self._restart_after(stuck_exhausted, cfg, restart_streak):
                                continue
                        else:
                            log.info(f"stopping — {stuck_exhausted}")
                        self._stop.set()
                        break
                    # backoff: after each unproductive recovery wait longer before the next tap; a real
                    # match resets the step. The wait is sliced so Stop or a config swap cuts it short.
                    wait_ms = min(cfg.recover_wait_max_ms,
                                  cfg.recover_wait_ms * (2 ** min(recover_backoff_step, 16)))
                    waited_ms = wait_ms if (wait_ms > 0 and not dry) else 0
                    if wait_ms > 0 and not dry:
                        log.info(f"stuck recovery · backoff {wait_ms}ms (attempt {recover_backoff_step + 1})")
                        deadline = time.monotonic() + wait_ms / 1000.0
                        while True:
                            remaining = deadline - time.monotonic()
                            if remaining <= 0 or self._stop.is_set() or self._epoch != seen_epoch:
                                break
                            self._stop.wait(min(0.05, remaining))
                        if self._stop.is_set():
                            break
                        if self._epoch != seen_epoch:
                            continue
                    point = recover_points[recover_index % len(recover_points)]
                    recover_index += 1
                    recover_backoff_step += 1
                    rx, ry = int(point[0]), int(point[1])
                    if not dry:
                        self._hub.tap(rx, ry, hold_ms=cfg.tap_hold_ms)
                        self.stats.taps += 1
                    self.stats.recoveries += 1
                    recovery_pending += 1
                    self.stats.recovery_log.append({
                        "at": round(time.time(), 3),
                        "x": rx,
                        "y": ry,
                        "attempt": self.stats.recoveries,
                        "backoff_ms": int(waited_ms),
                        "stuck_ticks": int(stuck_streak),
                        "resolved": False,
                    })
                    del self.stats.recovery_log[:-RECOVERY_LOG_MAX]
                    self.stats.last_action = "stuck-recovery"
                    self.stats.last_target = (rx, ry)
                    log.add("tap", f"stuck-recovery · tap ({rx}, {ry})" + (" · dry" if dry else ""))
                    self._note_step("stuck-recovery", 0.0, 1 if not dry else 0, dry)
                    stuck_streak = 0
                    idle_streak = 0
                    fired = True
                    tapped_at = time.monotonic()
                    tap_settle_ms = cfg.post_tap_ms

                # 1.67.0: human-paced settle: the configured value is the floor, the spread is on top
                settle_ms = tap_settle_ms or cfg.post_tap_ms
                post_tap = human_delay(settle_ms, self._rng) / 1000.0 if (fired and not dry) else 0.0
                dt = time.monotonic() - tick_start
                if dt > 1e-6:
                    instant = 1.0 / dt
                    self.stats.fps = instant if self.stats.fps == 0 else 0.85 * self.stats.fps + 0.15 * instant

                reason = self._stop_reason(cfg, idle_streak)
                if reason:
                    self.stats.stop_reason = reason
                    if cfg.auto_restart:
                        restart_streak += 1
                        if self._restart_after(reason, cfg, restart_streak):
                            continue
                    else:
                        log.info(f"stopping — {reason}")
                    self._stop.set()
                    break
            except AdbError as exc:
                fail_streak = self._failed_tick(f"adb: {exc}", fail_streak, last_cfg)
                if last_cfg and last_cfg.max_failures and fail_streak >= last_cfg.max_failures:
                    restart_streak += 1
                if self._failure_limit(fail_streak, last_cfg, restart_streak):
                    fail_streak = 0
                    if self._stop.is_set():
                        break
                continue
            except Exception as exc:
                fail_streak = self._failed_tick(f"engine: {type(exc).__name__}: {exc}", fail_streak, last_cfg)
                if last_cfg and last_cfg.max_failures and fail_streak >= last_cfg.max_failures:
                    restart_streak += 1
                if self._failure_limit(fail_streak, last_cfg, restart_streak):
                    fail_streak = 0
                    if self._stop.is_set():
                        break
                continue

            elapsed = time.monotonic() - tick_start
            if tapped_at:
                # real post-tap floor: wait the remaining settle time measured from the tap itself
                post_tap = max(0.0, post_tap - (time.monotonic() - tapped_at))
            self._stop.wait(max(0.0, period - elapsed, post_tap))

        self.stats.running = False
        self.stats.paused = False
        self.stats.starting_in = 0
        self.stats.ended_at = time.time()
        self._pause.clear()
        detail = f" — {self.stats.stop_reason}" if self.stats.stop_reason else ""
        log.add("info", f"engine stopped{detail}")
        self._archive_run(ended_at=self.stats.ended_at)
        if self.stats.stop_reason:
            # a run that ended on its own (not manual Stop): snapshot the last frame and fire the event
            if last_capture is not None:
                self._emit_stop_frame(last_capture, self.stats.stop_reason)
            event = "failure_limit" if stop_kind(self.stats.stop_reason) == "failure_limit" else "stopped"
            self._emit(event, self.stats.stop_reason)

    # -- helpers -------------------------------------------------------
    def _emit(self, event: str, reason: str) -> None:
        if self._on_event is None:
            return
        try:
            self._on_event(event, reason, int(self.stats.taps), round(self.stats.uptime, 1), bool(self.stats.dry))
        except Exception as exc:
            self._log.warn(f"event hook failed: {type(exc).__name__}: {exc}")

    def _emit_stop_frame(self, frame: np.ndarray, reason: str) -> None:
        if self._on_stop_frame is None:
            return
        try:
            self._on_stop_frame(frame, reason)
        except Exception as exc:
            self._log.warn(f"stop frame save failed: {type(exc).__name__}: {exc}")

    def _failed_tick(self, text: str, streak: int, cfg: Config | None) -> int:
        """Book a failed tick, back off exponentially, and attempt a device reconnect on schedule."""
        streak += 1
        self.stats.failures += 1
        self.stats.last_error = text
        base = (cfg.retry_base_ms if cfg else 1000) / 1000.0
        cap = (cfg.retry_max_ms if cfg else 15000) / 1000.0
        wait = min(cap, base * (2 ** min(streak - 1, 16)))     # cap the exponent so it never overflows
        if streak == 1:
            self._log.error(text)
        if cfg and cfg.reconnect_after and streak % cfg.reconnect_after == 0 and self._reconnect():
            streak = 0          # fresh connection: reset the backoff and let the next tick prove it
            wait = min(base, 0.25)      # a working reconnect should not sit out the old backoff
        else:
            prev = base * (2 ** min(max(streak - 2, 0), 16))
            if streak > 1 and wait >= cap and prev < cap:
                self._log.warn(f"retry backoff capped at {cap:.0f}s — retrying every {cap:.0f}s")
        if streak and cfg and cfg.max_failures and streak >= cfg.max_failures:
            return streak                 # the loop stops or restarts right away; no point sleeping
        # sliced wait: a reset_stats()/config swap mid-backoff (epoch bump) cuts the sleep short
        epoch = self._epoch
        deadline = time.monotonic() + wait
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or self._stop.is_set() or self._epoch != epoch:
                break
            self._stop.wait(min(0.25, remaining))
        return streak

    def _failure_limit(self, streak: int, cfg: Config | None, restart_streak: int = 1) -> bool:
        """Stop (or auto-restart) once consecutive failed ticks reach max_failures. True = handled."""
        if not cfg or not cfg.max_failures or streak < cfg.max_failures or self._stop.is_set():
            return False
        reason = f"failure limit reached ({streak} failed ticks)"
        if cfg.auto_restart and self._restart_after(reason, cfg, restart_streak):
            return True
        if not self._stop.is_set():
            self._log.info(f"stopping — {reason}")
        self.stats.stop_reason = reason
        self._stop.set()
        return True

    def _reconnect(self) -> bool:
        """Call device.connect() when the device exposes it. Test doubles may not."""
        if self._stop.is_set():
            return False
        connect = getattr(self._hub.device, "connect", None)
        if not callable(connect):
            return False
        try:
            connect()
        except Exception as exc:
            self._log.warn(f"reconnect failed: {exc}")
            return False
        self.stats.reconnects += 1
        self._log.info("adb reconnected — retrying")
        return True

    def _restart_after(self, reason: str, cfg: Config, streak: int = 1) -> bool:
        """Wait out the auto-restart delay and reset the run. True = continue, False = stop was pressed.

        `streak` is the consecutive restart count: the log announces the first restart and every 20th after
        it, so an idle loop that restarts forever does not flood the event ring.
        """
        if self._finish.is_set():
            self._log.info(f"finish requested — stopping after this run ({reason})")
            return False
        limit = int(cfg.auto_restart_max)
        if limit > 0 and self.stats.restarts >= limit:
            reason_text = f"auto-restart limit reached ({limit})"
            self._log.info(f"stopping — {reason_text}")
            self.stats.stop_reason = reason_text
            return False
        wait_s = max(0, cfg.auto_restart_wait_s)
        announce = streak == 1 or streak % 20 == 0
        if announce:
            self._log.info(f"auto-restart in {wait_s}s — {reason}")
        # sliced wait: a manual Stop or a finish request during the delay ends the run right away
        deadline = time.monotonic() + wait_s
        while True:
            if self._stop.is_set():
                return False
            if self._finish.is_set():
                self._log.info(f"finish requested — stopping after this run ({reason})")
                return False
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            self._stop.wait(min(0.25, remaining))
        self._emit("auto_restart", reason)
        self.stats.stop_reason = ""
        self.stats.started_at = time.time()   # a fresh run: uptime and max_runtime restart
        self.stats.restarts += 1
        self._fired.clear()                   # cooldowns and max_fires caps belong to the finished run
        self._cooldown_for.clear()
        self.stats.action_counts.clear()
        self.stats.recoveries = 0             # the recovery budget is per run too
        self.stats.recovery_log.clear()
        self._epoch += 1                      # the epoch block clears streaks, gone waits and parked announcements
        if announce:
            self._log.info(f"auto-restarted after {reason}"
                           + (f" (x{streak})" if streak > 1 else ""))
        # the callers `continue`, which skips the end-of-tick wait: pay one tick period here
        self._stop.wait(max(0.0, self._period(cfg)))
        return True

    def _next_cooldown(self, action: ActionSpec) -> float:
        """Cooldown applied after this fire: the action's own value +- cooldown_jitter_pct."""
        base = action.cooldown_ms / 1000.0
        if action.cooldown_jitter_pct:
            spread = action.cooldown_jitter_pct / 100.0
            return max(0.0, base * (1.0 + self._rng.uniform(-spread, spread)))
        return base

    def _period(self, cfg: Config) -> float:
        base = cfg.tick_ms / 1000.0
        if cfg.tick_jitter_pct:
            spread = cfg.tick_jitter_pct / 100.0
            return base * (1.0 + self._rng.uniform(-spread, spread))
        return base

    def _stop_reason(self, cfg: Config, idle_streak: int) -> str:
        if cfg.max_runtime_s and self.stats.uptime >= cfg.max_runtime_s:
            return f"max runtime reached ({cfg.max_runtime_s}s)"
        if cfg.idle_limit_ticks and idle_streak >= cfg.idle_limit_ticks:
            return f"idle limit reached ({cfg.idle_limit_ticks} ticks with nothing to fire)"
        if cfg.stop_at_daily_goal and cfg.daily_tap_goal and self._taps_today is not None:
            try:
                taps_today = int(self._taps_today() or 0)
            except Exception:
                taps_today = 0
            if taps_today >= cfg.daily_tap_goal:
                return f"daily tap goal reached ({taps_today}/{cfg.daily_tap_goal} taps)"
        return ""
