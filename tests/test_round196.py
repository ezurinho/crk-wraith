"""crk-wraith 1.96.0: start delay, launch game on start, run end sound,
skip this version, Ctrl+Alt+R run routine hotkey and today's taps in the tray tooltip."""

from __future__ import annotations

import sys
import time
import types
from pathlib import Path
from typing import ClassVar

from fastapi.testclient import TestClient

import crkwraith.server as server_mod
from crkwraith import __version__, app_settings, desktop, tray
from crkwraith import updater as up
from crkwraith.adb import AdbError
from crkwraith.changelog import BUNDLED
from crkwraith.config import Config
from crkwraith.demo import DemoDevice
from crkwraith.engine import Engine, FrameHub
from crkwraith.events import EventLog
from crkwraith.server import create_app
from crkwraith.state import AppState
from crkwraith.templates import TemplateStore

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


def _run_desktop(monkeypatch, tmp_path, during=None, tray_factory=_FakeTray, state=None):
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


class _FakeLog:
    def __init__(self):
        self.lines: list[str] = []

    def info(self, text):
        self.lines.append(str(text))

    def warn(self, text):
        self.lines.append(str(text))


class _FakeEngine:
    def __init__(self, running: bool = False):
        self.running = running


class _FakeFullAuto:
    def status(self):
        return {"active": False}


class _FakeState:
    def __init__(self, home: Path):
        self.home = Path(home)
        self.log = _FakeLog()
        self.engine = _FakeEngine()
        self.fullauto = _FakeFullAuto()


def _demo_engine(tmp_path, delay) -> tuple[Engine, EventLog]:
    device = DemoDevice()
    store = TemplateStore(tmp_path / "templates")
    log = EventLog()
    cfg = Config(start_delay_s=delay, tick_ms=150, actions=[])
    return Engine(FrameHub(device), store, log, lambda: cfg), log


def test_config_start_delay_and_launch_on_start_round_trip():
    cfg = Config.from_json({"start_delay_s": 5, "launch_on_start": True, "actions": []})
    assert cfg.start_delay_s == 5 and cfg.launch_on_start is True
    raw = cfg.to_json()
    assert raw["start_delay_s"] == 5 and raw["launch_on_start"] is True
    assert Config.from_json(raw).start_delay_s == 5 and Config.from_json(raw).launch_on_start is True
    assert Config(start_delay_s=99).normalised().start_delay_s == 30
    assert Config(start_delay_s=-5).normalised().start_delay_s == 0
    assert Config(start_delay_s="junk").normalised().start_delay_s == 0
    assert Config().normalised().launch_on_start is False
    old = Config.from_json({"tick_ms": 700, "actions": []})
    assert old.start_delay_s == 0 and old.launch_on_start is False


def test_engine_waits_the_start_delay_before_the_first_tick(tmp_path):
    engine, log = _demo_engine(tmp_path, 0.4)
    assert engine.start(dry=True)
    try:
        time.sleep(0.15)
        stats = engine.stats.to_json()
        assert stats["running"] is True and stats["starting_in"] >= 1 and stats["ticks"] == 0
        texts = [ev["text"] for ev in log.since(0)[1]]
        assert any("starting in 1 s" in text and "get the game in front" in text for text in texts)
        deadline = time.time() + 3.0
        while time.time() < deadline and engine.stats.ticks == 0:
            time.sleep(0.05)
        assert engine.stats.ticks > 0 and engine.stats.starting_in == 0
        texts = [ev["text"] for ev in log.since(0)[1]]
        assert any("start delay over" in text for text in texts)
    finally:
        engine.stop()


def test_engine_stop_cancels_the_start_delay(tmp_path):
    engine, log = _demo_engine(tmp_path, 5)
    assert engine.start(dry=True)
    time.sleep(0.15)
    assert engine.stats.starting_in >= 1 and engine.stats.ticks == 0
    started = time.monotonic()
    engine.stop(timeout=2.0)
    assert not engine.running and engine.stats.starting_in == 0 and engine.stats.ticks == 0
    assert time.monotonic() - started < 1.5
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert any("engine stopped" in text for text in texts)


def test_engine_start_launches_the_game_when_told(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.config.launch_on_start = True
        engine = state.engine_start(dry=True)
        state.engine_stop()
        assert engine["running"] is True
        assert state.device.launched == 1
        assert any("game launched (com.devsisters.ck)" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_engine_start_skips_the_launch_when_toggle_is_off(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.engine_start(dry=True)
        state.engine_stop()
        assert state.device.launched == 0
        assert not any("game launched" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_launch_failure_does_not_block_the_start(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.config.launch_on_start = True

        def boom(*_args, **_kwargs):
            raise AdbError("adb monkey failed: offline")

        state.device.launch_game = boom
        engine = state.engine_start(dry=True)
        state.engine_stop()
        assert engine["running"] is True
        assert any("could not open the game before start" in ev["text"]
                   for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_engine_run_routine_launches_the_game_before_the_run(tmp_path):
    state = AppState(tmp_path, routine=True)
    try:
        state.config.launch_on_start = True
        state.engine_run_routine()
        state.engine_stop()
        assert state.device.launched == 1
        assert any("game launched (com.devsisters.ck)" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_app_settings_sound_and_skipped_version(tmp_path):
    assert app_settings.DEFAULTS["notify_sound"] is False and app_settings.DEFAULTS["skipped_version"] == ""
    assert app_settings.LABELS["notify_sound"] == "run end sound"
    assert app_settings.normalise({"notify_sound": 1, "skipped_version": " 9.9.9 "})["notify_sound"] is True
    assert app_settings.normalise({"skipped_version": " 9.9.9 "})["skipped_version"] == "9.9.9"
    assert app_settings.normalise({"skipped_version": "bad"})["skipped_version"] == ""
    assert app_settings.normalise({"skipped_version": "1.2"})["skipped_version"] == ""
    assert app_settings.clean_version(" 1.96.1 ") == "1.96.1" and app_settings.clean_version(None) == ""
    assert app_settings.save_app_settings(tmp_path, {"notify_sound": True, "skipped_version": "9.9.9"}) is True
    loaded = app_settings.load_app_settings(tmp_path)
    assert loaded["notify_sound"] is True and loaded["skipped_version"] == "9.9.9"
    assert not (tmp_path / "config" / "app.json.tmp").exists()


def test_state_set_app_settings_skipped_version_and_sound(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        info = state.set_app_settings({"skipped_version": "9.9.9"})
        assert info["desktop"]["skipped_version"] == "9.9.9"
        assert app_settings.load_app_settings(tmp_path)["skipped_version"] == "9.9.9"
        texts = [ev["text"] for ev in state.log.since(0)[1]]
        assert any("update v9.9.9 skipped" in text for text in texts)
        info = state.set_app_settings({"skipped_version": "junk"})
        assert info["desktop"]["skipped_version"] == ""
        texts = [ev["text"] for ev in state.log.since(0)[1]]
        assert any("skipped update cleared" in text for text in texts)
        info = state.set_app_settings({"notify_sound": True})
        assert info["desktop"]["notify_sound"] is True
        assert any("run end sound on" in ev["text"] for ev in state.log.since(0)[1])
        client = TestClient(create_app(state))
        res = client.post("/api/app/settings", json={"notify_sound": False, "skipped_version": "9.9.9"})
        assert res.status_code == 200
        desk = res.json()["desktop"]
        assert desk["notify_sound"] is False and desk["skipped_version"] == "9.9.9"
        try:
            state.set_app_settings({"junk": True})
            raise AssertionError("expected StateError")
        except Exception as exc:  # StateError
            assert "no app settings to change" in str(exc)
    finally:
        state.shutdown()


def test_update_route_reports_skipped_version(tmp_path, monkeypatch):
    state = AppState(tmp_path, demo=True)
    monkeypatch.setattr(server_mod, "update_info", lambda check=False, use_cache=False: {
        "version": __version__, "changelog": [], "latest": "9.9.9", "update_available": True,
        "url": "", "checked": True, "error": ""})
    client = TestClient(create_app(state))
    try:
        body = client.get("/api/update").json()
        assert body["skipped"] is False and body["skipped_version"] == ""
        state.set_app_settings({"skipped_version": "9.9.9"})
        body = client.get("/api/update").json()
        assert body["skipped"] is True and body["skipped_version"] == "9.9.9"
        state.set_app_settings({"skipped_version": ""})
        body = client.get("/api/update").json()
        assert body["skipped"] is False
    finally:
        state.shutdown()


def test_updater_auto_loop_skips_a_skipped_version(tmp_path, monkeypatch):
    state = _FakeState(tmp_path)
    app_settings.save_app_settings(tmp_path, {"skipped_version": "9.9.9"})
    updater = up.Updater(state, mode="source", auto=True, first_delay=0.01, every=0.05, program=tmp_path)
    calls = []

    def fake_update_info(check=False, use_cache=False):
        return {"ok": True, "update_available": True, "latest": "9.9.9", "error": ""}

    def fake_install(info):
        calls.append(info["latest"])
        return {"ok": True}

    monkeypatch.setattr(up, "update_info", fake_update_info)
    monkeypatch.setattr(updater, "install", fake_install)
    updater.start()
    deadline = time.time() + 2.0
    while time.time() < deadline and not any("skipped" in line for line in state.log.lines):
        time.sleep(0.02)
    updater.stop()
    assert calls == []
    assert any("update: v9.9.9 skipped" in line for line in state.log.lines)


def test_updater_auto_loop_installs_when_not_skipped(tmp_path, monkeypatch):
    state = _FakeState(tmp_path)
    app_settings.save_app_settings(tmp_path, {"skipped_version": "1.0.0"})
    updater = up.Updater(state, mode="source", auto=True, first_delay=0.01, every=0.05, program=tmp_path)
    calls = []

    def fake_update_info(check=False, use_cache=False):
        return {"ok": True, "update_available": True, "latest": "9.9.9", "error": ""}

    def fake_install(info):
        calls.append(info["latest"])
        return {"ok": True}

    monkeypatch.setattr(up, "update_info", fake_update_info)
    monkeypatch.setattr(updater, "install", fake_install)
    updater.start()
    deadline = time.time() + 2.0
    while time.time() < deadline and not calls:
        time.sleep(0.02)
    updater.stop()
    assert calls == ["9.9.9"]


def test_tray_routine_hotkey_and_tooltip_today():
    names = [item["name"] for item in tray.HOTKEYS]
    labels = {item["name"]: item["label"] for item in tray.HOTKEYS}
    assert names == ["start_stop", "pause", "show", "routine", "finish"] and labels["routine"] == "Ctrl+Alt+R"
    assert labels["finish"] == "Ctrl+Alt+F"
    text = tray.hotkey_text()
    assert "Ctrl+Alt+R run routine" in text and "Ctrl+Alt+S" in text and "Ctrl+Alt+O" in text
    assert tray.tooltip_text(False, False, 0, 120, 400) == "CRK Wraith — idle · today 120/400"
    assert tray.tooltip_text(True, False, 12, 40, 0) == "CRK Wraith — running · 12 taps · today 40"
    assert tray.tooltip_text(True, True, 12, 5, 400) == "CRK Wraith — paused · today 5/400"
    assert tray.tooltip_text(False, False) == "CRK Wraith — idle"
    assert tray.tooltip_text(True, False, 12) == "CRK Wraith — running · 12 taps"


def test_tray_hotkey_dispatch_runs_the_routine():
    calls = []
    t = tray.TrayIcon.__new__(tray.TrayIcon)
    t.on_open = lambda: calls.append("open")
    t.on_toggle = lambda: calls.append("toggle")
    t.on_pause = lambda: calls.append("pause")
    t.on_routine = lambda: calls.append("routine")
    t.on_quit = lambda: calls.append("quit")
    t._hotkey(4)
    t._hotkey(1)
    assert calls == ["routine", "toggle"]


def test_desktop_sound_beeps_only_when_enabled_hidden_and_not_demo(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    beeps = []
    monkeypatch.setattr(desktop, "beep", lambda: beeps.append(1) or True)
    seen = {}

    def during(window, state, tray_ctl):
        state.app_settings["notify_sound"] = True
        state._on_engine_event("stopped", "idle limit", 12, 30.0, False)
        seen["visible"] = list(beeps)
        state.window_ctl.hide()
        state._on_engine_event("stopped", "idle limit", 12, 30.0, False)
        seen["hidden"] = list(beeps)
        state.app_settings["notify_sound"] = False
        state._on_engine_event("failure_limit", "too many failures", 5, 1.0, False)
        seen["off"] = list(beeps)

    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during, state=AppState(tmp_path))
    assert code == 0
    assert seen["visible"] == [] and seen["hidden"] == [1] and seen["off"] == [1]


def test_desktop_demo_mode_never_beeps(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    beeps = []
    monkeypatch.setattr(desktop, "beep", lambda: beeps.append(1) or True)
    seen = {}

    def during(window, state, tray_ctl):
        state.app_settings["notify_sound"] = True
        state.window_ctl.hide()
        state._on_engine_event("stopped", "idle limit", 12, 30.0, False)
        seen["notes"] = list(tray_ctl.notes)

    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during)
    assert code == 0 and beeps == []
    assert len(seen["notes"]) == 1


def test_desktop_engine_state_reports_today_and_goal(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    seen = {}

    def during(window, state, tray_ctl):
        state.config.daily_tap_goal = 400
        seen["state"] = tray_ctl.state_fn()

    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during)
    assert code == 0
    assert seen["state"]["today"] == 0 and seen["state"]["goal"] == 400
    assert seen["state"]["running"] is False and seen["state"]["taps"] == 0


def test_start_delay_and_skip_update_ui_hooks():
    html = _html()
    for hook in ('id="cfgStartDelay"', 'id="cfgLaunchOnStart"', 'id="appSound"', 'id="btnUpdateSkip"',
                 "Start delay", "launch game on start", "sound when a run ends",
                 "Ctrl+Alt+R run routine"):
        assert hook in html, hook
    js = _js()
    for hook in ("starting in ${Number(eng.starting_in)} s", "state.draft.start_delay_s",
                 "state.draft.launch_on_start", "['#appSound', 'notify_sound', 'run end sound']",
                 "body: { skipped_version: skipping ? latest : '' }",
                 "v${latest} skipped", "v${latest} shows again",
                 "skipBtn.textContent = info.skipped ? 'unskip' : 'skip'",
                 "you skipped v${info.latest}", "(skipped)"):
        assert hook in js, hook
    css = _css()
    layer = css[css.index("1.96.0: start delay"):]
    for hook in (".update-apply { flex-wrap: wrap; }", ".update-apply-text { flex: 1 1 140px;",
                 ".update-panel { position: fixed; left: 10px; right: 10px;", ".shortcut-panel { width: auto; }"):
        assert hook in layer, hook


def test_ui_check_covers_round_196():
    ui = _ui()
    for hook in (
        "update panel offers skip for a newer release",
        "skip remembers the version and offers unskip",
        "unskip shows the newer release again",
        "app card lists the routine hotkey",
        "run end sound starts off",
        "run end sound toggle turns on",
        "run end sound toggle turns off",
        "start delay and launch game on start save in the config",
        "start delay shows the countdown in the pill, transport bar and engine card",
        "engine waits before the first tick during the start delay",
        "start delay ends and the engine runs the first tick",
        "launch game on start opens the game before the engine starts",
        "start delay logs the countdown and the first tick",
        "start delay and launch game on start go back off",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_96_0():
    assert __version__ == "1.107.0"
    assert 'version = "1.107.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.96.0" in changelog and "Start delay" in changelog and "Skip this version" in changelog
    assert "Sound when a run ends" in changelog and "Ctrl+Alt+R" in changelog
    assert BUNDLED[0]["version"] == "1.107.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.107.0", "1.106.0", "1.105.0", "1.104.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.89.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.96.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("gamertagmythras.com", "mumuplayer.com", "support.microsoft.com",
                   "learn.microsoft.com", "sourceforge.net", "stackoverflow.com"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.107.0.exe" in readme
    assert "What 1.96.0 changes" in readme
    assert "docs/research/round-1.96.0.md" in readme
    assert "start_delay_s" in readme and "launch_on_start" in readme and "skipped_version" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.96.0" in agents
