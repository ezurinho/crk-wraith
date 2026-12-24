"""Webhook notifications: payload shape, local HTTP delivery, notifier throttle, engine events, test route."""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np
from fastapi.testclient import TestClient

from crkwraith.adb import AdbError
from crkwraith.config import ActionSpec, Config
from crkwraith.engine import Engine, FrameHub
from crkwraith.events import EventLog
from crkwraith.server import create_app
from crkwraith.state import AppState
from crkwraith.templates import TemplateStore
from crkwraith.webhook import WebhookNotifier, post_webhook, webhook_payload


class HookServer:
    """Loopback HTTP server that records every POST body and answers 200 or a chosen status."""

    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.posts: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(min(length, 65536))
                outer.posts.append({
                    "path": self.path,
                    "content_type": self.headers.get("Content-Type"),
                    "user_agent": self.headers.get("User-Agent"),
                    "json": json.loads(raw.decode("utf-8")),
                })
                self.send_response(outer.status)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, *_args):
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}/hook"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_exc):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(1.0)


# -- payload + delivery ---------------------------------------------------


def test_payload_is_discord_friendly_and_compact():
    body = webhook_payload("stopped", "stop template matched (tickets-empty, score 0.97)", taps=19, runtime_s=4.237,
                           dry=False)
    assert body["content"].startswith("crk-wraith · stopped — ")
    assert "tickets-empty" in body["content"]
    assert body["event"] == "stopped"
    assert body["taps"] == 19 and body["runtime_s"] == 4.2 and body["dry"] is False
    assert set(body) == {"content", "text", "title", "message", "embeds", "event", "reason", "taps",
                         "runtime_s", "dry"}
    dry = webhook_payload("auto_restart", "idle limit reached", dry=True)
    assert "dry run" in dry["content"] and dry["dry"] is True
    long = webhook_payload("stopped", "x" * 5000)
    assert len(long["content"]) <= 1800


def test_post_webhook_delivers_json_to_a_local_server_and_reports_status():
    with HookServer(200) as hook:
        ok, detail = post_webhook(hook.url, webhook_payload("stopped", "done", 3, 1.5))
    assert ok is True and detail == "HTTP 200"
    assert len(hook.posts) == 1
    post = hook.posts[0]
    assert post["path"] == "/hook"
    assert post["content_type"] == "application/json"
    assert post["user_agent"] == "crk-wraith"
    assert post["json"]["event"] == "stopped" and post["json"]["taps"] == 3
    with HookServer(500) as hook:
        ok, detail = post_webhook(hook.url, webhook_payload("stopped", "done"))
    assert ok is False and detail == "HTTP 500"
    ok, detail = post_webhook("http://127.0.0.1:1/hook", webhook_payload("stopped", "done"), timeout=1.0)
    assert ok is False and detail


# -- notifier -------------------------------------------------------------


def test_notifier_respects_url_and_event_subscription_and_logs_failures_once():
    log = EventLog()
    sent: list[dict] = []
    state = {"ok": False}

    def poster(url, payload):
        sent.append({"url": url, "payload": payload})
        return (True, "HTTP 204") if state["ok"] else (False, "URLError: refused")

    notifier = WebhookNotifier(log, poster=poster)
    assert notifier.notify("", ["stopped"], "stopped", "r") is False
    assert notifier.notify("http://x.test/h", ["failure_limit"], "stopped", "r") is False
    assert notifier.notify("http://x.test/h", ["stopped"], "bogus", "r") is False
    assert sent == []
    assert notifier.notify("http://x.test/h", ["stopped"], "stopped", "stop template matched", 5, 2.0,
                           background=False) is True
    assert sent[-1]["payload"]["event"] == "stopped" and sent[-1]["payload"]["taps"] == 5
    # second failure for the same event/reason is silent
    assert notifier.notify("http://x.test/h", ["stopped"], "stopped", "stop template matched", background=False) is True
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert sum(1 for text in texts if text.startswith("webhook failed")) == 1
    # a different reason logs its own failure once
    notifier.notify("http://x.test/h", ["stopped"], "stopped", "idle limit reached", background=False)
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert sum(1 for text in texts if text.startswith("webhook failed")) == 2
    # after a successful delivery the failure key is cleared again
    state["ok"] = True
    notifier.notify("http://x.test/h", ["stopped"], "stopped", "stop template matched", background=False)
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert any("webhook sent · stopped" in text for text in texts)
    state["ok"] = False
    notifier.notify("http://x.test/h", ["stopped"], "stopped", "stop template matched", background=False)
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert sum(1 for text in texts if text.startswith("webhook failed")) == 3


def test_notifier_background_delivery_and_test_validation():
    with HookServer(200) as hook:
        notifier = WebhookNotifier(EventLog())
        assert notifier.notify(hook.url, ["stopped"], "stopped", "done", background=True) is True
        notifier.wait(3.0)
    assert len(hook.posts) == 1 and hook.posts[0]["json"]["event"] == "stopped"
    result = notifier.test("ftp://nope")
    assert result["ok"] is False and result["status"] == 400 and "http" in result["detail"]
    result = notifier.test("")
    assert result["ok"] is False and result["detail"] == "webhook url is empty"
    with HookServer(200) as hook:
        result = notifier.test(hook.url)
    assert result["ok"] is True and result["status"] == 200 and len(hook.posts) == 1
    assert hook.posts[0]["json"]["event"] == "test"
    ok, detail = post_webhook("http://127.0.0.1:1/hook", webhook_payload("test", "x"), timeout=0.5)
    assert ok is False and detail
    bad = notifier.test("http://127.0.0.1:1/hook")
    assert bad["ok"] is False and bad["status"] == 200


# -- engine events ----------------------------------------------------------


class StopDevice:
    """Frame with a bright block so one template matches; then the stop template appears."""

    size = (320, 180)
    connected = True

    def __init__(self, frames):
        self.frames = list(frames)
        self.taps = []

    def capture(self, fast=False):
        frame = self.frames[min(len(self.taps), len(self.frames) - 1)]
        return frame.copy()

    def tap(self, x, y):
        self.taps.append((x, y))


def stop_pair():
    rng = np.random.default_rng(7)
    play = np.zeros((180, 320, 3), np.uint8)
    play[60:120, 40:160] = rng.integers(30, 255, (60, 120, 3), dtype=np.uint8)
    stop = play.copy()
    stop[20:50, 200:300] = rng.integers(30, 255, (30, 100, 3), dtype=np.uint8)
    return play, stop


def make_store(tmp_path, play_frame, stop_frame):
    store = TemplateStore(tmp_path / "templates")
    ok, buf = cv2.imencode(".png", play_frame[60:120, 40:160])
    assert ok
    store.save_png("play", buf.tobytes())
    ok, buf = cv2.imencode(".png", stop_frame[20:50, 200:300])
    assert ok
    store.save_png("stop", buf.tobytes())
    return store


def test_engine_emits_stopped_event_and_stop_frame_on_stop_template(tmp_path):
    play, stop = stop_pair()
    store = make_store(tmp_path, play, stop)
    log = EventLog()
    events: list[tuple] = []
    frames: list[tuple[int, str]] = []
    cfg = Config(tick_ms=120, confidence=0.9, stop_template="stop", post_tap_ms=0,
                 actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)]).normalised()
    device = StopDevice([play, play, stop, stop])
    engine = Engine(FrameHub(device), store, log, lambda: cfg,
                    on_event=lambda *args: events.append(args),
                    on_stop_frame=lambda frame, reason: frames.append((frame.shape, reason)))
    try:
        engine.start()
        deadline = time.time() + 4.0
        while time.time() < deadline and engine.running:
            time.sleep(0.05)
        assert not engine.running
    finally:
        engine.stop()
    assert any(ev[0] == "stopped" for ev in events), events
    ev = next(ev for ev in events if ev[0] == "stopped")
    assert "stop template matched" in ev[1] and ev[2] >= 1 and ev[4] is False
    assert events[0][0] == "started", "starting the loop announces itself first"
    assert events[1:] == [ev], "a natural stop must send exactly one event"
    assert len(frames) == 1 and frames[0][0] == (180, 320, 3)
    assert "stop template matched" in frames[0][1]


class OfflineDevice:
    size = (320, 180)
    connected = True

    def capture(self, fast=False):
        raise AdbError("device offline")

    def tap(self, x, y):
        raise AssertionError("must not tap")


def test_engine_emits_failure_limit_event_not_stopped(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    log = EventLog()
    events: list[tuple] = []
    cfg = Config(tick_ms=100, confidence=0.9, retry_base_ms=200, retry_max_ms=300, reconnect_after=0,
                 max_failures=2, actions=[ActionSpec(name="play", template="play", threshold=0.9)]).normalised()
    engine = Engine(FrameHub(OfflineDevice()), store, log, lambda: cfg,
                    on_event=lambda *args: events.append(args))
    try:
        engine.start()
        deadline = time.time() + 5.0
        while time.time() < deadline and engine.running:
            time.sleep(0.05)
        assert not engine.running
    finally:
        engine.stop()
    assert [ev[0] for ev in events] == ["started", "failure_limit"], events
    assert "failure limit reached" in events[1][1]


def test_engine_emits_auto_restart_event_and_skips_stopped(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    log = EventLog()
    events: list[tuple] = []
    cfg = Config(tick_ms=100, confidence=0.95, idle_limit_ticks=2, auto_restart=True, auto_restart_wait_s=0,
                 actions=[ActionSpec(name="play", template="play", threshold=0.95)]).normalised()
    from crkwraith.demo import DemoDevice

    engine = Engine(FrameHub(DemoDevice()), store, log, lambda: cfg,
                    on_event=lambda *args: events.append(args))
    try:
        engine.start()
        deadline = time.time() + 4.0
        while time.time() < deadline and not any(ev[0] == "auto_restart" for ev in events):
            time.sleep(0.05)
        engine.stop()
    finally:
        engine.stop()
    assert any(ev[0] == "auto_restart" and "idle limit reached" in ev[1] for ev in events), events
    assert not any(ev[0] == "stopped" for ev in events), "auto-restart must not also emit stopped"


# -- state wiring + HTTP test route ----------------------------------------


def test_webhook_test_route_with_http_stub_and_saved_config(tmp_path, monkeypatch):
    state = AppState(tmp_path, demo=True)
    app = create_app(state)
    with HookServer(200) as hook:
        with TestClient(app) as client:
            res = client.post("/api/webhook/test", json={"url": hook.url})
            assert res.status_code == 200
            body = res.json()
            assert body["ok"] is True and body["status"] == 200 and body["detail"] == "HTTP 200"
            assert len(hook.posts) == 1 and hook.posts[0]["json"]["event"] == "test"
            # blank body url falls back to the saved config URL
            cfg = client.get("/api/config").json()
            cfg["webhook_url"] = hook.url
            assert client.put("/api/config", json=cfg).status_code == 200
            res = client.post("/api/webhook/test")
            assert res.status_code == 200 and res.json()["ok"] is True
            assert len(hook.posts) == 2
            # an unreachable URL is reported, never a 500
            res = client.post("/api/webhook/test", json={"url": "http://127.0.0.1:1/hook"})
            assert res.status_code == 200 and res.json()["ok"] is False
            # invalid scheme and empty URL are ok false with status 400
            res = client.post("/api/webhook/test", json={"url": "ftp://x"})
            assert res.status_code == 200 and res.json()["ok"] is False and res.json()["status"] == 400
            # clearing the saved URL makes a blank test fail closed with the empty-url message
            cfg["webhook_url"] = ""
            assert client.put("/api/config", json=cfg).status_code == 200
            res = client.post("/api/webhook/test", json={"url": ""})
            assert res.status_code == 200 and res.json()["ok"] is False
            assert res.json()["detail"] == "webhook url is empty"
            events = [ev["text"] for ev in client.get("/api/events?since=0").json()["events"]]
            assert any("webhook test ok" in text for text in events)
            assert any("webhook test failed" in text for text in events)


def test_state_delivers_configured_events_and_skips_unsubscribed(tmp_path):
    state = AppState(tmp_path, demo=True)
    with HookServer(200) as hook:
        cfg = state.config_json()
        cfg["webhook_url"] = hook.url
        cfg["webhook_events"] = ["stopped"]
        state.set_config(cfg)
        state._on_engine_event("stopped", "stop template matched (tickets-empty, score 0.97)", 19, 4.5, False)
        state.webhook.wait(3.0)
        assert len(hook.posts) == 1
        assert hook.posts[0]["json"]["event"] == "stopped" and hook.posts[0]["json"]["taps"] == 19
        state._on_engine_event("failure_limit", "failure limit reached (3 failed ticks)", 0, 1.0, False)
        state._on_engine_event("auto_restart", "idle limit reached", 0, 1.0, True)
        state.webhook.wait(3.0)
        assert len(hook.posts) == 1, "events not in webhook_events must not be sent"
        cfg["webhook_events"] = ["stopped", "failure_limit", "auto_restart"]
        state.set_config(cfg)
        state._on_engine_event("failure_limit", "failure limit reached (3 failed ticks)", 0, 1.0, False)
        state.webhook.wait(3.0)
        assert len(hook.posts) == 2 and hook.posts[1]["json"]["event"] == "failure_limit"


def test_started_event_is_opt_in_and_carries_the_dry_flag(tmp_path):
    from crkwraith.config import clean_webhook_events
    from crkwraith.demo import DemoDevice

    assert Config().normalised().webhook_events == ["stopped", "failure_limit", "auto_restart"]
    assert clean_webhook_events(["started", "stopped"]) == ["started", "stopped"]
    events: list[tuple] = []
    cfg = Config(tick_ms=100, actions=[ActionSpec(name="play", template="play", threshold=0.95)]).normalised()
    engine = Engine(FrameHub(DemoDevice()), TemplateStore(tmp_path / "templates"), EventLog(), lambda: cfg,
                    on_event=lambda *args: events.append(args))
    try:
        assert engine.start(dry=True) is True
        deadline = time.time() + 4.0
        while time.time() < deadline and not events:
            time.sleep(0.05)
    finally:
        engine.stop()
    assert events[0][0] == "started" and events[0][1] == "dry run" and events[0][4] is True
    assert all(ev[0] != "started" for ev in events[1:]), "a start announces itself once"
