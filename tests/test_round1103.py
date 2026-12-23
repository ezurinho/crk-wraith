"""crk-wraith 1.103.0: turn on low CPU tips, CPU cap, restart game."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__, mumu
from crkwraith.adb import AdbError, Device
from crkwraith.changelog import BUNDLED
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


# -- MuMuManager setting writes and CPU cap --------------------------------


def test_low_cpu_keys_constant():
    assert mumu.LOW_CPU_KEYS == ("system_disk_readonly", "dynamic_adjust_frame_rate", "system_volume_close")
    assert mumu.CPU_CAP_MIN == 1 and mumu.CPU_CAP_MAX == 100


def test_set_setting_runs_setting_key_value(monkeypatch):
    calls = []

    def fake_run(args, timeout=8.0):
        calls.append((args, timeout))
        return 0, "ok"

    monkeypatch.setattr(mumu, "_run", fake_run)
    ok, detail = mumu.set_setting(1, "system_disk_readonly", "true", manager="C:/MuMu/MuMuManager.exe")
    assert ok is True and detail == "ok"
    assert calls[0][0] == ["C:/MuMu/MuMuManager.exe", "setting", "-v", "1", "-k", "system_disk_readonly", "-val", "true"]
    assert calls[0][1] == 8.0
    assert mumu.set_setting(1, "x", "true", manager="") == (False, "MuMuManager not found")
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "bad key"))
    assert mumu.set_setting(1, "x", "true", manager="C:/MuMu/MuMuManager.exe") == (False, "bad key")


def test_cap_cpu_runs_downcpu(monkeypatch):
    calls = []

    def fake_run(args, timeout=8.0):
        calls.append((args, timeout))
        return 0, "ok"

    monkeypatch.setattr(mumu, "_run", fake_run)
    ok, detail = mumu.cap_cpu(2, 50, manager="C:/MuMu/MuMuManager.exe")
    assert ok is True and detail == "ok"
    assert calls[0][0] == ["C:/MuMu/MuMuManager.exe", "control", "-v", "2", "tool", "downcpu", "-c", "50"]
    assert calls[0][1] == 8.0
    mumu.cap_cpu(2, 0, manager="C:/MuMu/MuMuManager.exe")
    assert calls[1][0][-1] == "1"
    mumu.cap_cpu(2, 500, manager="C:/MuMu/MuMuManager.exe")
    assert calls[2][0][-1] == "100"
    assert mumu.cap_cpu(2, "nope", manager="C:/MuMu/MuMuManager.exe") == (False, "cpu cap must be a number from 1 to 100")
    assert mumu.cap_cpu(2, 50, manager="") == (False, "MuMuManager not found")
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "no such instance"))
    assert mumu.cap_cpu(2, 50, manager="C:/MuMu/MuMuManager.exe") == (False, "no such instance")


# -- state: turn on tips and cap CPU ---------------------------------------


def test_state_mumu_fix_cpu_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        res = state.mumu_fix_cpu(0, ["dynamic_adjust_frame_rate"])
        assert res["demo"] is True and res["score"] == 2
        assert res["applied"] == ["dynamic_adjust_frame_rate"] and res["failed"] == []
        assert [c["on"] for c in res["checks"]] == [True, True, False]
        assert any("mumu: turned on dynamic_adjust_frame_rate for instance 0" in ev["text"]
                   for ev in state.log.since(0)[1])
        res = state.mumu_fix_cpu(0)
        assert res["score"] == 3
        assert res["applied"] == ["system_disk_readonly", "dynamic_adjust_frame_rate", "system_volume_close"]
        assert state.mumu_settings(0)["score"] == 3
        assert state.mumu_settings(1)["score"] == 3
        with pytest.raises(StateError) as err:
            state.mumu_fix_cpu(0, ["nope"])
        assert "unknown low CPU key" in str(err.value)
        with pytest.raises(StateError) as err:
            state.mumu_fix_cpu(-1)
        assert "bad MuMu instance index" in str(err.value)
    finally:
        state.shutdown()


def test_state_mumu_fix_cpu_real(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        calls = []

        def fake_set(index, key, value, manager=None, timeout=8.0):
            calls.append((index, key, value))
            return True, "ok"

        def fake_read(index, manager=None, timeout=8.0):
            return {"manager": "C:/MuMu/MuMuManager.exe", "index": str(index),
                    "settings": {"system_disk_readonly": "true", "dynamic_adjust_frame_rate": "true",
                                 "system_volume_close": "true"}, "error": ""}

        monkeypatch.setattr(mumu, "set_setting", fake_set)
        monkeypatch.setattr(mumu, "read_settings", fake_read)
        res = state.mumu_fix_cpu(1, ["dynamic_adjust_frame_rate"])
        assert calls == [("1", "dynamic_adjust_frame_rate", "true")]
        assert res["applied"] == ["dynamic_adjust_frame_rate"] and res["failed"] == []
        assert res["score"] == 3 and res["demo"] is False
        assert any("mumu: turned on dynamic_adjust_frame_rate for instance 1" in ev["text"]
                   for ev in state.log.since(0)[1])
        monkeypatch.setattr(mumu, "set_setting", lambda index, key, value, manager=None, timeout=8.0: (False, "denied"))
        with pytest.raises(StateError) as err:
            state.mumu_fix_cpu(1, ["system_volume_close"])
        assert "could not turn on system_volume_close for instance 1: denied" in str(err.value)
        assert any("mumu: could not turn on system_volume_close for instance 1 — denied" in ev["text"]
                   for ev in state.log.since(0)[1])

        def partial(index, key, value, manager=None, timeout=8.0):
            if key == "system_volume_close":
                return False, "denied"
            return True, "ok"

        monkeypatch.setattr(mumu, "set_setting", partial)
        res = state.mumu_fix_cpu(1, ["system_disk_readonly", "system_volume_close"])
        assert res["applied"] == ["system_disk_readonly"]
        assert res["failed"] == [{"key": "system_volume_close", "error": "denied"}]
    finally:
        state.shutdown()


def test_mumu_cpu_route(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/mumu/cpu", json={"index": 0, "keys": ["system_volume_close"]})
        assert res.status_code == 200
        body = res.json()
        assert body["score"] == 2 and body["applied"] == ["system_volume_close"] and body["failed"] == []
        assert body["demo"] is True
        res = client.post("/api/mumu/cpu", json={"index": 0})
        assert res.status_code == 200 and res.json()["score"] == 3
        assert res.json()["applied"] == ["system_disk_readonly", "dynamic_adjust_frame_rate", "system_volume_close"]
        assert client.post("/api/mumu/cpu", json={"index": 0, "keys": ["nope"]}).status_code == 400
        assert client.post("/api/mumu/cpu", json={"index": -1}).status_code == 400
        assert client.post("/api/mumu/cpu", json={"index": "x"}).status_code == 422
    finally:
        state.shutdown()


def test_state_mumu_cap_cpu_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        res = state.mumu_cap_cpu(0, 50)
        assert res == {"ok": True, "index": "0", "percent": 50, "demo": True}
        assert any("mumu: cpu cap 50% for instance 0" in ev["text"] for ev in state.log.since(0)[1])
        assert state.mumu_cap_cpu(1, 0)["percent"] == 1
        assert state.mumu_cap_cpu(1, 999)["percent"] == 100
        with pytest.raises(StateError) as err:
            state.mumu_cap_cpu(0, "nope")
        assert "cpu cap must be a number" in str(err.value)
        with pytest.raises(StateError):
            state.mumu_cap_cpu(-1, 50)
    finally:
        state.shutdown()


def test_state_mumu_cap_cpu_real(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        calls = []

        def fake_cap(index, percent, manager=None, timeout=8.0):
            calls.append((index, percent))
            return True, "ok"

        monkeypatch.setattr(mumu, "cap_cpu", fake_cap)
        res = state.mumu_cap_cpu(2, 50)
        assert res == {"ok": True, "index": "2", "percent": 50}
        assert calls == [("2", 50)]
        assert any("mumu: cpu cap 50% for instance 2" in ev["text"] for ev in state.log.since(0)[1])
        monkeypatch.setattr(mumu, "cap_cpu", lambda index, percent, manager=None, timeout=8.0: (False, "denied"))
        with pytest.raises(StateError) as err:
            state.mumu_cap_cpu(2, 50)
        assert "could not cap CPU for instance 2: denied" in str(err.value)
        assert any("mumu: could not cap CPU for instance 2 — denied" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_mumu_cap_route(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/mumu/cap", json={"index": 0, "percent": 50})
        assert res.status_code == 200
        assert res.json() == {"ok": True, "index": "0", "percent": 50, "demo": True}
        assert client.post("/api/mumu/cap", json={"index": 0, "percent": 0}).json()["percent"] == 1
        assert client.post("/api/mumu/cap", json={"index": -1, "percent": 50}).status_code == 400
        assert client.post("/api/mumu/cap", json={"index": "x", "percent": 50}).status_code == 422
    finally:
        state.shutdown()


# -- restart game ----------------------------------------------------------


def test_device_restart_game_runs_force_stop_then_launch():
    device = Device("adb.exe", 16384)
    calls = []
    device.shell = lambda *args, **kwargs: calls.append(args) or ""
    assert device.restart_game("com.devsisters.ck") == ""
    assert calls == [("am", "force-stop", "com.devsisters.ck"),
                     ("monkey", "-p", "com.devsisters.ck", "-c", "android.intent.category.LAUNCHER", "1")]

    def boom(*args, **kwargs):
        raise AdbError("adb refused")

    device.shell = boom
    with pytest.raises(AdbError) as err:
        device.restart_game("com.devsisters.ck")
    assert "restart game failed" in str(err.value)


def test_demo_device_restart_game():
    device = DemoDevice()
    device.scene = "battle"
    assert device.restart_game("com.devsisters.ck") == "demo restart"
    assert device.restarts == 1 and device.launched == 1
    assert device.scene == "home" and device.focused is True and device.package == "com.devsisters.ck"


def test_state_device_restart_game_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        res = state.device_restart_game()
        assert res == {"ok": True, "package": "com.devsisters.ck", "detail": "demo restart"}
        assert state.device.restarts == 1
        assert any("game restarted (com.devsisters.ck)" in ev["text"] for ev in state.log.since(0)[1])
        state.device = None
        with pytest.raises(StateError) as err:
            state.device_restart_game()
        assert "no device connected" in str(err.value)
    finally:
        state.shutdown()


def test_state_device_restart_game_real_paths(tmp_path):
    state = AppState(tmp_path)
    try:
        class Fake:
            connected = True

            def __init__(self, fail=None):
                self.fail = fail
                self.calls = []

            def restart_game(self, package):
                self.calls.append(package)
                if self.fail == "adb":
                    raise AdbError("adb refused")
                if self.fail == "boom":
                    raise RuntimeError("weird")
                return "restarted"

        fake = Fake()
        state.device = fake
        res = state.device_restart_game()
        assert res == {"ok": True, "package": "com.devsisters.ck", "detail": "restarted"}
        assert fake.calls == ["com.devsisters.ck"]
        assert any("game restarted (com.devsisters.ck)" in ev["text"] for ev in state.log.since(0)[1])
        state.device = Fake(fail="adb")
        with pytest.raises(AdbError):
            state.device_restart_game()
        state.device = Fake(fail="boom")
        with pytest.raises(StateError) as err:
            state.device_restart_game()
        assert "could not restart the game" in str(err.value)

        class Old:
            connected = True

            def __init__(self):
                self.calls = []

            def shell(self, *args, **kwargs):
                self.calls.append(args)
                return ""

            def launch_game(self, package):
                self.calls.append(("launch", package))
                return "ok"

        old = Old()
        state.device = old
        res = state.device_restart_game()
        assert res["detail"] == "ok"
        assert old.calls == [("am", "force-stop", "com.devsisters.ck"), ("launch", "com.devsisters.ck")]
    finally:
        state.shutdown()


def test_device_restart_route(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/device/restart")
        assert res.status_code == 200
        assert res.json() == {"ok": True, "package": "com.devsisters.ck", "detail": "demo restart"}
        state.device = None
        assert client.post("/api/device/restart").status_code == 400

        class Boom:
            connected = True

            def restart_game(self, package):
                raise AdbError("adb refused")

        state.device = Boom()
        assert client.post("/api/device/restart").status_code == 502
    finally:
        state.shutdown()


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1103():
    html = _html()
    for hook in ('id="btnRestartGame"', "restart game", "close Cookie Run: Kingdom and open it again"):
        assert hook in html, hook
    js = _js()
    for hook in (
        "function mumuCpuHint()",
        "mumu-fix-all",
        "mumu-cap",
        "api('/api/mumu/cpu', { method: 'POST', body })",
        "api('/api/mumu/cap', { method: 'POST', body: { index: Number(index), percent } })",
        "api('/api/device/restart', { method: 'POST' })",
        "turned on ${applied} tip(s) for ${name}",
        "cpu cap ${percent}% for ${name}",
        "cpu cap off for ${name}",
        "restart the game",
        "game restarted (${(res && res.package) || 'com.devsisters.ck'})",
        "turn on ${esc(c.label)} for ${name} with MuMuManager",
        "turn on every low CPU tip for ${name} with MuMuManager",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    for hook in (".mumu-cpu-actions {", ".mumu-tip .mumu-fix {", ".mumu-cpu-cap {", ".mumu-cap {",
                 ".mumu-cap:focus-visible {"):
        assert hook in css, hook


def test_ui_check_covers_round_1103():
    ui = _ui()
    for hook in (
        "device card has a restart game button",
        "restart game force-stops and opens the game again",
        "missing low CPU tips offer turn on buttons",
        "turn on names the tip and the instance",
        "turn on flips the tip and updates the row",
        "turn on is logged in the event log",
        "turn on all fills every tip and hides the button",
        "each low CPU row has a cpu cap select",
        "cpu cap calls MuMuManager downcpu and logs it",
        "cpu cap off is offered as no cap",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_103_0():
    assert __version__ == "1.105.0"
    assert 'version = "1.105.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.103.0" in changelog and "Turn on low CPU tips" in changelog
    assert "CPU cap" in changelog and "Restart game" in changelog
    assert BUNDLED[0]["version"] == "1.105.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.105.0", "1.104.0", "1.103.0", "1.102.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.97.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.103.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("mumu.163.com", "pymumu", "developer.android.com"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.105.0.exe" in readme
    assert "What 1.103.0 changes" in readme
    assert "docs/research/round-1.103.0.md" in readme
    assert "1.105.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.105.0" in agents
