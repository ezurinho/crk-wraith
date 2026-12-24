"""crk-wraith 1.108.0: find newer MuMu installs, settings only save while stopped, backup macros and profiles, start all."""

from __future__ import annotations

import io
import json
import sys
import types
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__, adb, doctor, mumu
from crkwraith.changelog import BUNDLED
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError

ROOT = Path(__file__).resolve().parent.parent
LOCKED = "MuMu only saves settings while the instance is stopped \u2014 close it first"


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


# -- find newer MuMu installs ----------------------------------------------


def test_uninstall_dir_strips_quotes_and_exe():
    assert mumu.uninstall_dir(r'"C:\Program Files\Netease\MuMu Player 12\uninstall.exe" /S') \
        == r"C:\Program Files\Netease\MuMu Player 12"
    assert mumu.uninstall_dir(r"C:\Program Files\Netease\MuMu Player 12\uninstall.exe") \
        == r"C:\Program Files\Netease\MuMu Player 12"
    assert mumu.uninstall_dir(r'"D:\Program Files\Netease\MuMuPlayer-12.0\uninstall.exe"') \
        == r"D:\Program Files\Netease\MuMuPlayer-12.0"
    assert mumu.uninstall_dir(r"C:\Program Files\Netease\MuMu Player 12\uninstall.exe /S") \
        == r"C:\Program Files\Netease\MuMu Player 12"
    assert mumu.uninstall_dir(r"C:\Program Files\Netease\MuMu Player 12") \
        == r"C:\Program Files\Netease\MuMu Player 12"
    assert mumu.uninstall_dir(r"C:\Program Files\Netease\MuMu Player 12\other.exe") \
        == r"C:\Program Files\Netease\MuMu Player 12"
    assert mumu.uninstall_dir("") == "" and mumu.uninstall_dir(None) == ""


def test_manager_in_prefers_mumu_cli(tmp_path):
    folder = tmp_path / "MuMu Player 12"
    (folder / "nx_main").mkdir(parents=True)
    assert mumu.manager_in(folder) == ""
    (folder / "nx_main" / "MuMuManager.exe").write_text("x", encoding="utf-8")
    assert mumu.manager_in(folder) == str(folder / "nx_main" / "MuMuManager.exe")
    (folder / "nx_main" / "mumu-cli.exe").write_text("x", encoding="utf-8")
    assert mumu.manager_in(folder) == str(folder / "nx_main" / "mumu-cli.exe")
    shell = tmp_path / "MuMuPlayer-12.0"
    (shell / "shell").mkdir(parents=True)
    (shell / "shell" / "MuMuManager.exe").write_text("x", encoding="utf-8")
    assert mumu.manager_in(shell) == str(shell / "shell" / "MuMuManager.exe")
    assert mumu.manager_in(tmp_path / "missing") == ""


def test_find_manager_registry_and_install_dirs(monkeypatch, tmp_path):
    monkeypatch.delenv(mumu.MUMU_ENV, raising=False)
    install = tmp_path / "MuMu Player 12"
    (install / "nx_main").mkdir(parents=True)
    cli = install / "nx_main" / "mumu-cli.exe"
    cli.write_text("x", encoding="utf-8")
    monkeypatch.setattr(mumu, "registry_dirs", lambda: [str(install)])
    assert mumu.find_manager() == str(cli)

    monkeypatch.setattr(mumu, "registry_dirs", lambda: [str(tmp_path / "gone"), str(install)])
    assert mumu.find_manager() == str(cli)

    monkeypatch.setattr(mumu, "registry_dirs", lambda: [])
    monkeypatch.setattr(mumu, "DRIVES", ())
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "PF"))
    monkeypatch.setenv("ProgramFiles(x86)", str(tmp_path / "PF86"))
    assert mumu.find_manager() == ""
    default = tmp_path / "PF" / "Netease" / "MuMu Player 12" / "nx_main"
    default.mkdir(parents=True)
    (default / "mumu-cli.exe").write_text("x", encoding="utf-8")
    assert mumu.find_manager() == str(default / "mumu-cli.exe")

    override = tmp_path / "custom" / "MuMuManager.exe"
    override.parent.mkdir(parents=True)
    override.write_text("x", encoding="utf-8")
    monkeypatch.setenv(mumu.MUMU_ENV, str(override))
    assert mumu.find_manager() == str(override)
    monkeypatch.setenv(mumu.MUMU_ENV, str(tmp_path / "missing.exe"))
    assert mumu.find_manager() == ""


def test_registry_dirs_reads_uninstall_string(monkeypatch):
    class FakeKey:
        def __init__(self, path):
            self.path = path

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    class FakeWinreg(types.ModuleType):
        HKEY_LOCAL_MACHINE = "HKLM"

        def __init__(self, values):
            super().__init__("winreg")
            self.values = values

        def OpenKey(self, root, path):
            if path not in self.values:
                raise OSError("no key")
            return FakeKey(path)

        def QueryValueEx(self, key, name):
            return self.values[key.path], 1

    values = {
        mumu.REG_UNINSTALL_KEYS[0]: r'"D:\Program Files\Netease\MuMu Player 12\uninstall.exe" /S',
        mumu.REG_UNINSTALL_KEYS[1]: r'"D:\Program Files\Netease\MuMu Player 12\uninstall.exe"',
    }
    monkeypatch.setitem(sys.modules, "winreg", FakeWinreg(values))
    assert mumu.registry_dirs() == [r"D:\Program Files\Netease\MuMu Player 12"]
    monkeypatch.setitem(sys.modules, "winreg", FakeWinreg({}))
    assert mumu.registry_dirs() == []


def test_adb_candidates_and_beside_manager(monkeypatch, tmp_path):
    assert any(c.endswith(r"MuMu Player 12\nx_main\adb.exe") for c in adb.ADB_CANDIDATES)
    assert any(c.endswith(r"MuMuPlayer-12.0\nx_main\adb.exe") for c in adb.ADB_CANDIDATES)
    assert any(c.startswith("D:") and c.endswith("nx_main\\adb.exe") for c in adb.ADB_CANDIDATES)
    monkeypatch.delenv("CRK_WRAITH_ADB", raising=False)
    monkeypatch.setattr(adb, "ADB_CANDIDATES", ())
    monkeypatch.setattr(adb.shutil, "which", lambda name: None)
    monkeypatch.setattr(mumu, "find_manager", lambda: "")
    assert adb.detect_adb() is None
    nx = tmp_path / "nx_main"
    nx.mkdir()
    (nx / "mumu-cli.exe").write_text("x", encoding="utf-8")
    (nx / "adb.exe").write_text("x", encoding="utf-8")
    monkeypatch.setattr(mumu, "find_manager", lambda: str(nx / "mumu-cli.exe"))
    assert adb.detect_adb() == str(nx / "adb.exe")


def test_doctor_mumu_row_names_the_cli(monkeypatch):
    monkeypatch.setattr(mumu, "find_manager", lambda: "C:/MuMu/nx_main/mumu-cli.exe")
    rows = doctor.check_mumu()
    assert rows == [doctor.Check("mumu", "ok", "MuMu CLI at C:/MuMu/nx_main/mumu-cli.exe")]
    monkeypatch.setattr(mumu, "find_manager", lambda: "")
    rows = doctor.check_mumu()
    assert rows[0].status == "warn" and "MuMuManager not found" in rows[0].detail


# -- settings only save while the instance is stopped ----------------------


def test_setting_error_maps_key_not_writable():
    assert mumu.SETTING_LOCKED == LOCKED
    assert mumu.setting_error("key not writable") == LOCKED
    assert mumu.setting_error('{"errcode": -101, "errmsg": "x"}') == LOCKED
    assert mumu.setting_error('{"errcode":-101}') == LOCKED
    assert mumu.setting_error("denied") == "denied"
    assert mumu.setting_error("") == ""
    assert mumu.setting_error(LOCKED) == LOCKED


def test_set_setting_maps_locked_and_launch_all(monkeypatch):
    calls = []

    def fake_run(args, timeout=8.0):
        calls.append((args, timeout))
        return 0, "ok"

    monkeypatch.setattr(mumu, "_run", fake_run)
    manager = "C:/MuMu/nx_main/mumu-cli.exe"
    assert mumu.launch_all(manager=manager) == (True, "ok")
    assert calls[0][0] == [manager, "control", "-v", "all", "launch"]
    assert calls[0][1] == 30.0
    assert mumu.launch_all(manager="") == (False, "MuMuManager not found")
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "key not writable"))
    assert mumu.set_setting(1, "system_volume_close", "true", manager=manager) == (False, LOCKED)
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (0, '{"errcode": -101}'))
    assert mumu.set_setting(1, "system_volume_close", "true", manager=manager) == (False, LOCKED)
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "no instances"))
    assert mumu.launch_all(manager=manager) == (False, "no instances")


def test_state_mumu_start_all_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.mumu_shutdown(2)
        assert [r["state"] for r in state.mumu_instances()["instances"]] == ["running", "running", "stopped"]
        assert state.mumu_start_all() == {"ok": True, "demo": True}
        assert any("mumu: starting all instances" in ev["text"] for ev in state.log.since(0)[1])
        rows = state.mumu_instances()["instances"]
        assert [r["state"] for r in rows] == ["running", "running", "running"]
        assert rows[2]["port"] == 16448
    finally:
        state.shutdown()


def test_state_mumu_start_all_real(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        calls = []

        def fake_all(manager=None, timeout=30.0):
            calls.append(timeout)
            return True, "ok"

        monkeypatch.setattr(mumu, "launch_all", fake_all)
        assert state.mumu_start_all() == {"ok": True}
        assert calls == [30.0]
        assert any("mumu: starting all instances" in ev["text"] for ev in state.log.since(0)[1])
        monkeypatch.setattr(mumu, "launch_all", lambda manager=None, timeout=30.0: (False, "denied"))
        with pytest.raises(StateError) as err:
            state.mumu_start_all()
        assert "could not start all MuMu instances: denied" in str(err.value)
        assert any("mumu: could not start all instances \u2014 denied" in ev["text"]
                   for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_state_setting_locked_message(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        monkeypatch.setattr(mumu, "set_setting",
                            lambda index, key, value, manager=None, timeout=8.0: (False, "key not writable"))
        with pytest.raises(StateError) as err:
            state.mumu_fix_cpu(1, ["system_volume_close"])
        assert f"could not turn on system_volume_close for instance 1: {LOCKED}" in str(err.value)
        assert any(f"mumu: could not turn on system_volume_close for instance 1 \u2014 {LOCKED}" in ev["text"]
                   for ev in state.log.since(0)[1])
        with pytest.raises(StateError) as err:
            state.mumu_setting(1, "prevent_sleep", "true")
        assert f"could not set prevent_sleep for MuMu instance 1: {LOCKED}" in str(err.value)
        assert any(f"mumu: could not set prevent_sleep for instance 1 \u2014 {LOCKED}" in ev["text"]
                   for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


# -- backup and restore with macros, profiles and app settings -------------


def test_backup_zip_carries_macros_profiles_and_app_settings(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.save_macro("claim mail", [{"kind": "tap", "x": 10, "y": 20}])
        state.save_profile("farm")
        state.set_app_settings({"close_to_tray": False, "notify_sound": True})
        client = TestClient(create_app(state))
        res = client.get("/api/backup")
        assert res.status_code == 200
        archive = zipfile.ZipFile(io.BytesIO(res.content))
        names = set(archive.namelist())
        assert "macros/claim-mail.json" in names, names
        assert "profiles/farm.json" in names, names
        assert "config/app.json" in names, names
        macro = json.loads(archive.read("macros/claim-mail.json"))
        assert macro["name"] == "claim-mail" and macro["steps"] == [{"kind": "tap", "x": 10, "y": 20, "delay_ms": 0}]
        profile = json.loads(archive.read("profiles/farm.json"))
        assert profile["tick_ms"] == state.config.tick_ms and len(profile["actions"]) == len(state.config.actions)
        app = json.loads(archive.read("config/app.json"))
        assert app["close_to_tray"] is False and app["notify_sound"] is True
    finally:
        state.shutdown()


def test_restore_brings_back_macros_profiles_and_app_settings(tmp_path):
    source = AppState(tmp_path / "source", demo=True)
    try:
        source.save_macro("claim mail", [{"kind": "tap", "x": 10, "y": 20}])
        source.save_profile("farm")
        source.set_app_settings({"close_to_tray": False, "notify_sound": True})
        backup = TestClient(create_app(source)).get("/api/backup").content
    finally:
        source.shutdown()

    state = AppState(tmp_path / "target", demo=True)
    try:
        client = TestClient(create_app(state))
        res = client.post("/api/restore", content=backup, headers={"Content-Type": "application/zip"})
        assert res.status_code == 200
        body = res.json()
        assert body["macros"] == ["claim-mail"] and body["profiles"] == ["farm"] and body["app_settings"] is True
        assert [row["name"] for row in state.list_macros()] == ["claim-mail"]
        assert state.macros.load("claim-mail") == [{"kind": "tap", "x": 10, "y": 20, "delay_ms": 0}]
        assert state.list_profiles() == ["farm"]
        assert state.app_settings["close_to_tray"] is False and state.app_settings["notify_sound"] is True
        assert any("app settings restored" in ev["text"] for ev in state.log.since(0)[1])
        assert any("backup restored \u2014 0 templates, 1 macros, 1 profiles, 0 new runs" in ev["text"]
                   for ev in state.log.since(0)[1])
        again = client.post("/api/restore", content=backup, headers={"Content-Type": "application/zip"})
        assert again.status_code == 200 and again.json()["macros"] == ["claim-mail"]
    finally:
        state.shutdown()


def test_restore_skips_bad_macros_and_profiles(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        bank = io.BytesIO()
        with zipfile.ZipFile(bank, "w") as zf:
            zf.writestr("macros/good.json", json.dumps({"name": "good", "steps": [{"kind": "tap", "x": 1, "y": 2}]}))
            zf.writestr("macros/bad.json", json.dumps({"name": "bad", "steps": "nope"}))
            zf.writestr("macros/broken.json", "{not json")
            zf.writestr("profiles/good.json", json.dumps(state.config_json()))
            zf.writestr("profiles/bad.json", json.dumps({"tick_ms": "fast"}))
            zf.writestr("profiles/broken.json", "{not json")
            zf.writestr("config/app.json", "{not json")
        client = TestClient(create_app(state))
        res = client.post("/api/restore", content=bank.getvalue())
        assert res.status_code == 200
        body = res.json()
        assert body["macros"] == ["good"] and body["profiles"] == ["good"] and body["app_settings"] is False
        assert [row["name"] for row in state.list_macros()] == ["good"]
        assert state.list_profiles() == ["good"]
        assert state.app_settings["close_to_tray"] is True
    finally:
        state.shutdown()


# -- routes ----------------------------------------------------------------


def test_mumu_start_all_route(monkeypatch, tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        client = TestClient(create_app(state))
        res = client.post("/api/mumu/start-all")
        assert res.status_code == 200 and res.json() == {"ok": True, "demo": True}
        assert any("mumu: starting all instances" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()
    real = AppState(tmp_path / "real")
    try:
        monkeypatch.setattr(mumu, "launch_all", lambda manager=None, timeout=30.0: (False, "denied"))
        client = TestClient(create_app(real))
        res = client.post("/api/mumu/start-all")
        assert res.status_code == 400 and "could not start all MuMu instances: denied" in res.json()["detail"]
    finally:
        real.shutdown()


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1108():
    html = _html()
    for hook in ('id="btnMumuStartAll"', "start every MuMu instance with MuMuManager", "start all",
                 'id="mumuCpuStopped"', "settings only save while the instance is stopped",
                 "download config, templates, macros, profiles, app settings, run history and schedule counter as a zip"):
        assert hook in html, hook
    js = _js()
    for hook in (
        "function mumuCpuRowHtml(row, stopped)",
        "function renderMumuCpuStopped(rows)",
        "function updateMumuCpuRow(index, patch)",
        "const MUMU_CPU_NOTE = 'MuMu only saves settings while the instance is stopped \u2014 close it, turn on the tips, then start it again.';",
        "const MUMU_STOPPED_NOTE = 'stopped instances \u2014 settings can be changed now';",
        "api('/api/mumu/start-all', { method: 'POST', body: {} })",
        "const line = 'starting all MuMu instances';",
        "no running MuMu instance to check \u2014 stopped instances are listed below",
        "onMumuCpuClick",
        "onMumuCpuChange",
        "for (const box of [$('#mumuCpu'), $('#mumuCpuStopped')])",
        "payload.macros",
        "payload.profiles",
        "payload.app_settings",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    for hook in (".mumu-cpu-note {", "#mumuCpuStopped {"):
        assert hook in css, hook


def test_ui_check_covers_round_1108():
    ui = _ui()
    for hook in (
        "device card has a start all button",
        "start all calls MuMuManager and logs it",
        "low CPU panel says MuMu only saves settings while the instance is stopped",
        "stopped instances show their low CPU tips",
        "turn on works on a stopped instance",
        "backup zip carries macros, profiles and app settings",
        "restore brings back macros, profiles and app settings",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_108_0():
    assert __version__ == "1.109.0"
    assert 'version = "1.109.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.108.0" in changelog and "Find newer MuMu installs" in changelog
    assert "Settings only save while the instance is stopped" in changelog
    assert "Backup with macros, profiles and app settings" in changelog
    assert "Start all MuMu instances" in changelog
    assert BUNDLED[0]["version"] == "1.109.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.109.0", "1.108.0", "1.107.0", "1.106.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.102.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.108.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("skills.mumu.163.com/mumu-control", "mumu.163.com/help/20240726/35047_1170006.html",
                   "mumu.163.com/help/20240807/40912_1170006.html"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.109.0.exe" in readme
    assert "What 1.108.0 changes" in readme
    assert "docs/research/round-1.108.0.md" in readme
    assert "1.109.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.109.0" in agents
