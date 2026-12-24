"""crk-wraith 1.104.0: show or hide a MuMu window, game version, cookie alliance daily."""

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


# -- MuMu window show and hide ---------------------------------------------


def test_window_action_runs_show_and_hide(monkeypatch):
    calls = []

    def fake_run(args, timeout=8.0):
        calls.append((args, timeout))
        return 0, "ok"

    monkeypatch.setattr(mumu, "_run", fake_run)
    assert mumu.window_action(1, "hide", manager="C:/MuMu/MuMuManager.exe") == (True, "ok")
    assert calls[0][0] == ["C:/MuMu/MuMuManager.exe", "control", "-v", "1", "hide_window"]
    assert calls[0][1] == 8.0
    assert mumu.window_action(1, "show", manager="C:/MuMu/MuMuManager.exe") == (True, "ok")
    assert calls[1][0] == ["C:/MuMu/MuMuManager.exe", "control", "-v", "1", "show_window"]
    assert mumu.window_action(1, "nope", manager="C:/MuMu/MuMuManager.exe") == (False, "unknown action: nope")
    assert mumu.window_action(1, "hide", manager="") == (False, "MuMuManager not found")
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "no such instance"))
    assert mumu.window_action(1, "hide", manager="C:/MuMu/MuMuManager.exe") == (False, "no such instance")


def test_state_mumu_window_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.mumu_window(0, "hide") == {"ok": True, "index": "0", "action": "hide", "demo": True}
        assert state.mumu_window(0, "show") == {"ok": True, "index": "0", "action": "show", "demo": True}
        events = state.log.since(0)[1]
        assert any("mumu: hiding instance 0" in ev["text"] for ev in events)
        assert any("mumu: showing instance 0" in ev["text"] for ev in events)
        with pytest.raises(StateError) as err:
            state.mumu_window(0, "nope")
        assert "action must be show or hide" in str(err.value)
        with pytest.raises(StateError):
            state.mumu_window(-1, "hide")
    finally:
        state.shutdown()


def test_state_mumu_window_real(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        calls = []

        def fake_window(index, action, manager=None, timeout=8.0):
            calls.append((index, action))
            return True, "ok"

        monkeypatch.setattr(mumu, "window_action", fake_window)
        assert state.mumu_window(1, "hide") == {"ok": True, "index": "1", "action": "hide"}
        assert calls == [("1", "hide")]
        assert any("mumu: hiding instance 1" in ev["text"] for ev in state.log.since(0)[1])
        monkeypatch.setattr(mumu, "window_action", lambda index, action, manager=None, timeout=8.0: (False, "denied"))
        with pytest.raises(StateError) as err:
            state.mumu_window(1, "show")
        assert "could not show MuMu instance 1: denied" in str(err.value)
        assert any("mumu: could not show instance 1 — denied" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_mumu_window_route(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/mumu/window", json={"index": 0, "action": "hide"})
        assert res.status_code == 200
        assert res.json() == {"ok": True, "index": "0", "action": "hide", "demo": True}
        assert client.post("/api/mumu/window", json={"index": 0, "action": "show"}).status_code == 200
        assert client.post("/api/mumu/window", json={"index": 0, "action": "nope"}).status_code == 400
        assert client.post("/api/mumu/window", json={"index": -1, "action": "hide"}).status_code == 400
        assert client.post("/api/mumu/window", json={"index": "x", "action": "hide"}).status_code == 422
    finally:
        state.shutdown()


# -- game version ----------------------------------------------------------


def test_package_version_parses_dumpsys():
    device = Device("adb.exe", 16384)
    calls = []
    device.shell = lambda *args, **kwargs: calls.append(args) or (
        "Packages:\n  Package [com.devsisters.ck]\n    versionName=7.12.0\n")
    assert device.package_version() == "7.12.0"
    assert calls == [("dumpsys", "package", "com.devsisters.ck")]
    device.shell = lambda *args, **kwargs: "Unable to find package: com.devsisters.ck"
    assert device.package_version() == ""

    def boom(*args, **kwargs):
        raise AdbError("adb refused")

    device.shell = boom
    assert device.package_version() == ""


def test_demo_device_package_version():
    device = DemoDevice()
    assert device.game_version == "7.12.0"
    assert device.package_version() == "7.12.0"
    assert device.package_version("com.other") == ""


def test_state_connect_reads_game_version(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        class FakeDevice:
            def __init__(self, adb_path, port):
                self.adb_path = adb_path
                self.port = int(port)
                self.serial = f"127.0.0.1:{port}"
                self.size = (1280, 720)
                self.connected = False
                self.last_error = ""
                self.game_version = ""
                self.calls = []

            def connect(self):
                self.connected = True
                return self.size

            def package_version(self, package):
                self.calls.append(package)
                return "7.13.0"

        monkeypatch.setattr("crkwraith.state.detect_adb", lambda: "C:/adb.exe")
        monkeypatch.setattr("crkwraith.state.Device", FakeDevice)
        dev = state.connect(port=16384)
        assert dev["connected"] is True and dev["game_version"] == "7.13.0"
        assert state.device.calls == ["com.devsisters.ck"]
        assert state.snapshot()["device"]["game_version"] == "7.13.0"
    finally:
        state.shutdown()


def test_state_snapshot_includes_game_version(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.snapshot()["device"]["game_version"] == "7.12.0"
    finally:
        state.shutdown()


def test_state_device_restart_game_refreshes_version(tmp_path):
    state = AppState(tmp_path)
    try:
        class Fake:
            connected = True
            game_version = "7.12.0"

            def __init__(self):
                self.calls = []

            def restart_game(self, package):
                self.calls.append(("restart", package))
                return "ok"

            def package_version(self, package):
                self.calls.append(("version", package))
                return "7.13.0"

        fake = Fake()
        state.device = fake
        res = state.device_restart_game()
        assert res["ok"] is True
        assert fake.game_version == "7.13.0"
        assert fake.calls == [("restart", "com.devsisters.ck"), ("version", "com.devsisters.ck")]
    finally:
        state.shutdown()


# -- cpu cap memory --------------------------------------------------------


def test_cpu_cap_is_remembered_and_cleared(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.mumu_settings(0)["cap"] == 100
        state.mumu_cap_cpu(0, 50)
        assert state.mumu_settings(0)["cap"] == 50
        assert state.mumu_fix_cpu(0, ["system_volume_close"])["cap"] == 50
        state.mumu_restart(0)
        assert state.mumu_settings(0)["cap"] == 100
        state.mumu_cap_cpu(0, 25)
        assert state.mumu_settings(0)["cap"] == 25
        state.mumu_shutdown(0)
        assert state.mumu_settings(0)["cap"] == 100
    finally:
        state.shutdown()


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1104():
    html = _html()
    for hook in ('id="devGame"', "game version", 'id="dailyPill">0/18<'):
        assert hook in html, hook
    js = _js()
    for hook in (
        "dev.game_version",
        "mumu-window",
        "mumuHidden",
        "api('/api/mumu/window', { method: 'POST', body: { index: Number(index), action } })",
        "hiding ${name}",
        "showing ${name}",
        "row.cap || 100",
        "['alliance', 'cookie alliance tickets']",
        "mumuListData",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    assert ".mumu-item .mumu-window {" in css


def test_daily_checklist_has_eighteen_items_with_cookie_alliance():
    js = _js()
    start = js.index("const DAILY_ITEMS = [")
    end = js.index("];", start)
    block = js[start:end]
    items = [line.strip() for line in block.splitlines() if line.strip().startswith("['")]
    assert len(items) == 18, items
    order = [item.split("'")[1] for item in items]
    assert order == ["login", "energy", "quests", "pass", "shop", "gifts", "wafflephone", "workshop", "guild",
                     "arena", "battle", "alliance", "event", "fountain", "balloon", "bounties", "super", "wishes"]
    assert "['alliance', 'cookie alliance tickets']," in block


def test_ui_check_covers_round_1104():
    ui = _ui()
    for hook in (
        "device card shows the game version",
        "running MuMu rows offer hide and show",
        "hide hides the MuMu window and flips the button",
        "show shows the MuMu window again",
        "cpu cap is remembered after a new check",
        "eighteen dailies",
        "cookie alliance tickets",
        "0/18",
        "2 of 18 done · 16 left",
        "all eighteen ticked",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_104_0():
    assert __version__ == "1.109.0"
    assert 'version = "1.109.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.104.0" in changelog and "Show and hide MuMu window" in changelog
    assert "Game version" in changelog and "Cookie Alliance" in changelog
    assert BUNDLED[0]["version"] == "1.109.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.109.0", "1.108.0", "1.107.0", "1.106.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.102.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.104.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("mumu.163.com", "cookierun.wiki", "developer.android.com"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.109.0.exe" in readme
    assert "What 1.104.0 changes" in readme
    assert "docs/research/round-1.104.0.md" in readme
    assert "1.109.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.109.0" in agents
