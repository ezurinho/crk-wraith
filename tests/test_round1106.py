"""crk-wraith 1.106.0: game update notice, MuMu rename, game state, keep PC awake, keep-alive warning."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__, mumu
from crkwraith.changelog import BUNDLED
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


# -- MuMu rename -----------------------------------------------------------


def test_clean_name_and_rename_instance(monkeypatch):
    assert mumu.clean_name("  farm   alt ") == "farm alt"
    assert mumu.clean_name("main") == "main"
    assert mumu.clean_name("a" * 32) == "a" * 32
    for bad in ("", "   ", "a" * 33, "bad\nname", "tab\tname"):
        with pytest.raises(ValueError):
            mumu.clean_name(bad)

    calls = []

    def fake_run(args, timeout=8.0):
        calls.append((args, timeout))
        return 0, "ok"

    monkeypatch.setattr(mumu, "_run", fake_run)
    assert mumu.rename_instance(1, " farm   main ", manager="C:/MuMu/MuMuManager.exe") == (True, "ok")
    assert calls[0][0] == ["C:/MuMu/MuMuManager.exe", "rename", "-v", "1", "-n", "farm main"]
    assert calls[0][1] == 8.0
    assert mumu.rename_instance(1, "", manager="C:/MuMu/MuMuManager.exe") == (False, "name is empty")
    assert mumu.rename_instance(1, "x" * 40, manager="C:/MuMu/MuMuManager.exe")[0] is False
    assert mumu.rename_instance(1, "main", manager="") == (False, "MuMuManager not found")
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "no such instance"))
    assert mumu.rename_instance(1, "main", manager="C:/MuMu/MuMuManager.exe") == (False, "no such instance")


def test_state_mumu_rename_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.mumu_rename(2, "  guild   main ") == {"ok": True, "index": "2", "name": "guild main", "demo": True}
        rows = state.mumu_instances()["instances"]
        assert [row["name"] for row in rows] == ["MuMu 12", "farm alt", "guild main"]
        assert any("mumu: renamed instance 2 to guild main" in ev["text"] for ev in state.log.since(0)[1])
        assert state.mumu_settings(2)["settings"]["player_name"] == "guild main"
        with pytest.raises(StateError) as err:
            state.mumu_rename(0, "   ")
        assert "name is empty" in str(err.value)
        with pytest.raises(StateError):
            state.mumu_rename(0, "x" * 40)
        with pytest.raises(StateError):
            state.mumu_rename(-1, "main")
    finally:
        state.shutdown()


def test_state_mumu_rename_real(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        calls = []

        def fake_rename(index, name, manager=None, timeout=8.0):
            calls.append((index, name))
            return True, "ok"

        monkeypatch.setattr(mumu, "rename_instance", fake_rename)
        assert state.mumu_rename(1, "farm main") == {"ok": True, "index": "1", "name": "farm main"}
        assert calls == [("1", "farm main")]
        assert any("mumu: renamed instance 1 to farm main" in ev["text"] for ev in state.log.since(0)[1])
        monkeypatch.setattr(mumu, "rename_instance", lambda index, name, manager=None, timeout=8.0: (False, "denied"))
        with pytest.raises(StateError) as err:
            state.mumu_rename(1, "farm main")
        assert "could not rename MuMu instance 1: denied" in str(err.value)
        assert any("mumu: could not rename instance 1 \u2014 denied" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


# -- MuMu game state -------------------------------------------------------


def test_parse_app_state_and_app_state(monkeypatch):
    assert mumu.parse_app_state('{"state": "running"}') == "running"
    assert mumu.parse_app_state('log line\n{"state": "not_installed"}\n') == "not_installed"
    assert mumu.parse_app_state('{"state": "stopped"}') == "stopped"
    assert mumu.parse_app_state('"state": "running"') == "running"
    assert mumu.parse_app_state('{"state": "weird"}') == ""
    assert mumu.parse_app_state("") == ""
    assert mumu.parse_app_state("no json here") == ""

    calls = []

    def fake_run(args, timeout=8.0):
        calls.append((args, timeout))
        return 0, '{"state": "stopped"}'

    monkeypatch.setattr(mumu, "_run", fake_run)
    assert mumu.app_state(2, "com.devsisters.ck", manager="C:/MuMu/MuMuManager.exe") == {"state": "stopped", "error": ""}
    assert calls[0][0] == ["C:/MuMu/MuMuManager.exe", "control", "-v", "2", "app", "info", "-pkg", "com.devsisters.ck"]
    assert calls[0][1] == 8.0
    assert mumu.app_state(2, "", manager="C:/MuMu/MuMuManager.exe") == {"state": "", "error": "package is empty"}
    assert mumu.app_state(2, "com.devsisters.ck", manager="") == {"state": "", "error": "MuMuManager not found"}
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "instance not running"))
    assert mumu.app_state(2, "com.devsisters.ck", manager="C:/MuMu/MuMuManager.exe") == {
        "state": "", "error": "instance not running"}


def test_state_mumu_app_state_demo_and_real(monkeypatch, tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.mumu_app_state(0) == {"ok": True, "index": "0", "package": "com.devsisters.ck",
                                           "state": "running", "error": "", "demo": True}
        assert state.mumu_app_state(1)["state"] == "stopped"
        assert state.mumu_app_state(2)["state"] == "not_installed"
        with pytest.raises(StateError):
            state.mumu_app_state(-1)
    finally:
        state.shutdown()
    real = AppState(tmp_path / "real")
    try:
        calls = []

        def fake_state(index, package, manager=None, timeout=8.0):
            calls.append((index, package))
            return {"state": "running", "error": ""}

        monkeypatch.setattr(mumu, "app_state", fake_state)
        assert real.mumu_app_state(1) == {"ok": True, "index": "1", "package": "com.devsisters.ck",
                                          "state": "running", "error": ""}
        assert calls == [("1", "com.devsisters.ck")]
        monkeypatch.setattr(mumu, "app_state",
                            lambda index, package, manager=None, timeout=8.0: {"state": "", "error": "instance not running"})
        out = real.mumu_app_state(1)
        assert out["ok"] is False and out["state"] == "" and out["error"] == "instance not running"
        assert any("mumu: app state for instance 1 \u2014 instance not running" in ev["text"]
                   for ev in real.log.since(0)[1])
    finally:
        real.shutdown()


# -- keep PC awake and background keep-alive -------------------------------


def test_keptlive_and_prevent_sleep_helpers():
    assert mumu.keptlive_on({"app_keptlive": "true"}) is True
    assert mumu.keptlive_on({"app_keptlive": "TRUE"}) is True
    assert mumu.keptlive_on({"app_keptlive": "false"}) is False
    assert mumu.keptlive_on({}) is False and mumu.keptlive_on(None) is False
    assert mumu.prevent_sleep_on({"prevent_sleep": "true"}) is True
    assert mumu.prevent_sleep_on({"prevent_sleep": "false"}) is False
    assert mumu.prevent_sleep_on(None) is False
    report = mumu.low_cpu_report({"app_keptlive": "true", "prevent_sleep": "true", "system_disk_readonly": "true"})
    assert report["total"] == 3 and report["score"] == 1
    assert report["keptlive"] is True and report["prevent_sleep"] is True
    plain = mumu.low_cpu_report({})
    assert plain["keptlive"] is False and plain["prevent_sleep"] is False and plain["total"] == 3


def test_demo_settings_keptlive_and_sleep():
    main = mumu.demo_settings("0")
    alt = mumu.demo_settings("1")
    assert main["app_keptlive"] == "true" and main["prevent_sleep"] == "false"
    assert alt["app_keptlive"] == "false" and alt["prevent_sleep"] == "true"
    assert mumu.low_cpu_report(main)["score"] == 1 and mumu.low_cpu_report(main)["keptlive"] is True
    assert mumu.low_cpu_report(alt)["score"] == 3 and mumu.low_cpu_report(alt)["prevent_sleep"] is True
    assert mumu.demo_settings("2")["app_keptlive"] == "false"


def test_demo_instances_names():
    rows = mumu.demo_instances(names={"2": "guild main"})
    assert [row["name"] for row in rows] == ["MuMu 12", "farm alt", "guild main"]
    rows = mumu.demo_instances(started={"2"}, names={"0": "main account"})
    assert rows[0]["name"] == "main account" and rows[2]["state"] == "running"


def test_state_mumu_setting_demo_and_real(monkeypatch, tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        res = state.mumu_setting(0, "app_keptlive", "false")
        assert res == {"ok": True, "index": "0", "key": "app_keptlive", "value": "false", "demo": True}
        assert state.mumu_settings(0)["keptlive"] is False
        assert any("mumu: set app_keptlive to false for instance 0" in ev["text"] for ev in state.log.since(0)[1])
        res = state.mumu_setting(1, "prevent_sleep", "TRUE")
        assert res["value"] == "true" and res["key"] == "prevent_sleep"
        assert state.mumu_settings(1)["prevent_sleep"] is True
        with pytest.raises(StateError) as err:
            state.mumu_setting(0, "resolution_mode", "true")
        assert "setting must be app_keptlive or prevent_sleep" in str(err.value)
        with pytest.raises(StateError) as err:
            state.mumu_setting(0, "prevent_sleep", "maybe")
        assert "value must be true or false" in str(err.value)
        with pytest.raises(StateError):
            state.mumu_setting(-1, "prevent_sleep", "true")
    finally:
        state.shutdown()
    real = AppState(tmp_path / "real")
    try:
        calls = []

        def fake_set(index, key, value, manager=None, timeout=8.0):
            calls.append((index, key, value))
            return True, "ok"

        monkeypatch.setattr(mumu, "set_setting", fake_set)
        assert real.mumu_setting(2, "prevent_sleep", "true") == {
            "ok": True, "index": "2", "key": "prevent_sleep", "value": "true"}
        assert calls == [("2", "prevent_sleep", "true")]
        assert any("mumu: set prevent_sleep to true for instance 2" in ev["text"] for ev in real.log.since(0)[1])
        monkeypatch.setattr(mumu, "set_setting", lambda index, key, value, manager=None, timeout=8.0: (False, "denied"))
        with pytest.raises(StateError) as err:
            real.mumu_setting(2, "app_keptlive", "false")
        assert "could not set app_keptlive for MuMu instance 2: denied" in str(err.value)
        assert any("mumu: could not set app_keptlive for instance 2 \u2014 denied" in ev["text"]
                   for ev in real.log.since(0)[1])
    finally:
        real.shutdown()


# -- routes ----------------------------------------------------------------


def test_mumu_rename_setting_app_routes(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/mumu/rename", json={"index": 2, "name": "guild main"})
        assert res.status_code == 200
        assert res.json() == {"ok": True, "index": "2", "name": "guild main", "demo": True}
        assert client.post("/api/mumu/rename", json={"index": 2, "name": "  "}).status_code == 400
        assert client.post("/api/mumu/rename", json={"index": -1, "name": "x"}).status_code == 400
        assert client.post("/api/mumu/rename", json={"index": "x", "name": "x"}).status_code == 422
        res = client.post("/api/mumu/setting", json={"index": 0, "key": "app_keptlive", "value": "false"})
        assert res.status_code == 200 and res.json()["key"] == "app_keptlive" and res.json()["value"] == "false"
        assert client.post("/api/mumu/setting", json={"index": 0, "key": "nope", "value": "true"}).status_code == 400
        assert client.post("/api/mumu/setting", json={"index": 0, "key": "prevent_sleep", "value": "maybe"}).status_code == 400
        res = client.get("/api/mumu/app?index=0")
        assert res.status_code == 200 and res.json()["state"] == "running"
        assert client.get("/api/mumu/app?index=2").json()["state"] == "not_installed"
        assert client.get("/api/mumu/app?index=-1").status_code == 400
        assert client.get("/api/mumu/app?index=x").status_code == 422
    finally:
        state.shutdown()


# -- game update notice ----------------------------------------------------


def test_game_update_notice(tmp_path):
    state = AppState(tmp_path)
    try:
        class Fake:
            connected = False
            serial = "127.0.0.1:16384"
            adb_path = "adb.exe"
            port = 16384
            size = (1280, 720)
            last_error = ""
            screen_awake = True
            stay_awake = False
            game_version = ""
            game_updated = False

            def __init__(self, version):
                self.version = version
                self.calls = []

            def package_version(self, package="com.devsisters.ck"):
                self.calls.append(package)
                return self.version

        fake = Fake("7.12.0")
        assert state._read_game_version(fake, "com.devsisters.ck") == "7.12.0"
        assert fake.game_version == "7.12.0" and fake.game_updated is False
        assert (tmp_path / "reports" / "game_version.txt").read_text(encoding="utf-8").strip() == "7.12.0"
        assert not any("game updated" in ev["text"] for ev in state.log.since(0)[1])

        fake.version = "7.13.0"
        assert state._read_game_version(fake, "com.devsisters.ck") == "7.13.0"
        assert fake.game_updated is True
        assert (tmp_path / "reports" / "game_version.txt").read_text(encoding="utf-8").strip() == "7.13.0"
        assert any("game updated: 7.12.0 \u2192 7.13.0 \u2014 check your templates" in ev["text"]
                   for ev in state.log.since(0)[1])
        state.device = fake
        assert state.snapshot()["device"]["game_updated"] is True

        before = len(state.log.since(0)[1])
        state._read_game_version(fake, "com.devsisters.ck")
        assert len(state.log.since(0)[1]) == before

        fake.version = ""
        state._read_game_version(fake, "com.devsisters.ck")
        assert (tmp_path / "reports" / "game_version.txt").read_text(encoding="utf-8").strip() == "7.13.0"
    finally:
        state.shutdown()


def test_game_update_notice_demo_connect(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        reports = tmp_path / "reports"
        reports.mkdir(parents=True, exist_ok=True)
        (reports / "game_version.txt").write_text("7.11.0\n", encoding="utf-8")
        dev = state.connect()
        assert dev["game_version"] == "7.12.0" and dev["game_updated"] is True
        assert any("game updated: 7.11.0 \u2192 7.12.0 \u2014 check your templates" in ev["text"]
                   for ev in state.log.since(0)[1])
        before = len(state.log.since(0)[1])
        dev = state.connect()
        assert dev["game_updated"] is True
        assert len(state.log.since(0)[1]) == before
    finally:
        state.shutdown()


def test_demo_connect_without_previous_version(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        dev = state.connect()
        assert dev["game_version"] == "7.12.0" and dev["game_updated"] is False
        assert (tmp_path / "reports" / "game_version.txt").read_text(encoding="utf-8").strip() == "7.12.0"
        assert not any("game updated" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1106():
    html = _html()
    for hook in ('id="devGameHint"', 'id="btnMumuGame"', "check game", "background keep-alive"):
        assert hook in html, hook
    js = _js()
    for hook in (
        "dev.game_updated",
        "notifyGameUpdate",
        "game updated to",
        "mumu-rename",
        "mumu-game",
        "mumu-keptlive-off",
        "mumu-prevent-sleep",
        "keep PC awake",
        "api('/api/mumu/rename', { method: 'POST', body: { index: Number(index), name: clean } })",
        "api('/api/mumu/setting', { method: 'POST', body: { index: Number(index), key: 'app_keptlive', value: 'false' } })",
        "api('/api/mumu/setting', { method: 'POST', body: { index: Number(index), key: 'prevent_sleep', value: on ? 'true' : 'false' } })",
        "api(`/api/mumu/app?index=${encodeURIComponent(r.index)}`)",
        "check the game on MuMu",
        "window.prompt(`New name for ${name}`, name)",
        "renamed to ${res.name}",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    for hook in (".game-hint {", ".mumu-item .mumu-rename {", ".mumu-item .mumu-game {",
                 ".mumu-cpu-warn {", ".mumu-sleep {"):
        assert hook in css, hook
    script = (ROOT / "tools" / "render_dashboard.py").read_text(encoding="utf-8")
    assert "btnMumuGame" in script and "devGameHint" in script


def test_ui_check_covers_round_1106():
    ui = _ui()
    for hook in (
        "connect shows a game update hint when the game version changed",
        "game update is logged with both versions",
        "every MuMu row offers rename",
        "rename calls MuMuManager and shows the new name",
        "device card has a check game button",
        "check game shows running, stopped and not installed per instance",
        "low CPU row warns when background keep-alive is on",
        "turn off background keep-alive writes the MuMu setting and logs it",
        "low CPU rows show the keep PC awake toggle",
        "keep PC awake writes prevent_sleep and logs it",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_106_0():
    assert __version__ == "1.109.0"
    assert 'version = "1.109.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.106.0" in changelog and "Game update notice" in changelog
    assert "MuMu instance rename" in changelog and "Keep PC awake" in changelog
    assert "Background keep-alive warning" in changelog and "Game state on each MuMu row" in changelog
    assert BUNDLED[0]["version"] == "1.109.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.109.0", "1.108.0", "1.107.0", "1.106.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.102.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.106.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("mumu.163.com/help/20230802/35047_1102450.html",
                   "mumu.163.com/help/20240726/35047_1170006.html"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.109.0.exe" in readme
    assert "What 1.106.0 changes" in readme
    assert "docs/research/round-1.106.0.md" in readme
    assert "1.109.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.109.0" in agents
