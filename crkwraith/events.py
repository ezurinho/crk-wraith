"""In-memory event ring buffer polled by the dashboard."""
from __future__ import annotations

import threading
from collections import deque
from datetime import datetime

LEVELS = ("info", "tap", "warn", "error")


class EventLog:
    """Thread-safe ring buffer; the UI polls `since(cursor)` and never misses a line."""

    def __init__(self, limit: int = 400) -> None:
        self._events: deque[dict] = deque(maxlen=limit)
        self._lock = threading.Lock()
        self._seq = 0

    def add(self, level: str, text: str) -> dict:
        if level not in LEVELS:
            level = "info"
        with self._lock:
            self._seq += 1
            now = datetime.now()
            event = {
                "seq": self._seq,
                "t": now.strftime("%H:%M:%S"),
                "ts": now.isoformat(timespec="seconds"),
                "level": level,
                "text": text,
            }
            self._events.append(event)
            return event

    def info(self, text: str) -> dict:
        return self.add("info", text)

    def warn(self, text: str) -> dict:
        return self.add("warn", text)

    def error(self, text: str) -> dict:
        return self.add("error", text)

    def since(self, cursor: int) -> tuple[int, list[dict]]:
        with self._lock:
            events = [event for event in self._events if event["seq"] > cursor]
            return self._seq, events

    def clear(self) -> int:
        with self._lock:
            self._events.clear()
            return self._seq
