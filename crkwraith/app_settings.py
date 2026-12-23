"""Desktop app settings: close to tray, run end notify, global hotkeys and always on top.

Saved in ``config/app.json`` next to the window memory. Every value is a bool
with a safe default, so a missing or broken file never blocks the app.
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULTS = {
    "close_to_tray": True,
    "notify_run_end": True,
    "hotkeys": True,
    "on_top": False,
}
LABELS = {
    "close_to_tray": "close to tray",
    "notify_run_end": "run end notify",
    "hotkeys": "global hotkeys",
    "on_top": "always on top",
}


def settings_path(home) -> Path:
    return Path(home) / "config" / "app.json"


def normalise(raw) -> dict:
    """Keep only the known keys as bools; bad fields fall back to the defaults."""
    data = raw if isinstance(raw, dict) else {}
    return {key: bool(data.get(key, default)) for key, default in DEFAULTS.items()}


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
