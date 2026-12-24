"""Desktop app settings: tray, run end notify, sound, hotkeys, on top, connect on start and skipped update.

Saved in ``config/app.json`` next to the window memory. Every bool has a safe
default and the skipped version is validated, so a missing or broken file never
blocks the app.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DEFAULTS = {
    "close_to_tray": True,
    "notify_run_end": True,
    "notify_sound": False,
    "hotkeys": True,
    "on_top": False,
    "connect_on_start": True,
    "auto_backup": False,
    "skipped_version": "",
}
LABELS = {
    "close_to_tray": "close to tray",
    "notify_run_end": "run end notify",
    "notify_sound": "run end sound",
    "hotkeys": "global hotkeys",
    "on_top": "always on top",
    "connect_on_start": "connect on start",
    "auto_backup": "auto backup",
    "skipped_version": "skipped update",
}
BOOL_KEYS = tuple(key for key, value in DEFAULTS.items() if isinstance(value, bool))
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")


def settings_path(home) -> Path:
    return Path(home) / "config" / "app.json"


def clean_version(raw) -> str:
    """A version to skip like '1.96.1'; anything else is blank (not skipped)."""
    text = str(raw or "").strip()
    return text if _VERSION_RE.match(text) else ""


def normalise(raw) -> dict:
    """Keep only the known keys: bools stay bools, the skipped version stays a clean version."""
    data = raw if isinstance(raw, dict) else {}
    out = {key: bool(data.get(key, DEFAULTS[key])) for key in BOOL_KEYS}
    out["skipped_version"] = clean_version(data.get("skipped_version", DEFAULTS["skipped_version"]))
    return out


def load_app_settings(home) -> dict:
    """Read config/app.json; a missing or broken file gives the defaults."""
    path = settings_path(home)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(DEFAULTS)
    return normalise(raw)


def save_app_settings(home, data: dict) -> bool:
    """Write config/app.json atomically; a write failure is ignored."""
    path = settings_path(home)
    clean = normalise(data)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(clean, separators=(",", ":")), encoding="utf-8")
        tmp.replace(path)
        return True
    except OSError:
        return False
