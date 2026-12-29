"""crk-wraith 1.114.0: saved backups list, restore and delete from the App card."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__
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


# -- saved backups list ----------------------------------------------------


def test_backup_info_lists_items_newest_first(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        assert state.backup_info()["items"] == []
        first = state.write_backup()
        second = state.write_backup()
        info = state.backup_info()
        assert info["count"] == 2 and len(info["items"]) == 2
        names = [row["name"] for row in info["items"]]
        assert set(names) == {first["name"], second["name"]}
        assert all(row["bytes"] > 0 and row["mtime"] > 0 for row in info["items"])
        assert info["last"] == info["items"][0]["name"]
        assert info["items"][0]["mtime"] >= info["items"][1]["mtime"]
    finally:
        state.shutdown()


def test_backup_path_accepts_only_saved_backup_names(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        saved = state.write_backup()
        assert state.backup_path(saved["name"]) == state.backups_dir() / saved["name"]
        for bad in ("", "  ", "../x.zip", "sub/x.zip", "other.zip", "crk-wraith-backup-nope.zip",
                    "crk-wraith-backup-x.txt", "C:/Windows/win.ini"):
            assert state.backup_path(bad) is None, bad
    finally:
        state.shutdown()


# -- restore from a saved backup -------------------------------------------


def test_restore_backup_brings_back_the_saved_config(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.set_config({**state.config_json(), "tick_ms": 432})
        saved = state.write_backup()
        state.set_config({**state.config_json(), "tick_ms": 700})
        res = state.restore_backup(saved["name"])
        assert res["name"] == saved["name"] and res["config"] is True
        assert res["backup"]["count"] == 1 and res["backup"]["last"] == saved["name"]
        assert state.config_json()["tick_ms"] == 432
        texts = [ev["text"] for ev in state.log.since(0)[1]]
        assert any(f"restoring saved backup: backups/{saved['name']}" in text for text in texts)
        assert any("backup restored \u2014 " in text for text in texts)
    finally:
        state.shutdown()


def test_restore_backup_brings_back_macros_profiles_and_app_settings(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.save_macro("claim mail", [{"kind": "tap", "x": 10, "y": 20}])
        state.save_profile("farm")
        state.set_app_settings({"close_to_tray": False, "notify_sound": True})
        saved = state.write_backup()
        state.delete_macro("claim-mail")
        state.delete_profile("farm")
        state.set_app_settings({"close_to_tray": True, "notify_sound": False})
        res = state.restore_backup(saved["name"])
        assert res["macros"] == ["claim-mail"] and res["profiles"] == ["farm"] and res["app_settings"] is True
        assert [row["name"] for row in state.list_macros()] == ["claim-mail"]
        assert state.list_profiles() == ["farm"]
        assert state.app_settings["close_to_tray"] is False and state.app_settings["notify_sound"] is True
    finally:
        state.shutdown()


def test_restore_backup_rejects_missing_and_bad_names(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        for bad in ("nope.zip", "../x.zip", "crk-wraith-backup-nope.zip", ""):
            with pytest.raises(StateError) as err:
                state.restore_backup(bad)
            assert "backup not found" in str(err.value)
    finally:
        state.shutdown()


def test_restore_zip_rejects_bad_payloads(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        with pytest.raises(StateError) as err:
            state.restore_zip(b"")
        assert str(err.value) == "empty body"
        with pytest.raises(StateError) as err:
            state.restore_zip(b"not a zip")
        assert str(err.value) == "body is not a zip archive"
        stray = io.BytesIO()
        with zipfile.ZipFile(stray, "w") as zf:
            zf.writestr("elsewhere.txt", "x")
        with pytest.raises(StateError) as err:
            state.restore_zip(stray.getvalue())
        assert str(err.value) == "not a CRK Wraith backup zip"
        bank = io.BytesIO()
        with zipfile.ZipFile(bank, "w") as zf:
            zf.writestr("config/crk_config.json", '{"tick_ms": "fast"}')
        with pytest.raises(StateError) as err:
            state.restore_zip(bank.getvalue())
        assert "config in the backup is invalid" in str(err.value)
    finally:
        state.shutdown()


# -- delete a saved backup -------------------------------------------------


def test_delete_backup_removes_the_zip_and_reports_the_list(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        first = state.write_backup()
        second = state.write_backup()
        res = state.delete_backup(first["name"])
        assert res["ok"] is True and res["name"] == first["name"]
        assert not (state.backups_dir() / first["name"]).exists()
        assert (state.backups_dir() / second["name"]).is_file()
        assert [row["name"] for row in res["backups"]] == [second["name"]]
        assert res["backup"]["count"] == 1 and res["backup"]["last"] == second["name"]
        assert any(f"backup deleted: backups/{first['name']}" in ev["text"] for ev in state.log.since(0)[1])
        with pytest.raises(StateError) as err:
            state.delete_backup(first["name"])
        assert "backup not found" in str(err.value)
    finally:
        state.shutdown()


# -- routes ----------------------------------------------------------------


def test_backups_routes_list_restore_and_delete(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        client = TestClient(create_app(state))
        empty = client.get("/api/backups")
        assert empty.status_code == 200 and empty.json()["backups"] == []
        assert empty.json()["info"]["count"] == 0
        state.set_config({**state.config_json(), "tick_ms": 432})
        saved = client.post("/api/backup/save").json()
        state.set_config({**state.config_json(), "tick_ms": 700})
        listed = client.get("/api/backups").json()
        assert [row["name"] for row in listed["backups"]] == [saved["name"]]
        assert listed["info"]["last"] == saved["name"]
        res = client.post(f"/api/backups/{saved['name']}/restore")
        assert res.status_code == 200
        body = res.json()
        assert body["name"] == saved["name"] and body["config"] is True
        assert state.config_json()["tick_ms"] == 432
        missing = client.post("/api/backups/crk-wraith-backup-nope.zip/restore")
        assert missing.status_code == 404 and "backup not found" in missing.json()["detail"]
        bad = client.post("/api/backups/..%2Fx.zip/restore")
        assert bad.status_code in (400, 404)
        gone = client.delete(f"/api/backups/{saved['name']}")
        assert gone.status_code == 200 and gone.json()["ok"] is True
        assert client.get("/api/backups").json()["backups"] == []
        again = client.delete(f"/api/backups/{saved['name']}")
        assert again.status_code == 404 and "backup not found" in again.json()["detail"]
    finally:
        state.shutdown()


def test_restore_route_still_reports_bad_zips(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        client = TestClient(create_app(state))
        assert client.post("/api/restore", content=b"").status_code == 400
        res = client.post("/api/restore", content=b"not a zip")
        assert res.status_code == 400 and res.json()["detail"] == "body is not a zip archive"
        stray = io.BytesIO()
        with zipfile.ZipFile(stray, "w") as zf:
            zf.writestr("elsewhere.txt", "x")
        res = client.post("/api/restore", content=stray.getvalue())
        assert res.status_code == 400 and "not a CRK Wraith backup" in res.json()["detail"]
    finally:
        state.shutdown()


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1110():
    html = _html()
    assert 'id="backupList"' in html
    assert 'aria-live="polite"' in html
    js = _js()
    for hook in (
        "function backupWhen(ms)",
        "function backupSize(bytes)",
        "function renderBackupList(items)",
        "async function restoreSavedBackup(name, btn)",
        "async function deleteSavedBackup(name, btn)",
        "renderBackupList(bk.items || []);",
        "no saved backups yet \u2014 save backup writes one in the backups folder",
        "api(`/api/backups/${encodeURIComponent(name)}/restore`, { method: 'POST', body: {} })",
        "api(`/api/backups/${encodeURIComponent(name)}`, { method: 'DELETE' })",
        "toast(`backup deleted: ${name}`, 'ok')",
        "if (!confirm(`restore ${name}? this replaces the config, templates, macros and profiles in this home`)) return;",
        "if (!confirm(`delete backup ${name}?`)) return;",
        "restore.className = 'btn sm ghost backup-restore';",
        "del.className = 'btn sm ghost danger backup-delete';",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    for hook in (".backup-list {", ".backup-row {", ".backup-name {", ".backup-size {", ".backup-empty {"):
        assert hook in css, hook


def test_ui_check_covers_round_1110():
    ui = _ui()
    for hook in (
        "saved backups list shows the backup with restore and delete",
        "restore from the saved backups list works",
        "delete removes the saved backup and shows the empty hint",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_110_0():
    assert __version__ == "1.114.0"
    assert 'version = "1.114.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.114.0" in changelog
    assert "Saved backups list" in changelog
    assert "Restore a saved backup" in changelog
    assert "Delete a saved backup" in changelog
    assert BUNDLED[0]["version"] == "1.114.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.114.0", "1.113.0", "1.112.0", "1.111.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.103.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.110.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("docs.python.org/3/library/zipfile.html", "best.openssf.org/Secure-Coding-Guide-for-Python",
                   "nngroup.com/articles/confirmation-dialog", "learn.microsoft.com/en-us/windows/win32/uxguide/mess-confirm"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.114.0.exe" in readme
    assert "What 1.110.0 changes" in readme
    assert "docs/research/round-1.110.0.md" in readme
    assert "1.114.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.114.0" in agents
