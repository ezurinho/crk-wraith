"""Webhook notifications for finished runs, failure limits and auto-restarts.

Stdlib only. Delivery runs off the engine thread with a short timeout and
never raises into the loop; a repeated failure is logged once per event/reason.
The JSON body carries `content` (Discord), `text` (Slack), `title` / `message`
(ntfy JSON) and a Discord `embeds` card. ntfy.sh URLs get a plain text body
with a Title header instead, the way ntfy asks for.
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from email.header import Header

from .config import WEBHOOK_EVENTS, clean_webhook_events, clean_webhook_url

TIMEOUT_S = 3.0
MAX_CONTENT = 1800
EMBED_COLORS = {
    "started": 0x58A6FF,
    "stopped": 0x3FB950,
    "failure_limit": 0xF85149,
    "auto_restart": 0xD29922,
    "daily_goal": 0x3FB950,
    "test": 0x8B949E,
}
DEFAULT_COLOR = 0x8B949E


def runtime_text(seconds: float) -> str:
    """Short runtime text for the embed: 4.2s, 1m 5s, 1h 2m."""
    total = max(0.0, float(seconds or 0.0))
    if total < 60:
        return f"{total:.1f}s" if total % 1 else f"{int(total)}s"
    minutes, secs = divmod(round(total), 60)
    if minutes < 60:
        return f"{minutes}m {secs}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m"


def webhook_payload(event: str, reason: str, taps: int = 0, runtime_s: float = 0.0, dry: bool = False) -> dict:
    """Compact JSON body that works with Discord, Slack and ntfy."""
    label = "dry run · " if dry else ""
    reason_text = str(reason or "no reason")
    title = f"crk-wraith · {label}{event}"
    content = f"{title} — {reason_text}"[:MAX_CONTENT]
    embed = {
        "title": title,
        "description": content,
        "color": EMBED_COLORS.get(event, DEFAULT_COLOR),
        "fields": [
            {"name": "taps", "value": str(int(taps)), "inline": True},
            {"name": "runtime", "value": runtime_text(runtime_s), "inline": True},
        ],
    }
    return {
        "content": content,
        "text": content,
        "title": title,
        "message": content,
        "embeds": [embed],
        "event": event,
        "reason": str(reason or ""),
        "taps": int(taps),
        "runtime_s": round(float(runtime_s), 1),
        "dry": bool(dry),
    }


def is_ntfy_url(url: str) -> bool:
    """True for ntfy hosts: ntfy wants a plain text body and a Title header."""
    try:
        host = (urllib.parse.urlsplit(str(url or "")).hostname or "").lower()
    except ValueError:
        return False
    return host == "ntfy.sh" or host.endswith(".ntfy.sh") or host.startswith("ntfy.")


def webhook_request(url: str, payload: dict) -> tuple[bytes, dict]:
    """Body bytes and headers for one webhook POST (plain text for ntfy, JSON for the rest)."""
    if is_ntfy_url(url):
        title = str(payload.get("title") or payload.get("event") or "crk-wraith")
        body = str(payload.get("content") or payload.get("message") or "")
        headers = {
            "Content-Type": "text/plain; charset=utf-8",
            "User-Agent": "crk-wraith",
            "Title": Header(title, "utf-8", maxlinelen=998).encode(),
        }
        return body.encode("utf-8"), headers
    data = json.dumps(payload).encode("utf-8")
    return data, {"Content-Type": "application/json", "User-Agent": "crk-wraith"}


def post_webhook(url: str, payload: dict, timeout: float = TIMEOUT_S) -> tuple[bool, str]:
    """POST once. Returns (ok, detail); never raises."""
    data, headers = webhook_request(url, payload)
    request = urllib.request.Request(url, data=data, method="POST", headers=headers)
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
