"""Routine scheduler clock helpers: pure functions, no threads, no device.

The window is half-open [start, end) in local time; a window that wraps past
midnight (start > end) is supported. Blank start/end means "any time".
"""
from __future__ import annotations

from datetime import datetime, timedelta


def parse_hhmm(text: str) -> int | None:
    """'HH:MM' -> minutes since midnight; blank -> None."""
    raw = str(text or "").strip()
    if not raw:
        return None
    hour, minute = raw.split(":")
    return int(hour) * 60 + int(minute)


def in_window(now: float, start: str = "", end: str = "") -> bool:
    """True when `now` (epoch seconds) falls inside the daily window."""
    a = parse_hhmm(start)
    b = parse_hhmm(end)
    if a is None or b is None:
        return True
    moment = datetime.fromtimestamp(now)
    minute = moment.hour * 60 + moment.minute
    if a <= b:
        return a <= minute < b
    return minute >= a or minute < b          # overnight window, e.g. 22:00-06:00


def seconds_to_window(now: float, start: str = "", end: str = "") -> float:
    """Seconds until the window next opens; 0 when already inside (or no window)."""
    if in_window(now, start, end):
        return 0.0
    a = parse_hhmm(start)
    if a is None:
        return 0.0
    moment = datetime.fromtimestamp(now)
    opens = moment.replace(hour=a // 60, minute=a % 60, second=0, microsecond=0)
    if opens.timestamp() <= now:
        opens = opens + timedelta(days=1)
    return max(0.0, opens.timestamp() - now)


def next_eligible_at(candidate: float, start: str = "", end: str = "") -> float:
    """Earliest time >= candidate that falls inside the window."""
    if in_window(candidate, start, end):
        return candidate
    return candidate + seconds_to_window(candidate, start, end)
