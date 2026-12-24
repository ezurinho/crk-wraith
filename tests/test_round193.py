"""crk-wraith 1.93.0: desktop app by default, app icon, single instance, window memory,
start with Windows, startup error box, App card, sixteen dailies and the collect preset."""

from __future__ import annotations

import builtins
import json
import os
import sys
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__, autostart, desktop, single_instance, window_state
from crkwraith.changelog import BUNDLED
from crkwraith.cli import build_parser, desktop_available
from crkwraith.config import Config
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


def test_autostart_launch_command_and_memory_backend():
    assert autostart.launch_command("C:\\Apps\\CRK Wraith.exe") == '"C:\\Apps\\CRK Wraith.exe" --background'
    backend = autostart.MemoryBackend()
    assert autostart.supported(backend) is True
    assert autostart.is_enabled(backend) is False
    assert autostart.set_enabled(True, backend) is True
    assert autostart.is_enabled(backend) is True
    assert "--background" in (backend.read() or "")
    assert autostart.set_enabled(False, backend) is True
    assert autostart.is_enabled(backend) is False
    assert autostart.supported(None) == (os.name == "nt")


def test_autostart_frozen_and_source_commands(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "C:\\Program Files\\CRK Wraith\\CRK Wraith.exe")
    assert autostart.launch_command() == '"C:\\Program Files\\CRK Wraith\\CRK Wraith.exe" --background'
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr(sys, "executable", "C:\\Python312\\python.exe")
    command = autostart.launch_command()
    assert command.endswith("--background") and ("run.py" in command or "-m crkwraith" in command)


def test_autostart_set_enabled_fails_closed():
    class BrokenWrite:
        def read(self):
            return None

        def write(self, value):
            raise OSError("denied")

        def delete(self):
            return None

    class SilentWrite:
        def read(self):
            return None

        def write(self, value):
            return None

        def delete(self):
            return None

    assert autostart.set_enabled(True, BrokenWrite()) is False
    assert autostart.set_enabled(True, SilentWrite()) is False
    assert autostart.set_enabled(False, SilentWrite()) is True


def test_window_state_defaults_clamp_and_round_trip(tmp_path):
    assert window_state.load_window_state(tmp_path) == window_state.DEFAULTS
    assert window_state.save_window_state(tmp_path, {"width": 1200, "height": 700, "x": 10, "y": 20,
                                                     "maximized": False}) is True
    assert window_state.load_window_state(tmp_path) == {"width": 1200, "height": 700, "x": 10, "y": 20,
                                                        "maximized": False}
    assert not (tmp_path / "config" / "window.json.tmp").exists()
    clean = window_state.normalise({"width": 100, "height": 99999, "x": "bad", "y": -99999, "maximized": 1})
    assert clean == {"width": 960, "height": 10000, "x": None, "y": -10000, "maximized": True}
    (tmp_path / "config" / "window.json").write_text("{not json", encoding="utf-8")
    assert window_state.load_window_state(tmp_path) == window_state.DEFAULTS


def test_single_instance_file_lock(tmp_path):
    first = single_instance.SingleInstance(tmp_path, use_mutex=False)
    second = single_instance.SingleInstance(tmp_path, use_mutex=False)
    assert first.acquire() is True
    assert second.acquire() is False
    first.release()
    assert second.acquire() is True
    second.release()
    lock = tmp_path / "reports" / "app.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("999999", encoding="ascii")
    third = single_instance.SingleInstance(tmp_path, use_mutex=False)
    assert third.acquire() is True
    third.release()
    lock.write_text("not-a-pid", encoding="ascii")
    fourth = single_instance.SingleInstance(tmp_path, use_mutex=False)
    assert fourth.acquire() is True
    fourth.release()
    assert not lock.exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows mutex")
def test_single_instance_mutex_on_windows(tmp_path):
    name = "Local\\CRK-Wraith-Test-" + os.urandom(6).hex()
    first = single_instance.SingleInstance(tmp_path, name=name, use_mutex=True)
    second = single_instance.SingleInstance(tmp_path, name=name, use_mutex=True)
    assert first.acquire() is True
    assert second.acquire() is False
    first.release()
    third = single_instance.SingleInstance(tmp_path, name=name, use_mutex=True)
    assert third.acquire() is True
    third.release()


class _FakeEvent:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def fire(self):
        for handler in list(self.handlers):
            handler()


class _FakeEvents:
    def __init__(self):
        self.resized = _FakeEvent()
        self.moved = _FakeEvent()
        self.closed = _FakeEvent()
        self.maximized = _FakeEvent()
        self.restored = _FakeEvent()


class _FakeWindow:
    def __init__(self):
        self.width = 1300
        self.height = 750
        self.x = 30
        self.y = 40
        self.events = _FakeEvents()
        self.destroyed = False

    def destroy(self):
        self.destroyed = True


def test_desktop_run_restores_and_saves_window_state(monkeypatch, tmp_path):
    window = _FakeWindow()
    captured = {}

    class FakeServer:
        url = "http://127.0.0.1:1/"

        def __init__(self, app):
            self.stopped = False

        def start(self):
            return True

        def stop(self):
            self.stopped = True

    def fake_create_window(*args, **kwargs):
        captured.update(kwargs)
        return window

    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(
        create_window=fake_create_window, start=lambda: None))
    monkeypatch.setattr(desktop, "LocalServer", FakeServer)
    window_state.save_window_state(tmp_path, {"width": 1200, "height": 700, "x": 10, "y": 20, "maximized": False})
    state = AppState(tmp_path, demo=True)
    try:
        code = desktop.run_desktop(state)
    finally:
        state.shutdown()
    assert code == 0
    assert captured["width"] == 1200 and captured["height"] == 700
    assert captured["x"] == 10 and captured["y"] == 20
    assert captured["minimized"] is False and captured["maximized"] is False
    window.events.closed.fire()
    saved = window_state.load_window_state(tmp_path)
    assert saved["width"] == 1300 and saved["height"] == 750 and saved["x"] == 30 and saved["y"] == 40
    window.events.maximized.fire()
    assert window_state.load_window_state(tmp_path)["maximized"] is True
    window.events.restored.fire()
    assert window_state.load_window_state(tmp_path)["maximized"] is False


def test_desktop_second_launch_wakes_the_open_window(monkeypatch, tmp_path):
    calls = []

    class BusyInstance:
        def __init__(self, home):
            self.home = home

        def acquire(self):
            return False

        def release(self):
            return None

    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(
        create_window=lambda *a, **k: None, start=lambda: None))
    monkeypatch.setattr(desktop, "SingleInstance", BusyInstance)
    monkeypatch.setattr(desktop, "wake_window", lambda title=desktop.APP_TITLE: calls.append(title) or True)
    state = AppState(tmp_path, demo=True)
    try:
        assert desktop.run_desktop(state) == 0
        assert calls == [desktop.APP_TITLE]
        state.background = True
        assert desktop.run_desktop(state) == 0
        assert calls == [desktop.APP_TITLE]
    finally:
        state.shutdown()


def test_desktop_startup_error_log_and_box(monkeypatch, tmp_path):
    shown = []
    monkeypatch.setattr(desktop, "frozen", lambda: True)
    monkeypatch.setattr(desktop, "show_error_box", lambda message, title=desktop.APP_TITLE: shown.append(message) or True)
    path = desktop.report_startup_error(RuntimeError("boom"), tmp_path)
    assert Path(path).is_file() and "boom" in Path(path).read_text(encoding="utf-8")
    assert len(shown) == 1 and "CRK Wraith could not open." in shown[0] and "boom" in shown[0]
    assert str(tmp_path) in shown[0]
    monkeypatch.setattr(desktop, "frozen", lambda: False)
    desktop.report_startup_error(RuntimeError("quiet"), tmp_path)
    assert len(shown) == 1


def test_desktop_main_reports_startup_error(monkeypatch):
    import crkwraith.cli as cli

    seen = []

    def fake_cli(args):
        seen.append(list(args))
        raise RuntimeError("no webview")

    monkeypatch.setattr(cli, "main", fake_cli)
    monkeypatch.setattr(desktop, "report_startup_error", lambda exc, home=None: seen.append(str(exc)) or "")
    assert desktop.main([]) == 1
    assert "--desktop" in seen[0] and "no webview" in seen[1]
    seen.clear()
    assert desktop.main(["--web"]) == 1
    assert "--desktop" not in seen[0] and "--web" in seen[0]


def test_cli_defaults_to_desktop_when_webview_is_available(monkeypatch):
    parser = build_parser()
    assert parser.parse_args(["--web"]).web is True
    assert parser.parse_args(["--background"]).background is True
    assert parser.parse_args([]).desktop is False
    real_import = builtins.__import__

    def no_webview(name, *args, **kwargs):
        if name == "webview":
            raise ImportError("no webview")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_webview)
    assert desktop_available() is False
    monkeypatch.setattr(builtins, "__import__", lambda name, *a, **k: types.SimpleNamespace() if name == "webview" else real_import(name, *a, **k))
    assert desktop_available() is True
    src = (ROOT / "crkwraith" / "cli.py").read_text(encoding="utf-8")
    for hook in ("--web", "--background", "desktop_available()", "use_desktop = desktop_available()",
                 "desktop=use_desktop, background=args.background", "if use_desktop:"):
        assert hook in src, hook


def test_state_app_info_and_autostart_route(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        info = client.get("/api/app").json()
        assert info["version"] == __version__ == "1.107.0"
        assert info["mode"] == "demo" and info["home"] == str(tmp_path)
        assert info["autostart"]["enabled"] is False and info["autostart"]["supported"] is True
        assert "--background" in info["autostart"]["command"]
        assert info["window"] == {"width": 1360, "height": 860, "x": None, "y": None, "maximized": False}
        res = client.post("/api/app/autostart", json={"enabled": True})
        assert res.status_code == 200 and res.json()["autostart"]["enabled"] is True
        assert any("start with Windows on" in ev["text"] for ev in state.log.since(0)[1])
        res = client.post("/api/app/autostart", json={"enabled": False})
        assert res.status_code == 200 and res.json()["autostart"]["enabled"] is False
        assert any("start with Windows off" in ev["text"] for ev in state.log.since(0)[1])
        assert client.post("/api/app/autostart", json={"enabled": "maybe"}).status_code == 422

        class Broken:
            def read(self):
                return None

            def write(self, value):
                raise OSError("denied")

            def delete(self):
                return None

        state._autostart_backend = Broken()
        res = client.post("/api/app/autostart", json={"enabled": True})
        assert res.status_code == 400 and "could not change start with Windows" in res.json()["detail"]
        monkeypatch_supported = autostart.supported
        autostart.supported = lambda backend=None: False
        try:
            with pytest.raises(StateError):
                state.set_autostart(True)
        finally:
            autostart.supported = monkeypatch_supported
    finally:
        state.shutdown()


def test_app_card_ui_hooks():
    html = _html()
    for hook in ('id="appCard"', 'id="appVersion"', 'id="appModePill"', 'id="appHome"', 'id="appWindow"',
                 'id="appAutostart"', "start with Windows"):
        assert hook in html, hook
    js = _js()
    for hook in ("function paintAppInfo(info)", "async function loadAppInfo()", "api('/api/app')",
                 "api('/api/app/autostart'", "start with Windows on", "start with Windows off",
                 "loadAppInfo();"):
        assert hook in js, hook
    css = _css()
    layer = css[css.index("1.93.0: app card"):]
    for hook in (".app-rows {", ".app-row {", ".app-label {", ".app-val {"):
        assert hook in layer, hook


def test_daily_checklist_has_sixteen_items_with_bounties_and_wishes():
    js = _js()
    start = js.index("const DAILY_ITEMS = [")
    end = js.index("];", start)
    block = js[start:end]
    items = [line.strip() for line in block.splitlines() if line.strip().startswith("['")]
    assert len(items) == 18, items
    order = [item.split("'")[1] for item in items]
    assert order == ["login", "energy", "quests", "pass", "shop", "gifts", "wafflephone", "workshop", "guild", "arena",
                     "battle", "alliance", "event", "fountain", "balloon", "bounties", "super", "wishes"]
    assert "['bounties', 'daily bounties']," in block and "['wishes', 'wish tree']," in block
    assert "['wafflephone', 'wafflephone daily gifts']," in block
    assert "['workshop', 'gift workshop crafts']," in block
    assert 'id="dailyPill">0/18<' in _html()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "eighteen Cookie Run: Kingdom dailies" in readme
    assert "daily bounties" in readme and "wish tree" in readme


def test_today_goal_pct_keeps_small_progress_visible(tmp_path):
    import time

    state = AppState(tmp_path, demo=True)
    try:
        state.config.daily_tap_goal = 400
        now = time.time()
        state.engine._history.append({"started_at": now - 10, "ended_at": now, "taps": 2, "failures": 0})
        summary = state._today_summary()
        assert summary["taps"] == 2 and summary["goal_pct"] == 1
        state.engine._history.clear()
        assert state._today_summary()["goal_pct"] == 0
    finally:
        state.shutdown()


def test_collect_preset_loads(tmp_path):
    raw = json.loads((ROOT / "presets" / "crk-collect.json").read_text(encoding="utf-8"))
    cfg = Config.from_json(raw)
    assert [a.name for a in cfg.actions] == ["claim", "confirm", "ok", "mail", "fountain", "balloon", "wishes", "trains"]
    assert cfg.idle_limit_ticks == 8 and cfg.max_runtime_s == 180
    assert cfg.require_package == "com.devsisters.ck" and cfg.schedule_enabled is False
    state = AppState(tmp_path, demo=True)
    try:
        rows = {row["name"]: row for row in state.list_presets()}
        assert rows["crk-collect"]["actions"] == 8 and rows["crk-collect"]["source"] == "bundled"
        state.load_preset("crk-collect")
        assert [a.name for a in state.config.actions] == ["claim", "confirm", "ok", "mail", "fountain", "balloon",
                                                          "wishes", "trains"]
    finally:
        state.shutdown()


def test_icon_and_build_hooks():
    ico = ROOT / "assets" / "icon.ico"
    png = ROOT / "assets" / "icon.png"
    assert ico.is_file() and ico.read_bytes()[:4] == b"\x00\x00\x01\x00" and ico.stat().st_size > 1000
    assert png.is_file() and png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    exe = (ROOT / "scripts" / "build_exe.py").read_text(encoding="utf-8")
    assert '"--icon"' in exe and "assets" in exe and "icon.ico" in exe
    iss = (ROOT / "installer" / "CRK-Wraith.iss").read_text(encoding="utf-8")
    assert "SetupIconFile=..\\assets\\icon.ico" in iss
    req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "pywebview>=5" in req and "win32" in req
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "desktop = [" in pyproject and "pywebview>=5" in pyproject


def test_ui_check_covers_round_193():
    ui = _ui()
    for hook in (
        "app card shows the version, mode and data folder",
        "app card shows the saved window size",
        "start with Windows starts off and can be toggled",
        "start with Windows toggle turns on",
        "start with Windows toggle turns off",
        "all eighteen ticked says all done today with the local reset time",
        "preset picker lists the bundled collect preset with its action count",
    ):
        assert hook in ui, hook
    script = (ROOT / "tools" / "render_dashboard.py").read_text(encoding="utf-8")
    assert 'app-{tag}.png' in script and "app_card.screenshot" in script


def test_research_note_exists():
    note = ROOT / "docs" / "research" / "round-1.93.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("gamertagmythras.com", "cookierunkingdom.app", "pywebview.flowrl.com",
                   "github.com/ezurinho/vanta", "reddit.com"):
        assert source in text, source


def test_version_and_docs_for_1_93_0():
    assert __version__ == "1.107.0"
    assert 'version = "1.107.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.93.0" in changelog and "Desktop app" in changelog and "Start with Windows" in changelog
    assert "Collect preset" in changelog
    assert "## 1.93.1" in changelog and "Today goal bar" in changelog
    assert BUNDLED[0]["version"] == "1.107.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.107.0", "1.106.0", "1.105.0", "1.104.0"]
    assert len(BUNDLED) == 12
    assert any(e["version"] == "1.77.0" for e in BUNDLED) and any(e["version"] == "1.74.0" for e in BUNDLED)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.107.0.exe" in readme
    assert "What 1.93.0 changes" in readme and "What 1.93.1 changes" in readme
    assert "docs/research/round-1.93.0.md" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.93.0" in agents and "1.93.1" in agents
