"""crk-wraith 1.99.0: MuMu instances, connect on start retries, tray next run, taskbar progress, Ctrl+S."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import types
from pathlib import Path
from typing import ClassVar

from fastapi.testclient import TestClient

from crkwraith import __version__, desktop, mumu, taskbar, tray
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


# -- MuMuManager parsing and calls -----------------------------------------


def test_mumu_parse_info_reads_instances():
    payload = [
        {"index": "1", "name": "farm alt", "adb_port": 16416, "is_process_started": True,
         "is_android_started": True, "is_main": False, "player_state": "start_finished"},
        {"index": "0", "name": "MuMu 12", "adb_port": 16384, "is_process_started": True,
         "is_android_started": True, "is_main": True, "player_state": "start_finished"},
        {"index": "2", "name": "guild alt", "is_process_started": False, "is_android_started": False},
        {"index": "3", "name": "booting", "is_process_started": True, "is_android_started": False},
    ]
    rows = mumu.parse_info(json.dumps(payload))
    assert [r["index"] for r in rows] == ["0", "1", "2", "3"]
    assert rows[0]["port"] == 16384 and rows[0]["main"] is True and rows[0]["state"] == "running"
    assert rows[1]["port"] == 16416 and rows[1]["state"] == "running"
    assert rows[2]["port"] == 0 and rows[2]["state"] == "stopped"
    assert rows[3]["state"] == "starting"
    assert mumu.parse_info("") == []
    assert mumu.parse_info("not json at all") == []
    prefixed = "MuMuManager log line\n" + json.dumps({"0": payload[1]})
    assert mumu.parse_info(prefixed)[0]["name"] == "MuMu 12"
    single = mumu.parse_info(json.dumps(payload[1]))
    assert len(single) == 1 and single[0]["index"] == "0"


def test_mumu_find_manager_env_override(monkeypatch, tmp_path):
    fake = tmp_path / "MuMuManager.exe"
    fake.write_text("x", encoding="utf-8")
    monkeypatch.setenv(mumu.MUMU_ENV, str(fake))
    assert mumu.find_manager() == str(fake)
    monkeypatch.setenv(mumu.MUMU_ENV, str(tmp_path / "missing.exe"))
    assert mumu.find_manager() == ""


def test_mumu_list_instances_and_launch(monkeypatch):
    calls = []

    def fake_run(args, timeout=8.0):
        calls.append(list(args))
        if args[1] == "info":
            return 0, json.dumps([{"index": "0", "name": "MuMu 12", "adb_port": 16384,
                                   "is_process_started": True, "is_android_started": True, "is_main": True}])
        return 0, "ok"

    monkeypatch.setattr(mumu, "_run", fake_run)
    info = mumu.list_instances(manager="C:/MuMu/MuMuManager.exe")
    assert info["error"] == "" and info["manager"] == "C:/MuMu/MuMuManager.exe"
    assert info["instances"][0]["port"] == 16384
    assert calls[0] == ["C:/MuMu/MuMuManager.exe", "info", "-v", "all"]
    ok, detail = mumu.launch_instance(2, package="com.devsisters.ck", manager="C:/MuMu/MuMuManager.exe")
    assert ok is True and detail == "ok"
    assert calls[1] == ["C:/MuMu/MuMuManager.exe", "control", "-v", "2", "launch", "-pkg", "com.devsisters.ck"]
    ok, detail = mumu.launch_instance(2, manager="C:/MuMu/MuMuManager.exe")
    assert ok is True and calls[2] == ["C:/MuMu/MuMuManager.exe", "control", "-v", "2", "launch"]
    assert mumu.list_instances(manager="")["error"] == "MuMuManager not found"
    assert mumu.launch_instance(0, manager="") == (False, "MuMuManager not found")


def test_mumu_errors_come_back_as_text(monkeypatch):
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "boom happened"))
    info = mumu.list_instances(manager="C:/MuMu/MuMuManager.exe")
    assert info["instances"] == [] and "MuMuManager failed: boom happened" in info["error"]
    ok, detail = mumu.launch_instance(1, manager="C:/MuMu/MuMuManager.exe")
    assert ok is False and detail == "boom happened"


# -- state and routes ------------------------------------------------------


def test_state_mumu_instances_demo_and_launch(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        info = state.mumu_instances()
        assert info["demo"] is True and len(info["instances"]) == 3
        assert info["instances"][0]["state"] == "running"
        assert info["instances"][2]["state"] == "stopped"
        res = state.mumu_launch(2)
        assert res["ok"] is True and res["index"] == "2"
        rows = state.mumu_instances()["instances"]
        assert rows[2]["state"] == "running" and rows[2]["port"] == 16448
        assert any("mumu: starting instance 2" in ev["text"] for ev in state.log.since(0)[1])
        for bad in (-1, "nope"):
            try:
                state.mumu_launch(bad)  # type: ignore[arg-type]
                raise AssertionError("bad index must raise")
            except StateError:
                pass
    finally:
        state.shutdown()


def test_state_mumu_instances_real_logs_and_errors(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        monkeypatch.setattr(mumu, "list_instances", lambda: {
            "manager": "C:/MuMu/MuMuManager.exe",
            "instances": [{"index": "0", "name": "MuMu 12", "port": 16384, "state": "running"},
                          {"index": "1", "name": "alt", "port": 0, "state": "stopped"}],
            "error": "",
        })
        info = state.mumu_instances()
        assert info["demo"] is False and len(info["instances"]) == 2
        assert any("mumu: 2 instance(s) found" in ev["text"] for ev in state.log.since(0)[1])
        monkeypatch.setattr(mumu, "list_instances", lambda: {
            "manager": "", "instances": [], "error": "MuMuManager not found"})
        assert state.mumu_instances()["error"] == "MuMuManager not found"
        assert any("mumu: MuMuManager not found" in ev["text"] for ev in state.log.since(0)[1])
        seen = {}

        def fake_launch(index, package="", manager=None, timeout=15.0):
            seen["args"] = (index, package)
            return True, "ok"

        monkeypatch.setattr(mumu, "launch_instance", fake_launch)
        state.config.require_package = "com.devsisters.ck"
        assert state.mumu_launch(1)["ok"] is True
        assert seen["args"] == ("1", "com.devsisters.ck")
        assert any("mumu: starting instance 1" in ev["text"] for ev in state.log.since(0)[1])
        monkeypatch.setattr(mumu, "launch_instance", lambda *a, **k: (False, "no such instance"))
        try:
            state.mumu_launch(9)
            raise AssertionError("launch failure must raise")
        except StateError as exc:
            assert "no such instance" in str(exc)
        assert any("mumu: could not start instance 9" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_mumu_routes(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.get("/api/mumu/instances")
        assert res.status_code == 200
        body = res.json()
        assert body["demo"] is True and len(body["instances"]) == 3
        res = client.post("/api/mumu/launch", json={"index": 2})
        assert res.status_code == 200 and res.json()["ok"] is True
        assert client.post("/api/mumu/launch", json={"index": -1}).status_code == 400
        assert client.post("/api/mumu/launch", json={"index": "x"}).status_code == 422
    finally:
        state.shutdown()


def test_state_mumu_port_prefers_last_then_main(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        rows = [
            {"index": "0", "name": "main", "port": 16384, "android": True, "main": True},
            {"index": "1", "name": "alt", "port": 16416, "android": True, "main": False},
            {"index": "2", "name": "off", "port": 0, "android": False, "main": False},
        ]
        monkeypatch.setattr(mumu, "list_instances", lambda: {"manager": "x", "instances": rows, "error": ""})
        assert state._mumu_port() == 16384
        state.reports_dir.mkdir(parents=True, exist_ok=True)
        (state.reports_dir / "last_port.txt").write_text("16416\n", encoding="utf-8")
        assert state._mumu_port() == 16416
        monkeypatch.setattr(mumu, "list_instances", lambda: {"manager": "", "instances": [], "error": ""})
        assert state._mumu_port() is None
    finally:
        state.shutdown()


def test_auto_connect_uses_mumu_port_and_retries(tmp_path):
    state = AppState(tmp_path)
    try:
        state._mumu_port = lambda: 16416
        calls = []

        def flaky(port=None):
            calls.append(port)
            if len(calls) == 1:
                raise StateError("device offline")
            return {"connected": True}

        state.connect = flaky
        assert state.auto_connect(tries=3, wait_s=0.0) is True
        assert calls == [16416, 16416]
        state.connect = lambda port=None: (_ for _ in ()).throw(StateError("still offline"))
        assert state.auto_connect(tries=2, wait_s=0.0) is False
        assert any("auto connect failed: still offline" in ev["text"] for ev in state.log.since(0)[1])
        demo = AppState(tmp_path, demo=True)
        try:
            assert demo.auto_connect(tries=3, wait_s=0.0) is False
        finally:
            demo.shutdown()
    finally:
        state.shutdown()


def test_cli_autoconnect_retries():
    cli = (ROOT / "crkwraith" / "cli.py").read_text(encoding="utf-8")
    assert 'kwargs={"tries": 6, "wait_s": 5.0}' in cli
    assert 'name="crk-autoconnect"' in cli
    assert "target=state.auto_connect" in cli


# -- tray next run ---------------------------------------------------------


def test_tray_tooltip_next_run():
    assert tray.next_run_text(45) == "45s"
    assert tray.next_run_text(720) == "12m"
    assert tray.next_run_text(3600) == "1h"
    assert tray.next_run_text(3900) == "1h 5m"
    assert tray.next_run_text(0) == "0s"
    assert tray.tooltip_text(False, False, 0, 120, 400, next_run_s=720) == \
        "CRK Wraith — idle · next run in 12m · today 120/400"
    assert tray.tooltip_text(False, False, next_run_s=45) == "CRK Wraith — idle · next run in 45s"
    assert tray.tooltip_text(True, False, 12, 40, 400, next_run_s=720) == \
        "CRK Wraith — running · 12 taps · today 40/400"
    assert tray.tooltip_text(True, True, 12, next_run_s=720) == "CRK Wraith — paused"
    assert tray.tooltip_text(False, False) == "CRK Wraith — idle"


# -- taskbar progress ------------------------------------------------------


def test_taskbar_progress_state():
    assert taskbar.progress_state(False, False, 40, 100, 5, 60) is None
    assert taskbar.progress_state(True, False, 40, 100, 5, 60) == (taskbar.TBPF_NORMAL, 40, 100)
    assert taskbar.progress_state(True, True, 40, 100, 5, 60) == (taskbar.TBPF_PAUSED, 40, 100)
    assert taskbar.progress_state(True, False, 140, 100, 5, 60) == (taskbar.TBPF_NORMAL, 100, 100)
    assert taskbar.progress_state(True, False, 0, 0, 30, 60) == (taskbar.TBPF_NORMAL, 30, 60)
    assert taskbar.progress_state(True, False, 0, 0, 90, 60) == (taskbar.TBPF_NORMAL, 60, 60)
    assert taskbar.progress_state(True, False, 0, 0, 30, 0) is None


def test_taskbar_com_object_on_windows():
    if os.name != "nt":
        return
    bar = taskbar.TaskbarProgress()
    try:
        assert bar._ensure() is True
        assert bar.apply(0, None) is False
    finally:
        bar.close()


class _FakeBar:
    def __init__(self):
        self.calls = []
        self.closed = False

    def apply(self, hwnd, spec):
        self.calls.append((hwnd, spec))
        return True

    def close(self):
        self.closed = True


def test_desktop_taskbar_spec_and_loop(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.config.daily_tap_goal = 100
        state.config.max_runtime_s = 60
        state.engine.stats.running = True
        state.engine.stats.paused = False
        state.engine.stats.started_at = time.time() - 5
        state._today_summary = lambda: {"taps": 40}
        assert desktop._taskbar_spec(state) == (taskbar.TBPF_NORMAL, 40, 100)
        state.engine.stats.paused = True
        assert desktop._taskbar_spec(state) == (taskbar.TBPF_PAUSED, 40, 100)
        state.engine.stats.running = False
        assert desktop._taskbar_spec(state) is None
        state.engine.stats.running = True
        state.engine.stats.paused = False
        state.config.daily_tap_goal = 0
        spec = desktop._taskbar_spec(state)
        assert spec[0] == taskbar.TBPF_NORMAL and spec[2] == 60 and 4 <= spec[1] <= 8
        bar = _FakeBar()
        stop = threading.Event()
        thread = threading.Thread(target=desktop._taskbar_loop, args=(state, stop, bar),
                                  kwargs={"hwnd_fn": lambda: 123, "interval": 0.01})
        thread.start()
        deadline = time.time() + 2
        while time.time() < deadline and not bar.calls:
            time.sleep(0.01)
        stop.set()
        thread.join(timeout=2)
        assert bar.calls[0][0] == 123 and bar.calls[0][1] == spec
        assert bar.calls[-1] == (123, None)
    finally:
        state.shutdown()


# -- desktop wiring --------------------------------------------------------


class _FakeEvent:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


class _FakeEvents:
    def __init__(self):
        for name in ("resized", "moved", "closed", "maximized", "restored", "closing", "shown"):
            setattr(self, name, _FakeEvent())


class _FakeWindow:
    def __init__(self):
        self.width = 1300
        self.height = 750
        self.x = 30
        self.y = 40
        self.events = _FakeEvents()
        self.destroyed = False
        self.minimized = False
        self.on_top = False

    def show(self):
        pass

    def hide(self):
        pass

    def restore(self):
        pass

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
        _FakeTray.instances.append(self)

    def set_handlers(self, **kwargs):
        self.handlers = kwargs

    def set_state_fn(self, fn):
        self.state_fn = fn

    def apply(self, settings):
        pass

    def start(self):
        self.started = True
        return True

    def stop(self):
        self.stopped = True

    def notify(self, title, body):
        return True


class _FakeServer:
    url = "http://127.0.0.1:1/"

    def __init__(self, app):
        pass

    def start(self):
        return True

    def stop(self):
        pass


def test_desktop_reports_next_run_and_wires_taskbar(monkeypatch, tmp_path):
    _FakeTray.instances.clear()
    window = _FakeWindow()
    bars = []
    seen = {}

    def make_bar():
        bar = _FakeBar()
        bars.append(bar)
        return bar

    state = AppState(tmp_path)
    state.config.schedule_enabled = True
    state._next_run_at = time.time() + 600

    def fake_start(*args, **kwargs):
        tray_ctl = _FakeTray.instances[-1]
        seen["state"] = tray_ctl.state_fn()

    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(
        create_window=lambda *a, **k: window, start=fake_start))
    monkeypatch.setattr(desktop, "LocalServer", _FakeServer)
    try:
        code = desktop.run_desktop(state, tray_factory=_FakeTray, taskbar_factory=make_bar)
        assert code == 0
        info = seen["state"]
        assert 590 <= info["next_run_s"] <= 600
        assert info["running"] is False
        if os.name == "nt":
            assert len(bars) == 1 and bars[0].closed is True
        else:
            assert bars == []
    finally:
        state.shutdown()


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_199():
    html = _html()
    for hook in ('id="btnMumuInstances"', "find MuMu", 'id="mumuHint"', 'id="mumuList"'):
        assert hook in html, hook
    js = _js()
    for hook in (
        "async function connectPort(port)",
        "function renderMumuList(data)",
        "async function waitForMumu(index, name)",
        "api('/api/mumu/instances')",
        "api('/api/mumu/launch', { method: 'POST', body: { index: Number(index) } })",
        "mumu-pick",
        "is up on port ${row.port} — click connect",
        "String(ev.key).toLowerCase() === 's'",
        "['ctrl + s', 'save the config']",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    assert ".mumu-row { display: flex;" in css and ".mumu-row .muted" in css


def test_ui_check_covers_round_199():
    ui = _ui()
    for hook in (
        "device card has a find MuMu button",
        "find MuMu hint counts the running instances",
        "MuMu rows show the port and connect for running instances",
        "MuMu rows show start for stopped instances",
        "MuMu connect uses the instance port",
        "MuMu start launches the instance and waits for its port",
        "MuMu start then connect uses the new port",
        "ctrl + s saves the config",
        '"ctrl + enter", "ctrl + s", "ctrl + k", "r", "p", "f", "s", "u", "/", "?", "esc"',
        "save the config",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_99_0():
    assert __version__ == "1.103.0"
    assert 'version = "1.103.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.99.0" in changelog and "MuMu instances" in changelog
    assert "Taskbar progress" in changelog and "Ctrl+S" in changelog
    assert BUNDLED[0]["version"] == "1.103.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.103.0", "1.102.0", "1.101.0", "1.100.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.92.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.99.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("mumu.163.com", "learn.microsoft.com", "cookierun-kingdom.com"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.103.0.exe" in readme
    assert "What 1.99.0 changes" in readme
    assert "docs/research/round-1.99.0.md" in readme
    assert "1.103.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.103.0" in agents
