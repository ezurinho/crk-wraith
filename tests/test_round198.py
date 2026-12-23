"""crk-wraith 1.98.0: tray and hotkey finish, schedule profile, dashboard p/f keys, connect on start."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from typing import ClassVar

from fastapi.testclient import TestClient

from crkwraith import __version__, app_settings, desktop, tray
from crkwraith.changelog import BUNDLED
from crkwraith.config import Config
from crkwraith.engine import EngineStats
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError

ROOT = Path(__file__).resolve().parent.parent


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


# -- tray and hotkey finish ------------------------------------------------


def test_tray_menu_has_finish_run():
    labels = [item["label"] for item in tray.menu_items(False, False)]
    assert labels == ["open CRK Wraith", "", "run routine once", "start engine", "pause", "finish run", "", "quit"]
    idle = {item["id"]: item for item in tray.menu_items(False, False) if item["id"]}
    assert idle[tray.MENU_FINISH]["enabled"] is False
    running = {item["id"]: item for item in tray.menu_items(True, False) if item["id"]}
    assert running[tray.MENU_FINISH]["label"] == "finish run" and running[tray.MENU_FINISH]["enabled"] is True
    finishing = {item["id"]: item for item in tray.menu_items(True, False, True) if item["id"]}
    assert finishing[tray.MENU_FINISH]["label"] == "cancel finish"
    assert finishing[tray.MENU_FINISH]["enabled"] is True


def test_tray_tooltip_shows_finishing():
    assert tray.tooltip_text(True, False, 12, finishing=True) == "CRK Wraith — finishing · 12 taps"
    assert tray.tooltip_text(True, False, 12, 40, 400, True) == "CRK Wraith — finishing · 12 taps · today 40/400"
    assert tray.tooltip_text(True, True, 12, finishing=True) == "CRK Wraith — paused"
    assert tray.tooltip_text(False, False, 12, finishing=True) == "CRK Wraith — idle"
    assert tray.tooltip_text(True, False, 12) == "CRK Wraith — running · 12 taps"


def test_tray_finish_hotkey_and_handlers():
    names = [item["name"] for item in tray.HOTKEYS]
    labels = {item["name"]: item["label"] for item in tray.HOTKEYS}
    assert names == ["start_stop", "pause", "show", "routine", "finish"]
    assert labels["finish"] == "Ctrl+Alt+F"
    text = tray.hotkey_text()
    assert "Ctrl+Alt+F finish" in text and "Ctrl+Alt+S" in text and "Ctrl+Alt+O" in text
    calls = []
    t = tray.TrayIcon.__new__(tray.TrayIcon)
    t.on_open = lambda: calls.append("open")
    t.on_toggle = lambda: calls.append("toggle")
    t.on_pause = lambda: calls.append("pause")
    t.on_routine = lambda: calls.append("routine")
    t.on_finish = lambda: calls.append("finish")
    t.on_quit = lambda: calls.append("quit")
    t._hotkey(5)
    t._hotkey(4)
    assert calls == ["finish", "routine"]
    icon = tray.TrayIcon()
    icon.set_handlers(on_finish=t.on_finish)
    assert icon.on_finish is t.on_finish


class _FakeEvent:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


class _FakeEvents:
    def __init__(self):
        self.resized = _FakeEvent()
        self.moved = _FakeEvent()
        self.closed = _FakeEvent()
        self.maximized = _FakeEvent()
        self.restored = _FakeEvent()
        self.closing = _FakeEvent()
        self.shown = _FakeEvent()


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
        self.icon = icon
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

    def start(self):
        self.started = True
        return True

    def stop(self):
        self.stopped = True

    def notify(self, title, body):
        self.notes.append((title, body))
        return True


def _run_desktop(monkeypatch, tmp_path, during=None):
    window = _FakeWindow()

    class FakeServer:
        url = "http://127.0.0.1:1/"

        def __init__(self, app):
            pass

        def start(self):
            return True

        def stop(self):
            pass

    state = AppState(tmp_path, demo=True)

    def fake_create_window(*args, **kwargs):
        return window

    def fake_start(*args, **kwargs):
        if during is not None:
            tray_ctl = _FakeTray.instances[-1] if _FakeTray.instances else None
            during(window, state, tray_ctl)

    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(
        create_window=fake_create_window, start=fake_start))
    monkeypatch.setattr(desktop, "LocalServer", FakeServer)
    code = desktop.run_desktop(state, tray_factory=_FakeTray)
    return code, window, state


def test_desktop_finish_handler_toggles_the_run(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    seen = {}

    def during(window, state, tray_ctl):
        state.engine_start(dry=True)
        seen["idle_state"] = tray_ctl.state_fn()
        tray_ctl.handlers["finish"]()
        seen["on"] = tray_ctl.state_fn()
        seen["finishing"] = state.engine.finishing
        tray_ctl.handlers["finish"]()
        seen["off"] = tray_ctl.state_fn()
        state.engine_stop()
        tray_ctl.handlers["finish"]()
        seen["stopped"] = tray_ctl.state_fn()

    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during)
    assert code == 0
    assert seen["idle_state"]["running"] is True and seen["idle_state"]["finishing"] is False
    assert seen["on"]["finishing"] is True and seen["finishing"] is True
    assert seen["off"]["finishing"] is False
    assert seen["stopped"]["running"] is False and seen["stopped"]["finishing"] is False
    assert any("finish requested — this run will stop on its own" in ev["text"]
               for ev in state.log.since(0)[1])


# -- schedule profile ------------------------------------------------------


def test_config_schedule_profile_round_trip():
    assert Config().schedule_profile == ""
    cfg = Config(schedule_profile="Morning Farm").normalised()
    assert cfg.schedule_profile == "morning-farm"
    assert Config(schedule_profile="  ").normalised().schedule_profile == ""
    assert Config(schedule_profile="!!!").normalised().schedule_profile == ""
    raw = cfg.to_json()
    assert raw["schedule_profile"] == "morning-farm"
    assert Config.from_json(raw).schedule_profile == "morning-farm"
    old = Config.from_json({k: v for k, v in raw.items() if k != "schedule_profile"})
    assert old.schedule_profile == ""


class _FakeEngine:
    def __init__(self) -> None:
        self.running_flag = False
        self.paused = False
        self.stats = EngineStats()
        self.reset_calls = 0

    @property
    def running(self) -> bool:
        return self.running_flag

    def start(self, dry: bool = False) -> bool:
        self.running_flag = True
        self.stats.running = True
        return True

    def stop(self, timeout: float = 4.0) -> None:
        self.running_flag = False
        self.stats.running = False

    def reset_state(self) -> None:
        self.reset_calls += 1

    def history(self) -> list[dict]:
        return []


def _schedule_state(tmp_path):
    state = AppState(tmp_path, demo=True)
    state.scheduler_stop()
    fake = _FakeEngine()
    state.engine = fake
    calls: list[int] = []

    def starter():
        calls.append(state.config.tick_ms)
        fake.running_flag = True
        fake.stats.running = True

    state.engine_run_routine = starter
    return state, fake, calls


def test_schedule_tick_loads_the_profile_and_keeps_schedule_settings(tmp_path):
    state, fake, calls = _schedule_state(tmp_path)
    try:
        state.set_config({**state.config_json(), "tick_ms": 333, "schedule_enabled": False,
                          "schedule_times": "", "schedule_days": "246", "schedule_max_runs": 0})
        state.save_profile("alt")
        state.set_config({**state.config_json(), "tick_ms": 555, "schedule_enabled": True,
                          "schedule_every_min": 5, "schedule_times": "09:00,21:30", "schedule_days": "135",
                          "schedule_max_runs": 3, "schedule_profile": "alt"})
        t0 = state._next_run_at
        assert t0 is not None
        res = state.schedule_tick(t0 + 0.1)
        assert len(calls) == 1 and calls[0] == 333
        assert fake.running is True and res["runs_done"] == 1
        cfg = state.config
        assert cfg.tick_ms == 333
        assert cfg.schedule_enabled is True and cfg.schedule_profile == "alt"
        assert cfg.schedule_times == "09:00,21:30" and cfg.schedule_days == "135"
        assert cfg.schedule_max_runs == 3 and cfg.schedule_every_min == 5
        texts = [ev["text"] for ev in state.log.since(0)[1]]
        assert any("schedule: profile alt loaded — " in t for t in texts), texts
        assert any("schedule: routine started" in t for t in texts), texts
        saved = Config.load(state.config_path)
        assert saved.tick_ms == 333 and saved.schedule_enabled is True and saved.schedule_profile == "alt"
    finally:
        state.shutdown()


def test_schedule_profile_missing_still_runs_with_the_current_config(tmp_path):
    state, fake, calls = _schedule_state(tmp_path)
    try:
        state.set_config({**state.config_json(), "tick_ms": 555, "schedule_enabled": True,
                          "schedule_every_min": 5, "schedule_profile": "ghost"})
        t0 = state._next_run_at
        state.schedule_tick(t0 + 0.1)
        assert len(calls) == 1 and calls[0] == 555 and fake.running is True
        assert state.config.tick_ms == 555 and state.config.schedule_profile == "ghost"
        texts = [ev["text"] for ev in state.log.since(0)[1]]
        assert any("schedule: profile ghost not loaded — no profile named ghost" in t for t in texts), texts
        assert any("schedule: routine started" in t for t in texts), texts
    finally:
        state.shutdown()


def test_schedule_profile_blank_keeps_the_current_config(tmp_path):
    state, fake, calls = _schedule_state(tmp_path)
    try:
        state.set_config({**state.config_json(), "tick_ms": 555, "schedule_enabled": True,
                          "schedule_every_min": 5, "schedule_profile": ""})
        t0 = state._next_run_at
        state.schedule_tick(t0 + 0.1)
        assert len(calls) == 1 and calls[0] == 555
        texts = [ev["text"] for ev in state.log.since(0)[1]]
        assert not any("schedule: profile" in t for t in texts), texts
    finally:
        state.shutdown()


# -- connect on start ------------------------------------------------------


def test_connect_on_start_setting_and_route(tmp_path):
    assert app_settings.DEFAULTS["connect_on_start"] is True
    assert app_settings.LABELS["connect_on_start"] == "connect on start"
    assert app_settings.normalise({"connect_on_start": 0})["connect_on_start"] is False
    assert app_settings.normalise({})["connect_on_start"] is True
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        info = client.get("/api/app").json()
        assert info["desktop"]["connect_on_start"] is True
        res = client.post("/api/app/settings", json={"connect_on_start": False})
        assert res.status_code == 200 and res.json()["desktop"]["connect_on_start"] is False
        saved = app_settings.load_app_settings(tmp_path)
        assert saved["connect_on_start"] is False
        assert any("connect on start off" in ev["text"] for ev in state.log.since(0)[1])
        again = client.post("/api/app/settings", json={"connect_on_start": True})
        assert again.status_code == 200 and again.json()["desktop"]["connect_on_start"] is True
        assert any("connect on start on" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_state_auto_connect_never_raises(tmp_path):
    demo = AppState(tmp_path, demo=True)
    try:
        assert demo.auto_connect() is False
    finally:
        demo.shutdown()
    state = AppState(tmp_path)
    try:
        state._mumu_port = lambda: None

        def boom(port=None):
            raise StateError("adb not found — install MuMu or set CRK_WRAITH_ADB")

        state.connect = boom
        assert state.auto_connect() is False
        assert any("auto connect failed: adb not found" in ev["text"] for ev in state.log.since(0)[1])
        state.connect = lambda port=None: {"connected": True}
        assert state.auto_connect() is True
    finally:
        state.shutdown()


def test_cli_starts_background_autoconnect_when_enabled():
    cli = (ROOT / "crkwraith" / "cli.py").read_text(encoding="utf-8")
    assert 'state.app_settings.get("connect_on_start", True)' in cli
    assert 'name="crk-autoconnect"' in cli
    assert "target=state.auto_connect" in cli
    assert "if args.autoconnect and not state.demo:" in cli


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_198():
    html = _html()
    for hook in ('id="appConnect"', "connect on start", 'id="cfgScheduleProfile"',
                 "Profile for scheduled runs", "Ctrl+Alt+F finish"):
        assert hook in html, hook
    js = _js()
    for hook in (
        "['#appConnect', 'connect_on_start', 'connect on start']",
        "['#appConnect', 'connect_on_start']",
        "function renderScheduleProfiles(profiles)",
        "renderScheduleProfiles(state.snapshot ? state.snapshot.profiles : []);",
        "state.draft.schedule_profile = ev.target.value;",
        "$('#cfgScheduleProfile').value = cfg.schedule_profile || '';",
        "['p', 'pause or resume the engine']",
        "['f', 'finish this run (stop after it ends)']",
        "if (ev.key === 'p') {",
        "if (ev.key === 'f') {",
        "const btn = $('#btnPause');",
        "const btn = $('#btnFinish');",
        "if (btn && !btn.disabled && btn.offsetParent) btn.click();",
        "Ctrl+Alt+F finish",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    assert "#view-control { overflow-anchor: none; }" in css


def test_ui_check_covers_round_198():
    ui = _ui()
    for hook in (
        "connect on start starts on",
        "connect on start toggle turns off",
        "connect on start toggle turns on",
        "app card lists the finish hotkey",
        "schedule profile select lists the saved profile",
        "schedule profile saves in the config",
        "schedule profile clears back to the current config",
        "deleting a profile removes it from the schedule select",
        "the f key toggles finish",
        "the p key pauses and resumes",
        "shortcut panel lists every hotkey in order",
        "what's new keeps the page at the top",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_98_0():
    assert __version__ == "1.104.0"
    assert 'version = "1.104.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.98.0" in changelog and "Tray and hotkey finish" in changelog
    assert "Schedule profile" in changelog and "Connect on start" in changelog
    assert BUNDLED[0]["version"] == "1.104.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.104.0", "1.103.0", "1.102.0", "1.101.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.91.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.98.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("hub.cookierun-kingdom.com", "github.com/Fluffer/AutoClicker", "learn.microsoft.com",
                   "store.steampowered.com"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.104.0.exe" in readme
    assert "What 1.98.0 changes" in readme
    assert "docs/research/round-1.98.0.md" in readme
    assert "schedule_profile" in readme and "connect_on_start" in readme and "Ctrl+Alt+F" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.98.0" in agents
