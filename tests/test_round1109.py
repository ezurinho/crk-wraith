"""crk-wraith 1.109.0: run routine on all instances, auto backup, more window tools, tile size warning."""

from __future__ import annotations

import io
import json
import time
import types
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__, app_settings, mumu
from crkwraith.changelog import BUNDLED
from crkwraith.server import create_app
from crkwraith.state import AUTO_BACKUP_EVERY_S, BACKUP_KEEP, AppState, StateError

ROOT = Path(__file__).resolve().parent.parent
STRETCH = "window size is not fixed \u2014 tiling can change the game resolution and break templates"


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


def _wait_done(state: AppState, timeout: float = 8.0) -> dict:
    deadline = time.time() + timeout
    status = state.routine_all_status()
    while time.time() < deadline and status.get("running"):
        time.sleep(0.05)
        status = state.routine_all_status()
    return status


class FakeEngine:
    """Engine stand-in: running stays true for a short while, then the run is over."""

    def __init__(self, seconds: float = 0.05, reason: str = "stop template matched (done)") -> None:
        self.until = time.time() + seconds
        self.stats = types.SimpleNamespace(stop_reason=reason)
        self.stopping = False
        self.stopped = False
        self.stops = 0

    @property
    def running(self) -> bool:
        return not self.stopped and time.time() < self.until

    def stop(self) -> None:
        self.stopped = True
        self.stops += 1


def _rows() -> list[dict]:
    return [
        {"index": "0", "name": "MuMu 12", "port": 16384, "running": True, "android": True, "main": True,
         "state": "running", "player_state": "start_finished"},
        {"index": "1", "name": "farm alt", "port": 16416, "running": True, "android": True, "main": False,
         "state": "running", "player_state": "start_finished"},
        {"index": "2", "name": "guild alt", "port": 0, "running": False, "android": False, "main": False,
         "state": "stopped", "player_state": ""},
    ]


# -- MuMu window tools and window size -------------------------------------


def test_tool_funcs_include_home_back_and_rotate(monkeypatch):
    assert mumu.TOOL_FUNCS == ("top_most", "fullscreen", "volume_mute", "go_home", "go_back", "rotate")
    calls = []

    def fake_run(args, timeout=8.0):
        calls.append(args)
        return 0, "ok"

    monkeypatch.setattr(mumu, "_run", fake_run)
    manager = "C:/MuMu/nx_main/mumu-cli.exe"
    for name in ("go_home", "go_back", "rotate"):
        assert mumu.tool_func(0, name, manager=manager) == (True, "ok")
    assert calls[0] == [manager, "control", "-v", "0", "tool", "func", "-n", "go_home"]
    assert calls[1][-1] == "go_back" and calls[2][-1] == "rotate"
    assert mumu.tool_func(0, "nope", manager=manager) == (False, "unknown tool: nope")
    assert mumu.tool_func(0, "go_home", manager="") == (False, "MuMuManager not found")


def test_window_fixed_reads_the_setting():
    assert mumu.window_fixed({"window_size_fixed": "true"}) is True
    assert mumu.window_fixed({"window_size_fixed": "TRUE"}) is True
    assert mumu.window_fixed({"window_size_fixed": "false"}) is False
    assert mumu.window_fixed({"window_size_fixed": "False"}) is False
    assert mumu.window_fixed({}) is None
    assert mumu.window_fixed(None) is None
    assert mumu.TILE_STRETCH_WARN == STRETCH


def test_demo_settings_window_fixed():
    assert mumu.demo_settings("0")["window_size_fixed"] == "false"
    assert mumu.demo_settings("1")["window_size_fixed"] == "true"
    assert mumu.demo_settings("2")["window_size_fixed"] == "false"


def test_state_mumu_tool_new_names(monkeypatch, tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.mumu_tool(0, "go_home") == {"ok": True, "index": "0", "tool": "go_home", "demo": True}
        assert any("mumu: tool go_home on instance 0" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()
    real = AppState(tmp_path / "real")
    try:
        calls = []

        def fake_tool(index, name, manager=None, timeout=8.0):
            calls.append((index, name))
            return True, "ok"

        monkeypatch.setattr(mumu, "tool_func", fake_tool)
        assert real.mumu_tool(1, "go_back") == {"ok": True, "index": "1", "tool": "go_back"}
        assert real.mumu_tool(1, "rotate") == {"ok": True, "index": "1", "tool": "rotate"}
        assert calls == [("1", "go_back"), ("1", "rotate")]
        with pytest.raises(StateError) as err:
            real.mumu_tool(1, "nope")
        assert "tool must be top_most, fullscreen, volume_mute, go_home, go_back or rotate" in str(err.value)
    finally:
        real.shutdown()


# -- tile window size warning ----------------------------------------------


def test_state_mumu_tile_warns_when_window_is_not_fixed(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        monkeypatch.setattr(mumu, "list_instances", lambda manager=None, timeout=8.0: {
            "manager": "C:/MuMu/MuMuManager.exe", "instances": _rows(), "error": ""})
        monkeypatch.setattr("crkwraith.state.screen_size", lambda: (1920, 1080))
        monkeypatch.setattr(mumu, "layout_window", lambda index, x, y, w, h, manager=None, timeout=8.0: (True, "ok"))
        seen = []

        def fake_settings(index, manager=None, timeout=8.0):
            seen.append((index, manager))
            fixed = "true" if index == "1" else "false"
            return {"manager": manager or "", "index": str(index), "settings": {"window_size_fixed": fixed}, "error": ""}

        monkeypatch.setattr(mumu, "read_settings", fake_settings)
        res = state.mumu_tile()
        assert res["tiled"] == 2 and res["failed"] == []
        assert res["warnings"] == [{"index": "0", "name": "MuMu 12", "text": STRETCH}]
        assert seen == [("0", "C:/MuMu/MuMuManager.exe"), ("1", "C:/MuMu/MuMuManager.exe")]
        assert any("mumu: window size is not fixed on MuMu 12 \u2014 tiling can change the game resolution" in ev["text"]
                   for ev in state.log.since(0)[1])
        monkeypatch.setattr(mumu, "read_settings", lambda index, manager=None, timeout=8.0: {
            "manager": "", "index": str(index), "settings": {}, "error": "MuMuManager not found"})
        assert state.mumu_tile()["warnings"] == []
    finally:
        state.shutdown()


def test_state_mumu_tile_demo_warns_main_instance(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        res = state.mumu_tile()
        assert res["demo"] is True and res["tiled"] == 2
        assert res["warnings"] == [{"index": "0", "name": "MuMu 12", "text": STRETCH}]
    finally:
        state.shutdown()


# -- routine on all running instances --------------------------------------


def test_routine_all_rows_demo_and_real(monkeypatch, tmp_path):
    state = AppState(tmp_path, routine=True)
    try:
        rows = state._routine_all_rows()
        assert [(r["index"], r["name"], r["port"]) for r in rows] == [
            ("0", "MuMu 12", 16384), ("1", "farm alt", 16416)]
        state.mumu_shutdown(1)
        assert [r["index"] for r in state._routine_all_rows()] == ["0"]
    finally:
        state.shutdown()
    real = AppState(tmp_path / "real", routine=True)
    try:
        real.demo = False
        monkeypatch.setattr(mumu, "list_instances", lambda manager=None, timeout=8.0: {
            "manager": "C:/MuMu/MuMuManager.exe", "instances": _rows(), "error": ""})
        assert [r["port"] for r in real._routine_all_rows()] == [16384, 16416]
        monkeypatch.setattr(mumu, "list_instances", lambda manager=None, timeout=8.0: {
            "manager": "", "instances": [], "error": "MuMuManager not found"})
        with pytest.raises(StateError) as err:
            real._routine_all_rows()
        assert "MuMuManager not found" in str(err.value)
    finally:
        real.shutdown()


def test_routine_all_start_checks_setup_and_instances(monkeypatch, tmp_path):
    plain = AppState(tmp_path / "plain", demo=True)
    try:
        with pytest.raises(StateError) as err:
            plain.routine_all_start()
        assert "routine is not set up \u2014 set a stop template so the run can end on its own" in str(err.value)
    finally:
        plain.shutdown()
    state = AppState(tmp_path / "routine", routine=True)
    try:
        state.mumu_shutdown(0)
        state.mumu_shutdown(1)
        with pytest.raises(StateError) as err:
            state.routine_all_start()
        assert "no running MuMu instance to run" in str(err.value)
        state.engine = FakeEngine(5.0)
        with pytest.raises(StateError) as err:
            state.routine_all_start()
        assert "engine is already running" in str(err.value)
    finally:
        state.shutdown()


def test_routine_all_demo_runs_every_running_instance(tmp_path):
    state = AppState(tmp_path, routine=True)
    try:
        started = state.routine_all_start()
        assert started["running"] is True and started["total"] == 2 and started["done"] == 0
        status = _wait_done(state)
        assert status["running"] is False and status["done"] == 2 and status["total"] == 2
        assert [row["name"] for row in status["results"]] == ["MuMu 12", "farm alt"]
        assert all(row["ok"] and row["reason"] == "demo" for row in status["results"])
        assert status["current"] == "" and status["current_name"] == "" and status["finished_at"] > 0
        texts = [ev["text"] for ev in state.log.since(0)[1]]
        assert any("routine all: starting 2 instance(s)" in text for text in texts)
        assert any("routine all: MuMu 12 (1/2)" in text for text in texts)
        assert any("routine all: farm alt (2/2)" in text for text in texts)
        assert any("routine all: finished \u2014 2 of 2 instance(s) done" in text for text in texts)
        assert state.snapshot()["routine_all"]["done"] == 2
    finally:
        state.shutdown()


def test_routine_all_real_connects_runs_and_waits(monkeypatch, tmp_path):
    state = AppState(tmp_path, routine=True)
    try:
        state.demo = False
        monkeypatch.setattr(mumu, "list_instances", lambda manager=None, timeout=8.0: {
            "manager": "C:/MuMu/MuMuManager.exe", "instances": _rows(), "error": ""})
        ports = []
        engines = []

        def fake_connect(adb_path=None, port=None):
            ports.append(port)
            state.device = types.SimpleNamespace(port=int(port), connected=True)
            return {"connected": True, "port": int(port)}

        def fake_run():
            engine = FakeEngine(0.05)
            engines.append(engine)
            state.engine = engine
            return {"running": True}

        monkeypatch.setattr(state, "connect", fake_connect)
        monkeypatch.setattr(state, "engine_run_routine", fake_run)
        state.routine_all_start()
        status = _wait_done(state)
        assert ports == [16384, 16416]
        assert status["running"] is False and status["done"] == 2
        assert [row["reason"] for row in status["results"]] == ["stop template matched (done)"] * 2
        assert all(row["ok"] for row in status["results"])
        assert len(engines) == 2
        texts = [ev["text"] for ev in state.log.since(0)[1]]
        assert any("routine all: finished \u2014 2 of 2 instance(s) done" in text for text in texts)
    finally:
        state.shutdown()


def test_routine_all_skips_connect_when_already_on_that_port(monkeypatch, tmp_path):
    state = AppState(tmp_path, routine=True)
    try:
        state.demo = False
        state.device = types.SimpleNamespace(port=16384, connected=True)
        monkeypatch.setattr(mumu, "list_instances", lambda manager=None, timeout=8.0: {
            "manager": "C:/MuMu/MuMuManager.exe", "instances": [_rows()[0]], "error": ""})
        ports = []

        def fake_connect(adb_path=None, port=None):
            ports.append(port)
            state.device = types.SimpleNamespace(port=int(port), connected=True)
            return {"connected": True, "port": int(port)}

        def fake_run():
            state.engine = FakeEngine(0.05)
            return {"running": True}

        monkeypatch.setattr(state, "connect", fake_connect)
        monkeypatch.setattr(state, "engine_run_routine", fake_run)
        state.routine_all_start()
        status = _wait_done(state)
        assert ports == [] and status["done"] == 1 and status["results"][0]["ok"] is True
    finally:
        state.shutdown()


def test_routine_all_records_a_failed_instance_and_keeps_going(monkeypatch, tmp_path):
    state = AppState(tmp_path, routine=True)
    try:
        state.demo = False
        monkeypatch.setattr(mumu, "list_instances", lambda manager=None, timeout=8.0: {
            "manager": "C:/MuMu/MuMuManager.exe", "instances": _rows(), "error": ""})
        monkeypatch.setattr(state, "connect", lambda adb_path=None, port=None: {"connected": True, "port": port})
        calls = []

        def fake_run():
            calls.append(1)
            if len(calls) == 1:
                raise StateError("boom")
            state.engine = FakeEngine(0.05)
            return {"running": True}

        monkeypatch.setattr(state, "engine_run_routine", fake_run)
        state.routine_all_start()
        status = _wait_done(state)
        assert status["done"] == 2 and status["running"] is False
        assert status["results"][0] == {"index": "0", "name": "MuMu 12", "port": 16384,
                                        "ok": False, "reason": "", "error": "boom"}
        assert status["results"][1]["ok"] is True and status["results"][1]["name"] == "farm alt"
        assert any("routine all: MuMu 12 failed \u2014 boom" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_routine_all_stop_stops_the_engine_and_the_batch(monkeypatch, tmp_path):
    state = AppState(tmp_path, routine=True)
    try:
        state.demo = False
        monkeypatch.setattr(mumu, "list_instances", lambda manager=None, timeout=8.0: {
            "manager": "C:/MuMu/MuMuManager.exe", "instances": _rows(), "error": ""})
        monkeypatch.setattr(state, "connect", lambda adb_path=None, port=None: {"connected": True, "port": port})
        engine = FakeEngine(5.0)

        def fake_run():
            state.engine = engine
            return {"running": True}

        monkeypatch.setattr(state, "engine_run_routine", fake_run)
        state.routine_all_start()
        deadline = time.time() + 5.0
        while time.time() < deadline and not state.routine_all_status()["current"]:
            time.sleep(0.02)
        assert state.routine_all_status()["current"] == "0"
        with pytest.raises(StateError) as err:
            state.routine_all_start()
        assert "routine on all instances is already running" in str(err.value)
        stopped = state.routine_all_stop()
        assert stopped["running"] is False and engine.stopped is True and engine.stops >= 1
        assert stopped["done"] == 1 and stopped["results"][0]["reason"] == "stopped"
        texts = [ev["text"] for ev in state.log.since(0)[1]]
        assert any("routine all: stop asked" in text for text in texts)
        assert any("routine all: stopped \u2014 1 of 2 instance(s) done" in text for text in texts)
    finally:
        state.shutdown()


def test_routine_all_routes(monkeypatch, tmp_path):
    state = AppState(tmp_path, routine=True)
    try:
        client = TestClient(create_app(state))
        res = client.post("/api/routine/all")
        assert res.status_code == 200 and res.json()["running"] is True and res.json()["total"] == 2
        deadline = time.time() + 8.0
        snap = client.get("/api/state").json()
        while time.time() < deadline and snap["routine_all"]["running"]:
            time.sleep(0.05)
            snap = client.get("/api/state").json()
        assert snap["routine_all"]["done"] == 2 and snap["routine_all"]["running"] is False
        stop = client.post("/api/routine/all/stop")
        assert stop.status_code == 200 and stop.json()["running"] is False
    finally:
        state.shutdown()
    plain = AppState(tmp_path / "plain", demo=True)
    try:
        client = TestClient(create_app(plain))
        res = client.post("/api/routine/all")
        assert res.status_code == 400 and "routine is not set up" in res.json()["detail"]
    finally:
        plain.shutdown()


# -- auto backup -----------------------------------------------------------


def test_write_backup_keeps_the_newest_five(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.list_backups() == [] and state.backup_info()["count"] == 0
        first = state.write_backup()
        assert first["removed"] == 0 and first["bytes"] > 0
        assert Path(first["path"]).is_file() and first["name"].startswith("crk-wraith-backup-")
        assert first["name"].endswith(".zip")
        archive = zipfile.ZipFile(io.BytesIO(Path(first["path"]).read_bytes()))
        assert "config/crk_config.json" in archive.namelist()
        for _ in range(BACKUP_KEEP + 1):
            res = state.write_backup()
        rows = state.list_backups()
        assert len(rows) == BACKUP_KEEP
        assert res["removed"] == 1 and Path(res["path"]).is_file()
        assert any("backup saved: backups/" in ev["text"] for ev in state.log.since(0)[1])
        assert state.backup_info()["count"] == BACKUP_KEEP
    finally:
        state.shutdown()


def test_auto_backup_tick_runs_once_a_day(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state._auto_backup_tick()
        assert state.list_backups() == []
        state.set_app_settings({"auto_backup": True})
        state._auto_backup_tick()
        assert len(state.list_backups()) == 1
        state._auto_backup_at = 0.0
        state._auto_backup_tick()
        assert len(state.list_backups()) == 1
        state._auto_backup_at = 0.0
        state._last_backup_at = lambda: time.time() - AUTO_BACKUP_EVERY_S - 10
        state._auto_backup_tick()
        assert len(state.list_backups()) == 2
        state._auto_backup_at = 0.0
        state._last_backup_at = lambda: time.time() - AUTO_BACKUP_EVERY_S - 10
        state._auto_backup_tick()
        assert len(state.list_backups()) == 3
    finally:
        state.shutdown()


def test_auto_backup_on_close(tmp_path):
    state = AppState(tmp_path / "off", demo=True)
    try:
        state._auto_backup_close()
        assert state.list_backups() == []
    finally:
        state.shutdown()
    state = AppState(tmp_path / "on", demo=True)
    try:
        state.set_app_settings({"auto_backup": True})
        state._auto_backup_close()
        assert len(state.list_backups()) == 1
        state._auto_backup_close()
        assert len(state.list_backups()) == 1
        state._last_backup_at = lambda: time.time() - 3600
        state._auto_backup_close()
        assert len(state.list_backups()) == 2
    finally:
        state.shutdown()
    closing = AppState(tmp_path / "closing", demo=True)
    closing.set_app_settings({"auto_backup": True})
    closing.shutdown()
    assert len(closing.list_backups()) == 1
    assert any("backup saved: backups/" in ev["text"] for ev in closing.log.since(0)[1])


def test_app_info_reports_auto_backup_and_last_backup(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        info = state.app_info()
        assert info["desktop"]["auto_backup"] is False
        assert info["backup"]["auto"] is False and info["backup"]["count"] == 0
        assert info["backup"]["last"] == "" and info["backup"]["last_at"] == 0.0
        assert info["backup"]["folder"].endswith("backups")
        state.set_app_settings({"auto_backup": True})
        info = state.app_info()
        assert info["desktop"]["auto_backup"] is True and info["backup"]["auto"] is True
        assert any("auto backup on" in ev["text"] for ev in state.log.since(0)[1])
        saved = state.write_backup()
        info = state.app_info()
        assert info["backup"]["count"] == 1 and info["backup"]["last"] == saved["name"]
        assert info["backup"]["last_at"] > 0
    finally:
        state.shutdown()


def test_app_settings_auto_backup_route_and_defaults(tmp_path):
    assert app_settings.DEFAULTS["auto_backup"] is False
    assert app_settings.LABELS["auto_backup"] == "auto backup"
    assert app_settings.normalise({"auto_backup": 1})["auto_backup"] is True
    state = AppState(tmp_path, demo=True)
    try:
        client = TestClient(create_app(state))
        res = client.post("/api/app/settings", json={"auto_backup": True})
        assert res.status_code == 200
        body = res.json()
        assert body["desktop"]["auto_backup"] is True and body["backup"]["auto"] is True
        saved = json.loads((tmp_path / "config" / "app.json").read_text(encoding="utf-8"))
        assert saved["auto_backup"] is True
        res = client.post("/api/app/settings", json={"auto_backup": False})
        assert res.status_code == 200 and res.json()["desktop"]["auto_backup"] is False
    finally:
        state.shutdown()


def test_save_backup_route_writes_a_zip_and_reports_it(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        client = TestClient(create_app(state))
        res = client.post("/api/backup/save")
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True and body["name"].startswith("crk-wraith-backup-")
        assert body["bytes"] > 0 and body["removed"] == 0
        assert body["backup"]["count"] == 1 and body["backup"]["last"] == body["name"]
        assert Path(state.backups_dir() / body["name"]).is_file()
        assert any("backup saved: backups/" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_backup_route_and_saved_backup_have_the_same_files(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.save_macro("claim mail", [{"kind": "tap", "x": 10, "y": 20}])
        state.save_profile("farm")
        client = TestClient(create_app(state))
        res = client.get("/api/backup")
        assert res.status_code == 200
        route_names = set(zipfile.ZipFile(io.BytesIO(res.content)).namelist())
        saved = state.write_backup()
        saved_names = set(zipfile.ZipFile(saved["path"]).namelist())
        assert route_names == saved_names
        assert {"config/crk_config.json", "macros/claim-mail.json", "profiles/farm.json"} <= saved_names
    finally:
        state.shutdown()


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1109():
    html = _html()
    for hook in ('id="btnRunAllRoutine"', "run the routine on every running MuMu instance, one by one",
                 'id="routineAll"', 'id="appAutoBackup"',
                 "save a backup zip in the backups folder when the app closes and once a day (keeps the last 5)",
                 'id="appBackup"', 'id="btnSaveBackup"', "save a backup zip in the backups folder now"):
        assert hook in html, hook
    js = _js()
    for hook in (
        "routineAllBusy: false,",
        "const all = (state.snapshot && state.snapshot.routine_all) || {};",
        "allBtn.textContent = allRunning ? 'stop all' : 'run on all';",
        "all instances: ${done} of ${total} done",
        "all instances: stopped \u2014 ${done} of ${total} done",
        "api('/api/routine/all', { method: 'POST', body: {} })",
        "api('/api/routine/all/stop', { method: 'POST', body: {} })",
        "toast('running routine on all instances', 'ok')",
        "toast('stopping all instances', 'ok')",
        "function backupAgo(seconds)",
        "['#appAutoBackup', 'auto_backup', 'auto backup']",
        "['#appAutoBackup', 'auto_backup']",
        "function paintBackup(bk)",
        "paintBackup(info.backup || {});",
        "api('/api/backup/save', { method: 'POST', body: {} })",
        "toast(`backup saved: ${res.name}`, 'ok')",
        "`${stateText} \u00b7 last ${when}`",
        'data-tool="go_home"',
        'data-tool="go_back"',
        'data-tool="rotate"',
        "window size is not fixed on ${names}",
        "turn on fixed window size in MuMu settings: display \u2192 window position and size",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    for hook in (".routine-all {", ".routine-all.running {"):
        assert hook in css, hook


def test_ui_check_covers_round_1109():
    ui = _ui()
    for hook in (
        "run on all runs the routine on every running instance",
        "run on all shows the clear setup error",
        "auto backup toggle saves and shows the last backup",
        "window tools include home, back and rotate",
        "tile windows warns when the window size is not fixed",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_109_0():
    assert __version__ == "1.112.0"
    assert 'version = "1.112.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.109.0" in changelog
    assert "Run the routine on all running instances" in changelog
    assert "Auto backup" in changelog
    assert "Home, back and rotate window tools" in changelog
    assert "Window size warning when tiling" in changelog
    assert BUNDLED[0]["version"] == "1.112.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.112.0", "1.111.0", "1.110.0", "1.109.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.102.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.109.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("mumu.163.com/help/20240726/35047_1170006.html", "mumu.163.com/help/20240807/40912_1170006.html",
                   "cicerakes.github.io/Game-Time-Master", "mumu.163.com/help/20210513/35047_947487.html"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.112.0.exe" in readme
    assert "What 1.109.0 changes" in readme
    assert "docs/research/round-1.109.0.md" in readme
    assert "1.112.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.112.0" in agents


# -- UI/UX pass ------------------------------------------------------------


def test_ui_pass_simple_mode_hides_the_extra_controls():
    html = _html()
    for hook in (
        '<div class="kv-grid" data-adv>',
        '<div class="mumu-row" data-adv>',
        '<details class="mumu-tips" id="mumuTips" data-adv>',
        '<div class="routine-timing" id="routineTiming" data-adv></div>',
        '<div class="routine-frame" id="routineFrame" data-adv hidden>',
        '<div class="routine-history" id="runsBody" data-adv>',
        '<div class="run-detail" id="runDetail" data-adv hidden></div>',
        '<button class="btn sm ghost" id="btnScanPorts" data-adv',
        '<button class="btn sm ghost" id="btnRestartGame" data-adv',
        'id="navSimpleHint"',
        'id="btnMoreMode"',
    ):
        assert hook in html, hook
    assert html.count('data-adv title="') >= 4
    css = _css()
    tail = css[css.index("1.109.0: UI/UX pass"):]
    for hook in (
        ".nav-simple-hint {",
        ':root[data-mode="advanced"] .nav-simple-hint { display: none; }',
        ':root[data-mode="simple"] #btnThemes,',
        ':root[data-mode="simple"] #btnTheme { display: none !important; }',
        ".preview-card { border-color: var(--line-2); }",
        ".device-card .mumu-row { padding-top: 10px; border-top: 1px solid var(--line); }",
    ):
        assert hook in tail, hook
    js = _js()
    assert "if ($('#btnMoreMode')) $('#btnMoreMode').addEventListener('click', () => applyMode('advanced', true));" in js


def test_ui_pass_dim_text_contrast_and_type_floor():
    css = _css()
    assert "--dim: #7c8ba1;" in css
    assert 'font-feature-settings: "tnum" 1;' not in css

    def lum(h):
        h = h.lstrip("#")
        c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    def ratio(a, b):
        x, y = lum(a), lum(b)
        return (max(x, y) + 0.05) / (min(x, y) + 0.05)

    for surface in ("#10151c", "#151c25", "#080a0e", "#0b0e13"):
        assert ratio("#7c8ba1", surface) >= 4.5, surface
    tail = css[css.index("1.109.0: UI/UX pass"):]
    for hook in (
        ".stat span { font-size: 11.5px; }",
        ".today-cell span { font-size: 11px; }",
        ".tf i { font-size: 11px; }",
        ".ver { font-size: 11px; }",
        ".pill { font-size: 11.5px; }",
        ".card-title .muted { font-size: 12.5px; }",
        ".topbar p { font-size: 13px; }",
        ".kv span, .kv code { font-size: 12px; }",
        ".whatsnew-list { font-size: 13px; }",
    ):
        assert hook in tail, hook


def test_ui_pass_whats_new_bullets_are_plain_and_not_cut():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = changelog[changelog.index("## 1.109.0"):changelog.index("## 1.108.0")]
    bullets = [line[2:] for line in section.splitlines() if line.startswith("- ")]
    assert bullets[0].startswith("**Simple and Advanced modes, cleaner screens** — Simple now shows only the essentials; Advanced shows every control and stat.")
    for bullet in bullets[:5]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    assert BUNDLED[3]["version"] == "1.109.0"
    assert BUNDLED[3]["bullets"][0] == "simple mode shows only the essentials; advanced shows every control and stat"
    js = _js()
    assert "if (raw.length <= 160) return raw;" in js
    assert "const stop = cut.search(/[.!?](\\s|$)/);" in js
    assert "if (stop >= 40) return cut.slice(0, stop + 1);" in js


def test_ui_pass_icon_buttons_have_names_and_empty_states_point_forward():
    js = _js()
    for hook in (
        'aria-label="start Cookie Run: Kingdom on ${name}"',
        'aria-label="close Cookie Run: Kingdom on ${name}"',
        'aria-label="rename ${name}"',
        'aria-label="window tools for ${name}"',
        'aria-label="restart ${name}"',
        'aria-label="close ${name}"',
    ):
        assert hook in js, hook
    html = _html()
    assert "no finished runs yet — press start engine or run routine once" in html
    assert "no decisions yet — turn on full auto" in html
    assert "no finished runs yet — press start engine or run routine once" in js
    assert "no decisions yet — turn on full auto" in js


def test_ui_pass_ui_check_and_renders_cover_simple_mode():
    ui = _ui()
    for hook in (
        "simple mode hides the engine detail rows",
        "simple mode hides the MuMu tools row",
        "simple mode hides the routine timing bars",
        "simple mode hides the run list",
        "simple mode hides the theme buttons",
        "simple mode hides the fine app toggles",
        "simple mode shows the sidebar hint",
        "show advanced opens advanced mode from the sidebar",
        "advanced mode shows the engine detail rows",
        "advanced mode shows the MuMu tools row",
        "advanced mode hides the sidebar hint",
        "dim text passes 4.5:1 on cards",
        "small labels are at least 11 px and body copy 13 px",
        "what's new shows full plain sentences",
    ):
        assert hook in ui, hook
    script = (ROOT / "tools" / "render_dashboard.py").read_text(encoding="utf-8")
    assert "simple-{tag}.png" in script
    assert "horizontal overflow on simple at {tag}" in script
