"""Webhook notifications for finished runs, failure limits and auto-restarts.

Stdlib only. Delivery runs off the engine thread with a short timeout and
never raises into the loop; a repeated failure is logged once per event/reason.
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

from .config import WEBHOOK_EVENTS, clean_webhook_events, clean_webhook_url

TIMEOUT_S = 3.0
MAX_CONTENT = 1800


def webhook_payload(event: str, reason: str, taps: int = 0, runtime_s: float = 0.0, dry: bool = False) -> dict:
    """Compact JSON body: `content` is the text field Discord webhooks read."""
    label = "dry run · " if dry else ""
    reason_text = str(reason or "no reason")
    content = f"crk-wraith · {label}{event} — {reason_text}"[:MAX_CONTENT]
    return {
        "content": content,
        "event": event,
        "reason": str(reason or ""),
        "taps": int(taps),
        "runtime_s": round(float(runtime_s), 1),
        "dry": bool(dry),
    }


def post_webhook(url: str, payload: dict, timeout: float = TIMEOUT_S) -> tuple[bool, str]:
    """POST JSON once. Returns (ok, detail); never raises."""
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "crk-wraith"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = int(getattr(response, "status", 200) or 200)
            response.read(512)
        return (200 <= status < 300), f"HTTP {status}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except Exception as exc:                # timeout, DNS, connection refused, bad URL
        return False, f"{type(exc).__name__}: {exc}"[:200]


class WebhookNotifier:
    """Sends run events to the configured URL; failures are logged once per event/reason."""

    def __init__(self, log=None, poster=post_webhook) -> None:
        self._log = log
        self._poster = poster
        self._warned: set[tuple[str, str]] = set()
        self._lock = threading.Lock()
        self._threads: list[threading.Thread] = []

    def notify(self, url: str, events: list[str] | tuple[str, ...], event: str, reason: str = "",
               taps: int = 0, runtime_s: float = 0.0, dry: bool = False, background: bool = True) -> bool:
        """Queue one notification. False when disabled, unknown event or not subscribed."""
        target = str(url or "").strip()
        if not target or event not in WEBHOOK_EVENTS or event not in (events or []):
            return False
        payload = webhook_payload(event, reason, taps, runtime_s, dry)
        if background:
            thread = threading.Thread(target=self._deliver, args=(target, event, str(reason or ""), payload),
                                      name="crk-webhook", daemon=True)
            with self._lock:
                self._threads = [t for t in self._threads if t.is_alive()]
                self._threads.append(thread)
            thread.start()
        else:
            self._deliver(target, event, str(reason or ""), payload)
        return True

    def wait(self, timeout: float = 5.0) -> None:
        """Join in-flight background deliveries (tests and shutdown)."""
        with self._lock:
            threads = list(self._threads)
        for thread in threads:
            thread.join(timeout)

    def _deliver(self, url: str, event: str, reason: str, payload: dict) -> None:
        ok, detail = self._poster(url, payload)
        key = (event, reason)
        if ok:
            with self._lock:
                self._warned.discard(key)
            if self._log is not None:
                self._log.info(f"webhook sent · {event}")
            return
        with self._lock:
            first = key not in self._warned
            self._warned.add(key)
        if first and self._log is not None:
            self._log.warn(f"webhook failed · {event} · {detail}")

    def test(self, url: str) -> dict:
        """Validate the URL and POST a synchronous test payload. Never raises on delivery."""
        try:
            clean = clean_webhook_url(url)
        except ValueError as exc:
            return {"ok": False, "detail": str(exc), "url": str(url or ""), "status": 400}
        if not clean:
            return {"ok": False, "detail": "webhook url is empty", "url": "", "status": 400}
        payload = webhook_payload("test", "test notification from crk-wraith")
        ok, detail = self._poster(clean, payload)
        return {"ok": ok, "detail": detail, "url": clean, "status": 200}


def events_from(raw: object) -> list[str]:
    """Normalise a webhook_events payload for the test endpoint (defaults to all)."""
    return clean_webhook_events(raw)
