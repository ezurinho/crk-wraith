"""crk-wraith 1.107.0: tile MuMu windows, hide or show all, start or close the game, webhook formats, wake mid-run."""

from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__, desktop, mumu
from crkwraith.changelog import BUNDLED
from crkwraith.config import ActionSpec, Config
from crkwraith.engine import Engine, FrameHub
from crkwraith.events import EventLog
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError
from crkwraith.templates import TemplateStore
from crkwraith.webhook import is_ntfy_url, runtime_text, webhook_payload, webhook_request

ROOT = Path(__file__).resolve().parent.parent
BTN = (540, 470, 200, 76)   # x, y, w, h of the fake PLAY button


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


# -- tile windows ----------------------------------------------------------


def test_tile_rects_grid_and_centering():
    assert mumu.tile_rects(0) == [] and mumu.tile_rects(-2) == [] and mumu.tile_rects("x") == []
    one = mumu.tile_rects(1, 1920, 1080)
    assert one == [{"col": 0, "row": 0, "x": 320, "y": 164, "w": 1280, "h": 720}]
    two = mumu.tile_rects(2, 1920, 1080)
    assert [(r["x"], r["y"], r["w"], r["h"]) for r in two] == [(0, 254, 960, 540), (960, 254, 960, 540)]
    three = mumu.tile_rects(3, 1920, 1080)
    assert [(r["col"], r["row"], r["x"], r["y"], r["w"], r["h"]) for r in three] == [
        (0, 0, 57, 1, 903, 507), (1, 0, 960, 1, 903, 507), (0, 1, 508, 540, 903, 507)]
    four = mumu.tile_rects(4, 1920, 1080)
    assert [(r["x"], r["y"]) for r in four] == [(57, 1), (960, 1), (57, 540), (960, 540)]
    six = mumu.tile_rects(6, 1920, 1080)
    assert [(r["x"], r["y"], r["w"], r["h"]) for r in six] == [
        (0, 148, 640, 360), (640, 148, 640, 360), (1280, 148, 640, 360),
        (0, 540, 640, 360), (640, 540, 640, 360), (1280, 540, 640, 360)]
    nine = mumu.tile_rects(9, 1920, 1080)
    assert len(nine) == 9 and nine[0]["x"] == 85 and nine[0]["y"] == 1 and nine[0]["w"] == 583
    assert nine[8]["x"] == 1251 and nine[8]["y"] == 719
    for count in (1, 2, 3, 4, 5, 6, 9, 12):
        for rect in mumu.tile_rects(count, 1920, 1080):
            assert rect["x"] >= 0 and rect["y"] >= 0
            assert rect["x"] + rect["w"] <= 1920 and rect["y"] + rect["h"] <= 1080
            assert abs(rect["w"] / rect["h"] - 16 / 9) < 0.02
    assert mumu.tile_rects(1, 0, 0) == [{"col": 0, "row": 0, "x": 320, "y": 164, "w": 1280, "h": 720}]
    small = mumu.tile_rects(1, 1366, 768)
    assert small == [{"col": 0, "row": 0, "x": 43, "y": 8, "w": 1280, "h": 720}]
    big = mumu.tile_rects(4, 3840, 2160)
    assert all(r["w"] == 1280 and r["h"] == 720 for r in big)


def test_layout_window_window_all_app_control_commands(monkeypatch):
    calls = []

    def fake_run(args, timeout=8.0):
        calls.append((args, timeout))
        return 0, "ok"

    monkeypatch.setattr(mumu, "_run", fake_run)
    manager = "C:/MuMu/MuMuManager.exe"
    assert mumu.layout_window(2, 10, 20, 960, 540, manager=manager) == (True, "ok")
    assert calls[0][0] == [manager, "control", "-v", "2", "layout_window",
                           "-px", "10", "-py", "20", "-sw", "960", "-sh", "540"]
    assert calls[0][1] == 8.0
    assert mumu.layout_window(2, 0, 0, 100, 100, manager="") == (False, "MuMuManager not found")
    assert mumu.window_all("hide", manager=manager) == (True, "ok")
    assert calls[-1][0] == [manager, "control", "-v", "all", "hide_window"]
    assert mumu.window_all("show", manager=manager) == (True, "ok")
    assert calls[-1][0] == [manager, "control", "-v", "all", "show_window"]
    assert mumu.window_all("nope", manager=manager) == (False, "unknown action: nope")
    assert mumu.window_all("hide", manager="") == (False, "MuMuManager not found")
    assert mumu.app_control(1, "launch", "com.devsisters.ck", manager=manager) == (True, "ok")
    assert calls[-1][0] == [manager, "control", "-v", "1", "app", "launch", "-pkg", "com.devsisters.ck"]
    assert calls[-1][1] == 15.0
    assert mumu.app_control(1, "close", "com.devsisters.ck", manager=manager) == (True, "ok")
    assert calls[-1][0] == [manager, "control", "-v", "1", "app", "close", "-pkg", "com.devsisters.ck"]
    assert mumu.app_control(1, "open", "com.devsisters.ck", manager=manager) == (False, "unknown action: open")
    assert mumu.app_control(1, "launch", "  ", manager=manager) == (False, "package is empty")
    assert mumu.app_control(1, "launch", "com.devsisters.ck", manager="") == (False, "MuMuManager not found")
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "no such instance"))
    assert mumu.layout_window(2, 0, 0, 100, 100, manager=manager) == (False, "no such instance")
    assert mumu.window_all("hide", manager=manager) == (False, "no such instance")
    assert mumu.app_control(1, "launch", "com.devsisters.ck", manager=manager) == (False, "no such instance")


def test_desktop_screen_size_fallback_and_dpi(monkeypatch):
    import ctypes

    size = desktop.screen_size()
    assert isinstance(size, tuple) and len(size) == 2
    assert all(isinstance(part, int) for part in size)
    assert size[0] >= 640 and size[1] >= 360

    class FakeUser32:
        def __init__(self, width, height):
            self.width, self.height = width, height

        def GetSystemMetrics(self, index):
            return self.width if index == 0 else self.height

    class FakeShcore:
        def __init__(self, awareness, dpi):
            self.awareness, self.dpi = awareness, dpi

        def GetProcessDpiAwareness(self, _handle, ref):
            ref._obj.value = self.awareness

        def GetDpiForSystem(self):
            return self.dpi

    class FakeWindll:
        def __init__(self, user32, shcore=None):
            self.user32 = user32
            if shcore is not None:
                self.shcore = shcore

    monkeypatch.setattr(ctypes, "windll", FakeWindll(FakeUser32(0, 0)), raising=False)
    assert desktop.screen_size() == (1920, 1080)
    monkeypatch.setattr(ctypes, "windll", FakeWindll(FakeUser32(1536, 864), FakeShcore(0, 120)), raising=False)
    assert desktop.screen_size() == (1920, 1080)
    monkeypatch.setattr(ctypes, "windll", FakeWindll(FakeUser32(1536, 864), FakeShcore(2, 120)), raising=False)
    assert desktop.screen_size() == (1536, 864)
    monkeypatch.setattr(ctypes, "windll", FakeWindll(FakeUser32(2560, 1440)), raising=False)
    assert desktop.screen_size() == (2560, 1440)


def test_state_mumu_tile_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        res = state.mumu_tile()
        assert res["ok"] is True and res["tiled"] == 2 and res["screen"] == [1920, 1080] and res["demo"] is True
        assert [w["index"] for w in res["windows"]] == ["0", "1"]
        assert [w["name"] for w in res["windows"]] == ["MuMu 12", "farm alt"]
        assert res["windows"][0] == {"index": "0", "name": "MuMu 12", "col": 0, "row": 0,
                                     "x": 0, "y": 254, "w": 960, "h": 540}
        assert res["windows"][1]["x"] == 960 and res["windows"][1]["y"] == 254
        assert any("mumu: tiled 2 window(s)" in ev["text"] for ev in state.log.since(0)[1])
        state.mumu_shutdown(0)
        state.mumu_shutdown(1)
        with pytest.raises(StateError) as err:
            state.mumu_tile()
        assert "no running MuMu instance to tile" in str(err.value)
    finally:
        state.shutdown()


def test_state_mumu_tile_real(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        rows = [
            {"index": "0", "name": "MuMu 12", "port": 16384, "running": True, "android": True, "main": True,
             "state": "running", "player_state": "start_finished"},
            {"index": "1", "name": "farm alt", "port": 16416, "running": True, "android": True, "main": False,
             "state": "running", "player_state": "start_finished"},
            {"index": "2", "name": "guild alt", "port": 0, "running": False, "android": False, "main": False,
             "state": "stopped", "player_state": ""},
        ]
        monkeypatch.setattr(mumu, "list_instances", lambda manager=None, timeout=8.0: {
            "manager": "C:/MuMu/MuMuManager.exe", "instances": rows, "error": ""})
        monkeypatch.setattr("crkwraith.state.screen_size", lambda: (1920, 1080))
        calls = []

        def fake_layout(index, x, y, w, h, manager=None, timeout=8.0):
            calls.append((index, x, y, w, h))
            return True, "ok"

        monkeypatch.setattr(mumu, "layout_window", fake_layout)
        res = state.mumu_tile()
        assert res == {"ok": True, "tiled": 2, "screen": [1920, 1080], "windows": [
            {"index": "0", "name": "MuMu 12", "col": 0, "row": 0, "x": 0, "y": 254, "w": 960, "h": 540},
            {"index": "1", "name": "farm alt", "col": 1, "row": 0, "x": 960, "y": 254, "w": 960, "h": 540},
        ], "failed": [], "warnings": []}
        assert calls == [("0", 0, 254, 960, 540), ("1", 960, 254, 960, 540)]
        assert any("mumu: tiled 2 window(s)" in ev["text"] for ev in state.log.since(0)[1])

        monkeypatch.setattr("crkwraith.state.screen_size", lambda: (1366, 768))
        calls.clear()

        def flaky(index, x, y, w, h, manager=None, timeout=8.0):
            calls.append((index, x, y, w, h))
            return (index == "0"), ("" if index == "0" else "window locked")

        monkeypatch.setattr(mumu, "layout_window", flaky)
        res = state.mumu_tile()
        assert res["tiled"] == 1 and res["failed"] == [{"index": "1", "name": "farm alt", "error": "window locked"}]
        assert calls == [("0", 0, 176, 683, 384), ("1", 683, 176, 683, 384)]

        monkeypatch.setattr(mumu, "layout_window", lambda *a, **k: (False, "denied"))
        with pytest.raises(StateError) as err:
            state.mumu_tile()
        assert "could not tile MuMu windows: denied" in str(err.value)
        assert any("mumu: could not tile windows \u2014 denied" in ev["text"] for ev in state.log.since(0)[1])

        monkeypatch.setattr(mumu, "list_instances", lambda manager=None, timeout=8.0: {
            "manager": "C:/MuMu/MuMuManager.exe", "instances": [rows[2]], "error": ""})
        with pytest.raises(StateError) as err:
            state.mumu_tile()
        assert "no running MuMu instance to tile" in str(err.value)

        monkeypatch.setattr(mumu, "list_instances", lambda manager=None, timeout=8.0: {
            "manager": "", "instances": [], "error": "MuMuManager not found"})
        with pytest.raises(StateError) as err:
            state.mumu_tile()
        assert "MuMuManager not found" in str(err.value)
    finally:
        state.shutdown()


# -- hide or show all windows ----------------------------------------------


def test_state_mumu_window_all_demo_and_real(monkeypatch, tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.mumu_window_all("hide") == {"ok": True, "action": "hide", "demo": True}
        assert any("mumu: hiding all instances" in ev["text"] for ev in state.log.since(0)[1])
        assert state.mumu_window_all("SHOW") == {"ok": True, "action": "show", "demo": True}
        assert any("mumu: showing all instances" in ev["text"] for ev in state.log.since(0)[1])
        with pytest.raises(StateError) as err:
            state.mumu_window_all("nope")
        assert "action must be show or hide" in str(err.value)
    finally:
        state.shutdown()
    real = AppState(tmp_path / "real")
    try:
        calls = []

        def fake_all(action, manager=None, timeout=8.0):
            calls.append(action)
            return True, "ok"

        monkeypatch.setattr(mumu, "window_all", fake_all)
        assert real.mumu_window_all("hide") == {"ok": True, "action": "hide"}
        assert calls == ["hide"]
        assert any("mumu: hiding all instances" in ev["text"] for ev in real.log.since(0)[1])
        monkeypatch.setattr(mumu, "window_all", lambda action, manager=None, timeout=8.0: (False, "denied"))
        with pytest.raises(StateError) as err:
            real.mumu_window_all("show")
        assert "could not show all MuMu instances: denied" in str(err.value)
        assert any("mumu: could not show all instances \u2014 denied" in ev["text"] for ev in real.log.since(0)[1])
    finally:
        real.shutdown()


# -- start or close the game -----------------------------------------------


def test_state_mumu_app_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        res = state.mumu_app(1, "launch")
        assert res == {"ok": True, "index": "1", "action": "launch", "package": "com.devsisters.ck",
                       "state": "running", "demo": True}
        assert state.mumu_app_state(1)["state"] == "running"
        assert any("mumu: launched com.devsisters.ck on instance 1" in ev["text"] for ev in state.log.since(0)[1])
        res = state.mumu_app(1, "close")
        assert res["state"] == "stopped" and res["action"] == "close"
        assert state.mumu_app_state(1)["state"] == "stopped"
        assert any("mumu: closed com.devsisters.ck on instance 1" in ev["text"] for ev in state.log.since(0)[1])
        with pytest.raises(StateError) as err:
            state.mumu_app(2, "launch")
        assert "Cookie Run: Kingdom is not installed on instance 2" in str(err.value)
        with pytest.raises(StateError) as err:
            state.mumu_app(0, "open")
        assert "action must be launch or close" in str(err.value)
        with pytest.raises(StateError):
            state.mumu_app(-1, "launch")
        state.mumu_app(0, "launch")
        assert state.mumu_app_state(0)["state"] == "running"
        state.mumu_shutdown(0)
        assert state.mumu_app_state(0)["state"] == "stopped"
        state.mumu_app(1, "launch")
        state.mumu_restart(1)
        assert state.mumu_app_state(1)["state"] == "stopped"
    finally:
        state.shutdown()


def test_state_mumu_app_real(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        calls = []

        def fake_control(index, action, package, manager=None, timeout=15.0):
            calls.append((index, action, package))
            return True, "ok"

        monkeypatch.setattr(mumu, "app_control", fake_control)
        monkeypatch.setattr(mumu, "app_state", lambda index, package, manager=None, timeout=8.0: {
            "state": "running", "error": ""})
        assert state.mumu_app(1, "launch") == {"ok": True, "index": "1", "action": "launch",
                                               "package": "com.devsisters.ck", "state": "running"}
        assert calls == [("1", "launch", "com.devsisters.ck")]
        assert any("mumu: launched com.devsisters.ck on instance 1" in ev["text"] for ev in state.log.since(0)[1])
        state.config.require_package = "com.other.game"
        monkeypatch.setattr(mumu, "app_state", lambda index, package, manager=None, timeout=8.0: {
            "state": "stopped", "error": ""})
        assert state.mumu_app(1, "close") == {"ok": True, "index": "1", "action": "close",
                                              "package": "com.other.game", "state": "stopped"}
        assert calls[-1] == ("1", "close", "com.other.game")
        assert any("mumu: closed com.other.game on instance 1" in ev["text"] for ev in state.log.since(0)[1])
        monkeypatch.setattr(mumu, "app_state", lambda index, package, manager=None, timeout=8.0: {
            "state": "", "error": "instance not running"})
        assert state.mumu_app(1, "launch")["state"] == "running"
        monkeypatch.setattr(mumu, "app_control",
                            lambda index, action, package, manager=None, timeout=15.0: (False, "denied"))
        with pytest.raises(StateError) as err:
            state.mumu_app(1, "launch")
        assert "could not launch Cookie Run: Kingdom on instance 1: denied" in str(err.value)
        assert any("mumu: could not launch com.other.game on instance 1 \u2014 denied" in ev["text"]
                   for ev in state.log.since(0)[1])
        with pytest.raises(StateError):
            state.mumu_app(1, "open")
    finally:
        state.shutdown()


# -- webhook formats -------------------------------------------------------


def test_webhook_payload_slack_ntfy_and_embed():
    body = webhook_payload("stopped", "stop template matched (tickets-empty, score 0.97)", taps=19, runtime_s=65.0)
    assert body["content"] == body["text"] == body["message"]
    assert body["content"] == "crk-wraith \u00b7 stopped \u2014 stop template matched (tickets-empty, score 0.97)"
    assert body["title"] == "crk-wraith \u00b7 stopped"
    assert set(body) == {"content", "text", "title", "message", "embeds", "event", "reason", "taps",
                         "runtime_s", "dry"}
    embed = body["embeds"][0]
    assert embed["title"] == body["title"] and embed["description"] == body["content"]
    assert embed["color"] == 0x3FB950
    assert embed["fields"] == [{"name": "taps", "value": "19", "inline": True},
                               {"name": "runtime", "value": "1m 5s", "inline": True}]
    dry = webhook_payload("auto_restart", "idle limit reached", dry=True)
    assert dry["title"] == "crk-wraith \u00b7 dry run \u00b7 auto_restart"
    assert dry["content"].startswith("crk-wraith \u00b7 dry run \u00b7 auto_restart \u2014 ")
    assert dry["embeds"][0]["color"] == 0xD29922
    assert webhook_payload("failure_limit", "x")["embeds"][0]["color"] == 0xF85149
    assert webhook_payload("started", "x")["embeds"][0]["color"] == 0x58A6FF
    assert webhook_payload("daily_goal", "x")["embeds"][0]["color"] == 0x3FB950
    assert webhook_payload("test", "x")["embeds"][0]["color"] == 0x8B949E
    assert webhook_payload("weird", "x")["embeds"][0]["color"] == 0x8B949E
    long = webhook_payload("stopped", "x" * 5000)
    assert len(long["content"]) <= 1800 and len(long["text"]) <= 1800 and len(long["message"]) <= 1800
    assert len(long["embeds"][0]["description"]) <= 1800
    assert runtime_text(0) == "0s" and runtime_text(4.237) == "4.2s" and runtime_text(65) == "1m 5s"
    assert runtime_text(3725) == "1h 2m" and runtime_text(-3) == "0s"


def test_webhook_request_ntfy_and_json():
    assert is_ntfy_url("https://ntfy.sh/crk-wraith") is True
    assert is_ntfy_url("https://ntfy.example.com/crk") is True
    assert is_ntfy_url("https://discord.com/api/webhooks/1/x") is False
    assert is_ntfy_url("https://hooks.slack.com/services/T/B/X") is False
    assert is_ntfy_url("") is False and is_ntfy_url("not a url") is False
    body = webhook_payload("stopped", "done", taps=3, runtime_s=1.5)
    data, headers = webhook_request("https://ntfy.sh/crk-wraith", body)
    assert data == body["content"].encode("utf-8")
    assert headers["Content-Type"] == "text/plain; charset=utf-8"
    assert headers["Title"].startswith("=?utf-8?") and headers["Title"].endswith("?=")
    assert "\u00b7" not in headers["Title"]
    assert headers["User-Agent"] == "crk-wraith"
    data, headers = webhook_request("https://discord.com/api/webhooks/1/x", body)
    assert json.loads(data.decode("utf-8")) == body
    assert headers == {"Content-Type": "application/json", "User-Agent": "crk-wraith"}


# -- wake the screen mid-run -----------------------------------------------


class SleepyDevice:
    """Fake emulator: the screen sleeps (black frame) until wake() is called."""

    def __init__(self, awake: bool = False) -> None:
        self.size = (1280, 720)
        self.connected = True
        self.awake = awake
        self.wakes = 0
        self.checks = 0
        self.taps: list[tuple[int, int]] = []

    def connect(self):
        return self.size

    def capture(self, fast: bool = False) -> np.ndarray:
        frame = np.full((720, 1280, 3), 24, dtype=np.uint8)
        if self.awake:
            x, y, w, h = BTN
            frame[y:y + h, x:x + w] = 200
            frame[y + 10:y + 30, x + 20:x + 120] = 255
        return frame

    def tap(self, x: int, y: int) -> None:
        self.taps.append((x, y))

    def screen_on(self):
        self.checks += 1
        return self.awake

    def wake(self) -> None:
        self.wakes += 1
        self.awake = True


def _store(tmp_path) -> TemplateStore:
    store = TemplateStore(tmp_path / "templates")
    x, y, w, h = BTN
    crop = SleepyDevice(awake=True).capture()[y:y + h, x:x + w]
    ok, buf = cv2.imencode(".png", crop)
    assert ok
    store.save_png("play", buf.tobytes())
    return store


def _play_cfg(**overrides) -> Config:
    action = ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)
    return Config(tick_ms=120, actions=[action], **overrides).normalised()


def _wait_for(predicate, timeout: float = 4.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


def test_frame_hub_wake_if_asleep():
    class Dev:
        def __init__(self, state):
            self.state = state
            self.wakes = 0

        def screen_on(self):
            return self.state

        def wake(self):
            self.wakes += 1
            self.state = True

    hub = FrameHub(Dev(False))
    assert hub.wake_if_asleep() is True and hub.device.wakes == 1
    assert hub.wake_if_asleep() is False and hub.device.wakes == 1
    assert FrameHub(Dev(None)).wake_if_asleep() is False
    assert FrameHub(Dev(True)).wake_if_asleep() is False

    class NoWake:
        def __init__(self):
            self.args = ()

        def screen_on(self):
            return False

        def shell(self, *args):
            self.args = args

    dev = NoWake()
    assert FrameHub(dev).wake_if_asleep() is True and dev.args == ("input", "keyevent", "224")

    class Boom:
        def screen_on(self):
            raise RuntimeError("adb gone")

    assert FrameHub(Boom()).wake_if_asleep() is False
    assert FrameHub(object()).wake_if_asleep() is False


def test_engine_wakes_screen_when_it_sleeps_mid_run(tmp_path):
    device = SleepyDevice(awake=False)
    log = EventLog()
    engine = Engine(FrameHub(device), _store(tmp_path), log, lambda: _play_cfg())
    assert engine.start() is True
    try:
        assert _wait_for(lambda: device.wakes >= 1), "engine never woke the sleeping screen"
        assert _wait_for(lambda: len(device.taps) >= 1), "engine did not play after waking the screen"
    finally:
        engine.stop()
    assert device.wakes == 1 and device.awake is True
    assert device.checks >= 1
    assert any("screen was off \u2014 waking it" in ev["text"] for ev in log.since(0)[1])
    assert engine.stats.idle >= 5 and engine.stats.recoveries == 0
    assert device.taps[0] == (BTN[0] + BTN[2] // 2, BTN[1] + BTN[3] // 2)


def test_engine_wake_on_start_off_and_dry_run_do_not_wake(tmp_path):
    device = SleepyDevice(awake=False)
    engine = Engine(FrameHub(device), _store(tmp_path), EventLog(), lambda: _play_cfg(wake_on_start=False))
    engine.start()
    time.sleep(0.9)
    engine.stop()
    assert device.wakes == 0 and device.checks == 0 and device.taps == []

    device2 = SleepyDevice(awake=False)
    engine2 = Engine(FrameHub(device2), _store(tmp_path), EventLog(), lambda: _play_cfg())
    engine2.start(dry=True)
    time.sleep(0.9)
    engine2.stop()
    assert device2.wakes == 0 and device2.checks == 0 and device2.taps == []


def test_engine_wakes_before_a_blind_recovery_tap(tmp_path):
    device = SleepyDevice(awake=False)
    log = EventLog()
    cfg = _play_cfg(stuck_after_ticks=2, recover_taps=[[10, 10]], recover_max=3)
    engine = Engine(FrameHub(device), _store(tmp_path), log, lambda: cfg)
    engine.start()
    try:
        assert _wait_for(lambda: device.wakes >= 1), "engine never woke the sleeping screen"
        assert _wait_for(lambda: len(device.taps) >= 1), "engine did not play after waking the screen"
    finally:
        engine.stop()
    assert device.wakes == 1
    assert engine.stats.recoveries == 0
    assert (10, 10) not in device.taps
    assert any("screen was off \u2014 waking it" in ev["text"] for ev in log.since(0)[1])
    assert not any("stuck-recovery" in ev["text"] for ev in log.since(0)[1])


# -- routes ----------------------------------------------------------------


def test_mumu_tile_windows_app_routes(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/mumu/tile")
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True and body["tiled"] == 2 and body["screen"] == [1920, 1080]
        assert [w["index"] for w in body["windows"]] == ["0", "1"]
        res = client.post("/api/mumu/windows", json={"action": "hide"})
        assert res.status_code == 200 and res.json() == {"ok": True, "action": "hide", "demo": True}
        assert client.post("/api/mumu/windows", json={"action": "nope"}).status_code == 400
        res = client.post("/api/mumu/app", json={"index": 1, "action": "launch"})
        assert res.status_code == 200 and res.json()["state"] == "running"
        assert client.post("/api/mumu/app", json={"index": 2, "action": "launch"}).status_code == 400
        assert client.post("/api/mumu/app", json={"index": 1, "action": "open"}).status_code == 400
        assert client.post("/api/mumu/app", json={"index": -1, "action": "launch"}).status_code == 400
        assert client.post("/api/mumu/app", json={"index": "x", "action": "launch"}).status_code == 422
        assert client.get("/api/mumu/app?index=1").json()["state"] == "running"
    finally:
        state.shutdown()


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1107():
    html = _html()
    for hook in ('id="btnMumuTile"', 'id="btnMumuWindows"', "tile windows", "hide all",
                 "works with Discord, Slack and ntfy webhooks"):
        assert hook in html, hook
    js = _js()
    for hook in (
        "mumuAllHidden",
        "updateMumuWindowsBtn",
        "mumu-game-start",
        "mumu-game-close",
        "api('/api/mumu/tile', { method: 'POST', body: {} })",
        "api('/api/mumu/windows', { method: 'POST', body: { action } })",
        "api('/api/mumu/app', { method: 'POST', body: { index: Number(index), action } })",
        "tiled ${n} window(s)",
        "hiding all MuMu windows",
        "showing all MuMu windows",
        "game started on ${name}",
        "game closed on ${name}",
        "start Cookie Run: Kingdom on ${name} with MuMuManager",
        "close Cookie Run: Kingdom on ${name} with MuMuManager",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    assert ".mumu-item .mumu-game-start, .mumu-item .mumu-game-close {" in css


def test_ui_check_covers_round_1107():
    ui = _ui()
    for hook in (
        "device card has a tile windows button",
        "tile windows calls MuMuManager and logs it",
        "device card has a hide all button",
        "hide all hides every MuMu window and flips the button",
        "show all shows every MuMu window again",
        "game rows offer start and close buttons",
        "start game launches Cookie Run: Kingdom on the instance",
        "close game closes Cookie Run: Kingdom on the instance",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_107_0():
    assert __version__ == "1.109.0"
    assert 'version = "1.109.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.107.0" in changelog and "Tile MuMu windows" in changelog
    assert "Hide or show all MuMu windows" in changelog and "Start or close the game" in changelog
    assert "Webhook for Slack, ntfy and Discord embeds" in changelog and "Wake the screen mid-run" in changelog
    assert BUNDLED[0]["version"] == "1.109.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.109.0", "1.108.0", "1.107.0", "1.106.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.102.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.107.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("mumu.163.com/help/20240726/35047_1170006.html",
                   "api.slack.com/messaging/webhooks",
                   "docs.ntfy.sh/publish",
                   "discord.com/developers/docs/resources/webhook"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.109.0.exe" in readme
    assert "What 1.107.0 changes" in readme
    assert "docs/research/round-1.107.0.md" in readme
    assert "1.109.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.109.0" in agents
