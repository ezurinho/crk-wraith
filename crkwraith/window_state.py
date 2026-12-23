"""Remember the desktop window size and position between runs."""
from __future__ import annotations

import json
from pathlib import Path

DEFAULTS = {"width": 1360, "height": 860, "x": None, "y": None, "maximized": False}
MIN_WIDTH, MIN_HEIGHT = 960, 640
MAX_WIDTH, MAX_HEIGHT = 10000, 10000
COORD_LIMIT = 10000


def window_path(home) -> Path:
    return Path(home) / "config" / "window.json"


def _int_or(value, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def normalise(raw) -> dict:
    """Clamp a saved window state to sane sizes; bad fields fall back to defaults."""
    data = raw if isinstance(raw, dict) else {}
    out = {
        "width": _int_or(data.get("width"), DEFAULTS["width"], MIN_WIDTH, MAX_WIDTH),
        "height": _int_or(data.get("height"), DEFAULTS["height"], MIN_HEIGHT, MAX_HEIGHT),
        "x": None,
        "y": None,
        "maximized": bool(data.get("maximized", False)),
    }
    for key in ("x", "y"):
        value = data.get(key)
        if value is None:
            continue
        try:
            out[key] = max(-COORD_LIMIT, min(COORD_LIMIT, int(value)))
        except (TypeError, ValueError):
            out[key] = None
    return out


def load_window_state(home) -> dict:
    """Read config/window.json; a missing or broken file gives the defaults."""
    path = window_path(home)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(DEFAULTS)
    return normalise(raw)


def save_window_state(home, data: dict) -> bool:
    """Write config/window.json atomically; a write failure is ignored."""
    path = window_path(home)
    clean = normalise(data)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(clean, separators=(",", ":")), encoding="utf-8")
        tmp.replace(path)
        return True
    except OSError:
        return False
