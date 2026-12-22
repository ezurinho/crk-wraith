"""Macro recorder and replay: a short list of taps and swipes saved as JSON.

A macro is for fixed sequences (claim mail, open a shop, walk a menu) where
image matching is not needed. Steps are bounded: at most 100 steps, delays
0-60 s, loops 1-50 and speed 0.25-4x. Playback stops on a device error or when
the stop event is set.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from uuid import uuid4

from .config import sanitize_name

MAX_STEPS = 100
MAX_DELAY_MS = 60_000
MAX_LOOPS = 50
MIN_SPEED = 0.25
MAX_SPEED = 4.0
DEFAULT_MS = 300
MAX_MS = 5000
MAX_COORD = 8191


def _int_field(raw: dict, key: str, default: int | None = None) -> int:
    value = raw.get(key, default)
    if value is None or isinstance(value, bool):
        raise ValueError(f"{key} must be a number")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{key} must be a number") from exc


def clean_step(raw: object) -> dict:
    """One macro step: tap {x, y} or swipe {x, y, x2, y2, ms}, plus delay_ms before it."""
    if not isinstance(raw, dict):
        raise ValueError("each macro step must be an object")
    kind = str(raw.get("kind") or "tap").strip().lower()
    if kind not in {"tap", "swipe"}:
        raise ValueError(f"unknown macro step kind: {kind!r}")
    x = max(0, min(MAX_COORD, _int_field(raw, "x", 0)))
    y = max(0, min(MAX_COORD, _int_field(raw, "y", 0)))
    delay = max(0, min(MAX_DELAY_MS, _int_field(raw, "delay_ms", 0)))
    if kind == "tap":
        return {"kind": "tap", "x": x, "y": y, "delay_ms": delay}
    x2 = max(0, min(MAX_COORD, _int_field(raw, "x2", x)))
    y2 = max(0, min(MAX_COORD, _int_field(raw, "y2", y)))
    ms = max(1, min(MAX_MS, _int_field(raw, "ms", DEFAULT_MS)))
    return {"kind": "swipe", "x": x, "y": y, "x2": x2, "y2": y2, "ms": ms, "delay_ms": delay}


def clean_steps(raw: object) -> list[dict]:
    """Validate a whole step list; raises ValueError on bad shapes or too many steps."""
    if not isinstance(raw, list):
        raise ValueError("steps must be a list")
    if len(raw) > MAX_STEPS:
        raise ValueError(f"a macro can hold at most {MAX_STEPS} steps")
    return [clean_step(item) for item in raw]


def step_text(step: dict) -> str:
    """Short plain text for one step, used in logs and the dashboard."""
    if step.get("kind") == "swipe":
        return f"swipe ({step['x']}, {step['y']}) -> ({step['x2']}, {step['y2']}) · {step['ms']} ms"
    return f"tap ({step['x']}, {step['y']})"


class MacroStore:
    """Owns `<home>/macros/*.json`: one file per macro, atomic writes."""

    def __init__(self, folder: Path) -> None:
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def list(self) -> list[dict]:
        """Saved macros sorted by name: name, step count and mtime."""
        rows: list[dict] = []
        with self._lock:
            for path in sorted(self.folder.glob("*.json")):
                if not path.is_file():
                    continue
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    steps = clean_steps(raw.get("steps") if isinstance(raw, dict) else raw)
                    updated = path.stat().st_mtime
                except (OSError, ValueError):
                    continue
                rows.append({"name": path.stem, "steps": len(steps), "updated": round(updated, 3)})
        return rows

    def load(self, name: str) -> list[dict]:
        """Steps of one saved macro; ValueError when it is missing, unreadable or empty."""
        clean = sanitize_name(name)
        path = self.folder / f"{clean}.json"
        if not path.is_file():
            raise ValueError(f"no macro named {clean}")
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"macro {clean} is unreadable: {exc}") from exc
        steps = clean_steps(raw.get("steps") if isinstance(raw, dict) else raw)
        if not steps:
            raise ValueError(f"macro {clean} has no steps")
        return steps

    def save(self, name: str, steps: object) -> dict:
        """Write one macro atomically; returns {name, steps}."""
        clean = sanitize_name(name)
        cleaned = clean_steps(steps)
        if not cleaned:
            raise ValueError("a macro needs at least one step")
        payload = {"name": clean, "steps": cleaned}
        path = self.folder / f"{clean}.json"
        tmp = self.folder / f".{clean}.{uuid4().hex[:8]}.tmp"
        with self._lock:
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            tmp.replace(path)
        return {"name": clean, "steps": len(cleaned)}

    def delete(self, name: str) -> bool:
        """Remove one macro file; False when it does not exist."""
        clean = sanitize_name(name)
        path = self.folder / f"{clean}.json"
        with self._lock:
            if not path.is_file():
                return False
            path.unlink()
        return True


def _wait(stop: threading.Event | None, seconds: float, sleep) -> bool:
    """Wait `seconds`; False when the stop event fired first."""
    if seconds <= 0:
        return not (stop is not None and stop.is_set())
    if stop is None:
        sleep(seconds)
        return True
    deadline = time.monotonic() + seconds
    while True:
        if stop.is_set():
            return False
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return True
        stop.wait(min(0.05, remaining))


def run_macro(device, steps: list[dict], loops: int = 1, speed: float = 1.0,
              stop: threading.Event | None = None, sleep=time.sleep, log=None,
              on_step=None) -> dict:
    """Play steps on the device. Returns {steps, loops, stopped, error}.

    `sleep` and `stop` are injectable so tests run with no real waiting.
    `log` gets one tap-level line per step; `on_step(loop, index, step)` runs after each step.
    """
    loops = max(1, min(MAX_LOOPS, int(loops or 1)))
    speed = max(MIN_SPEED, min(MAX_SPEED, float(speed or 1.0)))
    done = 0
    for loop in range(loops):
        for index, step in enumerate(steps):
            if stop is not None and stop.is_set():
                return {"steps": done, "loops": loops, "stopped": True, "error": ""}
            delay = max(0, int(step.get("delay_ms") or 0)) / 1000.0 / speed
            if not _wait(stop, delay, sleep):
                return {"steps": done, "loops": loops, "stopped": True, "error": ""}
            try:
                if step.get("kind") == "swipe":
                    swipe = getattr(device, "swipe", None)
                    if callable(swipe):
                        swipe(step["x"], step["y"], step["x2"], step["y2"], step["ms"])
                    else:
                        device.tap(step["x"], step["y"])
                else:
                    device.tap(step["x"], step["y"])
            except Exception as exc:
                error = str(exc)
                if log is not None:
                    log.error(f"macro stopped: {error}")
                return {"steps": done, "loops": loops, "stopped": False, "error": error}
            done += 1
            if log is not None:
                log.add("tap", f"macro {step_text(step)}")
            if on_step is not None:
                on_step(loop, index, step)
    return {"steps": done, "loops": loops, "stopped": False, "error": ""}
