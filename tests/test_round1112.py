"""crk-wraith 1.122.0: download and import a saved backup from the App card."""

from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import crkwraith.state as state_module
from crkwraith import __version__
from crkwraith.changelog import BUNDLED, parse_changelog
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


def _stray_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("elsewhere.txt", "x")
    return buffer.getvalue()


# -- download one saved backup ---------------------------------------------


def test_read_backup_returns_the_saved_zip_bytes(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        saved = state.write_backup()
        raw = state.read_backup(saved["name"])
        assert raw == (state.backups_dir() / saved["name"]).read_bytes()
        assert raw[:2] == b"PK"
        with pytest.raises(StateError) as err:
            state.read_backup("crk-wraith-backup-nope.zip")
        assert "backup not found" in str(err.value)
        for bad in ("", "  ", "../x.zip", "other.zip", "crk-wraith-backup-x.txt"):
            with pytest.raises(StateError) as err:
                state.read_backup(bad)
            assert "backup not found" in str(err.value)
    finally:
        state.shutdown()


# -- import a backup zip ---------------------------------------------------


def test_import_backup_saves_the_zip_and_can_be_restored(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.set_config({**state.config_json(), "tick_ms": 432})
        raw = state.build_backup_zip()
        state.set_config({**state.config_json(), "tick_ms": 700})
        res = state.import_backup(raw)
        assert res["ok"] is True and res["bytes"] == len(raw) and res["removed"] == 0
        assert res["name"].startswith("crk-wraith-backup-") and res["name"].endswith(".zip")
        assert (state.backups_dir() / res["name"]).is_file()
        assert res["backup"]["count"] == 1 and res["backup"]["last"] == res["name"]
        texts = [ev["text"] for ev in state.log.since(0)[1]]
        assert any(f"backup imported: backups/{res['name']}" in text for text in texts)
        restored = state.restore_backup(res["name"])
        assert restored["config"] is True and state.config_json()["tick_ms"] == 432
    finally:
        state.shutdown()


def test_import_backup_rejects_bad_payloads(tmp_path, monkeypatch):
    state = AppState(tmp_path, demo=True)
    try:
        with pytest.raises(StateError) as err:
            state.import_backup(b"")
        assert str(err.value) == "empty body"
        with pytest.raises(StateError) as err:
            state.import_backup(b"not a zip")
        assert str(err.value) == "body is not a zip archive"
        with pytest.raises(StateError) as err:
            state.import_backup(_stray_zip())
        assert str(err.value) == "not a CRK Wraith backup zip"
        bank = io.BytesIO()
        with zipfile.ZipFile(bank, "w") as archive:
            archive.writestr("config/crk_config.json", '{"tick_ms": "fast"}')
        with pytest.raises(StateError) as err:
            state.import_backup(bank.getvalue())
        assert "config in the backup is invalid" in str(err.value)
        assert state.list_backups() == []
        good = state.build_backup_zip()
        monkeypatch.setattr(state_module, "BACKUP_MAX_BYTES", 16)
        with pytest.raises(StateError) as err:
            state.import_backup(good)
        assert str(err.value) == "backup zip is too big (max 64 MB)"
        assert state.list_backups() == []
    finally:
        state.shutdown()


def test_import_and_restore_read_only_a_bounded_config(tmp_path, monkeypatch):
    state = AppState(tmp_path, demo=True)
    try:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("config/crk_config.json", '{"tick_ms": 700, "actions": []}')
        raw = buffer.getvalue()
        monkeypatch.setattr(state_module, "BACKUP_CONFIG_MAX", 8)
        with pytest.raises(StateError) as err:
            state.import_backup(raw)
        assert str(err.value) == "config in the backup is invalid: config is too big"
        with pytest.raises(StateError) as err:
            state.restore_zip(raw)
        assert str(err.value) == "config in the backup is invalid: config is too big"
        assert state.list_backups() == []
    finally:
        state.shutdown()


def test_import_backup_prunes_to_the_keep_count(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.set_app_settings({"backup_keep": 3})
        first = state.write_backup()
        os.utime(state.backups_dir() / first["name"], (1000, 1000))
        second = state.write_backup()
        os.utime(state.backups_dir() / second["name"], (2000, 2000))
        third = state.import_backup(state.build_backup_zip())
        os.utime(state.backups_dir() / third["name"], (3000, 3000))
        assert third["removed"] == 0 and third["backup"]["count"] == 3
        fourth = state.import_backup(state.build_backup_zip())
        os.utime(state.backups_dir() / fourth["name"], (4000, 4000))
        assert fourth["removed"] == 1 and fourth["backup"]["count"] == 3
        names = [row["name"] for row in state.list_backups()]
        assert names == [fourth["name"], third["name"], second["name"]]
        assert first["name"] not in names
    finally:
        state.shutdown()


# -- routes ----------------------------------------------------------------


def test_backups_download_and_import_routes(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        client = TestClient(create_app(state))
        saved = client.post("/api/backup/save").json()
        raw = (state.backups_dir() / saved["name"]).read_bytes()
        res = client.get(f"/api/backups/{saved['name']}/download")
        assert res.status_code == 200 and res.content == raw
        assert res.headers["content-type"] == "application/zip"
        assert f'attachment; filename="{saved["name"]}"' in res.headers["content-disposition"]
        assert res.headers["cache-control"] == "no-store"
        missing = client.get("/api/backups/crk-wraith-backup-nope.zip/download")
        assert missing.status_code == 404 and "backup not found" in missing.json()["detail"]
        bad = client.get("/api/backups/..%2Fx.zip/download")
        assert bad.status_code in (400, 404)
        imported = client.post("/api/backups/import", content=raw,
                               headers={"Content-Type": "application/zip"})
        assert imported.status_code == 200
        body = imported.json()
        assert body["ok"] is True and body["name"] != saved["name"]
        assert body["name"].startswith("crk-wraith-backup-") and body["bytes"] == len(raw)
        listed = client.get("/api/backups").json()
        assert listed["info"]["count"] == 2
        assert {row["name"] for row in listed["backups"]} == {saved["name"], body["name"]}
        empty = client.post("/api/backups/import", content=b"")
        assert empty.status_code == 400 and empty.json()["detail"] == "empty body"
        not_zip = client.post("/api/backups/import", content=b"not a zip")
        assert not_zip.status_code == 400 and not_zip.json()["detail"] == "body is not a zip archive"
        stray = client.post("/api/backups/import", content=_stray_zip())
        assert stray.status_code == 400 and stray.json()["detail"] == "not a CRK Wraith backup zip"
    finally:
        state.shutdown()


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1112():
    html = _html()
    assert 'id="btnImportBackup"' in html
    assert 'id="fileImportBackup"' in html
    assert 'accept=".zip,application/zip"' in html
    assert 'title="load a backup zip into the backups folder so it shows in the list"' in html
    js = _js()
    for hook in (
        "function downloadSavedBackup(name)",
        "async function importBackupFile(file)",
        "link.href = `/api/backups/${encodeURIComponent(name)}/download`;",
        "link.download = name;",
        "toast(`backup downloading: ${name}`, 'ok')",
        "res = await fetch('/api/backups/import', {",
        "paintBackup(payload.backup || {});",
        "toast(`backup imported: ${payload.name}`, 'ok')",
        "toast(`import failed: ${err.message}`, 'err')",
        "dl.className = 'btn sm ghost backup-download';",
        "dl.addEventListener('click', () => downloadSavedBackup(row.name));",
        "line.append(name, size, dl, restore, del);",
        "$('#btnImportBackup').addEventListener('click', () => $('#fileImportBackup').click());",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    for hook in ("/* ── 1.112.0: download and import a saved backup in the App card ── */",
                 ".app-actions { flex-wrap: wrap; }",
                 ".backup-row { row-gap: 6px; }",
                 ".backup-row .backup-download, .backup-row .backup-restore, .backup-row .backup-delete { flex: 0 0 auto; }"):
        assert hook in css, hook


def test_ui_check_covers_round_1112():
    ui = _ui()
    for hook in (
        "saved backups list shows a download button",
        "download saves the backup zip",
        "import adds the downloaded backup to the saved backups list",
        'page.set_input_files("#fileImportBackup", saved_path)',
    ):
        assert hook in ui, hook


def test_whats_new_bullets_for_1_112_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=11, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.112.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    assert entry["bullets"][0].startswith("Download a saved backup — ")
    assert "import backup" in entry["bullets"][1]


def test_research_note_and_docs_for_1_112_0():
    assert __version__ == "1.122.0"
    assert 'version = "1.122.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.122.0" in changelog
    assert "Download a saved backup" in changelog
    assert "Import a backup zip" in changelog
    assert BUNDLED[0]["version"] == "1.122.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.122.0", "1.121.0", "1.120.0", "1.119.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.105.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.112.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html",
                   "developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Content-Disposition",
                   "docs.python.org/3/library/zipfile.html",
                   "best.openssf.org/Secure-Coding-Guide-for-Python"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.122.0.exe" in readme
    assert "What 1.111.0 changes" in readme
    assert "docs/research/round-1.112.0.md" in readme
    assert "1.122.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.122.0" in agents
