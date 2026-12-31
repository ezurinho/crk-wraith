"""crk-wraith 1.123.0: backup keep setting in the App card."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from crkwraith import __version__
from crkwraith import app_settings
from crkwraith.changelog import BUNDLED
from crkwraith.server import create_app
from crkwraith.state import AppState

ROOT = Path(__file__).resolve().parent.parent


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


# -- the keep count ---------------------------------------------------------


def test_clean_keep_accepts_only_the_choices():
    assert app_settings.clean_keep(3) == 3
    assert app_settings.clean_keep("10") == 10
    assert app_settings.clean_keep(20) == 20
    assert app_settings.clean_keep(5) == 5
    for bad in (0, 4, 7, 50, -1, "many", None, "", True):
        assert app_settings.clean_keep(bad) == 5, bad


def test_normalise_keeps_the_keep_count_and_defaults_to_five():
    assert app_settings.DEFAULTS["backup_keep"] == 5
    assert app_settings.LABELS["backup_keep"] == "backup keep"
    assert app_settings.normalise({})["backup_keep"] == 5
    assert app_settings.normalise({"backup_keep": 20})["backup_keep"] == 20
    assert app_settings.normalise({"backup_keep": 7})["backup_keep"] == 5
    assert app_settings.normalise({"backup_keep": "10"})["backup_keep"] == 10
    assert app_settings.normalise({"auto_backup": True, "backup_keep": 3}) == {
        "close_to_tray": True,
        "notify_run_end": True,
        "notify_sound": False,
        "hotkeys": True,
        "on_top": False,
        "connect_on_start": True,
        "auto_backup": True,
        "backup_keep": 3,
        "skipped_version": "",
    }


def test_save_and_load_round_trip_the_keep_count(tmp_path):
    data = dict(app_settings.DEFAULTS)
    data["backup_keep"] = 10
    assert app_settings.save_app_settings(tmp_path, data)
    assert app_settings.load_app_settings(tmp_path)["backup_keep"] == 10


# -- the state and the API --------------------------------------------------


def test_write_backup_keeps_the_chosen_count(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.set_app_settings({"backup_keep": 3})
        for _ in range(5):
            state.write_backup()
        assert len(state.list_backups()) == 3
        state.set_app_settings({"backup_keep": 10})
        for _ in range(8):
            state.write_backup()
        assert len(state.list_backups()) == 10
    finally:
        state.shutdown()


def test_set_app_settings_cleans_the_keep_count(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        info = state.set_app_settings({"backup_keep": 20})
        assert info["desktop"]["backup_keep"] == 20
        info = state.set_app_settings({"backup_keep": 7})
        assert info["desktop"]["backup_keep"] == 5
        info = state.set_app_settings({"backup_keep": "3"})
        assert info["desktop"]["backup_keep"] == 3
        assert state.app_info()["desktop"]["backup_keep"] == 3
    finally:
        state.shutdown()


def test_api_app_settings_saves_the_keep_count(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        client = TestClient(create_app(state))
        res = client.post("/api/app/settings", json={"backup_keep": 10})
        assert res.status_code == 200
        assert res.json()["desktop"]["backup_keep"] == 10
        res = client.get("/api/app")
        assert res.json()["desktop"]["backup_keep"] == 10
    finally:
        state.shutdown()


# -- the App card -----------------------------------------------------------


def test_app_card_has_the_keep_button_and_wiring():
    html = _html()
    assert 'id="appBackupKeep"' in html
    assert 'title="how many backup zips to keep: 3, 5, 10 or 20"' in html
    assert ">keep 5<" in html
    js = _js()
    for hook in (
        "const KEEP_CHOICES = [3, 5, 10, 20];",
        "keepBtn.textContent = `keep ${keep}`;",
        "keepBtn.title = `how many backup zips to keep: 3, 5, 10 or 20 (now ${keep})`;",
        "api('/api/app/settings', { method: 'POST', body: { backup_keep: next } })",
        "toast(`backup keep ${next}`, 'ok')",
        "toast('backup keep failed: ' + err.message, 'err')",
    ):
        assert hook in js, hook
    assert chr(0) not in js


def test_research_note_and_docs_for_1_111_0():
    assert __version__ == "1.123.0"
    assert 'version = "1.123.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.123.0" in changelog
    assert "Backup keep" in changelog
    assert BUNDLED[0]["version"] == "1.123.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.123.0", "1.122.0", "1.121.0", "1.120.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.104.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.111.0.md"
    assert note.is_file()
