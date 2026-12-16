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


ALL_DAYS = "1234567"


def clean_days(raw: object) -> str:
    """ISO weekdays 1=Mon..7=Sun as sorted unique digits; blank means every day."""
    digits = sorted({ch for ch in str(raw or "") if ch in ALL_DAYS})
    return "".join(digits) or ALL_DAYS


def day_allowed(now: float, days: str = ALL_DAYS) -> bool:
    """True when the local weekday of `now` is in the mask (1 = Monday .. 7 = Sunday)."""
    return str(datetime.fromtimestamp(now).isoweekday()) in clean_days(days)


def in_window(now: float, start: str = "", end: str = "", days: str = ALL_DAYS) -> bool:
    """True when `now` (epoch seconds) is an allowed weekday inside the daily window."""
    if not day_allowed(now, days):
        return False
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


def parse_times(raw: object) -> list[int]:
    """'09:00, 21:30' -> sorted unique minutes since midnight; junk entries are dropped."""
    out: set[int] = set()
    for item in str(raw or "").replace(";", ",").split(","):
        chunk = item.strip()
        if not chunk:
            continue
        try:
            minutes = parse_hhmm(chunk)
        except (ValueError, TypeError):
            continue
        if minutes is not None and 0 <= minutes < 24 * 60:
            out.add(minutes)
    return sorted(out)


def clean_times(raw: object) -> str:
    """Canonical 'HH:MM,HH:MM' list (sorted, deduped, at most 24 entries); blank stays blank."""
    return ",".join(f"{m // 60:02d}:{m % 60:02d}" for m in parse_times(raw)[:24])


def next_clock_at(now: float, times: list[int], days: str = ALL_DAYS) -> float | None:
    """Earliest timestamp strictly after `now` at one of the HH:MM minutes on an allowed weekday."""
    if not times:
        return None
    moment = datetime.fromtimestamp(now)
    for offset in range(9):
        day = moment + timedelta(days=offset)
        for minute in times:
            cand = day.replace(hour=minute // 60, minute=minute % 60, second=0, microsecond=0)
            stamp = cand.timestamp()
            if stamp > now and day_allowed(stamp, days):
                return stamp
    return None


def next_eligible_at(candidate: float, start: str = "", end: str = "", days: str = ALL_DAYS) -> float:
    """Earliest time >= candidate that falls on an allowed day and inside the window (8-day scan)."""
    moment = candidate
    for _ in range(8):
        if not day_allowed(moment, days):
            stamp = datetime.fromtimestamp(moment)
            midnight = stamp.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
            moment = midnight.timestamp()
            continue
        if in_window(moment, start, end):
            return moment
        moment += seconds_to_window(moment, start, end)
    return moment
