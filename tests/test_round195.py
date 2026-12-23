"""crk-wraith 1.95.0: what's new after an update, get started card, open game,
tray run routine once and start with Windows opens in the tray."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from typing import ClassVar

from fastapi.testclient import TestClient

from crkwraith import __version__, desktop, tray
from crkwraith.adb import AdbError, Device
from crkwraith.changelog import BUNDLED
from crkwraith.demo import DemoDevice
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


def test_device_launch_game_shell_args():
    device = Device("C:/adb.exe", 16384)
    calls = []

    def fake_shell(*args, **kwargs):
        calls.append((args, kwargs))
        return "Events injected: 1"

    device.shell = fake_shell
    out = device.launch_game("com.devsisters.ck")
    assert out == "Events injected: 1"
    assert calls == [(("monkey", "-p", "com.devsisters.ck", "-c", "android.intent.category.LAUNCHER", "1"),
                      {"timeout": 10.0})]


def test_demo_device_launch_game():
    device = DemoDevice()
    device.focused = False
    assert device.launch_game("com.devsisters.ck") == "demo launch"
    assert device.focused is True and device.launched == 1 and device.package == "com.devsisters.ck"
    assert device.foreground_package() == "com.devsisters.ck"


def test_state_device_launch_game_route(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/device/launch")
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True and body["package"] == "com.devsisters.ck" and body["detail"] == "demo launch"
        assert state.device.launched == 1
        assert any("game launched (com.devsisters.ck)" in ev["text"] for ev in state.log.since(0)[1])

        class Boom:
            connected = True

            def launch_game(self, package):
                raise AdbError("adb gone")

        state.device = Boom()
        res = client.post("/api/device/launch")
        assert res.status_code == 502 and "adb gone" in res.json()["detail"]

        class Bad:
            connected = True

            def launch_game(self, package):
                raise RuntimeError("nope")

        state.device = Bad()
        res = client.post("/api/device/launch")
        assert res.status_code == 400 and "could not open the game" in res.json()["detail"]

        state.device = None
        res = client.post("/api/device/launch")
        assert res.status_code == 400 and "no device connected" in res.json()["detail"]
    finally:
        state.shutdown()


def test_state_device_launch_game_uses_require_package(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.config.require_package = "com.other.game"
        res = state.device_launch_game()
        assert res["package"] == "com.other.game"
        assert state.device.package == "com.other.game"
    finally:
        state.shutdown()


def test_tray_menu_has_run_routine_once():
    labels = [item["label"] for item in tray.menu_items(False, False)]
    assert labels == ["open CRK Wraith", "", "run routine once", "start engine", "pause", "finish run", "", "quit"]
    idle = {item["id"]: item for item in tray.menu_items(False, False) if item["id"]}
    assert idle[tray.MENU_ROUTINE]["enabled"] is True
    running = {item["id"]: item for item in tray.menu_items(True, False) if item["id"]}
    assert running[tray.MENU_ROUTINE]["enabled"] is False
    assert running[tray.MENU_TOGGLE]["label"] == "stop engine"


def test_tray_set_handlers_accepts_on_routine():
    icon = tray.TrayIcon()

    def fn():
        return None

    icon.set_handlers(on_open=fn, on_toggle=fn, on_pause=fn, on_quit=fn, on_routine=fn)
    assert icon.on_routine is fn and icon.on_open is fn


def test_desktop_tray_runs_routine_once(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    seen = {}

    def during(window, state, tray_ctl):
        seen["routine"] = tray_ctl.handlers["routine"]
        tray_ctl.handlers["routine"]()
        seen["running"] = state.engine.stats.running
        tray_ctl.handlers["toggle"]()
        seen["stopped"] = state.engine.stats.running

    state = AppState(tmp_path, routine=True)
    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during, state=state)
    assert code == 0
    assert seen["routine"] is not None
    assert seen["running"] is True and seen["stopped"] is False


def test_desktop_tray_routine_failure_logs(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    seen = {}

    def during(window, state, tray_ctl):
        tray_ctl.handlers["routine"]()
        seen["running"] = state.engine.stats.running

    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during)
    assert code == 0 and seen["running"] is False
    assert any("tray run routine failed" in ev["text"] for ev in state.log.since(0)[1])


def test_desktop_background_with_tray_hides_on_shown(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    seen = {}

    def during(window, state, tray_ctl):
        window.events.shown.fire()
        seen["hidden"] = window.hidden
        seen["visible"] = state.window_ctl.visible

    state = AppState(tmp_path, demo=True)
    state.background = True
    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during, state=state)
    assert code == 0
    assert seen["hidden"] == 1 and seen["visible"] is False

    _FakeTray.instances.clear()
    seen2 = {}

    def during2(window, state, tray_ctl):
        window.events.shown.fire()
        seen2["hidden"] = window.hidden

    code, window, state = _run_desktop(monkeypatch, tmp_path, during=during2)
    assert code == 0 and seen2["hidden"] == 0


def test_whats_new_and_start_card_ui_hooks():
    html = _html()
    for hook in ('id="whatsNew"', 'id="whatsNewVersion"', 'id="whatsNewList"', 'id="btnWhatsNew"',
                 'id="startCard"', 'id="startStepConnect"', 'id="startStepCapture"', 'id="startStepRun"',
                 'id="btnStartConnect"', 'id="btnStartCapture"', 'id="btnStartRun"', 'id="btnStartDismiss"',
                 'id="btnOpenGame"', "Get started", "What's new in", "open game"):
        assert hook in html, hook
    js = _js()
    for hook in ("function paintWhatsNew(info)", "function paintStartCard(snap)", "crk-whatsnew", "crk-seen-version",
                 "crk-start-dismissed", "api('/api/device/launch'", "game launched (", "what's new closed",
                 "get started hidden", "paintWhatsNew(info);", "paintStartCard(state.snapshot);"):
        assert hook in js, hook
    css = _css()
    layer = css[css.index("1.95.0: what's new"):]
    for hook in (".whatsnew-card {", ".whatsnew-list {", ".start-steps {", ".start-step {", ".start-dot {"):
        assert hook in layer, hook


def test_ui_check_covers_round_195():
    ui = _ui()
    for hook in (
        "what's new stays hidden on a fresh install",
        "fresh install remembers the version it saw",
        "what's new names the new version after an update",
        "what's new lists the changes of the new version",
        "got it remembers the version",
        "what's new stays hidden after got it",
        "get started marks connect and capture done, run still pending",
        "get started buttons follow the step state",
        "get started capture focuses the template name",
        "dismiss hides get started for good",
        "get started comes back when the dismiss flag is cleared",
        "open game launches the game and logs it",
        "get started hides after the first finished run",
    ):
        assert hook in ui, hook


def test_render_script_captures_whats_new():
    script = (ROOT / "tools" / "render_dashboard.py").read_text(encoding="utf-8")
    assert "whatsnew-{tag}.png" in script and "crk-seen-version" in script and "#btnWhatsNew" in script


def test_research_note_exists():
    note = ROOT / "docs" / "research" / "round-1.95.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("hub.cookierun-kingdom.com", "cookierunkingdom.fandom.com", "learn.microsoft.com",
                   "docs.lisaos.dev", "stackoverflow.com", "github.com/microsoft/PowerToys"):
        assert source in text, source


def test_version_and_docs_for_1_95_0():
    assert __version__ == "1.103.0"
    assert 'version = "1.103.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.95.0" in changelog and "What's new" in changelog and "Get started" in changelog
    assert "Open game" in changelog and "run routine once" in changelog
    assert BUNDLED[0]["version"] == "1.103.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.103.0", "1.102.0", "1.101.0", "1.100.0"]
    assert len(BUNDLED) == 12
    assert any(e["version"] == "1.77.0" for e in BUNDLED) and any(e["version"] == "1.74.0" for e in BUNDLED)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.103.0.exe" in readme
    assert "What 1.95.0 changes" in readme
    assert "docs/research/round-1.95.0.md" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.95.0" in agents
