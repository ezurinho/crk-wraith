"""crk-wraith 1.123.0: preview a saved backup before restore from the App card."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import cv2
import numpy as np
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


def _png(color=(40, 120, 200)) -> bytes:
    image = np.zeros((8, 8, 3), dtype=np.uint8)
    image[:, :] = color
    ok, buffer = cv2.imencode(".png", image)
    assert ok
    return buffer.tobytes()


def _zip(members: dict[str, bytes | str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)
    return buffer.getvalue()


# -- what a backup holds ----------------------------------------------------


def test_preview_backup_zip_summarizes_the_backup(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.store.save_png("play", _png((40, 120, 200)))
        state.store.save_png("claim", _png((10, 20, 30)))
        state.save_macro("mail", [{"kind": "tap", "x": 5, "y": 6}])
        state.save_profile("farm")
        state.set_app_settings({"auto_backup": True, "backup_keep": 10})
        cfg = state.config_json()
        assert len(cfg["actions"]) >= 2
        cfg["actions"][0]["enabled"] = False
        cfg["tick_ms"] = 432
        cfg["stop_template"] = "claim"
        state.set_config(cfg)
        state.set_scheduled_runs(5)
        saved_cfg = state.config_json()
        raw = state.build_backup_zip()
        preview = state.preview_backup_zip(raw)
        assert preview["ok"] is True
        assert preview["config"] == {
            "present": True,
            "actions": len(saved_cfg["actions"]),
            "enabled": len(saved_cfg["actions"]) - 1,
            "tick_ms": 432,
            "stop_template": "claim",
            "quiet_template": saved_cfg["quiet_template"],
            "daily_tap_goal": saved_cfg["daily_tap_goal"],
            "schedule_enabled": saved_cfg["schedule_enabled"],
        }
        assert preview["templates"] == {
            "count": 2, "names": ["claim", "play"], "new": [], "replaces": ["claim", "play"],
        }
        assert preview["macros"] == {"count": 1, "names": ["mail"], "new": [], "replaces": ["mail"]}
        assert preview["profiles"] == {"count": 1, "names": ["farm"], "new": [], "replaces": ["farm"]}
        assert preview["app_settings"]["present"] is True
        assert preview["app_settings"]["settings"]["auto_backup"] is True
        assert preview["app_settings"]["settings"]["backup_keep"] == 10
        assert preview["history"] == {"runs": 0, "new": 0}
        assert preview["schedule"] == {"present": True, "runs_done": 5}
        assert preview["changes"] == {"new": 0, "replaces": 4}
    finally:
        state.shutdown()


def test_preview_backup_shows_new_and_replaces_against_the_current_home(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.store.save_png("play", _png((40, 120, 200)))
        state.save_macro("mail", [{"kind": "tap", "x": 5, "y": 6}])
        state.save_profile("farm")
        raw = state.build_backup_zip()
        state.store.delete("play")
        state.store.save_png("ok", _png((90, 90, 90)))
        state.delete_macro("mail")
        state.save_macro("other", [{"kind": "tap", "x": 1, "y": 2}])
        state.delete_profile("farm")
        state.save_profile("arena")
        preview = state.preview_backup_zip(raw)
        assert preview["templates"]["names"] == ["play"]
        assert preview["templates"]["new"] == ["play"] and preview["templates"]["replaces"] == []
        assert preview["macros"]["new"] == ["mail"] and preview["macros"]["replaces"] == []
        assert preview["profiles"]["new"] == ["farm"] and preview["profiles"]["replaces"] == []
        assert preview["changes"] == {"new": 3, "replaces": 0}
        state.store.save_png("play", _png((40, 120, 200)))
        again = state.preview_backup_zip(raw)
        assert again["templates"]["new"] == [] and again["templates"]["replaces"] == ["play"]
        assert again["changes"] == {"new": 2, "replaces": 1}
        assert {info.name for info in state.store.list()} == {"ok", "play"}
        assert [row["name"] for row in state.list_macros()] == ["other"]
        assert state.list_profiles() == ["arena"]
    finally:
        state.shutdown()


def test_preview_backup_reads_a_partial_backup_and_counts_new_history(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.engine.merge_history([{"started_at": 100, "ended_at": 200}])
        raw = _zip({
            "config/crk_config.json": json.dumps({"tick_ms": 700, "actions": []}),
            "reports/runs.jsonl": "\n".join([
                json.dumps({"started_at": 100, "ended_at": 200}),
                json.dumps({"started_at": 300, "ended_at": 400}),
                "not json",
            ]),
            "reports/schedule.json": json.dumps({"runs_done": 7}),
        })
        preview = state.preview_backup_zip(raw)
        assert preview["config"]["present"] is True
        assert preview["config"]["actions"] == 0 and preview["config"]["enabled"] == 0
        assert preview["templates"] == {"count": 0, "names": [], "new": [], "replaces": []}
        assert preview["macros"]["count"] == 0 and preview["profiles"]["count"] == 0
        assert preview["app_settings"] == {"present": False, "settings": {}}
        assert preview["history"] == {"runs": 2, "new": 1}
        assert preview["schedule"] == {"present": True, "runs_done": 7}
        assert preview["changes"] == {"new": 0, "replaces": 0}
    finally:
        state.shutdown()


def test_preview_backup_rejects_bad_names_and_bad_zips(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        for bad in ("nope.zip", "../x.zip", "crk-wraith-backup-nope.zip", ""):
            with pytest.raises(StateError) as err:
                state.preview_backup(bad)
            assert "backup not found" in str(err.value)
        with pytest.raises(StateError) as err:
            state.preview_backup_zip(b"")
        assert str(err.value) == "empty body"
        with pytest.raises(StateError) as err:
            state.preview_backup_zip(b"not a zip")
        assert str(err.value) == "body is not a zip archive"
        with pytest.raises(StateError) as err:
            state.preview_backup_zip(_zip({"elsewhere.txt": "x"}))
        assert str(err.value) == "not a CRK Wraith backup zip"
        with pytest.raises(StateError) as err:
            state.preview_backup_zip(_zip({"config/crk_config.json": '{"tick_ms": "fast"}'}))
        assert "config in the backup is invalid" in str(err.value)
        folder = state.backups_dir()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "crk-wraith-backup-broken.zip").write_bytes(b"not a zip")
        with pytest.raises(StateError) as err:
            state.preview_backup("crk-wraith-backup-broken.zip")
        assert str(err.value) == "body is not a zip archive"
    finally:
        state.shutdown()


def test_preview_backup_bounds_member_reads_and_ignores_bad_extras(tmp_path, monkeypatch):
    state = AppState(tmp_path, demo=True)
    try:
        raw = _zip({
            "config/crk_config.json": json.dumps({"tick_ms": 700, "actions": []}),
            "config/app.json": json.dumps({"backup_keep": 10, "auto_backup": True}),
            "reports/runs.jsonl": json.dumps({"started_at": 1, "ended_at": 2}) + "\n",
            "reports/schedule.json": json.dumps({"runs_done": 3}),
        })
        full = state.preview_backup_zip(raw)
        assert full["app_settings"]["present"] is True
        assert full["app_settings"]["settings"]["backup_keep"] == 10
        assert full["history"] == {"runs": 1, "new": 1}
        assert full["schedule"] == {"present": True, "runs_done": 3}
        monkeypatch.setattr(state_module, "BACKUP_CONFIG_MAX", 8)
        with pytest.raises(StateError) as err:
            state.preview_backup_zip(raw)
        assert str(err.value) == "config in the backup is invalid: config is too big"
        monkeypatch.setattr(state_module, "BACKUP_CONFIG_MAX", 64)
        big_extra = _zip({
            "config/crk_config.json": json.dumps({"tick_ms": 700, "actions": []}),
            "config/app.json": json.dumps({"backup_keep": 10, "auto_backup": True}) + " " * 2000,
            "reports/runs.jsonl": "x" * 2000,
            "reports/schedule.json": "y" * 2000,
        })
        capped = state.preview_backup_zip(big_extra)
        assert capped["app_settings"] == {"present": False, "settings": {}}
        assert capped["history"] == {"runs": 0, "new": 0}
        assert capped["schedule"] == {"present": False, "runs_done": 0}
        bad_extra = _zip({
            "config/crk_config.json": json.dumps({"tick_ms": 700, "actions": []}),
            "config/app.json": "not json",
            "reports/runs.jsonl": "not json\n",
            "reports/schedule.json": json.dumps({"runs_done": "many"}),
        })
        relaxed = state.preview_backup_zip(bad_extra)
        assert relaxed["app_settings"]["present"] is False
        assert relaxed["history"] == {"runs": 0, "new": 0}
        assert relaxed["schedule"] == {"present": True, "runs_done": 0}
    finally:
        state.shutdown()


def test_preview_backup_leaves_the_home_untouched(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.set_config({**state.config_json(), "tick_ms": 432})
        state.store.save_png("play", _png((40, 120, 200)))
        state.save_macro("mail", [{"kind": "tap", "x": 5, "y": 6}])
        state.save_profile("farm")
        saved = state.write_backup()
        state.set_config({**state.config_json(), "tick_ms": 700})
        state.store.delete("play")
        state.store.save_png("ok", _png((90, 90, 90)))
        state.delete_macro("mail")
        state.delete_profile("farm")
        state.set_app_settings({"close_to_tray": False})
        before = {
            "config": state.config_json(),
            "templates": [info.name for info in state.store.list()],
            "macros": state.list_macros(),
            "profiles": state.list_profiles(),
            "app": dict(state.app_settings),
            "backups": state.list_backups(),
            "log": [ev["text"] for ev in state.log.since(0)[1]],
        }
        preview = state.preview_backup(saved["name"])
        assert preview["name"] == saved["name"] and preview["bytes"] == saved["bytes"]
        assert preview["mtime"] > 0 and preview["ok"] is True
        after = {
            "config": state.config_json(),
            "templates": [info.name for info in state.store.list()],
            "macros": state.list_macros(),
            "profiles": state.list_profiles(),
            "app": dict(state.app_settings),
            "backups": state.list_backups(),
            "log": [ev["text"] for ev in state.log.since(0)[1]],
        }
        assert after == before
    finally:
        state.shutdown()


# -- the route --------------------------------------------------------------


def test_backup_preview_route(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        client = TestClient(create_app(state))
        state.store.save_png("play", _png((40, 120, 200)))
        saved = client.post("/api/backup/save").json()
        state.store.delete("play")
        state.store.save_png("ok", _png((90, 90, 90)))
        res = client.get(f"/api/backups/{saved['name']}/preview")
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True and body["name"] == saved["name"] and body["bytes"] == saved["bytes"]
        assert body["mtime"] > 0
        assert body["templates"]["names"] == ["play"]
        assert body["templates"]["new"] == ["play"] and body["templates"]["replaces"] == []
        assert body["changes"] == {"new": 1, "replaces": 0}
        assert body["config"]["present"] is True
        missing = client.get("/api/backups/crk-wraith-backup-nope.zip/preview")
        assert missing.status_code == 404 and "backup not found" in missing.json()["detail"]
        bad = client.get("/api/backups/..%2Fx.zip/preview")
        assert bad.status_code in (400, 404)
        (state.backups_dir() / "crk-wraith-backup-broken.zip").write_bytes(b"not a zip")
        broken = client.get("/api/backups/crk-wraith-backup-broken.zip/preview")
        assert broken.status_code == 400 and broken.json()["detail"] == "body is not a zip archive"
    finally:
        state.shutdown()


# -- web UI hooks -----------------------------------------------------------


def test_ui_hooks_for_round_1113():
    html = _html()
    assert 'id="backupList"' in html
    js = _js()
    for hook in (
        "const backupPreviews = new Map();",
        "let lastBackupItems = [];",
        "function previewBackupLines(data)",
        "function renderBackupPreview(data)",
        "async function previewSavedBackup(name)",
        "res = await fetch(`/api/backups/${encodeURIComponent(name)}/preview`);",
        "backupPreviews.set(name, payload || {});",
        "toast(`backup preview: ${name}`, 'ok')",
        "toast(`preview failed: ${err.message}`, 'err')",
        "pv.className = 'btn sm ghost backup-preview';",
        "pv.textContent = backupPreviews.has(row.name) ? 'hide' : 'preview';",
        "pv.addEventListener('click', () => previewSavedBackup(row.name));",
        "line.append(name, size, dl, restore, del);",
        "line.insertBefore(pv, dl);",
        "item.className = 'backup-item';",
        "if (backupPreviews.has(row.name)) item.appendChild(renderBackupPreview(backupPreviews.get(row.name)));",
        "box.appendChild(item);",
        "backupPreviews.clear();",
        "backupPreviews.delete(name);",
        "lines.push(`restore would add ${files(Number(ch.new) || 0)} and replace ${files(Number(ch.replaces) || 0)}`);",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    for hook in ("/* ── 1.113.0: preview a saved backup before restore in the App card ── */",
                 ".backup-item { display: flex; flex-direction: column; gap: 4px; }",
                 ".backup-row .backup-preview { flex: 0 0 auto; }",
                 ".backup-preview-panel { display: flex; flex-direction: column;",
                 ".backup-preview-line { line-height: 1.45; }"):
        assert hook in css, hook


def test_ui_check_covers_round_1113():
    ui = _ui()
    for hook in (
        "saved backups list shows a preview button",
        "preview shows what the saved backup holds",
        "preview closes on a second click",
        "document.querySelector('#backupList .backup-preview-panel') !== null",
        "document.querySelector('#cfgStopTemplate').value === ''",
    ):
        assert hook in ui, hook


def test_whats_new_bullets_for_1_113_0_are_short():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = parse_changelog(changelog, max_versions=11, max_bullets=3)
    entry = next(e for e in entries if e["version"] == "1.113.0")
    assert len(entry["bullets"]) == 3
    for bullet in entry["bullets"]:
        first = bullet.split(". ")[0]
        assert len(first) <= 160, first
    assert entry["bullets"][0].startswith("Preview a saved backup — ")
    assert "preview" in entry["bullets"][1]


def test_research_note_and_docs_for_1_113_0():
    assert __version__ == "1.123.0"
    assert 'version = "1.123.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.123.0" in changelog
    assert "Preview a saved backup" in changelog
    assert BUNDLED[0]["version"] == "1.123.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.123.0", "1.122.0", "1.121.0", "1.120.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.106.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.113.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("docs.python.org/3/library/zipfile.html",
                   "nngroup.com/articles/confirmation-dialog",
                   "learn.microsoft.com/en-us/windows/win32/uxguide/mess-confirm",
                   "cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.123.0.exe" in readme
    assert "What 1.112.0 changes" in readme
    assert "What 1.113.0 changes" in readme
    assert "docs/research/round-1.113.0.md" in readme
    assert "1.123.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.123.0" in agents
