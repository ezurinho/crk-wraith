"""crk-wraith 1.105.0: wake the screen, keep it on, wake on start, MuMu window tools."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__, doctor, mumu
from crkwraith.adb import AdbError, Device
from crkwraith.changelog import BUNDLED
from crkwraith.config import Config
from crkwraith.demo import DemoDevice
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError

ROOT = Path(__file__).resolve().parent.parent


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


# -- adb screen power ------------------------------------------------------


def test_wake_runs_keyevent_and_dismisses_keyguard():
    device = Device("adb.exe", 16384)
    calls = []
    device.shell = lambda *args, **kwargs: calls.append(args) or ""
    device.wake()
    assert calls == [("input", "keyevent", "224"), ("wm", "dismiss-keyguard")]

    def keyguard_fails(*args, **kwargs):
        calls.append(args)
        if args[:2] == ("wm", "dismiss-keyguard"):
            raise AdbError("keyguard refused")
        return ""

    calls.clear()
    device.shell = keyguard_fails
    device.wake()
    assert calls == [("input", "keyevent", "224"), ("wm", "dismiss-keyguard")]

    def boom(*args, **kwargs):
        raise AdbError("offline")

    device.shell = boom
    with pytest.raises(AdbError) as err:
        device.wake()
    assert "wake screen failed" in str(err.value)


def test_wakefulness_and_screen_on_parse_dumpsys_power():
    device = Device("adb.exe", 16384)
    device.shell = lambda *args, **kwargs: "Power Manager State:\n  mWakefulness=Awake\n  mIsPowered=true\n"
    assert device.wakefulness() == "Awake" and device.screen_on() is True
    device.shell = lambda *args, **kwargs: "  mWakefulness=Asleep\n"
    assert device.wakefulness() == "Asleep" and device.screen_on() is False
    device.shell = lambda *args, **kwargs: "  mWakefulness=Dozing\n"
    assert device.wakefulness() == "Dozing" and device.screen_on() is False
    device.shell = lambda *args, **kwargs: "no power info"
    assert device.wakefulness() == "" and device.screen_on() is None

    def boom(*args, **kwargs):
        raise AdbError("offline")

    device.shell = boom
    assert device.wakefulness() == "" and device.screen_on() is None


def test_stay_on_reads_and_writes():
    device = Device("adb.exe", 16384)
    calls = []
    device.shell = lambda *args, **kwargs: calls.append(args) or "7\n"
    assert device.stay_on() is True
    assert calls == [("settings", "get", "global", "stay_on_while_plugged_in")]
    device.shell = lambda *args, **kwargs: "0\n"
    assert device.stay_on() is False
    device.shell = lambda *args, **kwargs: "null\n"
    assert device.stay_on() is None
    calls.clear()
    device.shell = lambda *args, **kwargs: calls.append(args) or ""
    device.set_stay_on(True)
    device.set_stay_on(False)
    assert calls == [("svc", "power", "stayon", "true"), ("svc", "power", "stayon", "false")]

    def boom(*args, **kwargs):
        raise AdbError("offline")

    device.shell = boom
    assert device.stay_on() is None
    with pytest.raises(AdbError) as err:
        device.set_stay_on(True)
    assert "keep screen on failed" in str(err.value)


def test_demo_device_screen_methods():
    device = DemoDevice()
    assert device.screen_awake is True and device.stay_awake is False
    assert device.wakefulness() == "Awake" and device.screen_on() is True
    device.screen_awake = False
    assert device.wakefulness() == "Asleep" and device.screen_on() is False
    device.wake()
    assert device.screen_awake is True and device.wakes == 1 and device.keyguards == 1
    device.set_stay_on(True)
    assert device.stay_on() is True
    device.set_stay_on(False)
    assert device.stay_on() is False


# -- state: wake and stay on -----------------------------------------------


def test_state_device_wake_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.device.screen_awake is True
        assert state.device_wake() == {"ok": True, "awake": True}
        assert state.device.wakes == 1 and state.device.keyguards == 1
        assert any("screen woken" in ev["text"] for ev in state.log.since(0)[1])
        dev = state.snapshot()["device"]
        assert dev["screen_awake"] is True and dev["stay_on"] is False
    finally:
        state.shutdown()


def test_state_device_wake_real(tmp_path):
    state = AppState(tmp_path)
    try:
        class Fake:
            connected = True
            serial = "127.0.0.1:16384"
            adb_path = "adb.exe"
            port = 16384
            size = (1280, 720)
            last_error = ""
            game_version = "7.12.0"
            screen_awake = False

            def __init__(self):
                self.calls = []
                self.stay_value = False

            def wake(self):
                self.calls.append("wake")
                self.screen_awake = True

            def screen_on(self):
                self.calls.append("screen_on")
                return self.screen_awake

            def stay_on(self):
                self.calls.append("stay_on")
                return self.stay_value

        fake = Fake()
        state.device = fake
        assert state.device_wake() == {"ok": True, "awake": True}
        assert fake.calls == ["wake", "screen_on", "stay_on"]
        assert any("screen woken" in ev["text"] for ev in state.log.since(0)[1])
        assert state.snapshot()["device"]["screen_awake"] is True

        def boom():
            raise AdbError("offline")

        fake.wake = boom
        with pytest.raises(AdbError):
            state.device_wake()
        assert any("wake screen failed" in ev["text"] for ev in state.log.since(0)[1])

        state.device = None
        with pytest.raises(StateError) as err:
            state.device_wake()
        assert "no device connected" in str(err.value)
    finally:
        state.shutdown()


def test_state_device_stay_on_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.device_stay_on(True) == {"ok": True, "stay_on": True}
        assert state.device.stay_awake is True
        assert state.snapshot()["device"]["stay_on"] is True
        assert any("keep screen on: on" in ev["text"] for ev in state.log.since(0)[1])
        assert state.device_stay_on(False) == {"ok": True, "stay_on": False}
        assert state.device.stay_awake is False
        assert any("keep screen on: off" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_state_device_stay_on_real(tmp_path):
    state = AppState(tmp_path)
    try:
        class Fake:
            connected = True

            def __init__(self):
                self.calls = []
                self.stay_value = False

            def set_stay_on(self, on):
                self.calls.append(("set", on))
                self.stay_value = bool(on)

            def screen_on(self):
                return True

            def stay_on(self):
                self.calls.append(("get",))
                return self.stay_value

        fake = Fake()
        state.device = fake
        assert state.device_stay_on(True) == {"ok": True, "stay_on": True}
        assert fake.calls == [("set", True), ("get",)]
        assert any("keep screen on: on" in ev["text"] for ev in state.log.since(0)[1])

        def boom(on):
            raise AdbError("offline")

        fake.set_stay_on = boom
        with pytest.raises(AdbError):
            state.device_stay_on(False)
        assert any("keep screen on failed" in ev["text"] for ev in state.log.since(0)[1])

        state.device = None
        with pytest.raises(StateError):
            state.device_stay_on(True)
    finally:
        state.shutdown()


def test_device_wake_and_stayon_routes(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/device/wake")
        assert res.status_code == 200 and res.json() == {"ok": True, "awake": True}
        res = client.post("/api/device/stayon", json={"on": True})
        assert res.status_code == 200 and res.json() == {"ok": True, "stay_on": True}
        res = client.post("/api/device/stayon", json={"on": False})
        assert res.status_code == 200 and res.json() == {"ok": True, "stay_on": False}
        assert client.post("/api/device/stayon", json={"on": "maybe"}).status_code == 422
    finally:
        state.shutdown()
    bare = AppState(tmp_path / "bare")
    client = TestClient(create_app(bare))
    try:
        assert client.post("/api/device/wake").status_code == 400
        assert client.post("/api/device/stayon", json={"on": True}).status_code == 400
    finally:
        bare.shutdown()


# -- wake on start ---------------------------------------------------------


def test_wake_on_start_config_round_trip():
    assert Config().wake_on_start is True
    assert Config().normalised().wake_on_start is True
    assert Config(wake_on_start=False).normalised().wake_on_start is False
    assert Config(wake_on_start="false").normalised().wake_on_start is False
    raw = Config(wake_on_start=False, actions=[]).to_json()
    assert raw["wake_on_start"] is False
    assert Config.from_json(raw).wake_on_start is False
    assert Config.from_json({"actions": []}).wake_on_start is True
    assert Config.from_json({"wake_on_start": None, "actions": []}).wake_on_start is True


def test_engine_start_wakes_the_screen_when_asleep(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.device.screen_awake = False
        engine = state.engine_start(dry=True)
        state.engine_stop()
        assert engine["running"] is True
        assert state.device.wakes == 1 and state.device.screen_awake is True
        assert any("woke the screen before start" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_engine_start_skips_wake_when_awake_or_off(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.engine_start(dry=True)
        state.engine_stop()
        assert state.device.wakes == 0
        assert not any("woke the screen" in ev["text"] for ev in state.log.since(0)[1])
        state.device.screen_awake = False
        state.config.wake_on_start = False
        state.engine_start(dry=True)
        state.engine_stop()
        assert state.device.wakes == 0 and state.device.screen_awake is False
    finally:
        state.shutdown()


def test_wake_failure_does_not_block_the_start(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.device.screen_awake = False

        def boom():
            raise AdbError("adb offline")

        state.device.wake = boom
        engine = state.engine_start(dry=True)
        state.engine_stop()
        assert engine["running"] is True
        assert any("could not wake the screen before start" in ev["text"]
                   for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


# -- MuMu window tools -----------------------------------------------------


def test_tool_func_runs_window_tools(monkeypatch):
    calls = []

    def fake_run(args, timeout=8.0):
        calls.append((args, timeout))
        return 0, "ok"

    monkeypatch.setattr(mumu, "_run", fake_run)
    assert mumu.tool_func(1, "top_most", manager="C:/MuMu/MuMuManager.exe") == (True, "ok")
    assert calls[0][0] == ["C:/MuMu/MuMuManager.exe", "control", "-v", "1", "tool", "func", "-n", "top_most"]
    assert calls[0][1] == 8.0
    assert mumu.tool_func(1, "volume_mute", manager="C:/MuMu/MuMuManager.exe") == (True, "ok")
    assert calls[1][0][-2:] == ["-n", "volume_mute"]
    assert mumu.tool_func(1, "nope", manager="C:/MuMu/MuMuManager.exe") == (False, "unknown tool: nope")
    assert mumu.tool_func(1, "fullscreen", manager="") == (False, "MuMuManager not found")
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "no such instance"))
    assert mumu.tool_func(1, "fullscreen", manager="C:/MuMu/MuMuManager.exe") == (False, "no such instance")


def test_state_mumu_tool_demo_and_real(monkeypatch, tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.mumu_tool(0, "top_most") == {"ok": True, "index": "0", "tool": "top_most", "demo": True}
        assert any("mumu: tool top_most on instance 0" in ev["text"] for ev in state.log.since(0)[1])
        with pytest.raises(StateError) as err:
            state.mumu_tool(0, "nope")
        assert "tool must be top_most, fullscreen, volume_mute, go_home, go_back or rotate" in str(err.value)
        with pytest.raises(StateError):
            state.mumu_tool(-1, "top_most")
    finally:
        state.shutdown()
    real = AppState(tmp_path / "real")
    try:
        calls = []

        def fake_tool(index, name, manager=None, timeout=8.0):
            calls.append((index, name))
            return True, "ok"

        monkeypatch.setattr(mumu, "tool_func", fake_tool)
        assert real.mumu_tool(1, "fullscreen") == {"ok": True, "index": "1", "tool": "fullscreen"}
        assert calls == [("1", "fullscreen")]
        assert any("mumu: tool fullscreen on instance 1" in ev["text"] for ev in real.log.since(0)[1])
        monkeypatch.setattr(mumu, "tool_func", lambda index, name, manager=None, timeout=8.0: (False, "denied"))
        with pytest.raises(StateError) as err:
            real.mumu_tool(1, "volume_mute")
        assert "could not run volume_mute on MuMu instance 1: denied" in str(err.value)
        assert any("mumu: could not run volume_mute on instance 1 — denied" in ev["text"]
                   for ev in real.log.since(0)[1])
    finally:
        real.shutdown()


def test_mumu_tool_route(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/mumu/tool", json={"index": 0, "name": "top_most"})
        assert res.status_code == 200
        assert res.json() == {"ok": True, "index": "0", "tool": "top_most", "demo": True}
        assert client.post("/api/mumu/tool", json={"index": 0, "name": "volume_mute"}).status_code == 200
        assert client.post("/api/mumu/tool", json={"index": 0, "name": "nope"}).status_code == 400
        assert client.post("/api/mumu/tool", json={"index": -1, "name": "top_most"}).status_code == 400
        assert client.post("/api/mumu/tool", json={"index": "x", "name": "top_most"}).status_code == 422
    finally:
        state.shutdown()


# -- doctor ----------------------------------------------------------------


def test_doctor_checks_screen_and_game(monkeypatch):
    class FakeDevice:
        def __init__(self, adb_path, port):
            self.serial = f"127.0.0.1:{port}"
            self.awake = True
            self.stay = True
            self.version = "7.12.0"

        def connect(self):
            return (1280, 720)

        def capture(self, fast=False):
            return np.zeros((720, 1280, 3), dtype=np.uint8)

        def screen_on(self):
            return self.awake

        def stay_on(self):
            return self.stay

        def package_version(self, package="com.devsisters.ck"):
            return self.version if package == "com.devsisters.ck" else ""

        def foreground_package(self):
            return "com.devsisters.ck"

    monkeypatch.setattr("crkwraith.doctor.Device", FakeDevice)
    cfg = Config(require_package="com.devsisters.ck", actions=[])
    rows, _ = doctor.check_device("adb.exe", 16384, cfg)
    by_name = {row.name: row for row in rows}
    assert by_name["screen"].status == "ok" and by_name["screen"].detail == "on · stay on"
    assert by_name["game"].status == "ok" and by_name["game"].detail == "com.devsisters.ck 7.12.0"

    class OffDevice(FakeDevice):
        def __init__(self, adb_path, port):
            super().__init__(adb_path, port)
            self.awake = False
            self.stay = False
            self.version = ""

    monkeypatch.setattr("crkwraith.doctor.Device", OffDevice)
    rows, _ = doctor.check_device("adb.exe", 16384, cfg)
    by_name = {row.name: row for row in rows}
    assert by_name["screen"].status == "warn" and "off" in by_name["screen"].detail
    assert by_name["screen"].hint == "press wake screen in the Device card"
    assert by_name["game"].status == "warn" and "not installed" in by_name["game"].detail


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1105():
    html = _html()
    for hook in ('id="devPower"', 'id="btnWakeScreen"', 'id="devStayOn"', 'id="cfgWakeOnStart"',
                 "keep screen on", "wake screen", "wake screen on start"):
        assert hook in html, hook
    js = _js()
    for hook in (
        "dev.screen_awake",
        "dev.stay_on",
        "api('/api/device/wake', { method: 'POST' })",
        "api('/api/device/stayon', { method: 'POST', body: { on } })",
        "mumu-tools-toggle",
        "mumu-tool",
        "api('/api/mumu/tool', { method: 'POST', body: { index: Number(index), name: tool } })",
        "state.draft.wake_on_start",
        "wake the screen",
        "toggle keep screen on",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    for hook in (".mumu-item .mumu-tools-toggle {", ".mumu-tools {", ".connect-row .toggle {"):
        assert hook in css, hook
    script = (ROOT / "tools" / "render_dashboard.py").read_text(encoding="utf-8")
    assert 'mumu-tools-toggle[data-index="0"]' in script


def test_ui_check_covers_round_1105():
    ui = _ui()
    for hook in (
        "device card shows the screen power",
        "wake screen wakes the device and logs it",
        "keep screen on toggles stay awake",
        "running MuMu rows offer window tools",
        "window tools call MuMuManager and log it",
        "wake screen on start is on by default",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_105_0():
    assert __version__ == "1.109.0"
    assert 'version = "1.109.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.105.0" in changelog and "Wake screen" in changelog
    assert "Keep screen on" in changelog and "MuMu window tools" in changelog
    assert BUNDLED[0]["version"] == "1.109.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.109.0", "1.108.0", "1.107.0", "1.106.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.102.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.105.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("phonegrid.id", "github.com/kaeawc/auto-mobile", "mumu.163.com"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.109.0.exe" in readme
    assert "What 1.105.0 changes" in readme
    assert "docs/research/round-1.105.0.md" in readme
    assert "1.109.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.109.0" in agents
