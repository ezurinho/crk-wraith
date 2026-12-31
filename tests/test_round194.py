"""crk-wraith 1.94.0: tray icon, global hotkeys, run end notify, always on top,
open data folder, arena and guild presets."""

from __future__ import annotations

import json
import os
import sys
import types
from pathlib import Path
from typing import ClassVar

import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__, app_settings, desktop, tray
from crkwraith.changelog import BUNDLED
from crkwraith.cli import build_parser
from crkwraith.config import Config
from crkwraith.server import create_app
from crkwraith.state import AppState

ROOT = Path(__file__).resolve().parent.parent


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


class _FakeEvent:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def fire(self):
        return [handler() for handler in list(self.handlers)]


class _FakeEvents:
    def __init__(self):
        self.resized = _FakeEvent()
        self.moved = _FakeEvent()
        self.closed = _FakeEvent()
        self.maximized = _FakeEvent()
        self.restored = _FakeEvent()
        self.closing = _FakeEvent()


class _FakeWindow:
    def __init__(self):
        self.width = 1300
        self.height = 750
        self.x = 30
        self.y = 40
        self.events = _FakeEvents()
        self.destroyed = False
        self.shown = 0
        self.hidden = 0
        self.restored_count = 0
        self.on_top = False
        self.minimized = False

    def show(self):
        self.shown += 1

    def hide(self):
        self.hidden += 1

    def restore(self):
        self.restored_count += 1

    def destroy(self):
        self.destroyed = True


class _FakeTray:
    instances: ClassVar[list] = []

    def __init__(self, title="CRK Wraith", icon=None, tooltip=None):
        self.title = title
        self.tooltip = tooltip
        self.handlers = {}
        self.state_fn = None
        self.hotkeys_enabled = True
        self.hotkeys_failed = []
        self.started = False
        self.stopped = False
        self.notes = []
        self.applied = []
        _FakeTray.instances.append(self)

    def set_handlers(self, on_open=None, on_toggle=None, on_pause=None, on_quit=None, on_routine=None,
                     on_finish=None):
        self.handlers = {"open": on_open, "toggle": on_toggle, "pause": on_pause, "quit": on_quit,
                         "routine": on_routine, "finish": on_finish}

    def set_state_fn(self, fn):
        self.state_fn = fn

    def apply(self, settings):
        self.applied.append(dict(settings))
        self.hotkeys_enabled = bool(settings.get("hotkeys", True))

    def start(self):
        self.started = True
        return True

    def stop(self):
        self.stopped = True

    def notify(self, title, body):
        self.notes.append((title, body))
        return True


def _run_desktop(monkeypatch, tmp_path, during=None, tray_factory=_FakeTray, state=None):
    """Run desktop.run_desktop with a fake webview; `during` runs while the window is open."""
    window = _FakeWindow()

    class FakeServer:
        url = "http://127.0.0.1:1/"

        def __init__(self, app):
            pass

        def start(self):
            return True

        def stop(self):
            pass

    def fake_create_window(*args, **kwargs):
        return window

    def fake_start(*args, **kwargs):
        if during is not None:
            tray_ctl = _FakeTray.instances[-1] if _FakeTray.instances else None
            during(window, state, tray_ctl)

    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(
        create_window=fake_create_window, start=fake_start))
    monkeypatch.setattr(desktop, "LocalServer", FakeServer)
    if state is None:
        state = AppState(tmp_path, demo=True)
    code = desktop.run_desktop(state, tray_factory=tray_factory)
    return code, window, state


def test_app_settings_defaults_normalise_and_round_trip(tmp_path):
    assert app_settings.load_app_settings(tmp_path) == app_settings.DEFAULTS
    assert app_settings.normalise({"close_to_tray": 0, "on_top": "yes", "junk": True}) == {
        "close_to_tray": False, "notify_run_end": True, "notify_sound": False, "hotkeys": True,
        "on_top": True, "connect_on_start": True, "auto_backup": False, "backup_keep": 5, "skipped_version": ""}
    assert app_settings.normalise(None) == app_settings.DEFAULTS
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "app.json").write_text("{not json", encoding="utf-8")
    assert app_settings.load_app_settings(tmp_path) == app_settings.DEFAULTS
    assert app_settings.save_app_settings(tmp_path, {"close_to_tray": False, "on_top": True}) is True
    loaded = app_settings.load_app_settings(tmp_path)
    assert loaded["close_to_tray"] is False and loaded["on_top"] is True and loaded["hotkeys"] is True
    assert not (tmp_path / "config" / "app.json.tmp").exists()
    assert app_settings.LABELS["close_to_tray"] == "close to tray"


def test_tray_pure_helpers():
    assert tray.supported() == (os.name == "nt")
    labels = [item["label"] for item in tray.menu_items(False, False)]
    assert labels == ["open CRK Wraith", "", "run routine once", "start engine", "pause", "finish run", "", "quit"]
    running = {item["id"]: item for item in tray.menu_items(True, True) if item["id"]}
    assert running[tray.MENU_TOGGLE]["label"] == "stop engine"
    assert running[tray.MENU_ROUTINE]["enabled"] is False
    assert running[tray.MENU_PAUSE]["label"] == "resume" and running[tray.MENU_PAUSE]["enabled"] is True
    idle = {item["id"]: item for item in tray.menu_items(False, False) if item["id"]}
    assert idle[tray.MENU_PAUSE]["enabled"] is False
    assert idle[tray.MENU_ROUTINE]["enabled"] is True
    assert tray.tooltip_text(False, False) == "CRK Wraith — idle"
    assert tray.tooltip_text(True, False, 12) == "CRK Wraith — running · 12 taps"
    assert tray.tooltip_text(True, True, 12) == "CRK Wraith — paused"
    assert tray.notify_text("stopped", "idle limit", 12, 30.4) == ("run finished", "idle limit · 12 taps · 30 s")
    assert tray.notify_text("failure_limit", "too many failures", 5, 0.0) == (
        "run stopped — too many failures", "too many failures · 5 taps")
    assert tray.notify_text("daily_goal", "daily tap goal reached (400/400 taps)", 400, 0.0) == (
        "daily goal reached", "daily tap goal reached (400/400 taps)")
    assert tray.notify_text("stopped", "", 0, 0.0) == ("run finished", "0 taps")
    text = tray.hotkey_text()
    assert "Ctrl+Alt+S" in text and "Ctrl+Alt+P" in text and "Ctrl+Alt+F" in text and "Ctrl+Alt+O" in text
    assert [item["name"] for item in tray.HOTKEYS] == ["start_stop", "pause", "show", "routine", "finish"]


@pytest.mark.skipif(os.name != "nt", reason="Windows only")
def test_tray_win32_structs_and_icon():
    import ctypes

    assert ctypes.sizeof(tray.NOTIFYICONDATAW) >= 900
    assert ctypes.sizeof(tray.WNDCLASSEXW) >= 48
    nid = tray.NOTIFYICONDATAW()
    nid.cbSize = ctypes.sizeof(tray.NOTIFYICONDATAW)
    nid.szTip = "CRK Wraith — idle"
    assert nid.szTip == "CRK Wraith — idle"
    path = tray.icon_path()
    assert path is not None and path.name == "icon.ico" and path.is_file()


def test_tray_start_returns_false_without_windows(monkeypatch):
    icon = tray.TrayIcon()
    monkeypatch.setattr(tray, "supported", lambda: False)
    assert icon.start() is False
    assert icon.notify("a", "b") is False
    icon.stop()
    icon.apply({"hotkeys": False})
    assert icon.hotkeys_enabled is False


def test_window_control_show_hide_on_top_quit():
    class Win:
        def __init__(self):
            self.calls = []
            self.on_top = False
            self.minimized = False

        def show(self):
            self.calls.append("show")

        def restore(self):
            self.calls.append("restore")

        def hide(self):
            self.calls.append("hide")

        def destroy(self):
            self.calls.append("destroy")

    win = Win()
    ctl = desktop.WindowControl(win)
    assert ctl.visible is True
    ctl.hide()
    assert ctl.visible is False and win.calls == ["hide"]
    ctl.show()
    assert ctl.visible is True and win.calls == ["hide", "show", "restore"]
    ctl.set_on_top(True)
    assert ctl.on_top is True and win.on_top is True
    win.minimized = True
    assert ctl.minimized() is True
    ctl.quit()
    assert ctl.quitting is True and win.calls[-1] == "destroy"
    bare = desktop.WindowControl(object())
    bare.show()
    bare.hide()
    bare.set_on_top(True)
    bare.quit()
    assert bare.visible is False and bare.minimized() is False and bare.quitting is True


def test_state_app_info_includes_desktop_settings(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        desk = state.app_info()["desktop"]
        assert desk["tray"] is False and desk["tray_available"] == tray.supported()
        assert desk["close_to_tray"] is True and desk["notify_run_end"] is True
        assert desk["hotkeys"] is True and desk["on_top"] is False
        assert desk["hotkeys_failed"] == [] and desk["window_open"] is False
        assert "Ctrl+Alt+S" in desk["hotkeys_text"]
    finally:
        state.shutdown()


def test_state_set_app_settings_route(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/app/settings", json={"close_to_tray": False})
        assert res.status_code == 200 and res.json()["desktop"]["close_to_tray"] is False
        saved = json.loads((tmp_path / "config" / "app.json").read_text(encoding="utf-8"))
        assert saved["close_to_tray"] is False and saved["notify_run_end"] is True
        assert any("close to tray off" in ev["text"] for ev in state.log.since(0)[1])
        res = client.post("/api/app/settings", json={"notify_run_end": False, "on_top": True})
        assert res.status_code == 200
        desk = res.json()["desktop"]
        assert desk["notify_run_end"] is False and desk["on_top"] is True and desk["close_to_tray"] is False
        assert client.post("/api/app/settings", json={}).status_code == 400
        assert client.post("/api/app/settings", json={"on_top": "maybe"}).status_code == 422
        assert client.post("/api/app/settings", json={"unknown": True}).status_code == 400
        again = AppState(tmp_path, demo=True)
        try:
            assert again.app_settings["on_top"] is True and again.app_settings["close_to_tray"] is False
        finally:
            again.shutdown()
    finally:
        state.shutdown()


def test_state_set_app_settings_applies_to_window_and_tray(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        class FakeWindowCtl:
            def __init__(self):
                self.on_top = []

            def set_on_top(self, value):
                self.on_top.append(value)

        class FakeTrayCtl:
            def __init__(self):
                self.applied = []
                self.hotkeys_failed = ["Ctrl+Alt+P"]

            def apply(self, settings):
                self.applied.append(dict(settings))

        state.window_ctl = FakeWindowCtl()
        state.tray_ctl = FakeTrayCtl()
        info = state.set_app_settings({"on_top": True, "hotkeys": False})
        assert state.window_ctl.on_top == [True]
        assert state.tray_ctl.applied[-1]["on_top"] is True and state.tray_ctl.applied[-1]["hotkeys"] is False
        assert info["desktop"]["on_top"] is True and info["desktop"]["hotkeys"] is False
        assert info["desktop"]["hotkeys_failed"] == ["Ctrl+Alt+P"]
        texts = [ev["text"] for ev in state.log.since(0)[1]]
        assert any("always on top on" in text for text in texts)
        assert any("global hotkeys off" in text for text in texts)
    finally:
        state.shutdown()


def test_open_data_folder_route(tmp_path, monkeypatch):
    import crkwraith.state as state_mod

    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/app/open-folder")
        assert res.status_code == 400 and "demo mode" in res.json()["detail"]
    finally:
        state.shutdown()
    opened = []
    real = AppState(tmp_path, demo=False)
    client = TestClient(create_app(real))
    try:
        monkeypatch.setattr(state_mod.os, "name", "nt", raising=False)
        monkeypatch.setattr(state_mod.os, "startfile", lambda path: opened.append(path), raising=False)
        res = client.post("/api/app/open-folder")
        assert res.status_code == 200 and res.json()["opened"] == str(tmp_path)
        assert opened == [str(tmp_path)]
        assert any("data folder opened" in ev["text"] for ev in real.log.since(0)[1])
    finally:
        real.shutdown()


def test_desktop_run_starts_tray_and_wires_callbacks(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    seen = {}

    def during(window, state, tray_ctl):
        seen["tray"] = tray_ctl
        seen["tray_active"] = state.tray_active
        seen["info"] = state.app_info()["desktop"]
        tray_ctl.handlers["open"]()
        seen["shown"] = window.shown
        tray_ctl.handlers["toggle"]()
        seen["running"] = state.engine.stats.running
        tray_ctl.handlers["pause"]()
        seen["paused"] = state.engine.stats.paused
        seen["state_running"] = tray_ctl.state_fn()
        tray_ctl.handlers["toggle"]()
        seen["stopped_running"] = state.engine.stats.running
        seen["state_idle"] = tray_ctl.state_fn()

    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during)
    assert code == 0
    tray_ctl = seen["tray"]
    assert tray_ctl is not None and tray_ctl.started and tray_ctl.stopped
    assert seen["tray_active"] is True and seen["info"]["tray"] is True
    assert seen["shown"] == 1
    assert seen["running"] is True and seen["paused"] is True
    assert seen["state_running"]["running"] is True and seen["state_running"]["paused"] is True
    assert seen["stopped_running"] is False and seen["state_idle"]["running"] is False
    assert state.tray_active is False and state.window_ctl is None and state.tray_ctl is None


def test_desktop_closing_to_tray_cancels_close_and_quit_destroys(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    seen = {}

    def during(window, state, tray_ctl):
        seen["closing"] = window.events.closing.fire()
        seen["hidden"] = window.hidden
        seen["visible"] = state.window_ctl.visible
        state.window_ctl.quit()
        seen["destroyed"] = window.destroyed
        seen["quitting"] = state.window_ctl.quitting
        seen["after_quit"] = window.events.closing.fire()

    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during)
    assert code == 0
    assert seen["closing"] == [False] and seen["hidden"] == 1 and seen["visible"] is False
    assert seen["destroyed"] is True and seen["quitting"] is True
    assert seen["after_quit"] == [None]


def test_desktop_closing_without_tray_or_setting_closes_the_window(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    seen = {}

    def during(window, state, tray_ctl):
        state.app_settings["close_to_tray"] = False
        seen["off"] = window.events.closing.fire()
        seen["hidden_off"] = window.hidden

    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during)
    assert code == 0
    assert seen["off"] == [None] and seen["hidden_off"] == 0

    class NoTray(_FakeTray):
        def start(self):
            self.started = True
            return False

    _FakeTray.instances.clear()
    seen2 = {}

    def during2(window, state, tray_ctl):
        seen2["active"] = state.tray_active
        seen2["closing"] = window.events.closing.fire()
        seen2["hidden"] = window.hidden

    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during2, tray_factory=NoTray)
    assert code == 0
    assert seen2["active"] is False and state.tray_active is False
    assert seen2["closing"] == [None] and seen2["hidden"] == 0


def test_desktop_run_end_notifies_only_when_hidden(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    seen = {}

    def during(window, state, tray_ctl):
        state._on_engine_event("started", "live run", 0, 0.0, False)
        state._on_engine_event("stopped", "idle limit", 12, 30.0, False)
        seen["visible_notes"] = list(tray_ctl.notes)
        state.window_ctl.hide()
        state._on_engine_event("stopped", "idle limit", 12, 30.0, False)
        seen["hidden_notes"] = list(tray_ctl.notes)
        state._on_engine_event("failure_limit", "too many failures", 5, 10.0, False)
        seen["failure_notes"] = list(tray_ctl.notes)
        state.app_settings["notify_run_end"] = False
        state._on_engine_event("stopped", "done", 1, 1.0, False)
        seen["off_notes"] = list(tray_ctl.notes)

    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during)
    assert code == 0
    assert seen["visible_notes"] == []
    assert seen["hidden_notes"] == [("run finished", "idle limit · 12 taps · 30 s")]
    assert seen["failure_notes"][-1] == ("run stopped — too many failures", "too many failures · 5 taps · 10 s")
    assert len(seen["off_notes"]) == len(seen["failure_notes"])


def test_desktop_skips_tray_in_demo_and_with_no_tray(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    code, window, state = _run_desktop(monkeypatch, tmp_path, tray_factory=None)
    assert code == 0 and _FakeTray.instances == [] and state.tray_active is False
    calls = []

    def factory(**kwargs):
        calls.append(kwargs)
        return _FakeTray(**kwargs)

    state2 = AppState(tmp_path, demo=False, no_tray=True)
    code, window, state2 = _run_desktop(monkeypatch, tmp_path, tray_factory=None, state=state2)
    assert code == 0 and calls == [] and state2.tray_active is False


def test_cli_no_tray_flag(tmp_path):
    parser = build_parser()
    assert parser.parse_args(["--no-tray"]).no_tray is True
    assert parser.parse_args([]).no_tray is False
    state = AppState(tmp_path, demo=True, no_tray=True)
    try:
        assert state.no_tray is True
    finally:
        state.shutdown()
    src = (ROOT / "crkwraith" / "cli.py").read_text(encoding="utf-8")
    assert '"--no-tray"' in src and "no_tray=args.no_tray" in src


def test_arena_and_guild_presets_load(tmp_path):
    arena = Config.load(ROOT / "presets" / "crk-arena.json")
    assert [a.name for a in arena.actions] == ["claim", "confirm", "ok", "arena", "refresh", "fight", "skip", "next"]
    assert arena.stop_template == "tickets-empty" and arena.quiet_template == "battle"
    assert arena.max_runtime_s == 300 and arena.idle_limit_ticks == 10
    assert arena.require_package == "com.devsisters.ck" and arena.schedule_enabled is False
    guild = Config.load(ROOT / "presets" / "crk-guild.json")
    assert [a.name for a in guild.actions] == ["claim", "confirm", "ok", "guild", "checkin", "battle", "start",
                                               "skip", "done"]
    assert guild.stop_template == "guild-done" and guild.quiet_template == "battle"
    assert guild.max_runtime_s == 300 and guild.idle_limit_ticks == 10
    state = AppState(tmp_path, demo=True)
    try:
        rows = {row["name"]: row for row in state.list_presets()}
        assert rows["crk-arena"]["actions"] == 8 and rows["crk-arena"]["source"] == "bundled"
        assert rows["crk-guild"]["actions"] == 9 and rows["crk-guild"]["source"] == "bundled"
        state.load_preset("crk-arena")
        assert [a.name for a in state.config.actions] == ["claim", "confirm", "ok", "arena", "refresh", "fight",
                                                          "skip", "next"]
        state.load_preset("crk-guild")
        assert state.config.stop_template == "guild-done"
    finally:
        state.shutdown()


def test_app_card_ui_hooks_round_194():
    html = _html()
    for hook in ('id="appTrayPill"', 'id="appCloseTray"', 'id="appNotify"', 'id="appHotkeys"', 'id="appOnTop"',
                 'id="appHotkeysHint"', 'id="btnOpenHome"', "close to tray", "notify when a run ends",
                 "global hotkeys", "always on top", "open data folder"):
        assert hook in html, hook
    js = _js()
    for hook in ("api('/api/app/settings'", "api('/api/app/open-folder'", "const APP_TOGGLES = [",
                 "close to tray", "run end notify", "global hotkeys", "always on top",
                 "in use by another app", "tray on", "tray off", "data folder opened"):
        assert hook in js, hook
    css = _css()
    layer = css[css.index("1.94.0: tray, hotkeys"):]
    for hook in (".app-toggles {", ".app-hint {", ".app-hint.warn {", ".app-actions {"):
        assert hook in layer, hook


def test_ui_check_covers_round_194():
    ui = _ui()
    for hook in (
        "app card shows the tray state (off in demo)",
        "desktop toggles start with the defaults",
        "close to tray toggle turns off",
        "close to tray toggle turns on",
        "always on top toggle turns on",
        "always on top toggle turns off",
        "app card lists the global hotkeys",
        "open data folder is refused in demo mode",
        "preset picker lists the bundled arena preset with its action count",
        "preset picker lists the bundled guild preset with its action count",
    ):
        assert hook in ui, hook


def test_research_note_exists():
    note = ROOT / "docs" / "research" / "round-1.94.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("cookierunkingdom.app", "reddit.com", "pywebview.flowrl.com", "learn.microsoft.com",
                   "github.com/ezurinho/vanta"):
        assert source in text, source


def test_version_and_docs_for_1_94_0():
    assert __version__ == "1.123.0"
    assert 'version = "1.123.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.94.0" in changelog and "Tray icon" in changelog and "Global hotkeys" in changelog
    assert "Arena and guild presets" in changelog
    assert BUNDLED[0]["version"] == "1.123.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.123.0", "1.122.0", "1.121.0", "1.120.0"]
    assert len(BUNDLED) == 12
    assert any(e["version"] == "1.77.0" for e in BUNDLED) and any(e["version"] == "1.74.0" for e in BUNDLED)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.123.0.exe" in readme
    assert "What 1.94.0 changes" in readme
    assert "docs/research/round-1.94.0.md" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.94.0" in agents
