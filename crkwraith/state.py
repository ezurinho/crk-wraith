"""Shared runtime state: device, engine, templates, config and the event log."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import cv2

from . import __version__, app_settings, autostart, tray
from .adb import DEFAULT_PORT, KEY_CODES, AdbError, Device, detect_adb, scan_ports
from .health import template_health
from .macros import MacroStore, run_macro
from . import mumu
from .quality import template_quality
from .config import Config, default_config, sanitize_name
from .desktop import screen_size
from .doctor import has_failures, run_checks
from .engine import Engine, FrameHub
from .events import EventLog
from .probe import check_templates, probe_actions
from .report import breakdown_history, build_report, render_markdown
from .scheduler import day_allowed, in_window, next_clock_at, next_eligible_at, parse_times
from .templates import TemplateStore
from .updater import Updater
from .webhook import WebhookNotifier
from .window_state import load_window_state

MAX_PIXEL_DIM = 8192
STOP_FRAMES_MAX = 50              # ceiling for stop_frame_keep (the default keeps 10)
STOP_FRAME_RE = re.compile(r"^stop-\d{8}-\d{6}-\d{3}(?:-\d+)?\.png$")
STOP_FRAME_KEY_RE = re.compile(r"^stop-(\d{8}-\d{6}-\d{3})(?:-(\d+))?\.png$")
SCHEDULE_TICK_S = 0.25             # how often the scheduler thread checks the clock
SCHEDULE_RETRY_S = 30.0            # wait before retrying a routine that could not start
SCHEDULE_FIELDS = ("schedule_enabled", "schedule_every_min", "schedule_max_runs", "schedule_times",
                   "schedule_window_start", "schedule_window_end", "schedule_days", "schedule_profile")
ROUTINE_ALL_POLL_S = 0.5           # how often the all-instances batch checks if the engine stopped
BACKUP_DIR = "backups"             # auto backups live in <home>/backups
BACKUP_KEEP = 5                    # how many backup zips to keep
AUTO_BACKUP_EVERY_S = 20 * 3600    # daily auto backup: skip when the last one is newer than this
AUTO_BACKUP_CLOSE_S = 30 * 60      # on close: skip when the last backup is newer than this
AUTO_BACKUP_CHECK_S = 300.0        # how often the scheduler loop looks at the backup folder
BACKUP_MAX_MB = 64                 # biggest backup zip the import accepts
BACKUP_MAX_BYTES = BACKUP_MAX_MB * 1024 * 1024
BACKUP_CONFIG_MAX = 1024 * 1024    # biggest config/crk_config.json read from a backup


def _stop_frame_key(path: Path) -> tuple[str, int]:
    """Chronological sort key: the timestamp, then the collision suffix (-2 sorts after the base)."""
    match = STOP_FRAME_KEY_RE.match(path.name)
    if not match:
        return path.name, 0
    return match.group(1), int(match.group(2) or 1)


class StateError(RuntimeError):
    """A request the dashboard can fix (bad name, no device, validation error)."""


def _open_backup_zip(raw: bytes) -> tuple[zipfile.ZipFile, list[str]]:
    """Open a backup zip and check its size and top-level folders."""
    if not raw:
        raise StateError("empty body")
    if len(raw) > BACKUP_MAX_BYTES:
        raise StateError(f"backup zip is too big (max {BACKUP_MAX_MB} MB)")
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise StateError("body is not a zip archive") from None
    names = archive.namelist()
    allowed = ("config", "templates", "reports", "macros", "profiles")
    if not names or not all(name.split("/", 1)[0] in allowed for name in names):
        raise StateError("not a CRK Wraith backup zip")
    return archive, names


def _read_backup_config(archive: zipfile.ZipFile, names: list[str]) -> dict | None:
    """Read and check config/crk_config.json from a backup zip; None when it has none."""
    if "config/crk_config.json" not in names:
        return None
    try:
        with archive.open("config/crk_config.json") as handle:
            blob = handle.read(BACKUP_CONFIG_MAX + 1)
        if len(blob) > BACKUP_CONFIG_MAX:
            raise ValueError("config is too big")
        payload = json.loads(blob)
        Config.from_json(payload)
    except (ValueError, TypeError, KeyError, RuntimeError, zipfile.BadZipFile, OSError) as err:
        raise StateError(f"config in the backup is invalid: {err}") from None
    return payload


def _read_backup_member(archive: zipfile.ZipFile, names: list[str], name: str, limit: int) -> bytes | None:
    """Read one zip member with a size cap; None when it is missing, unreadable or over the cap."""
    if name not in names:
        return None
    try:
        with archive.open(name) as handle:
            blob = handle.read(limit + 1)
    except (KeyError, zipfile.BadZipFile, OSError, RuntimeError):
        return None
    return blob if len(blob) <= limit else None


class AppState:
    def __init__(self, home: Path, demo: bool = False, routine: bool = False,
                 desktop: bool = False, background: bool = False, no_tray: bool = False) -> None:
        self.home = Path(home)
        self.config_path = self.home / "config" / "crk_config.json"
        self.reports_dir = self.home / "reports"
        self.demo = demo or routine
        self.routine = routine
        self.desktop = bool(desktop)
        self.background = bool(background)
        self.no_tray = bool(no_tray)
        self.app_settings = app_settings.load_app_settings(self.home)
        self.window_ctl = None
        self.tray_ctl = None
        self.tray_active = False
        self.hotkeys_failed: list[str] = []
        self._run_end_listeners: list = []
        self._autostart_backend = autostart.MemoryBackend() if self.demo else None
        self._demo_mumu_started: set[str] = set()
        self._demo_mumu_closed: set[str] = set()
        self._demo_mumu_names: dict[str, str] = {}
        self._demo_mumu_settings: dict[str, dict] = {}
        self._demo_app_states: dict[str, str] = {}
        self._mumu_caps: dict[str, int] = {}
        self.log = EventLog()
        self.store = TemplateStore(self.home / "templates")
        self.macros = MacroStore(self.home / "macros")
        self._macro_lock = threading.RLock()
        self._macro_stop = threading.Event()
        self._macro_thread: threading.Thread | None = None
        self._macro_state = {
            "playing": False, "name": "", "step": 0, "total": 0, "loop": 0, "loops": 0,
            "error": "", "stopped": False, "steps_done": 0,
        }
        self._lock = threading.RLock()
        self._frame_lock = threading.Lock()
        self._sched_lock = threading.RLock()
        self.config = self._load_config()
        self._doctor_lock = threading.Lock()
        self._doctor_cache: dict | None = None
        self.webhook = WebhookNotifier(self.log)
        self._next_run_at: float | None = None
        self._seen_running = False
        self._schedule_warned = ""
        self._goal_notified_day = self._load_goal_day()
        self._schedule_state_path = self.reports_dir / "schedule.json"
        self._scheduled_runs = self._load_scheduled_runs()   # survives a restart, so a cap always holds
        self._schedule_stop = threading.Event()
        self._scheduler_thread: threading.Thread | None = None
        self._fullauto_lock = threading.RLock()
        self._routine_all_lock = threading.Lock()
        self._routine_all_stop = threading.Event()
        self._routine_all_thread: threading.Thread | None = None
        self._routine_all_state = {
            "running": False, "total": 0, "done": 0, "current": "", "current_name": "",
            "current_port": 0, "results": [], "error": "", "started_at": 0.0, "finished_at": 0.0,
        }
        self._auto_backup_at = 0.0
        self.fullauto = None
        self.device: Device | None = None
        self.hub: FrameHub | None = None
        self.engine: Engine | None = None
        if routine:
            from .routine import RoutineDevice, seed_routine

            self.device = RoutineDevice()  # type: ignore[assignment]
            self.hub = self._make_hub(self.device)
            self.engine = self._make_engine(self.hub)
            if not self.store.list():
                seed_routine(self)      # first run: templates and routine config are ready to go
            self.log.info("routine demo ready — reward tiles, battle, ready, claim, confirm, out-of-tickets")
        elif demo:
            from .demo import DemoDevice

            self.device = DemoDevice()  # type: ignore[assignment]
            self.hub = self._make_hub(self.device)
            self.engine = self._make_engine(self.hub)
            self.log.info("demo device ready — synthetic 1280x720 screen, no emulator needed")
        else:
            adb = detect_adb()
            if adb:
                self.log.info(f"adb detected: {adb}")
            else:
                self.log.warn("adb not found — set CRK_WRAITH_ADB or point the dashboard at it")
        from .fullauto import FullAutoDriver
        self.fullauto = FullAutoDriver(self, day_path=self.reports_dir / "fullauto_day.json")
        self._sync_fullauto_config()
        if self.config.full_auto:
            self.fullauto.start(self.config.full_auto_rounds)   # full auto was on: resume it at boot
            self.fullauto.tick()
        if self.engine is not None and self.config.schedule_enabled:
            self._next_run_at = time.time()      # schedule was on: resume it as soon as the server is up
        self.updater = Updater(self)

    # -- scheduler counter on disk --------------------------------------
    def _load_scheduled_runs(self) -> int:
        """Read reports/schedule.json: automatic runs already started against the current cap."""
        path = self._schedule_state_path
        if not path.is_file():
            return 0
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self.log.warn(f"schedule counter unreadable ({exc}) — starting from zero")
            return 0
        try:
            return max(0, int(raw.get("runs_done", 0))) if isinstance(raw, dict) else 0
        except (TypeError, ValueError):
            return 0

    def set_scheduled_runs(self, runs: int) -> None:
        """Restore the max-runs counter (backup restore); negative or garbage values count as zero."""
        try:
            self._scheduled_runs = max(0, int(runs))
        except (TypeError, ValueError):
            self._scheduled_runs = 0
        self._save_scheduled_runs()

    def _save_scheduled_runs(self) -> None:
        """Persist the automatic-run counter so the max-runs cap holds across restarts."""
        path = self._schedule_state_path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"runs_done": int(self._scheduled_runs)}), encoding="utf-8")
        except OSError as exc:
            self.log.warn(f"schedule counter not saved ({exc})")

    # -- config --------------------------------------------------------
    def _make_hub(self, device) -> FrameHub:
        return FrameHub(device, fast=lambda: self.config.fast_capture)

    def _make_engine(self, hub: FrameHub | None) -> Engine:
        return Engine(hub, self.store, self.log, lambda: self.config,
                      on_event=self._on_engine_event, on_stop_frame=self._on_stop_frame,
                      history_path=self.reports_dir / "runs.jsonl", taps_today=self._taps_today)

    def _taps_today(self) -> int:
        """Today's taps (finished runs plus the live run) for the stop_at_daily_goal check."""
        return int(self._today_summary().get("taps") or 0)

    def _on_engine_event(self, event: str, reason: str, taps: int, runtime_s: float, dry: bool) -> bool:
        with self._lock:
            url = self.config.webhook_url
            events = list(self.config.webhook_events)
        sent = self.webhook.notify(url, events, event, reason, taps, runtime_s, dry)
        for listener in list(self._run_end_listeners):
            try:
                listener(event, reason, taps, runtime_s, dry)
            except Exception as exc:
                self.log.warn(f"run end listener failed: {type(exc).__name__}: {exc}")
        return sent

    def add_run_end_listener(self, fn) -> None:
        """Call fn(event, reason, taps, runtime_s, dry) when a run ends on its own."""
        with self._lock:
            if fn not in self._run_end_listeners:
                self._run_end_listeners.append(fn)

    def remove_run_end_listener(self, fn) -> None:
        with self._lock:
            if fn in self._run_end_listeners:
                self._run_end_listeners.remove(fn)

    def _load_goal_day(self) -> str:
        """Read reports/goal_day.json: the day the daily tap goal webhook was already sent."""
        path = self.reports_dir / "goal_day.json"
        if not path.is_file():
            return ""
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        return str(raw.get("day") or "") if isinstance(raw, dict) else ""

    def _save_goal_day(self, day: str) -> None:
        path = self.reports_dir / "goal_day.json"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"day": day}), encoding="utf-8")
        except OSError as exc:
            self.log.warn(f"daily goal day not saved ({exc})")

    def _maybe_goal_webhook(self, today: dict) -> None:
        """Send one daily_goal webhook the first time today's tap goal is reached."""
        goal = int(today.get("tap_goal") or 0)
        taps = int(today.get("taps") or 0)
        day = str(today.get("date") or "")
        if goal <= 0 or taps < goal or not day:
            return
        with self._lock:
            if self._goal_notified_day == day:
                return
            self._goal_notified_day = day
        if not self._on_engine_event("daily_goal", f"daily tap goal reached ({taps}/{goal} taps)", taps, 0.0, False):
            with self._lock:
                if self._goal_notified_day == day:
                    self._goal_notified_day = ""
            return
        self._save_goal_day(day)

    def _on_stop_frame(self, frame, reason: str) -> None:
        with self._lock:
            enabled = self.config.save_stop_frame
        if enabled:
            self.save_stop_frame(frame, reason)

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
            old = self.config
            self._save_active(cfg)
            self.config = cfg
        self._sync_schedule_after_config(old, cfg)
        # 1.85: Auto card settings apply to the running top bot right away.
        self._sync_fullauto_after_config(old, cfg)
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

    def _apply_saved_config(self, target: Path, label: str, name: str) -> dict:
        """Load one saved config file, persist it as the active config and sync live consumers."""
        try:
            cfg = Config.from_json(json.loads(target.read_text(encoding="utf-8")))
        except (ValueError, TypeError, KeyError, OSError) as exc:
            raise StateError(f"{label} {name} is unreadable: {exc}") from exc
        with self._lock:
            old = self.config
            self._save_active(cfg)
            self.config = cfg
            engine = self.engine
        self._sync_schedule_after_config(old, cfg)
        self._sync_fullauto_after_config(old, cfg)
        if engine is not None:
            engine.reset_state()    # old profile's cooldowns/streaks must not leak into the new one
        self.log.info(f"{label} loaded: {name} — {len(cfg.actions)} actions, tick {cfg.tick_ms} ms")
        return cfg.to_json()

    def load_profile(self, name: str) -> dict:
        """Replace the live config with a saved profile and persist it as the active config."""
        clean = self.profile_name(name)
        target = self._profiles_dir() / f"{clean}.json"
        if not target.is_file():
            raise StateError(f"no profile named {clean}")
        return self._apply_saved_config(target, "profile", clean)

    def restore_profile(self, name: str, raw: object) -> str:
        """Write one profile file from a backup after checking it is a valid config."""
        clean = self.profile_name(name)
        try:
            cfg = Config.from_json(raw)
        except (ValueError, TypeError, KeyError) as exc:
            raise StateError(f"profile {clean} is invalid: {exc}") from exc
        directory = self._profiles_dir()
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / f"{clean}.json"
        tmp = target.with_suffix(f".{uuid4().hex[:8]}.tmp")
        tmp.write_text(json.dumps(cfg.to_json(), indent=2), encoding="utf-8")
        tmp.replace(target)
        return clean

    def _load_schedule_profile(self, name: str) -> None:
        """Load a saved profile for a scheduled run; the live schedule settings stay as they are."""
        clean = self.profile_name(name)
        target = self._profiles_dir() / f"{clean}.json"
        if not target.is_file():
            raise StateError(f"no profile named {clean}")
        try:
            cfg = Config.from_json(json.loads(target.read_text(encoding="utf-8")))
        except (ValueError, TypeError, KeyError, OSError) as exc:
            raise StateError(f"profile {clean} is unreadable: {exc}") from exc
        with self._lock:
            old = self.config
            for field in SCHEDULE_FIELDS:
                setattr(cfg, field, getattr(old, field))
            self._save_active(cfg)
            self.config = cfg
            engine = self.engine
        self._sync_fullauto_after_config(old, cfg)
        if engine is not None:
            engine.reset_state()
        self.log.info(f"schedule: profile {clean} loaded — {len(cfg.actions)} actions, tick {cfg.tick_ms} ms")

    def _preset_dirs(self) -> list[tuple[str, Path]]:
        """Bundled presets shipped beside the package, then `<home>/presets` (same name: home wins)."""
        root = Path(__file__).resolve().parent.parent / "presets"
        return [("home", self.home / "presets"), ("bundled", root)]

    def list_presets(self) -> list[dict]:
        """Read-only catalogue of the shipped preset configs: name, action count, tick and where it lives."""
        seen: dict[str, dict] = {}
        for source, folder in self._preset_dirs():
            if not folder.is_dir():
                continue
            for path in sorted(folder.glob("*.json")):
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if not isinstance(raw, dict):
                    continue
                seen.setdefault(path.stem, {
                    "name": path.stem,
                    "actions": len(raw.get("actions") or []),
                    "tick_ms": raw.get("tick_ms"),
                    "source": source,
                })
        return [seen[name] for name in sorted(seen)]

    def load_preset(self, name: str) -> dict:
        """Replace the live config with a shipped preset, validated exactly like a saved profile."""
        clean = self.profile_name(name)
        target = None
        for _, folder in self._preset_dirs():
            candidate = folder / f"{clean}.json"
            if candidate.is_file():
                target = candidate
                break
        if target is None:
            raise StateError(f"no preset named {clean}")
        return self._apply_saved_config(target, "preset", clean)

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
            package = (getattr(self.config, "require_package", "") or "com.devsisters.ck").strip()
            self._read_game_version(self.device, package or "com.devsisters.ck")
            return self.snapshot()["device"]
        path = adb_path or detect_adb()
        if not path:
            raise StateError("adb not found — install MuMu or set CRK_WRAITH_ADB")
        port = int(port or self.last_port() or 16384)
        device = Device(path, port)
        try:
            width, height = device.connect()
        except AdbError as exc:
            raise StateError(str(exc)) from exc
        package = (getattr(self.config, "require_package", "") or "com.devsisters.ck").strip() or "com.devsisters.ck"
        self._read_game_version(device, package)
        self._read_screen(device)
        # stop the old engine outside the state lock so /api/state polls never block on join()
        with self._lock:
            previous = self.engine
        if previous is not None:
            previous.stop()
        with self._lock:
            self.device = device
            self.hub = self._make_hub(device)
            self.engine = self._make_engine(self.hub)
        self._remember_port(port)
        self.log.info(f"connected to {device.serial} — {width}x{height}")
        return self.snapshot()["device"]

    def _read_game_version(self, device, package: str) -> str:
        """Read the installed game version from the device and keep it on the device object."""
        getter = getattr(device, "package_version", None)
        if not callable(getter):
            return str(getattr(device, "game_version", "") or "")
        try:
            version = str(getter(package) or "").strip()
        except Exception:
            version = ""
        try:
            device.game_version = version
        except Exception:
            pass
        self._note_game_version(device, version)
        return version

    def _note_game_version(self, device, version: str) -> None:
        """Compare the game version with the last seen one and flag a game update."""
        if not version:
            return
        path = self.reports_dir / "game_version.txt"
        try:
            previous = path.read_text(encoding="utf-8").strip()
        except OSError:
            previous = ""
        if previous == version:
            return
        try:
            self.reports_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{version}\n", encoding="utf-8")
        except OSError as exc:
            self.log.warn(f"could not remember game version {version}: {exc}")
        if previous:
            try:
                device.game_updated = True
            except Exception:
                pass
            self.log.warn(f"game updated: {previous} \u2192 {version} \u2014 check your templates")

    def _read_screen(self, device) -> dict:
        """Read the screen power state and the stay-awake setting and keep them on the device object."""
        awake = None
        stay = None
        getter = getattr(device, "screen_on", None)
        if callable(getter):
            try:
                awake = getter()
            except Exception:
                awake = None
        stay_getter = getattr(device, "stay_on", None)
        if callable(stay_getter):
            try:
                stay = stay_getter()
            except Exception:
                stay = None
        try:
            device.screen_awake = awake
            device.stay_awake = stay
        except Exception:
            pass
        return {"screen_awake": awake, "stay_on": stay}

    def _mumu_port(self) -> int | None:
        """ADB port of a running MuMu instance: the last used one, else the main one."""
        try:
            info = mumu.list_instances()
        except Exception:
            return None
        rows = [row for row in (info.get("instances") or []) if row.get("android") and row.get("port")]
        if not rows:
            return None
        last = self.last_port()
        for row in rows:
            if last and int(row["port"]) == last:
                return last
        for row in rows:
            if row.get("main"):
                return int(row["port"])
        return int(rows[0]["port"])

    def auto_connect(self, tries: int = 1, wait_s: float = 0.0) -> bool:
        """Try the MuMu port (or the last one) at startup; retries while the emulator boots."""
        if self.demo:
            return False
        attempts = max(1, int(tries or 1))
        last_error = ""
        for attempt in range(attempts):
            port = self._mumu_port()
            try:
                self.connect(port=port)
                return True
            except Exception as exc:
                last_error = str(exc)
                if attempt + 1 < attempts:
                    time.sleep(max(0.0, float(wait_s or 0.0)))
        self.log.warn(f"auto connect failed: {last_error}")
        return False

    def mumu_instances(self) -> dict:
        """List MuMu instances through MuMuManager (demo returns fake rows)."""
        if self.demo:
            rows = mumu.demo_instances(self._demo_mumu_started, self._demo_mumu_closed, self._demo_mumu_names)
            return {"manager": "demo", "instances": rows, "error": "", "demo": True}
        result = mumu.list_instances()
        result["demo"] = False
        if result.get("error"):
            self.log.warn(f"mumu: {result['error']}")
        else:
            self.log.info(f"mumu: {len(result.get('instances') or [])} instance(s) found")
        return result

    def _mumu_index(self, index: int) -> str:
        try:
            idx = int(index)
        except (TypeError, ValueError) as exc:
            raise StateError("bad MuMu instance index") from exc
        if idx < 0:
            raise StateError("bad MuMu instance index")
        return str(idx)

    def mumu_launch(self, index: int) -> dict:
        """Start one MuMu instance (with the game package when set)."""
        key = self._mumu_index(index)
        if self.demo:
            self._demo_mumu_closed.discard(key)
            self._demo_mumu_started.add(key)
            self.log.info(f"mumu: starting instance {key}")
            return {"ok": True, "index": key, "demo": True}
        with self._lock:
            package = str(getattr(self.config, "require_package", "") or "")
        ok, detail = mumu.launch_instance(key, package=package)
        if not ok:
            self.log.warn(f"mumu: could not start instance {key} — {detail}")
            raise StateError(f"could not start MuMu instance {key}: {detail}")
        self.log.info(f"mumu: starting instance {key}")
        return {"ok": True, "index": key}

    def mumu_start_all(self) -> dict:
        """Start every MuMu instance through MuMuManager."""
        if self.demo:
            for key in ("0", "1", "2"):
                self._demo_mumu_closed.discard(key)
                self._demo_mumu_started.add(key)
            self.log.info("mumu: starting all instances")
            return {"ok": True, "demo": True}
        ok, detail = mumu.launch_all()
        if not ok:
            self.log.warn(f"mumu: could not start all instances \u2014 {detail}")
            raise StateError(f"could not start all MuMu instances: {detail}")
        self.log.info("mumu: starting all instances")
        return {"ok": True}

    def mumu_restart(self, index: int) -> dict:
        """Restart one MuMu instance through MuMuManager."""
        key = self._mumu_index(index)
        self._mumu_caps.pop(key, None)
        if self.demo:
            self._demo_mumu_closed.discard(key)
            self._demo_mumu_started.add(key)
            if self._demo_app_state(key) != "not_installed":
                self._demo_app_states[key] = "stopped"
            self.log.info(f"mumu: restarting instance {key}")
            return {"ok": True, "index": key, "demo": True}
        ok, detail = mumu.control_instance(key, "restart")
        if not ok:
            self.log.warn(f"mumu: could not restart instance {key} — {detail}")
            raise StateError(f"could not restart MuMu instance {key}: {detail}")
        self.log.info(f"mumu: restarting instance {key}")
        return {"ok": True, "index": key}

    def mumu_shutdown(self, index: int) -> dict:
        """Close one MuMu instance through MuMuManager."""
        key = self._mumu_index(index)
        self._mumu_caps.pop(key, None)
        if self.demo:
            self._demo_mumu_started.discard(key)
            self._demo_mumu_closed.add(key)
            if self._demo_app_state(key) != "not_installed":
                self._demo_app_states[key] = "stopped"
            self.log.info(f"mumu: closing instance {key}")
            return {"ok": True, "index": key, "demo": True}
        ok, detail = mumu.control_instance(key, "shutdown")
        if not ok:
            self.log.warn(f"mumu: could not close instance {key} — {detail}")
            raise StateError(f"could not close MuMu instance {key}: {detail}")
        self.log.info(f"mumu: closing instance {key}")
        return {"ok": True, "index": key}

    def _demo_settings(self, key: str) -> dict:
        if key not in self._demo_mumu_settings:
            self._demo_mumu_settings[key] = mumu.demo_settings(key)
        return self._demo_mumu_settings[key]

    def mumu_settings(self, index: int) -> dict:
        """Read one MuMu instance's settings and check the low CPU tips."""
        key = self._mumu_index(index)
        if self.demo:
            settings = self._demo_settings(key)
            report = mumu.low_cpu_report(settings)
            return {"index": key, "settings": settings, "checks": report["checks"],
                    "score": report["score"], "total": report["total"], "info": report["info"],
                    "keptlive": report["keptlive"], "prevent_sleep": report["prevent_sleep"],
                    "error": "", "demo": True, "cap": self._mumu_caps.get(key, 100)}
        result = mumu.read_settings(key)
        report = mumu.low_cpu_report(result.get("settings") or {})
        out = {"index": key, "settings": result.get("settings") or {}, "checks": report["checks"],
               "score": report["score"], "total": report["total"], "info": report["info"],
               "keptlive": report["keptlive"], "prevent_sleep": report["prevent_sleep"],
               "error": result.get("error", ""), "demo": False, "cap": self._mumu_caps.get(key, 100)}
        if out["error"]:
            self.log.warn(f"mumu: settings for instance {key} — {out['error']}")
        return out

    def mumu_fix_cpu(self, index: int, keys: list[str] | None = None) -> dict:
        """Turn on low CPU tips for one MuMu instance through MuMuManager."""
        key = self._mumu_index(index)
        wanted = [str(name) for name in (keys or [])] or list(mumu.LOW_CPU_KEYS)
        for name in wanted:
            if name not in mumu.LOW_CPU_KEYS:
                raise StateError(f"unknown low CPU key: {name}")
        if self.demo:
            settings = self._demo_settings(key)
            for name in wanted:
                settings[name] = "true"
                self.log.info(f"mumu: turned on {name} for instance {key}")
            report = mumu.low_cpu_report(settings)
            return {"index": key, "settings": settings, "checks": report["checks"],
                    "score": report["score"], "total": report["total"], "info": report["info"],
                    "keptlive": report["keptlive"], "prevent_sleep": report["prevent_sleep"],
                    "error": "", "demo": True, "applied": wanted, "failed": [],
                    "cap": self._mumu_caps.get(key, 100)}
        applied: list[str] = []
        failed: list[dict] = []
        for name in wanted:
            ok, detail = mumu.set_setting(key, name, "true")
            if ok:
                applied.append(name)
                self.log.info(f"mumu: turned on {name} for instance {key}")
            else:
                detail = mumu.setting_error(detail)
                failed.append({"key": name, "error": detail})
                self.log.warn(f"mumu: could not turn on {name} for instance {key} — {detail}")
        if not applied and failed:
            raise StateError(f"could not turn on {failed[0]['key']} for instance {key}: {failed[0]['error']}")
        result = mumu.read_settings(key)
        report = mumu.low_cpu_report(result.get("settings") or {})
        out = {"index": key, "settings": result.get("settings") or {}, "checks": report["checks"],
               "score": report["score"], "total": report["total"], "info": report["info"],
               "keptlive": report["keptlive"], "prevent_sleep": report["prevent_sleep"],
               "error": result.get("error", ""), "demo": False, "applied": applied, "failed": failed,
               "cap": self._mumu_caps.get(key, 100)}
        if out["error"]:
            self.log.warn(f"mumu: settings for instance {key} — {out['error']}")
        return out

    def mumu_cap_cpu(self, index: int, percent: int) -> dict:
        """Limit one MuMu instance's CPU with the MuMuManager downcpu tool."""
        key = self._mumu_index(index)
        try:
            cap = int(percent)
        except (TypeError, ValueError) as exc:
            raise StateError("cpu cap must be a number from 1 to 100") from exc
        cap = max(mumu.CPU_CAP_MIN, min(mumu.CPU_CAP_MAX, cap))
        if self.demo:
            self._mumu_caps[key] = cap
            self.log.info(f"mumu: cpu cap {cap}% for instance {key}")
            return {"ok": True, "index": key, "percent": cap, "demo": True}
        ok, detail = mumu.cap_cpu(key, cap)
        if not ok:
            self.log.warn(f"mumu: could not cap CPU for instance {key} — {detail}")
            raise StateError(f"could not cap CPU for instance {key}: {detail}")
        self._mumu_caps[key] = cap
        self.log.info(f"mumu: cpu cap {cap}% for instance {key}")
        return {"ok": True, "index": key, "percent": cap}

    def mumu_window(self, index: int, action: str) -> dict:
        """Show or hide one MuMu instance window through MuMuManager."""
        key = self._mumu_index(index)
        act = str(action or "").strip().lower()
        if act not in mumu.WINDOW_ACTIONS:
            raise StateError("action must be show or hide")
        line = "hiding" if act == "hide" else "showing"
        if self.demo:
            self.log.info(f"mumu: {line} instance {key}")
            return {"ok": True, "index": key, "action": act, "demo": True}
        ok, detail = mumu.window_action(key, act)
        if not ok:
            self.log.warn(f"mumu: could not {act} instance {key} — {detail}")
            raise StateError(f"could not {act} MuMu instance {key}: {detail}")
        self.log.info(f"mumu: {line} instance {key}")
        return {"ok": True, "index": key, "action": act}

    def mumu_window_all(self, action: str) -> dict:
        """Show or hide every MuMu instance window through MuMuManager."""
        act = str(action or "").strip().lower()
        if act not in mumu.WINDOW_ACTIONS:
            raise StateError("action must be show or hide")
        line = "hiding" if act == "hide" else "showing"
        if self.demo:
            self.log.info(f"mumu: {line} all instances")
            return {"ok": True, "action": act, "demo": True}
        ok, detail = mumu.window_all(act)
        if not ok:
            self.log.warn(f"mumu: could not {act} all instances — {detail}")
            raise StateError(f"could not {act} all MuMu instances: {detail}")
        self.log.info(f"mumu: {line} all instances")
        return {"ok": True, "action": act}

    def mumu_tile(self) -> dict:
        """Move every running MuMu window into a grid on the screen."""
        if self.demo:
            rows = mumu.demo_instances(self._demo_mumu_started, self._demo_mumu_closed, self._demo_mumu_names)
            running = [row for row in rows if row.get("state") == "running"]
            if not running:
                raise StateError("no running MuMu instance to tile")
            screen_w, screen_h = 1920, 1080
            rects = mumu.tile_rects(len(running), screen_w, screen_h)
            placed = [{"index": row["index"], "name": row["name"], **rect}
                      for row, rect in zip(running, rects, strict=True)]
            warnings = [{"index": row["index"], "name": row["name"], "text": mumu.TILE_STRETCH_WARN}
                        for row in running if mumu.window_fixed(self._demo_settings(row["index"])) is False]
            if warnings:
                names = ", ".join(row["name"] for row in warnings)
                self.log.warn(f"mumu: window size is not fixed on {names} — tiling can change the game resolution")
            self.log.info(f"mumu: tiled {len(placed)} window(s)")
            return {"ok": True, "tiled": len(placed), "screen": [screen_w, screen_h],
                    "windows": placed, "warnings": warnings, "demo": True}
        info = mumu.list_instances()
        if info.get("error"):
            self.log.warn(f"mumu: {info['error']}")
            raise StateError(info["error"])
        running = [row for row in (info.get("instances") or []) if row.get("state") == "running"]
        if not running:
            raise StateError("no running MuMu instance to tile")
        screen_w, screen_h = screen_size()
        rects = mumu.tile_rects(len(running), screen_w, screen_h)
        placed: list[dict] = []
        failed: list[dict] = []
        for row, rect in zip(running, rects, strict=True):
            ok, detail = mumu.layout_window(row["index"], rect["x"], rect["y"], rect["w"], rect["h"])
            if ok:
                placed.append({"index": row["index"], "name": row["name"], **rect})
            else:
                failed.append({"index": row["index"], "name": row["name"], "error": detail})
        if not placed and failed:
            self.log.warn(f"mumu: could not tile windows — {failed[0]['error']}")
            raise StateError(f"could not tile MuMu windows: {failed[0]['error']}")
        warnings = self._tile_warnings(placed, info.get("manager") or None)
        if warnings:
            names = ", ".join(row["name"] for row in warnings)
            self.log.warn(f"mumu: window size is not fixed on {names} — tiling can change the game resolution")
        self.log.info(f"mumu: tiled {len(placed)} window(s)")
        return {"ok": True, "tiled": len(placed), "screen": [screen_w, screen_h],
                "windows": placed, "failed": failed, "warnings": warnings}

    def _tile_warnings(self, placed: list[dict], manager: str | None = None) -> list[dict]:
        """Warn when a tiled window is not fixed in size: resizing can change the game resolution."""
        warnings: list[dict] = []
        for item in placed:
            info = mumu.read_settings(item["index"], manager=manager)
            if info.get("error"):
                continue
            if mumu.window_fixed(info.get("settings")) is False:
                warnings.append({"index": item["index"], "name": item["name"], "text": mumu.TILE_STRETCH_WARN})
        return warnings

    def mumu_tool(self, index: int, name: str) -> dict:
        """Trigger one MuMu window tool (top_most, fullscreen, volume_mute, go_home, go_back, rotate)."""
        key = self._mumu_index(index)
        tool = str(name or "").strip().lower()
        if tool not in mumu.TOOL_FUNCS:
            raise StateError("tool must be top_most, fullscreen, volume_mute, go_home, go_back or rotate")
        if self.demo:
            self.log.info(f"mumu: tool {tool} on instance {key}")
            return {"ok": True, "index": key, "tool": tool, "demo": True}
        ok, detail = mumu.tool_func(key, tool)
        if not ok:
            self.log.warn(f"mumu: could not run {tool} on instance {key} — {detail}")
            raise StateError(f"could not run {tool} on MuMu instance {key}: {detail}")
        self.log.info(f"mumu: tool {tool} on instance {key}")
        return {"ok": True, "index": key, "tool": tool}

    def mumu_rename(self, index: int, name: str) -> dict:
        """Rename one MuMu instance through MuMuManager."""
        key = self._mumu_index(index)
        try:
            clean = mumu.clean_name(name)
        except ValueError as exc:
            raise StateError(str(exc)) from exc
        if self.demo:
            self._demo_mumu_names[key] = clean
            self._demo_settings(key)["player_name"] = clean
            self.log.info(f"mumu: renamed instance {key} to {clean}")
            return {"ok": True, "index": key, "name": clean, "demo": True}
        ok, detail = mumu.rename_instance(key, clean)
        if not ok:
            self.log.warn(f"mumu: could not rename instance {key} — {detail}")
            raise StateError(f"could not rename MuMu instance {key}: {detail}")
        self.log.info(f"mumu: renamed instance {key} to {clean}")
        return {"ok": True, "index": key, "name": clean}

    def mumu_setting(self, index: int, key: str, value: str) -> dict:
        """Write one safe MuMu instance setting (app_keptlive, prevent_sleep) through MuMuManager."""
        idx = self._mumu_index(index)
        name = str(key or "").strip().lower()
        if name not in mumu.SAFE_SETTINGS:
            raise StateError("setting must be app_keptlive or prevent_sleep")
        val = str(value or "").strip().lower()
        if val not in ("true", "false"):
            raise StateError("value must be true or false")
        if self.demo:
            settings = self._demo_settings(idx)
            settings[name] = val
            self.log.info(f"mumu: set {name} to {val} for instance {idx}")
            return {"ok": True, "index": idx, "key": name, "value": val, "demo": True}
        ok, detail = mumu.set_setting(idx, name, val)
        if not ok:
            detail = mumu.setting_error(detail)
            self.log.warn(f"mumu: could not set {name} for instance {idx} — {detail}")
            raise StateError(f"could not set {name} for MuMu instance {idx}: {detail}")
        self.log.info(f"mumu: set {name} to {val} for instance {idx}")
        return {"ok": True, "index": idx, "key": name, "value": val}

    def _demo_app_state(self, key: str) -> str:
        if key in self._demo_app_states:
            return self._demo_app_states[key]
        return {"0": "running", "1": "stopped", "2": "not_installed"}.get(key, "stopped")

    def mumu_app_state(self, index: int) -> dict:
        """Check whether the game is running, stopped or not installed on one MuMu instance."""
        key = self._mumu_index(index)
        with self._lock:
            package = (getattr(self.config, "require_package", "") or "com.devsisters.ck").strip()
        package = package or "com.devsisters.ck"
        if self.demo:
            state = self._demo_app_state(key)
            return {"ok": True, "index": key, "package": package, "state": state, "error": "", "demo": True}
        result = mumu.app_state(key, package)
        out = {"ok": not result.get("error"), "index": key, "package": package,
               "state": result.get("state", ""), "error": result.get("error", "")}
        if out["error"]:
            self.log.warn(f"mumu: app state for instance {key} — {out['error']}")
        return out

    def mumu_app(self, index: int, action: str) -> dict:
        """Launch or close the game on one MuMu instance through MuMuManager."""
        key = self._mumu_index(index)
        act = str(action or "").strip().lower()
        if act not in mumu.APP_ACTIONS:
            raise StateError("action must be launch or close")
        with self._lock:
            package = (getattr(self.config, "require_package", "") or "com.devsisters.ck").strip()
        package = package or "com.devsisters.ck"
        line = "launched" if act == "launch" else "closed"
        expected = "running" if act == "launch" else "stopped"
        if self.demo:
            if self._demo_app_state(key) == "not_installed":
                raise StateError(f"Cookie Run: Kingdom is not installed on instance {key}")
            self._demo_app_states[key] = expected
            self.log.info(f"mumu: {line} {package} on instance {key}")
            return {"ok": True, "index": key, "action": act, "package": package,
                    "state": expected, "demo": True}
        ok, detail = mumu.app_control(key, act, package)
        if not ok:
            self.log.warn(f"mumu: could not {act} {package} on instance {key} — {detail}")
            raise StateError(f"could not {act} Cookie Run: Kingdom on instance {key}: {detail}")
        self.log.info(f"mumu: {line} {package} on instance {key}")
        state = expected
        check = mumu.app_state(key, package)
        if check.get("state"):
            state = check["state"]
        return {"ok": True, "index": key, "action": act, "package": package, "state": state}

    def last_port(self) -> int | None:
        """The MuMu port that last connected on this home folder, or None."""
        path = self.reports_dir / "last_port.txt"
        try:
            raw = path.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        return int(raw) if raw.isdigit() and 0 < int(raw) < 65536 else None

    def _remember_port(self, port: int) -> None:
        try:
            self.reports_dir.mkdir(parents=True, exist_ok=True)
            (self.reports_dir / "last_port.txt").write_text(f"{int(port)}\n", encoding="utf-8")
        except OSError as exc:
            self.log.warn(f"could not remember adb port {port}: {exc}")

    def scan_devices(self) -> list[dict]:
        """Probe the usual MuMu ADB ports and name any emulator that answers (demo names the synthetic one)."""
        if self.demo:
            port = int(self.snapshot()["device"].get("port") or 16384)
            return [{"port": port, "serial": f"127.0.0.1:{port}", "state": "device", "current": True}]
        path = detect_adb()
        if not path:
            raise StateError("adb not found — install MuMu or set CRK_WRAITH_ADB")
        current = getattr(self.device, "serial", "") if self.device is not None else ""
        rows = scan_ports(path)
        for row in rows:
            row["current"] = row["serial"] == current
        if rows:
            self.log.info("port scan found " + ", ".join(str(row["port"]) for row in rows))
        return rows

    def device_tap(self, x: int, y: int, hold_ms: int = 0) -> dict:
        """One manual tap (or hold) from the dashboard. Refused while the engine is tapping."""
        with self._lock:
            device = self.device
            engine = self.engine
        if device is None or not getattr(device, "connected", False):
            raise StateError("no device connected")
        if engine is not None and engine.running and not engine.paused:
            raise StateError("engine is running — stop or pause it first")
        tx, ty = int(x), int(y)
        size = getattr(device, "size", None)
        if size and len(size) == 2 and int(size[0]) > 0 and int(size[1]) > 0:
            tx = max(0, min(int(size[0]) - 1, tx))
            ty = max(0, min(int(size[1]) - 1, ty))
        hold = max(0, min(3000, int(hold_ms or 0)))
        used_hold = hold > 0 and callable(getattr(device, "press", None))
        try:
            if used_hold:
                device.press(tx, ty, hold)
            else:
                device.tap(tx, ty)
        except AdbError as exc:
            self.log.error(f"manual tap failed: {exc}")
            raise
        line = f"manual hold ({tx}, {ty}, {hold} ms)" if used_hold else f"manual tap ({tx}, {ty})"
        self.log.add("tap", line)
        return {"ok": True, "x": tx, "y": ty, "hold_ms": hold}

    def device_launch_game(self) -> dict:
        """Open Cookie Run: Kingdom on the emulator with the launcher intent (adb monkey)."""
        with self._lock:
            device = self.device
            cfg = self.config
        if device is None or not getattr(device, "connected", False):
            raise StateError("no device connected")
        package = (getattr(cfg, "require_package", "") or "com.devsisters.ck").strip() or "com.devsisters.ck"
        launcher = getattr(device, "launch_game", None)
        try:
            if callable(launcher):
                detail = launcher(package)
            else:
                detail = device.shell("monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1")
        except AdbError as exc:
            self.log.error(f"open game failed: {exc}")
            raise
        except Exception as exc:
            raise StateError(f"could not open the game: {exc}") from exc
        self.log.info(f"game launched ({package})")
        return {"ok": True, "package": package, "detail": str(detail or "").strip()[:200]}

    def device_restart_game(self) -> dict:
        """Close Cookie Run: Kingdom and open it again on the emulator."""
        with self._lock:
            device = self.device
            cfg = self.config
        if device is None or not getattr(device, "connected", False):
            raise StateError("no device connected")
        package = (getattr(cfg, "require_package", "") or "com.devsisters.ck").strip() or "com.devsisters.ck"
        restart = getattr(device, "restart_game", None)
        try:
            if callable(restart):
                detail = restart(package)
            else:
                device.shell("am", "force-stop", package)
                launcher = getattr(device, "launch_game", None)
                if callable(launcher):
                    detail = launcher(package)
                else:
                    detail = device.shell("monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1")
        except AdbError as exc:
            self.log.error(f"restart game failed: {exc}")
            raise
        except Exception as exc:
            raise StateError(f"could not restart the game: {exc}") from exc
        self._read_game_version(device, package)
        self.log.info(f"game restarted ({package})")
        return {"ok": True, "package": package, "detail": str(detail or "").strip()[:200]}

    def device_swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 300) -> dict:
        """One manual swipe (drag) from the dashboard. Refused while the engine is tapping."""
        with self._lock:
            device = self.device
            engine = self.engine
        if device is None or not getattr(device, "connected", False):
            raise StateError("no device connected")
        if engine is not None and engine.running and not engine.paused:
            raise StateError("engine is running — stop or pause it first")
        ax, ay, bx, by = int(x1), int(y1), int(x2), int(y2)
        size = getattr(device, "size", None)
        if size and len(size) == 2 and int(size[0]) > 0 and int(size[1]) > 0:
            width, height = int(size[0]), int(size[1])
            ax = max(0, min(width - 1, ax))
            ay = max(0, min(height - 1, ay))
            bx = max(0, min(width - 1, bx))
            by = max(0, min(height - 1, by))
        duration = max(1, min(5000, int(ms or 300)))
        swipe = getattr(device, "swipe", None)
        try:
            if callable(swipe):
                swipe(ax, ay, bx, by, duration)
            else:
                device.tap(ax, ay)
        except AdbError as exc:
            self.log.error(f"manual swipe failed: {exc}")
            raise
        if callable(swipe):
            self.log.add("tap", f"manual swipe ({ax}, {ay}) -> ({bx}, {by}) · {duration} ms")
        else:
            self.log.add("tap", f"manual tap ({ax}, {ay})")
        return {"ok": True, "x1": ax, "y1": ay, "x2": bx, "y2": by, "ms": duration}

    def device_key(self, key: str) -> dict:
        """Send one Android navigation key (back or home) from the dashboard."""
        name = str(key or "").strip().lower()
        if name not in KEY_CODES:
            raise StateError("key must be back or home")
        with self._lock:
            device = self.device
            engine = self.engine
        if device is None or not getattr(device, "connected", False):
            raise StateError("no device connected")
        if engine is not None and engine.running and not engine.paused:
            raise StateError("engine is running — stop or pause it first")
        try:
            sender = getattr(device, "keyevent", None)
            if callable(sender):
                sender(name)
            else:
                device.shell("input", "keyevent", str(KEY_CODES[name]))
        except AdbError as exc:
            self.log.error(f"manual key {name} failed: {exc}")
            raise
        self.log.add("tap", f"manual key {name}")
        return {"ok": True, "key": name}

    def device_wake(self) -> dict:
        """Wake the emulator screen and dismiss a lock screen that has no PIN."""
        with self._lock:
            device = self.device
        if device is None or not getattr(device, "connected", False):
            raise StateError("no device connected")
        waker = getattr(device, "wake", None)
        try:
            if callable(waker):
                waker()
            else:
                device.shell("input", "keyevent", "224")
                device.shell("wm", "dismiss-keyguard")
        except AdbError as exc:
            self.log.error(f"wake screen failed: {exc}")
            raise
        except Exception as exc:
            raise StateError(f"could not wake the screen: {exc}") from exc
        screen = self._read_screen(device)
        self.log.info("screen woken")
        return {"ok": True, "awake": bool(screen["screen_awake"])}

    def device_stay_on(self, on: bool = True) -> dict:
        """Keep the emulator screen on while plugged in (`svc power stayon`)."""
        with self._lock:
            device = self.device
        if device is None or not getattr(device, "connected", False):
            raise StateError("no device connected")
        want = bool(on)
        setter = getattr(device, "set_stay_on", None)
        try:
            if callable(setter):
                setter(want)
            else:
                device.shell("svc", "power", "stayon", "true" if want else "false")
        except AdbError as exc:
            self.log.error(f"keep screen on failed: {exc}")
            raise
        except Exception as exc:
            raise StateError(f"could not change keep screen on: {exc}") from exc
        screen = self._read_screen(device)
        value = bool(screen["stay_on"]) if screen["stay_on"] is not None else want
        self.log.info(f"keep screen on: {'on' if value else 'off'}")
        return {"ok": True, "stay_on": value}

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

    def template_health(self) -> dict:
        """Check referenced vs stored templates and duplicate PNG content; no device needed."""
        with self._lock:
            cfg = self.config
        infos = self.store.list()
        digests = {}
        for info in infos:
            try:
                digests[info.name] = hashlib.sha256(self.store.png_path(info.name).read_bytes()).hexdigest()
            except OSError:
                continue
        return template_health(cfg.to_json(), [info.name for info in infos], digests)

    def template_quality(self) -> dict:
        """Flag tiny, large, flat or blurry template crops without a device frame."""
        return template_quality(self.store.current())

    def check_templates(self) -> dict:
        """Score every stored template PNG on the current frame; nothing is tapped or saved."""
        hub = self.require_hub()
        frame = hub.frame(max_age=0.0)
        with self._lock:
            cfg = self.config
        rows = check_templates(frame, cfg, self.store)
        return {"templates": rows, "confidence": cfg.confidence, "count": len(rows)}

    def shutdown(self) -> None:
        """Stop the scheduler and the engine before the server process exits."""
        self.updater.stop()
        self.scheduler_stop()
        self.stop_macro()
        self._routine_all_stop.set()
        with self._lock:
            engine = self.engine
        if engine is not None and engine.running:
            engine.stop()
        with self._routine_all_lock:
            thread = self._routine_all_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(1.0)
        self._auto_backup_close()
        self.webhook.wait(1.0)

    # -- engine --------------------------------------------------------
    def _wake_for_start(self) -> None:
        """Wake the emulator screen before the engine starts when wake_on_start is on. Never blocks a start."""
        with self._lock:
            cfg = self.config
            device = self.device
        if not getattr(cfg, "wake_on_start", True) or device is None:
            return
        if not getattr(device, "connected", False):
            return
        try:
            state = ""
            reader = getattr(device, "wakefulness", None)
            if callable(reader):
                state = str(reader() or "")
            if state == "Awake":
                return
            waker = getattr(device, "wake", None)
            if callable(waker):
                waker()
            else:
                device.shell("input", "keyevent", "224")
            self.log.info("woke the screen before start")
        except Exception as exc:
            self.log.warn(f"could not wake the screen before start: {exc}")

    def _launch_for_start(self) -> None:
        """Open the game before the engine starts when launch_on_start is on. Never blocks a start."""
        with self._lock:
            cfg = self.config
            device = self.device
        if not getattr(cfg, "launch_on_start", False) or device is None:
            return
        if not getattr(device, "connected", False):
            return
        try:
            self.device_launch_game()
        except Exception as exc:
            self.log.warn(f"could not open the game before start: {exc}")

    def engine_start(self, dry: bool = False) -> dict:
        self.stop_macro()
        self._wake_for_start()
        self._launch_for_start()
        with self._lock:
            if self.engine is None:
                raise StateError("no device connected")
            started = self.engine.start(dry=bool(dry))
        if not started:
            self.log.warn("engine already running")
        return self.snapshot()["engine"]

    def engine_stop(self) -> dict:
        with self._lock:
            engine = self.engine
            cfg = self.config
        if engine is not None:
            engine.stop()
        with self._sched_lock:
            self._seen_running = False
            if cfg.schedule_enabled and engine is not None:
                # manual Stop resets the timer: the next automatic run waits a full interval from now
                self._next_run_at = self._arm_next(cfg, time.time())
                self._schedule_warned = ""
        return self.snapshot()["engine"]

    # -- full auto ---------------------------------------------------------
    def _sync_fullauto_config(self) -> None:
        if self.fullauto is None:
            return
        cfg = self.config
        self.fullauto.plan.daily_rounds = int(getattr(cfg, "full_auto_daily_rounds", 0) or 0)
        self.fullauto._launch_enabled = bool(getattr(cfg, "full_auto_launch", True))

    def _sync_fullauto_after_config(self, old: Config, cfg: Config) -> None:
        self._sync_fullauto_config()
        if self.fullauto is not None and old.full_auto_rounds != cfg.full_auto_rounds:
            self.fullauto.plan.rounds = int(getattr(cfg, "full_auto_rounds", 0) or 0)

    def _save_full_auto(self, on: bool) -> None:
        with self._lock:
            raw = self.config.to_json()
            raw["full_auto"] = bool(on)
            self._save_active(Config.from_json(raw))

    def fullauto_start(self, rounds: int | None = None, daily_rounds: int | None = None) -> dict:
        with self._fullauto_lock:
            cfg = self.config
            self._save_full_auto(True)
            with self._lock:
                self.config.full_auto = True
            self._sync_fullauto_config()
            self.fullauto.start(cfg.full_auto_rounds if rounds is None else int(rounds), daily_rounds=daily_rounds)
            self._sync_fullauto_config()
            self.fullauto.tick()
            return self.fullauto.status()

    def fullauto_stop(self) -> dict:
        with self._fullauto_lock:
            self._save_full_auto(False)
            with self._lock:
                self.config.full_auto = False
            self.fullauto.stop()
            return self.fullauto.status()

    def fullauto_status(self) -> dict:
        return self.fullauto.status() if self.fullauto is not None else {}

    def _routine_problem(self) -> str:
        """Why the routine cannot run right now (empty when it is ready to start)."""
        with self._lock:
            cfg = self.config
        if not cfg.stop_template:
            return "routine is not set up — set a stop template so the run can end on its own"
        present = {info.name for info in self.store.list()}
        needed = {cfg.stop_template} | {a.template for a in cfg.actions if a.enabled}
        needed |= {a.gate_template for a in cfg.actions if a.enabled and a.gate_template}
        if cfg.quiet_template:
            needed.add(cfg.quiet_template)
        missing = sorted(needed - present)
        if missing:
            return "routine is not set up — missing templates: " + ", ".join(missing)
        if not any(a.enabled for a in cfg.actions):
            return "routine is not set up — no enabled actions"
        return ""

    def engine_run_routine(self) -> dict:
        """Start one full routine pass: reset the scene when the device supports it and start the engine.

        Fail closed with a clear StateError when the config has no stop template or a referenced template
        is missing, so the dashboard's run-routine button never starts a loop that cannot end.
        """
        self.stop_macro()
        with self._lock:
            engine = self.engine
            device = self.device
        if engine is None or device is None or not device.connected:
            raise StateError("no device connected")
        # A run whose thread is still unwinding (archiving, stop frame) has already stopped; start() joins it.
        if engine.running and not engine.stopping:
            raise StateError("engine is already running")
        problem = self._routine_problem()
        if problem:
            raise StateError(problem)
        self._wake_for_start()
        self._launch_for_start()
        reset = getattr(device, "reset_scene", None)
        if callable(reset):
            reset()
        self.log.info("routine once — starting from the home scene")
        started = engine.start(dry=False)
        if not started:
            raise StateError("engine could not start")
        return self.snapshot()["engine"]

    # -- routine on all running instances ---------------------------------
    def _routine_all_rows(self) -> list[dict]:
        """Running MuMu instances with an ADB port, in index order."""
        if self.demo:
            rows = mumu.demo_instances(self._demo_mumu_started, self._demo_mumu_closed, self._demo_mumu_names)
        else:
            info = mumu.list_instances()
            if info.get("error"):
                raise StateError(info["error"])
            rows = info.get("instances") or []
        out: list[dict] = []
        for row in rows:
            if row.get("state") != "running":
                continue
            try:
                port = int(row.get("port") or 0)
            except (TypeError, ValueError):
                port = 0
            if port <= 0:
                continue
            index = str(row.get("index", ""))
            out.append({"index": index, "name": str(row.get("name") or f"MuMu {index}"), "port": port})
        return out

    def _routine_all_update(self, **patch) -> None:
        with self._routine_all_lock:
            self._routine_all_state.update(patch)

    def routine_all_status(self) -> dict:
        with self._routine_all_lock:
            out = dict(self._routine_all_state)
            out["results"] = [dict(row) for row in self._routine_all_state.get("results") or []]
        return out

    def routine_all_start(self) -> dict:
        """Run the routine on every running MuMu instance, one by one, in a background thread."""
        with self._routine_all_lock:
            thread = self._routine_all_thread
            if thread is not None and thread.is_alive():
                raise StateError("routine on all instances is already running")
        with self._lock:
            engine = self.engine
        if engine is not None and engine.running and not engine.stopping:
            raise StateError("engine is already running")
        problem = self._routine_problem()
        if problem:
            raise StateError(problem)
        rows = self._routine_all_rows()
        if not rows:
            raise StateError("no running MuMu instance to run")
        self._routine_all_stop.clear()
        with self._routine_all_lock:
            self._routine_all_state = {
                "running": True, "total": len(rows), "done": 0, "current": "", "current_name": "",
                "current_port": 0, "results": [], "error": "", "started_at": time.time(), "finished_at": 0.0,
            }
            thread = threading.Thread(target=self._routine_all_loop, args=(rows,), name="crk-routine-all",
                                      daemon=True)
            self._routine_all_thread = thread
            thread.start()
        self.log.info(f"routine all: starting {len(rows)} instance(s)")
        return self.routine_all_status()

    def routine_all_stop(self) -> dict:
        """Stop the all-instances batch and the routine it is running."""
        self._routine_all_stop.set()
        with self._lock:
            engine = self.engine
        if engine is not None and engine.running:
            engine.stop()
        with self._routine_all_lock:
            thread = self._routine_all_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(2.0)
        self.log.info("routine all: stop asked")
        return self.routine_all_status()

    def _routine_all_loop(self, rows: list[dict]) -> None:
        results: list[dict] = []
        error = ""
        try:
            for pos, row in enumerate(rows, start=1):
                if self._routine_all_stop.is_set():
                    break
                self._routine_all_update(current=row["index"], current_name=row["name"],
                                         current_port=row["port"], done=pos - 1)
                self.log.info(f"routine all: {row['name']} ({pos}/{len(rows)})")
                entry = {"index": row["index"], "name": row["name"], "port": row["port"],
                         "ok": False, "reason": "", "error": ""}
                try:
                    entry["reason"] = self._routine_all_one(row)
                    entry["ok"] = True
                except Exception as exc:
                    entry["error"] = str(exc)
                    self.log.warn(f"routine all: {row['name']} failed — {exc}")
                results.append(entry)
                self._routine_all_update(results=list(results), done=len(results))
                if self._routine_all_stop.is_set():
                    break
        except Exception as exc:
            error = str(exc)
            self.log.warn(f"routine all: stopped — {exc}")
        finally:
            ok = sum(1 for row in results if row["ok"])
            if self._routine_all_stop.is_set():
                self.log.info(f"routine all: stopped — {ok} of {len(rows)} instance(s) done")
            else:
                self.log.info(f"routine all: finished — {ok} of {len(rows)} instance(s) done")
            with self._routine_all_lock:
                self._routine_all_state.update({
                    "running": False, "done": len(results), "current": "", "current_name": "",
                    "current_port": 0, "results": list(results), "error": error, "finished_at": time.time(),
                })

    def _routine_all_one(self, row: dict) -> str:
        """Connect to one instance, run the routine and wait until the engine stops. Returns the stop reason."""
        if self.demo:
            self._routine_all_stop.wait(0.2)
            return "demo"
        port = int(row["port"])
        with self._lock:
            device = self.device
            current_port = int(getattr(device, "port", 0) or 0) if device is not None else 0
            connected = bool(device is not None and getattr(device, "connected", False))
        if not (connected and current_port == port):
            self.connect(port=port)
        self.engine_run_routine()
        with self._lock:
            engine = self.engine
        while engine is not None and engine.running and not self._routine_all_stop.is_set():
            self._routine_all_stop.wait(ROUTINE_ALL_POLL_S)
        if self._routine_all_stop.is_set():
            if engine is not None and engine.running:
                engine.stop()
            return "stopped"
        reason = str(getattr(getattr(engine, "stats", None), "stop_reason", "") or "")
        return reason or "finished"

    def engine_pause(self, paused: bool = True) -> dict:
        """Manual pause/resume. Pausing twice is a no-op; resuming an unpaused engine is a no-op too."""
        with self._lock:
            engine = self.engine
            if engine is None:
                raise StateError("no device connected")
            if not engine.running:
                raise StateError("engine is not running")
            if paused:
                engine.pause()
            else:
                engine.resume()
        return self.snapshot()["engine"]

    def engine_finish(self, on: bool = True) -> dict:
        """Let this run end on its own, then stay stopped instead of auto-restarting (on=False cancels)."""
        with self._lock:
            engine = self.engine
            if engine is None:
                raise StateError("no device connected")
            if not engine.running:
                raise StateError("engine is not running")
            engine.finish(bool(on))
        return self.snapshot()["engine"]

    def clear_run_history(self) -> int:
        """Drop the finished-run history from memory and from reports/runs.jsonl."""
        engine = self.engine
        with self._lock:
            removed = engine.clear_history() if engine is not None else 0
        if removed:
            self.log.info(f"run history cleared ({removed})")
        return removed

    def annotate_run(self, started_at: object, ended_at: object, tag: str = "", note: str = "") -> dict:
        """Save a run journal tag/note on one finished run (memory and runs.jsonl)."""
        with self._lock:
            engine = self.engine
        if engine is None:
            raise StateError("no device connected")
        try:
            row = engine.annotate_run(started_at, ended_at, tag, note)
        except ValueError as exc:
            raise StateError(str(exc)) from exc
        if row is None:
            raise StateError("no finished run matches that start and end")
        bits = []
        if row.get("tag"):
            bits.append(f"tag {row['tag']}")
        if row.get("note"):
            bits.append("note saved")
        self.log.info("run journal updated — " + (" · ".join(bits) if bits else "cleared"))
        return row

    def delete_run(self, started_at: object, ended_at: object) -> dict:
        """Delete one finished run from the history and reports/runs.jsonl."""
        with self._lock:
            engine = self.engine
        if engine is None:
            raise StateError("no device connected")
        try:
            removed = engine.delete_run(started_at, ended_at)
        except ValueError as exc:
            raise StateError(str(exc)) from exc
        if removed is None:
            raise StateError("no finished run matches that start and end")
        self.log.info(f"run deleted — {int(removed.get('taps') or 0)} taps")
        return removed

    def engine_reset(self) -> dict:
        """Replace the engine's counters with a fresh EngineStats (running/dry kept)."""
        with self._lock:
            if self.engine is None:
                raise StateError("no device connected")
            self.engine.reset_stats()
        self.log.info("session reset (counters zeroed)")
        return self.snapshot()["engine"]

    # -- routine scheduler ---------------------------------------------
    def _sync_schedule_after_config(self, old: Config, new: Config) -> None:
        """Arm the timer when the schedule is switched on; disarm it when switched off."""
        with self._sched_lock:
            if not new.schedule_enabled:
                self._next_run_at = None
                self._schedule_warned = ""
                self._scheduled_runs = 0
                self._save_scheduled_runs()
                return
            if not old.schedule_enabled:
                engine_running = bool(self.engine is not None and self.engine.running)
                self._seen_running = engine_running
                self._scheduled_runs = 0
                self._save_scheduled_runs()
                # first automatic run is due now when the loop is idle; a running loop arms N min after it ends
                if engine_running:
                    self._next_run_at = None
                elif parse_times(new.schedule_times):
                    self._next_run_at = self._arm_next(new, time.time())
                else:
                    self._next_run_at = time.time()
                self._schedule_warned = ""

    @staticmethod
    def _arm_next(cfg: Config, moment: float) -> float:
        """When the next automatic run is due: the next clock time when schedule_times is set, else N min."""
        times = parse_times(cfg.schedule_times)
        if times:
            upcoming = next_clock_at(moment, times, cfg.schedule_days)
            if upcoming is not None:
                return upcoming
        return moment + cfg.schedule_every_min * 60.0

    def _schedule_json(self, now: float | None = None) -> dict:
        moment = time.time() if now is None else float(now)
        with self._lock:
            cfg = self.config
        with self._sched_lock:
            next_at = self._next_run_at
            runs_done = self._scheduled_runs
        cap_reached = cfg.schedule_max_runs > 0 and runs_done >= cfg.schedule_max_runs
        if cap_reached:
            next_at = None
        times = parse_times(cfg.schedule_times)
        eligible = None
        if cfg.schedule_enabled and next_at is not None:
            if times:
                eligible = next_clock_at(moment, times, cfg.schedule_days)
            else:
                eligible = next_eligible_at(next_at, cfg.schedule_window_start, cfg.schedule_window_end,
                                            cfg.schedule_days)
        return {
            "enabled": bool(cfg.schedule_enabled),
            "every_min": int(cfg.schedule_every_min),
            "times": cfg.schedule_times,
            "window_start": cfg.schedule_window_start,
            "window_end": cfg.schedule_window_end,
            "days": cfg.schedule_days,
            "day_allowed": day_allowed(moment, cfg.schedule_days),
            "in_window": in_window(moment, cfg.schedule_window_start, cfg.schedule_window_end, cfg.schedule_days),
            "next_run_at": round(eligible, 3) if eligible is not None else None,
            "next_run_in_s": max(0, round(eligible - moment)) if eligible is not None else None,
            "runs_done": int(runs_done),
            "max_runs": int(cfg.schedule_max_runs),
            "cap_reached": bool(cap_reached),
        }

    def schedule_tick(self, now: float | None = None) -> dict:
        """One scheduler pass: start the routine when due and inside the window. Safe to call with a fake clock."""
        moment = time.time() if now is None else float(now)
        with self._lock:
            cfg = self.config
            engine = self.engine
            device = self.device
        should_start = False
        blocked: str | None = None
        with self._sched_lock:
            if not cfg.schedule_enabled:
                self._next_run_at = None
                self._schedule_warned = ""
            else:
                running = bool(engine is not None and engine.running)
                was_running = self._seen_running
                if running:
                    self._seen_running = True
                else:
                    self._seen_running = False
                    times = parse_times(cfg.schedule_times)
                    if was_running:
                        # a run just finished or was stopped: next one a full interval later
                        self._next_run_at = self._arm_next(cfg, moment)
                        self._schedule_warned = ""
                    elif self._next_run_at is None:
                        self._next_run_at = self._arm_next(cfg, moment) if times else moment
                    capped = cfg.schedule_max_runs > 0 and self._scheduled_runs >= cfg.schedule_max_runs
                    if capped:
                        self._next_run_at = None
                    inside = bool(times) or in_window(moment, cfg.schedule_window_start,
                                                      cfg.schedule_window_end, cfg.schedule_days)
                    if (not capped and self._next_run_at is not None and moment >= self._next_run_at
                            and inside):
                        if engine is not None and device is not None and getattr(device, "connected", False):
                            should_start = True
        if should_start:
            with self._lock:
                profile = str(getattr(self.config, "schedule_profile", "") or "")
            if profile:
                try:
                    self._load_schedule_profile(profile)
                except StateError as exc:
                    self.log.warn(f"schedule: profile {profile} not loaded — {exc}")
            try:
                self.engine_run_routine()
                with self._sched_lock:
                    self._next_run_at = None
                    self._seen_running = True
                    self._schedule_warned = ""
                    self._scheduled_runs += 1
                    done = self._scheduled_runs
                    self._save_scheduled_runs()
                self.log.info("schedule: routine started")
                cap = self.config.schedule_max_runs
                if cap > 0 and done >= cap:
                    self.log.info(f"schedule: max runs reached ({cap}) — disarmed")
            except StateError as exc:
                blocked = str(exc)
                with self._sched_lock:
                    self._next_run_at = moment + SCHEDULE_RETRY_S
                    first = self._schedule_warned != blocked
                    self._schedule_warned = blocked
                if first:
                    self.log.warn(f"schedule: routine not started — {blocked}")
        result = self._schedule_json(moment)
        if blocked is not None:
            result["blocked"] = blocked
        return result

    def scheduler_start(self) -> None:
        """Start the background scheduler thread (idempotent; called from the app lifespan)."""
        with self._sched_lock:
            if self._scheduler_thread is not None and self._scheduler_thread.is_alive():
                return
            self._schedule_stop.clear()
            self._scheduler_thread = threading.Thread(target=self._scheduler_loop, name="crk-scheduler", daemon=True)
            self._scheduler_thread.start()

    def _scheduler_loop(self) -> None:
        while not self._schedule_stop.wait(SCHEDULE_TICK_S):
            try:
                self.schedule_tick()
                if self.fullauto is not None:
                    self.fullauto.tick()
                self._goal_tick()
                self._auto_backup_tick()
            except Exception as exc:            # a bad clock/config must never kill the timer thread
                self.log.warn(f"schedule tick failed: {type(exc).__name__}: {exc}")

    def _goal_tick(self) -> None:
        """Send the daily_goal webhook even when no dashboard is polling the snapshot."""
        with self._lock:
            cfg = self.config
        if not cfg.daily_tap_goal or not cfg.webhook_url or "daily_goal" not in cfg.webhook_events:
            return
        self._maybe_goal_webhook(self._today_summary())

    def scheduler_stop(self) -> None:
        self._schedule_stop.set()
        with self._sched_lock:
            thread = self._scheduler_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(1.0)
        with self._sched_lock:
            if self._scheduler_thread is thread:
                self._scheduler_thread = None

    # -- webhook test --------------------------------------------------
    def webhook_test(self, url: str | None = None) -> dict:
        """POST a synchronous test notification. Uses the saved URL when `url` is blank."""
        with self._lock:
            saved = self.config.webhook_url
        target = str(url).strip() if url is not None and str(url).strip() else saved
        result = self.webhook.test(target)
        if result.get("ok"):
            self.log.info(f"webhook test ok · {result.get('detail', '')}")
        else:
            self.log.warn(f"webhook test failed · {result.get('detail', '')}")
        return result

    # -- macros --------------------------------------------------------
    def list_macros(self) -> list[dict]:
        return self.macros.list()

    def macro_status(self) -> dict:
        with self._macro_lock:
            status = dict(self._macro_state)
            thread = self._macro_thread
        status["playing"] = bool(thread is not None and thread.is_alive())
        return status

    def save_macro(self, name: str, steps: object) -> dict:
        try:
            saved = self.macros.save(name, steps)
        except ValueError as exc:
            raise StateError(str(exc)) from exc
        self.log.info(f"macro saved: {saved['name']} — {saved['steps']} steps")
        return saved

    def delete_macro(self, name: str) -> bool:
        try:
            removed = self.macros.delete(name)
        except ValueError as exc:
            raise StateError(str(exc)) from exc
        if removed:
            self.log.info(f"macro deleted: {name}")
        return removed

    def play_macro(self, name: str, loops: int = 1, speed: float = 1.0) -> dict:
        """Play a saved macro on the device in a background thread."""
        with self._lock:
            device = self.device
            engine = self.engine
        if device is None or not getattr(device, "connected", False):
            raise StateError("no device connected")
        if engine is not None and engine.running and not engine.paused:
            raise StateError("engine is running — stop or pause it first")
        try:
            steps = self.macros.load(name)
        except ValueError as exc:
            raise StateError(str(exc)) from exc
        try:
            loop_count = max(1, min(50, int(loops or 1)))
            rate = max(0.25, min(4.0, float(speed or 1.0)))
        except (TypeError, ValueError) as exc:
            raise StateError("loops and speed must be numbers") from exc
        with self._macro_lock:
            thread = self._macro_thread
            if thread is not None and thread.is_alive():
                raise StateError("a macro is already playing")
            self._macro_stop.clear()
            self._macro_state = {
                "playing": True, "name": sanitize_name(name), "step": 0, "total": len(steps),
                "loop": 0, "loops": loop_count, "error": "", "stopped": False, "steps_done": 0,
            }
            self._macro_thread = threading.Thread(
                target=self._macro_loop, args=(device, steps, loop_count, rate),
                name="crk-macro", daemon=True,
            )
            self._macro_thread.start()
        self.log.info(f"macro playing: {sanitize_name(name)} — {len(steps)} steps x{loop_count}")
        return self.macro_status()

    def _macro_loop(self, device, steps: list[dict], loops: int, speed: float) -> None:
        def on_step(loop: int, index: int, step: dict) -> None:
            with self._macro_lock:
                self._macro_state["loop"] = loop + 1
                self._macro_state["step"] = index + 1
                self._macro_state["steps_done"] = self._macro_state.get("steps_done", 0) + 1

        result = run_macro(device, steps, loops=loops, speed=speed, stop=self._macro_stop,
                           log=self.log, on_step=on_step)
        with self._macro_lock:
            self._macro_state["playing"] = False
            self._macro_state["error"] = result.get("error", "")
            self._macro_state["stopped"] = bool(result.get("stopped"))
            self._macro_state["steps_done"] = int(result.get("steps", 0))
        if result.get("error"):
            self.log.error(f"macro failed: {result['error']}")
        elif result.get("stopped"):
            self.log.info(f"macro stopped ({result.get('steps', 0)} steps)")
        else:
            self.log.info(f"macro done ({result.get('steps', 0)} steps)")

    def stop_macro(self) -> dict:
        """Ask the macro playback thread to stop and wait briefly for it."""
        self._macro_stop.set()
        with self._macro_lock:
            thread = self._macro_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(1.0)
        return self.macro_status()

    # -- stop frames ---------------------------------------------------
    def save_stop_frame(self, frame, reason: str = "", now: float | None = None) -> str | None:
        """Write the last captured frame as reports/stop-<stamp>.png; keep the newest 10."""
        if frame is None or not hasattr(frame, "shape"):
            return None
        ok, buf = cv2.imencode(".png", frame)
        if not ok:
            raise ValueError("could not encode stop frame")
        data = buf.tobytes()
        stamp = datetime.fromtimestamp(time.time() if now is None else float(now))
        base = f"stop-{stamp.strftime('%Y%m%d-%H%M%S')}-{stamp.microsecond // 1000:03d}"
        with self._frame_lock:
            self.reports_dir.mkdir(parents=True, exist_ok=True)
            name = f"{base}.png"
            suffix = 2
            while (self.reports_dir / name).exists():
                name = f"{base}-{suffix}.png"
                suffix += 1
            target = self.reports_dir / name
            tmp = self.reports_dir / f".{name}.tmp"
            tmp.write_bytes(data)
            tmp.replace(target)
            self._write_frame_meta(target, reason)
            self._prune_stop_frames()
        self.log.info(f"stop frame saved: {name}" + (f" — {reason}" if reason else ""))
        return name

    def _write_frame_meta(self, png: Path, reason: str) -> None:
        """Keep the stop reason next to the PNG (`<name>.json`); a failed write never loses the frame."""
        if not reason:
            return
        sidecar = png.with_suffix(".json")
        try:
            sidecar.write_text(json.dumps({"reason": str(reason)[:200]}), encoding="utf-8")
        except OSError:
            pass

    def _stop_frame_keep(self) -> int:
        """How many stop frames to keep: the `stop_frame_keep` setting, capped at STOP_FRAMES_MAX."""
        return max(1, min(STOP_FRAMES_MAX, int(self.config.stop_frame_keep)))

    def _prune_stop_frames(self, keep: int | None = None) -> None:
        keep = self._stop_frame_keep() if keep is None else keep
        frames = sorted((path for path in self.reports_dir.glob("stop-*.png")
                         if STOP_FRAME_RE.match(path.name)), key=_stop_frame_key)
        if len(frames) <= keep:
            return
        for old in frames[: len(frames) - keep]:
            for sidecar in (old, old.with_suffix(".json")):
                try:
                    sidecar.unlink()
                except OSError:
                    pass

    def clear_stop_frames(self) -> int:
        """Delete every saved stop frame; returns how many PNGs were removed."""
        removed = 0
        with self._frame_lock:
            if self.reports_dir.is_dir():
                for path in self.reports_dir.glob("stop-*.png"):
                    for file in (path, path.with_suffix(".json")):
                        try:
                            file.unlink()
                        except OSError:
                            pass
                    removed += 1
        if removed:
            self.log.info(f"stop frames cleared ({removed})")
        return removed

    def list_stop_frames(self) -> list[dict]:
        """Saved stop frames, newest first (bounded to the `stop_frame_keep` setting)."""
        with self._frame_lock:
            if not self.reports_dir.is_dir():
                return []
            paths = [path for path in self.reports_dir.iterdir()
                     if path.is_file() and STOP_FRAME_RE.match(path.name)]
            paths.sort(key=_stop_frame_key, reverse=True)
            frames: list[dict] = []
            for path in paths[: self._stop_frame_keep()]:
                try:
                    info = path.stat()
                except OSError:
                    continue
                entry = {
                    "name": path.name,
                    "url": f"/api/report/frames/{path.name}",
                    "bytes": int(info.st_size),
                    "saved_at": round(info.st_mtime, 3),
                }
                try:
                    meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
                    if isinstance(meta, dict) and meta.get("reason"):
                        entry["reason"] = str(meta["reason"])
                except (OSError, ValueError):
                    pass
                frames.append(entry)
            return frames

    def stop_frame_path(self, name: str) -> Path | None:
        """Resolve one saved stop frame by exact safe name; None when missing or invalid."""
        if not STOP_FRAME_RE.match(str(name or "")):
            return None
        with self._frame_lock:
            root = self.reports_dir.resolve()
            path = (self.reports_dir / name).resolve()
            if path.parent != root or not path.is_file():
                return None
            return path

    def delete_stop_frame(self, name: str) -> bool:
        """Delete one saved stop frame and its reason sidecar; False when the name is unknown or unsafe."""
        path = self.stop_frame_path(name)
        if path is None:
            return False
        with self._frame_lock:
            for file in (path, path.with_suffix(".json")):
                try:
                    file.unlink()
                except OSError:
                    pass
        self.log.info(f"stop frame deleted: {path.name}")
        return True

    def latest_stop_frame_path(self) -> Path | None:
        frames = self.list_stop_frames()
        return self.stop_frame_path(frames[0]["name"]) if frames else None

    # -- today summary -------------------------------------------------
    def _event_summary(self, now: datetime | None = None) -> dict:
        """Current in-game event from config: name, active flag, window percent and time left.

        The event comes from the config fields `event_name`, `event_from` and
        `event_to` (local "YYYY-MM-DD HH:MM"). No network call: the dashboard
        only reports what the operator entered.
        """
        name = str(getattr(self.config, "event_name", "") or "").strip()
        blank = {"name": name, "active": False, "state": "none", "progress": 0.0,
                 "remaining_s": None, "from": "", "to": ""}
        if not name:
            return blank

        def parse(value: str) -> datetime | None:
            text = str(value or "").strip().replace("T", " ")
            for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                try:
                    return datetime.strptime(text, fmt)
                except ValueError:
                    continue
            return None

        start = parse(getattr(self.config, "event_from", ""))
        end = parse(getattr(self.config, "event_to", ""))
        now = now or datetime.now()
        out = dict(blank, **{"from": start.isoformat(sep=" ") if start else "",
                             "to": end.isoformat(sep=" ") if end else ""})
        if end is not None and now >= end:
            out.update(active=False, state="ended", progress=1.0, remaining_s=0)
            return out
        if start is not None and now < start:
            out.update(active=False, state="upcoming",
                       remaining_s=max(0, int((start - now).total_seconds())))
            return out
        progress = 0.0
        if start is not None and end is not None and end > start:
            progress = max(0.0, min(1.0, (now - start).total_seconds() / (end - start).total_seconds()))
        remaining = int((end - now).total_seconds()) if end is not None else None
        out.update(active=True, state="active", progress=round(progress, 4), remaining_s=remaining)
        return out

    def _today_summary(self, now: datetime | None = None) -> dict:
        """Runs, taps and failures for the local calendar day: finished history plus a live run."""
        today = (now or datetime.now()).date()
        with self._lock:
            engine = self.engine
            history = engine.history() if engine is not None else []
            live = None
            if engine is not None and engine.running:
                stats = engine.stats
                live = (stats.started_at, int(stats.taps), int(stats.failures))
        runs = taps = failures = 0
        for run in history:
            ended = float(run.get("ended_at") or 0.0)
            if ended and datetime.fromtimestamp(ended).date() == today:
                runs += 1
                taps += int(run.get("taps") or 0)
                failures += int(run.get("failures") or 0)
        if live is not None:
            started, live_taps, live_failures = live
            if started and datetime.fromtimestamp(started).date() == today:
                runs += 1
                taps += live_taps
                failures += live_failures
        goal = int(self.config.daily_tap_goal or 0)
        pct = min(100, max(1, round(taps * 100 / goal))) if goal > 0 and taps > 0 else 0
        return {"date": today.isoformat(), "runs": runs, "taps": taps, "failures": failures,
                "tap_goal": goal, "goal_pct": pct}

    def report(self) -> dict:
        """Run summary for the dashboard / tools: device, engine numbers, per-action fires and config."""
        return build_report(self.snapshot())

    def report_markdown(self) -> str:
        return render_markdown(self.report())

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

    def rename_template(self, old: str, new: str) -> dict:
        """Rename the PNG and repoint any action, stop template or profile that referenced it."""
        try:
            info = self.store.rename(old, new)
        except ValueError as exc:
            raise StateError(str(exc)) from exc
        old_clean = sanitize_name(old)
        new_clean = info.name
        if new_clean == old_clean:
            # same name after sanitising ("play" -> "Play"): nothing to repoint, nothing to write
            return {"template": info.to_json(), "config": self.config_json(),
                    "repinned": False, "profiles_updated": []}
        with self._lock:
            repinned_actions = [a for a in self.config.actions
                                if a.template == old_clean or a.gate_template == old_clean]
            repinned_stop = self.config.stop_template == old_clean
            repinned_quiet = self.config.quiet_template == old_clean
            changed = bool(repinned_actions) or repinned_stop or repinned_quiet
            if changed:
                for action in repinned_actions:
                    if action.template == old_clean:
                        action.template = new_clean
                    if action.gate_template == old_clean:
                        action.gate_template = new_clean
                if repinned_stop:
                    self.config.stop_template = new_clean
                if repinned_quiet:
                    self.config.quiet_template = new_clean
                try:
                    self._save_active(self.config)
                except StateError:
                    # put memory and disk back the way they were before the rename
                    for action in repinned_actions:
                        if action.template == new_clean:
                            action.template = old_clean
                        if action.gate_template == new_clean:
                            action.gate_template = old_clean
                    if repinned_stop:
                        self.config.stop_template = old_clean
                    if repinned_quiet:
                        self.config.quiet_template = old_clean
                    try:
                        self.store.rename(new_clean, old_clean)
                    except ValueError:
                        pass        # the PNG stays renamed; the config still points at the old name
                    raise
        # profiles can reference the old name even when the live config does not
        profiles_updated = self._repoint_profiles(old_clean, new_clean)
        self.log.info(f"template renamed: {old_clean}.png -> {new_clean}.png"
                      + (" (config updated)" if changed else ""))
        return {"template": info.to_json(), "config": self.config_json(),
                "repinned": changed, "profiles_updated": profiles_updated}

    def _repoint_profiles(self, old_clean: str, new_clean: str) -> list[str]:
        """Saved profiles hold full configs: swap the template name there too so loading one stays valid."""
        directory = self._profiles_dir()
        if not directory.is_dir():
            return []
        updated: list[str] = []
        for path in sorted(directory.glob("*.json")):
            if not path.is_file() or path.stem != path.stem.lower():
                continue
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(raw, dict):
                continue
            touched = False
            for action in raw.get("actions") or []:
                if not isinstance(action, dict):
                    continue
                if action.get("template") == old_clean:
                    action["template"] = new_clean
                    touched = True
                if action.get("gate_template") == old_clean:
                    action["gate_template"] = new_clean
                    touched = True
            if raw.get("stop_template") == old_clean:
                raw["stop_template"] = new_clean
                touched = True
            if raw.get("quiet_template") == old_clean:
                raw["quiet_template"] = new_clean
                touched = True
            if not touched:
                continue
            tmp = path.with_suffix(f".{uuid4().hex[:8]}.tmp")
            tmp.write_text(json.dumps(raw, indent=2), encoding="utf-8")
            tmp.replace(path)
            updated.append(path.stem)
        return updated

    def doctor(self) -> dict:
        """Run the environment checks against the live state (demo mode skips the emulator probe).

        One sweep at a time: a second caller while adb is still answering gets the last result.
        """
        if not self._doctor_lock.acquire(blocking=False):
            cached = self._doctor_cache
            if cached is not None:
                return {**cached, "cached": True}
            return {"checks": [{"name": "doctor", "status": "warn", "detail": "a check is already running",
                                "hint": "retry in a moment"}], "failures": 0, "ok": True, "cached": False}
        try:
            port = getattr(self.device, "port", None) or DEFAULT_PORT
            adb_path = None if self.demo else getattr(self.device, "adb_path", None)
            checks = run_checks(self.home, port=port, adb_path=adb_path, probe_device=not self.demo)
            result = {
                "checks": [
                    {"name": c.name, "status": c.status, "detail": c.detail, "hint": c.hint} for c in checks
                ],
                "failures": len([c for c in checks if c.status == "fail"]),
                "ok": not has_failures(checks),
                "cached": False,
            }
            self._doctor_cache = result
            return result
        finally:
            self._doctor_lock.release()

    def template_references(self, name: str) -> dict:
        """Who points at this template: action templates, action gates and the stop template."""
        slug = sanitize_name(name)
        return {
            "actions": [a.name for a in self.config.actions if a.template == slug],
            "gates": [a.name for a in self.config.actions if a.gate_template == slug],
            "stop": self.config.stop_template == slug,
        }

    def delete_template(self, name: str) -> dict:
        try:
            slug = sanitize_name(name)
        except ValueError as exc:
            raise StateError(str(exc)) from exc
        refs = self.template_references(slug)
        quiet = self.config.quiet_template == slug
        try:
            removed = self.store.delete(name)
        except ValueError as exc:
            raise StateError(str(exc)) from exc
        if not removed:
            raise StateError(f"no template named {name}")
        if refs["actions"] or refs["gates"] or refs["stop"] or quiet:
            who = []
            if refs["actions"]:
                who.append("action(s) " + ", ".join(refs["actions"]))
            if refs["gates"]:
                who.append("gate of " + ", ".join(refs["gates"]))
            if refs["stop"]:
                who.append("stop template")
            if quiet:
                who.append("quiet template")
            self.log.warn(f"template removed: {slug}.png — still referenced by {'; '.join(who)}")
        else:
            self.log.info(f"template removed: {slug}.png")
        return {"deleted": name, "references": refs}

    # -- desktop app ---------------------------------------------------
    def app_info(self) -> dict:
        """Version, mode, data folder, window memory and start-with-Windows state."""
        backend = self._autostart_backend
        supported = autostart.supported(backend)
        window = load_window_state(self.home)
        return {
            "version": __version__,
            "mode": "demo" if self.demo else ("desktop" if self.desktop else "browser"),
            "frozen": bool(getattr(sys, "frozen", False)),
            "home": str(self.home),
            "autostart": {
                "enabled": autostart.is_enabled(backend) if supported else False,
                "supported": supported,
                "command": autostart.launch_command(),
            },
            "window": {
                "width": window["width"],
                "height": window["height"],
                "x": window["x"],
                "y": window["y"],
                "maximized": window["maximized"],
            },
            "desktop": {
                "tray": bool(self.tray_active),
                "tray_available": tray.supported(),
                "close_to_tray": bool(self.app_settings["close_to_tray"]),
                "notify_run_end": bool(self.app_settings["notify_run_end"]),
                "notify_sound": bool(self.app_settings.get("notify_sound", False)),
                "hotkeys": bool(self.app_settings["hotkeys"]),
                "skipped_version": str(self.app_settings.get("skipped_version", "")),
                "hotkeys_failed": list(self.hotkeys_failed),
                "hotkeys_text": tray.hotkey_text(),
                "on_top": bool(self.app_settings["on_top"]),
                "connect_on_start": bool(self.app_settings.get("connect_on_start", True)),
                "auto_backup": bool(self.app_settings.get("auto_backup", False)),
                "backup_keep": int(self.app_settings.get("backup_keep", BACKUP_KEEP)),
                "window_open": bool(getattr(self.window_ctl, "visible", False)),
            },
            "backup": self.backup_info(),
        }

    def set_autostart(self, enabled: bool) -> dict:
        """Write or remove the HKCU Run value; fail closed when Windows refuses it."""
        backend = self._autostart_backend
        if not autostart.supported(backend):
            raise StateError("start with Windows is only available on Windows")
        want = bool(enabled)
        if not autostart.set_enabled(want, backend):
            raise StateError("could not change start with Windows")
        self.log.info(f"start with Windows {'on' if want else 'off'}")
        return self.app_info()

    def set_app_settings(self, patch: dict) -> dict:
        """Save the desktop app settings and apply them to the window and the tray."""
        clean = {}
        for key, value in (patch or {}).items():
            if key not in app_settings.DEFAULTS:
                continue
            if key == "skipped_version":
                clean[key] = app_settings.clean_version(value)
            elif key == "backup_keep":
                clean[key] = app_settings.clean_keep(value)
            else:
                clean[key] = bool(value)
        if not clean:
            raise StateError("no app settings to change")
        with self._lock:
            merged = dict(self.app_settings)
            merged.update(clean)
            self.app_settings = app_settings.normalise(merged)
        if not app_settings.save_app_settings(self.home, self.app_settings):
            raise StateError("could not save app settings")
        if "on_top" in clean and self.window_ctl is not None:
            self.window_ctl.set_on_top(self.app_settings["on_top"])
        if self.tray_ctl is not None:
            try:
                self.tray_ctl.apply(self.app_settings)
                self.hotkeys_failed = list(getattr(self.tray_ctl, "hotkeys_failed", []) or [])
            except Exception as exc:
                self.log.warn(f"tray settings failed: {exc}")
        for key, value in clean.items():
            if key == "skipped_version":
                self.log.info(f"update v{value} skipped" if value else "skipped update cleared")
            else:
                self.log.info(f"{app_settings.LABELS[key]} {'on' if value else 'off'}")
        return self.app_info()

    def restore_app_settings(self, raw: dict) -> dict:
        """Replace the desktop app settings from a backup and apply them to the window and the tray."""
        clean = app_settings.normalise(raw)
        with self._lock:
            self.app_settings = clean
        if not app_settings.save_app_settings(self.home, clean):
            raise StateError("could not save app settings")
        if self.window_ctl is not None:
            self.window_ctl.set_on_top(clean["on_top"])
        if self.tray_ctl is not None:
            try:
                self.tray_ctl.apply(clean)
                self.hotkeys_failed = list(getattr(self.tray_ctl, "hotkeys_failed", []) or [])
            except Exception as exc:
                self.log.warn(f"tray settings failed: {exc}")
        self.log.info("app settings restored")
        return self.app_info()

    # -- backup --------------------------------------------------------
    def backups_dir(self) -> Path:
        return self.home / BACKUP_DIR

    def list_backups(self) -> list[dict]:
        """Saved backup zips, newest first."""
        folder = self.backups_dir()
        rows: list[dict] = []
        try:
            paths = list(folder.glob("crk-wraith-backup-*.zip"))
        except OSError:
            paths = []
        for path in paths:
            try:
                stat = path.stat()
            except OSError:
                continue
            rows.append({"name": path.name, "bytes": int(stat.st_size), "mtime": float(stat.st_mtime)})
        rows.sort(key=lambda row: (row["mtime"], row["name"]), reverse=True)
        return rows

    def _last_backup_at(self) -> float:
        rows = self.list_backups()
        return float(rows[0]["mtime"]) if rows else 0.0

    def backup_info(self) -> dict:
        rows = self.list_backups()
        last = rows[0] if rows else None
        return {
            "auto": bool(self.app_settings.get("auto_backup", False)),
            "count": len(rows),
            "last": last["name"] if last else "",
            "last_at": last["mtime"] if last else 0.0,
            "folder": str(self.backups_dir()),
            "items": rows,
        }

    def backup_path(self, name: str) -> Path | None:
        """One saved backup zip by name, or None when the name is not a saved backup."""
        clean = str(name or "").strip()
        if (not clean or Path(clean).name != clean or not clean.startswith("crk-wraith-backup-")
                or not clean.endswith(".zip")):
            return None
        path = self.backups_dir() / clean
        return path if path.is_file() else None

    def build_backup_zip(self) -> bytes:
        """One zip with config, templates, macros, profiles, app settings, run history and schedule counter."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("config/crk_config.json",
                             json.dumps(self.config_json(), indent=2, ensure_ascii=False))
            app_path = app_settings.settings_path(self.home)
            if app_path.is_file():
                archive.write(app_path, "config/app.json")
            for info in self.store.list():
                try:
                    archive.write(self.store.png_path(info.name), f"templates/{info.name}.png")
                except OSError:
                    continue
            for row in self.list_macros():
                path = self.macros.folder / f"{row['name']}.json"
                if path.is_file():
                    archive.write(path, f"macros/{row['name']}.json")
            profiles_dir = self._profiles_dir()
            for name in self.list_profiles():
                path = profiles_dir / f"{name}.json"
                if path.is_file():
                    archive.write(path, f"profiles/{name}.json")
            for name in ("runs.jsonl", "schedule.json"):
                path = self.reports_dir / name
                if path.is_file():
                    archive.write(path, f"reports/{name}")
        return buffer.getvalue()

    def _backup_name(self, folder: Path) -> Path:
        """A fresh backup zip path in the backups folder for right now."""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = folder / f"crk-wraith-backup-{stamp}.zip"
        bump = 1
        while target.exists():
            bump += 1
            target = folder / f"crk-wraith-backup-{stamp}-{bump}.zip"
        return target

    def _prune_backups(self, folder: Path, keep_name: str) -> int:
        """Delete the oldest backup zips past the keep count; returns how many went."""
        keep = max(1, int(self.app_settings.get("backup_keep", BACKUP_KEEP)))
        others = [row for row in self.list_backups() if row["name"] != keep_name]
        removed = 0
        for row in others[keep - 1:]:
            try:
                (folder / row["name"]).unlink()
                removed += 1
            except OSError:
                continue
        return removed

    def write_backup(self) -> dict:
        """Save a backup zip in <home>/backups and keep only the newest ones."""
        data = self.build_backup_zip()
        folder = self.backups_dir()
        folder.mkdir(parents=True, exist_ok=True)
        target = self._backup_name(folder)
        tmp = target.with_suffix(".zip.tmp")
        tmp.write_bytes(data)
        tmp.replace(target)
        removed = self._prune_backups(folder, target.name)
        self.log.info(f"backup saved: {BACKUP_DIR}/{target.name} ({max(1, len(data) // 1024)} KB)")
        return {"name": target.name, "path": str(target), "bytes": len(data), "removed": removed}

    def save_backup(self) -> dict:
        """Save a backup zip now (the App card button) and return its name and the backup info."""
        try:
            saved = self.write_backup()
        except OSError as exc:
            self.log.warn(f"could not save the backup: {exc}")
            raise StateError(f"could not save the backup: {exc}") from exc
        return {"ok": True, "name": saved["name"], "bytes": saved["bytes"],
                "removed": saved["removed"], "backup": self.backup_info()}

    def restore_zip(self, raw: bytes) -> dict:
        """Apply a backup zip: templates, config, macros, profiles, app settings and schedule counter.
        History rows are merged, never dropped."""
        archive, names = _open_backup_zip(raw)
        restored: dict = {"config": False, "templates": [], "macros": [], "profiles": [],
                          "app_settings": False, "history_added": 0, "schedule": False}
        config_payload = _read_backup_config(archive, names)
        if config_payload is not None:
            try:
                self.set_config(config_payload)
                restored["config"] = True
            except (ValueError, StateError, TypeError, KeyError, zipfile.BadZipFile, OSError) as err:
                raise StateError(f"config in the backup is invalid: {err}") from None
        if "config/app.json" in names:
            try:
                saved_app = json.loads(archive.read("config/app.json"))
            except (ValueError, zipfile.BadZipFile, OSError):
                saved_app = None
            if isinstance(saved_app, dict):
                try:
                    self.restore_app_settings(saved_app)
                    restored["app_settings"] = True
                except StateError:
                    pass
        for info in archive.infolist():
            if not info.filename.startswith("templates/") or not info.filename.endswith(".png"):
                continue
            name = Path(info.filename).name[:-4]
            if not name:
                continue
            try:
                self.store.save_png(name, archive.read(info))
            except (ValueError, zipfile.BadZipFile, OSError):
                continue
            restored["templates"].append(name)
        for info in archive.infolist():
            if not info.filename.startswith("macros/") or not info.filename.endswith(".json"):
                continue
            name = Path(info.filename).name[:-5]
            if not name:
                continue
            try:
                payload = json.loads(archive.read(info))
            except (ValueError, zipfile.BadZipFile, OSError):
                continue
            steps = payload.get("steps") if isinstance(payload, dict) else payload
            try:
                saved_macro = self.macros.save(name, steps)
            except (ValueError, OSError):
                continue
            restored["macros"].append(saved_macro["name"])
        for info in archive.infolist():
            if not info.filename.startswith("profiles/") or not info.filename.endswith(".json"):
                continue
            name = Path(info.filename).name[:-5]
            if not name:
                continue
            try:
                payload = json.loads(archive.read(info))
            except (ValueError, zipfile.BadZipFile, OSError):
                continue
            try:
                restored["profiles"].append(self.restore_profile(name, payload))
            except (StateError, OSError):
                continue
        if "reports/runs.jsonl" in names:
            rows = []
            try:
                text = archive.read("reports/runs.jsonl").decode("utf-8", "replace")
            except (zipfile.BadZipFile, OSError):
                text = ""
            for line in text.splitlines():
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
            if self.engine is not None:
                restored["history_added"] = self.engine.merge_history(rows)
        if "reports/schedule.json" in names:
            try:
                saved = json.loads(archive.read("reports/schedule.json"))
                self.set_scheduled_runs(saved.get("runs_done", 0) if isinstance(saved, dict) else 0)
                restored["schedule"] = True
            except (ValueError, zipfile.BadZipFile, OSError):
                pass
        self.log.info(f"backup restored \u2014 {len(restored['templates'])} templates, "
                      f"{len(restored['macros'])} macros, {len(restored['profiles'])} profiles, "
                      f"{restored['history_added']} new runs")
        return restored

    def read_backup(self, name: str) -> bytes:
        """Raw bytes of one saved backup zip from <home>/backups."""
        path = self.backup_path(name)
        if path is None:
            raise StateError(f"backup not found: {name}")
        try:
            return path.read_bytes()
        except OSError as exc:
            raise StateError(f"could not read the backup: {exc}") from exc

    def preview_backup_zip(self, raw: bytes) -> dict:
        """Say what restoring a backup zip would add or replace, without touching this home."""
        archive, names = _open_backup_zip(raw)
        config_payload = _read_backup_config(archive, names)
        config: dict = {"present": False}
        if config_payload is not None:
            cfg = Config.from_json(config_payload)
            config = {
                "present": True,
                "actions": len(cfg.actions),
                "enabled": sum(1 for action in cfg.actions if action.enabled),
                "tick_ms": int(cfg.tick_ms),
                "stop_template": cfg.stop_template,
                "quiet_template": cfg.quiet_template,
                "daily_tap_goal": int(cfg.daily_tap_goal),
                "schedule_enabled": bool(cfg.schedule_enabled),
            }
        current_templates = {info.name for info in self.store.list()}
        current_macros = {row["name"] for row in self.list_macros()}
        current_profiles = set(self.list_profiles())

        def group(prefix: str, suffix: str, current: set[str]) -> dict:
            items = sorted({
                Path(info.filename).name[: -len(suffix)]
                for info in archive.infolist()
                if info.filename.startswith(prefix) and info.filename.endswith(suffix)
                and Path(info.filename).name[: -len(suffix)]
            })
            new = [item for item in items if item not in current]
            replaces = [item for item in items if item in current]
            return {"count": len(items), "names": items, "new": new, "replaces": replaces}

        templates = group("templates/", ".png", current_templates)
        macros = group("macros/", ".json", current_macros)
        profiles = group("profiles/", ".json", current_profiles)
        app_saved: dict = {"present": False, "settings": {}}
        blob = _read_backup_member(archive, names, "config/app.json", BACKUP_CONFIG_MAX)
        if blob is not None:
            try:
                payload = json.loads(blob)
            except ValueError:
                payload = None
            if isinstance(payload, dict):
                app_saved = {"present": True, "settings": app_settings.normalise(payload)}
        history = {"runs": 0, "new": 0}
        blob = _read_backup_member(archive, names, "reports/runs.jsonl", BACKUP_CONFIG_MAX)
        if blob is not None:
            seen = set()
            if self.engine is not None:
                seen = {(row.get("started_at"), row.get("ended_at")) for row in self.engine.history()}
            runs = 0
            new_runs = 0
            for line in blob.decode("utf-8", "replace").splitlines():
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict) or "started_at" not in row:
                    continue
                runs += 1
                key = (row.get("started_at"), row.get("ended_at"))
                if key not in seen:
                    seen.add(key)
                    new_runs += 1
            history = {"runs": runs, "new": new_runs}
        schedule: dict = {"present": False, "runs_done": 0}
        blob = _read_backup_member(archive, names, "reports/schedule.json", BACKUP_CONFIG_MAX)
        if blob is not None:
            try:
                saved = json.loads(blob)
            except ValueError:
                saved = None
            if isinstance(saved, dict):
                try:
                    runs_done = max(0, int(saved.get("runs_done", 0) or 0))
                except (TypeError, ValueError):
                    runs_done = 0
                schedule = {"present": True, "runs_done": runs_done}
        changes = {
            "new": len(templates["new"]) + len(macros["new"]) + len(profiles["new"]),
            "replaces": len(templates["replaces"]) + len(macros["replaces"]) + len(profiles["replaces"]),
        }
        return {
            "ok": True,
            "config": config,
            "templates": templates,
            "macros": macros,
            "profiles": profiles,
            "app_settings": app_saved,
            "history": history,
            "schedule": schedule,
            "changes": changes,
        }

    def preview_backup(self, name: str) -> dict:
        """What one saved backup zip holds and what restoring it would add or replace."""
        path = self.backup_path(name)
        if path is None:
            raise StateError(f"backup not found: {name}")
        raw = self.read_backup(path.name)
        try:
            stat = path.stat()
        except OSError as exc:
            raise StateError(f"could not read the backup: {exc}") from exc
        preview = self.preview_backup_zip(raw)
        return {"name": path.name, "bytes": int(stat.st_size), "mtime": float(stat.st_mtime), **preview}

    def import_backup(self, raw: bytes) -> dict:
        """Save an uploaded backup zip in <home>/backups after the same checks as restore."""
        archive, names = _open_backup_zip(raw)
        _read_backup_config(archive, names)
        folder = self.backups_dir()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            target = self._backup_name(folder)
            tmp = target.with_suffix(".zip.tmp")
            tmp.write_bytes(raw)
            tmp.replace(target)
        except OSError as exc:
            raise StateError(f"could not save the backup: {exc}") from exc
        removed = self._prune_backups(folder, target.name)
        self.log.info(f"backup imported: {BACKUP_DIR}/{target.name} ({max(1, len(raw) // 1024)} KB)")
        return {"ok": True, "name": target.name, "bytes": len(raw), "removed": removed,
                "backup": self.backup_info()}

    def restore_backup(self, name: str) -> dict:
        """Restore one saved backup zip from <home>/backups."""
        path = self.backup_path(name)
        if path is None:
            raise StateError(f"backup not found: {name}")
        raw = self.read_backup(path.name)
        self.log.info(f"restoring saved backup: {BACKUP_DIR}/{path.name}")
        restored = self.restore_zip(raw)
        return {**restored, "name": path.name, "backup": self.backup_info()}

    def delete_backup(self, name: str) -> dict:
        """Delete one saved backup zip from <home>/backups."""
        path = self.backup_path(name)
        if path is None:
            raise StateError(f"backup not found: {name}")
        try:
            path.unlink()
        except OSError as exc:
            raise StateError(f"could not delete the backup: {exc}") from exc
        self.log.info(f"backup deleted: {BACKUP_DIR}/{path.name}")
        return {"ok": True, "name": path.name, "backup": self.backup_info(), "backups": self.list_backups()}

    def _auto_backup_tick(self) -> None:
        """Daily auto backup while the app runs (checked every few minutes)."""
        if not self.app_settings.get("auto_backup"):
            return
        now = time.time()
        if now < self._auto_backup_at:
            return
        self._auto_backup_at = now + AUTO_BACKUP_CHECK_S
        last = self._last_backup_at()
        if last and now - last < AUTO_BACKUP_EVERY_S:
            return
        try:
            self.write_backup()
        except OSError as exc:
            self.log.warn(f"auto backup failed: {exc}")

    def _auto_backup_close(self) -> None:
        """Save a backup zip when the app closes and auto backup is on (skipped when one is fresh)."""
        if not self.app_settings.get("auto_backup"):
            return
        now = time.time()
        last = self._last_backup_at()
        if last and now - last < AUTO_BACKUP_CLOSE_S:
            return
        try:
            self.write_backup()
        except OSError as exc:
            self.log.warn(f"auto backup failed: {exc}")

    def open_data_folder(self) -> dict:
        """Open the data folder in File Explorer (Windows desktop only)."""
        if self.demo:
            raise StateError("open data folder is not available in demo mode")
        if os.name != "nt":
            raise StateError("open data folder is only available on Windows")
        try:
            os.startfile(str(self.home))  # type: ignore[attr-defined]
        except OSError as exc:
            raise StateError(f"could not open the data folder: {exc}") from exc
        self.log.info(f"data folder opened: {self.home}")
        return {"opened": str(self.home)}

    # -- snapshot ------------------------------------------------------
    def snapshot(self) -> dict:
        with self._lock:
            device = self.device
            engine = self.engine
            engine_json = engine.stats.to_json() if engine else None
            if engine is not None and not engine.running:
                engine_json["running"] = False
            if engine_json is not None:
                engine_json["paused_manual"] = bool(engine is not None and engine.running and engine.paused)
                engine_json["finishing"] = bool(engine is not None and engine.running and engine.finishing)
                engine_json["history"] = engine.history() if engine is not None else []
                engine_json["breakdown"] = breakdown_history(engine_json["history"])
                engine_json["journal"] = {
                    "runs": sum(1 for run in engine_json["history"] if run.get("tag") or run.get("note")),
                    "tags": sorted({run["tag"] for run in engine_json["history"] if run.get("tag")}),
                }
                counts = engine_json.get("action_counts", {})
                engine_json["parked"] = [a.name for a in self.config.actions
                                         if a.max_fires and counts.get(a.name, 0) >= a.max_fires]
            device_json = {
                "connected": bool(device and device.connected),
                "serial": device.serial if device else None,
                "adb": device.adb_path if device else None,
                "port": device.port if device else None,
                "last_port": None if self.demo else self.last_port(),
                "width": device.size[0] if device and device.size else 0,
                "height": device.size[1] if device and device.size else 0,
                "game_version": getattr(device, "game_version", "") if device else "",
                "game_updated": bool(getattr(device, "game_updated", False)) if device else False,
                "screen_awake": getattr(device, "screen_awake", None) if device else None,
                "stay_on": getattr(device, "stay_awake", None) if device else None,
                "demo": self.demo,
                "last_error": getattr(device, "last_error", "") if device else "",
            }
            out = {
                "version": __version__,
                "device": device_json,
                "engine": engine_json,
                "templates": [info.to_json() for info in self.store.list()],
                "profiles": self.list_profiles(),
                "config": self.config.to_json(),
                "schedule": self._schedule_json(),
                "today": self._today_summary(),
                "event": self._event_summary(),
                "stop_frames": self.list_stop_frames(),
                "macros": self.list_macros(),
                "macro": self.macro_status(),
                "routine_all": self.routine_all_status(),
                "updater": self.updater.status_dict(),
            }
        self._maybe_goal_webhook(out["today"])
        return out
