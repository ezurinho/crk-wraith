"""Shared runtime state: device, engine, templates, config and the event log."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from uuid import uuid4

from . import __version__
from .adb import AdbError, Device, detect_adb
from .config import Config, default_config, sanitize_name
from .engine import Engine, FrameHub
from .events import EventLog
from .probe import probe_actions
from .templates import TemplateStore

MAX_PIXEL_DIM = 8192


class StateError(RuntimeError):
    """A request the dashboard can fix (bad name, no device, validation error)."""


class AppState:
    def __init__(self, home: Path, demo: bool = False) -> None:
        self.home = Path(home)
        self.config_path = self.home / "config" / "crk_config.json"
        self.demo = demo
        self.log = EventLog()
        self.store = TemplateStore(self.home / "templates")
        self._lock = threading.RLock()
        self.config = self._load_config()
        self.device: Device | None = None
        self.hub: FrameHub | None = None
        self.engine: Engine | None = None
        if demo:
            from .demo import DemoDevice

            self.device = DemoDevice()  # type: ignore[assignment]
            self.hub = self._make_hub(self.device)
            self.engine = Engine(self.hub, self.store, self.log, lambda: self.config)
            self.log.info("demo device ready — synthetic 1280x720 screen, no emulator needed")
        else:
            adb = detect_adb()
            if adb:
                self.log.info(f"adb detected: {adb}")
            else:
                self.log.warn("adb not found — set CRK_WRAITH_ADB or point the dashboard at it")

    # -- config --------------------------------------------------------
    def _make_hub(self, device) -> FrameHub:
        return FrameHub(device, fast=lambda: self.config.fast_capture)

    def _load_config(self) -> Config:
        try:
            return Config.load(self.config_path)
        except (ValueError, OSError, TypeError) as exc:
            self.log.error(f"config unreadable ({exc}) — starting from defaults")
            return default_config()

    def config_json(self) -> dict:
        with self._lock:
            return self.config.to_json()

    def set_config(self, raw: dict) -> dict:
        try:
            cfg = Config.from_json(raw)
        except (ValueError, TypeError, KeyError) as exc:
            raise StateError(str(exc)) from exc
        with self._lock:
            self._save_active(cfg)
            self.config = cfg
        self.log.info(f"config saved — {len(cfg.actions)} actions, tick {cfg.tick_ms} ms")
        return cfg.to_json()

    def _save_active(self, cfg: Config) -> None:
        try:
            cfg.save(self.config_path)
        except OSError as exc:
            raise StateError(f"could not save the active config: {exc}") from exc

    # -- profiles ------------------------------------------------------
    def _profiles_dir(self) -> Path:
        return self.home / "profiles"

    def list_profiles(self) -> list[str]:
        directory = self._profiles_dir()
        if not directory.is_dir():
            return []
        names = []
        for path in directory.glob("*.json"):
            stem = path.stem
            if not path.is_file() or stem != stem.lower():
                continue        # hand-dropped names must round-trip through sanitize_name
            try:
                if sanitize_name(stem) != stem:
                    continue
            except ValueError:
                continue
            names.append(stem)
        return sorted(names)

    def profile_name(self, name: str) -> str:
        try:
            return sanitize_name(name)
        except ValueError as exc:
            raise StateError(str(exc)) from exc

    def save_profile(self, name: str) -> list[str]:
        """Snapshot the live config into `profiles/<name>.json` (atomic write)."""
        clean = self.profile_name(name)
        with self._lock:
            payload = self.config.to_json()
        directory = self._profiles_dir()
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / f"{clean}.json"
        tmp = target.with_suffix(f".{uuid4().hex[:8]}.tmp")     # unique: concurrent saves must not share it
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(target)
        self.log.info(f"profile saved: {clean} — {len(payload['actions'])} actions")
        return self.list_profiles()

    def load_profile(self, name: str) -> dict:
        """Replace the live config with a saved profile and persist it as the active config."""
        clean = self.profile_name(name)
        target = self._profiles_dir() / f"{clean}.json"
        if not target.is_file():
            raise StateError(f"no profile named {clean}")
        try:
            cfg = Config.from_json(json.loads(target.read_text(encoding="utf-8")))
        except (ValueError, TypeError, KeyError, OSError) as exc:
            raise StateError(f"profile {clean} is unreadable: {exc}") from exc
        with self._lock:
            self._save_active(cfg)
            self.config = cfg
            engine = self.engine
        if engine is not None:
            engine.reset_state()    # old profile's cooldowns/streaks must not leak into the new one
        self.log.info(f"profile loaded: {clean} — {len(cfg.actions)} actions, tick {cfg.tick_ms} ms")
        return cfg.to_json()

    def delete_profile(self, name: str) -> list[str]:
        clean = self.profile_name(name)
        target = self._profiles_dir() / f"{clean}.json"
        if not target.is_file():
            raise StateError(f"no profile named {clean}")
        target.unlink()
        self.log.info(f"profile deleted: {clean}")
        return self.list_profiles()

    # -- device --------------------------------------------------------
    def connect(self, adb_path: str | None = None, port: int | None = None) -> dict:
        if self.demo:
            return self.snapshot()["device"]
        path = adb_path or detect_adb()
        if not path:
            raise StateError("adb not found — install MuMu or set CRK_WRAITH_ADB")
        port = int(port or 16384)
        device = Device(path, port)
        try:
            width, height = device.connect()
        except AdbError as exc:
            raise StateError(str(exc)) from exc
        # stop the old engine outside the state lock so /api/state polls never block on join()
        with self._lock:
            previous = self.engine
        if previous is not None:
            previous.stop()
        with self._lock:
            self.device = device
            self.hub = self._make_hub(device)
            self.engine = Engine(self.hub, self.store, self.log, lambda: self.config)
        self.log.info(f"connected to {device.serial} — {width}x{height}")
        return self.snapshot()["device"]

    def require_hub(self) -> FrameHub:
        with self._lock:
            if self.hub is None or self.device is None or not self.device.connected:
                raise StateError("no device connected")
            return self.hub

    def frame(self):
        return self.require_hub().frame()

    def stream_frame(self):
        """Preview frame at the engine's tick cadence, so an idle dashboard does not spin adb."""
        hub = self.require_hub()
        with self._lock:
            tick = self.config.tick_ms / 1000.0
        return hub.frame(max_age=max(0.12, min(tick, 2.0)))

    # -- probe ---------------------------------------------------------
    def probe(self) -> list[dict]:
        """Score every action against the current frame without tapping."""
        hub = self.require_hub()
        frame = hub.frame(max_age=0.0)
        with self._lock:
            cfg = self.config
        return probe_actions(frame, cfg, self.store)

    def shutdown(self) -> None:
        """Stop the engine before the server process exits."""
        with self._lock:
            engine = self.engine
        if engine is not None and engine.running:
            engine.stop()

    # -- engine --------------------------------------------------------
    def engine_start(self, dry: bool = False) -> dict:
        with self._lock:
            if self.engine is None:
                raise StateError("no device connected")
            started = self.engine.start(dry=bool(dry))
        if not started:
            self.log.warn("engine already running")
        return self.snapshot()["engine"]

    def engine_stop(self) -> dict:
        with self._lock:
            if self.engine is not None:
                self.engine.stop()
        return self.snapshot()["engine"]

    # -- templates -----------------------------------------------------
    def save_template(self, name: str, png: str) -> dict:
        try:
            clean = sanitize_name(name)
            info = self.store.save_data_url(clean, png)
        except ValueError as exc:
            raise StateError(str(exc)) from exc
        with self._lock:
            # first capture sets the reference width, so later runs on another resolution scale cleanly
            if self.config.template_width == 0 and self.device is not None and self.device.connected:
                self.config.template_width = int(self.device.size[0]) if self.device.size else 0
                self.config.save(self.config_path)
        self.log.info(f"template saved: {info.name}.png ({info.width}x{info.height})")
        return info.to_json()

    def delete_template(self, name: str) -> None:
        try:
            removed = self.store.delete(name)
        except ValueError as exc:
            raise StateError(str(exc)) from exc
        if not removed:
            raise StateError(f"no template named {name}")
        self.log.info(f"template removed: {sanitize_name(name)}.png")

    # -- snapshot ------------------------------------------------------
    def snapshot(self) -> dict:
        with self._lock:
            device = self.device
            engine = self.engine
            engine_json = engine.stats.to_json() if engine else None
            if engine is not None and not engine.running:
                engine_json["running"] = False
            device_json = {
                "connected": bool(device and device.connected),
                "serial": device.serial if device else None,
                "adb": device.adb_path if device else None,
                "port": device.port if device else None,
                "width": device.size[0] if device and device.size else 0,
                "height": device.size[1] if device and device.size else 0,
                "demo": self.demo,
                "last_error": getattr(device, "last_error", "") if device else "",
            }
            return {
                "version": __version__,
                "device": device_json,
                "engine": engine_json,
                "templates": [info.to_json() for info in self.store.list()],
                "profiles": self.list_profiles(),
                "config": self.config.to_json(),
            }
