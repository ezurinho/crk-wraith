"""crk-wraith 1.97.0: hidden preview sleep, finish this run, recapture template."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__
from crkwraith.changelog import BUNDLED
from crkwraith.config import Config
from crkwraith.demo import DemoDevice
from crkwraith.engine import Engine, FrameHub
from crkwraith.events import EventLog
from crkwraith.fullauto import FullAutoDriver
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError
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


def _demo_engine(tmp_path, **cfg_kwargs) -> tuple[Engine, EventLog]:
    device = DemoDevice()
    store = TemplateStore(tmp_path / "templates")
    log = EventLog()
    cfg = Config(actions=[], **cfg_kwargs)
    return Engine(FrameHub(device), store, log, lambda: cfg), log


def _texts(log: EventLog) -> list[str]:
    return [ev["text"] for ev in log.since(0)[1]]


def _wait(predicate, timeout: float = 4.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.03)
    return bool(predicate())


# -- finish this run ------------------------------------------------------


def test_finish_is_ignored_when_the_engine_is_idle(tmp_path):
    engine, _ = _demo_engine(tmp_path)
    assert engine.finishing is False
    assert engine.finish(True) is False
    assert engine.finishing is False


def test_finish_toggles_and_cancel_keeps_the_run_going(tmp_path):
    engine, log = _demo_engine(tmp_path, tick_ms=80, auto_restart=True, auto_restart_wait_s=0,
                               idle_limit_ticks=0)
    assert engine.start(dry=True)
    try:
        assert engine.finish(True) is True and engine.finishing is True
        assert _wait(lambda: "finish requested — this run will stop on its own" in _texts(log))
        assert engine.finish(False) is False and engine.finishing is False
        assert _wait(lambda: "finish cancelled — auto-restart stays on" in _texts(log))
        ticks = engine.stats.ticks
        assert _wait(lambda: engine.stats.ticks > ticks)
        assert engine.running is True and engine.finishing is False
        engine.finish(True)
        assert engine.finishing is True
    finally:
        engine.stop()
    assert engine.running is False and engine.finishing is False


def test_finish_stops_after_this_run_instead_of_auto_restarting(tmp_path):
    engine, log = _demo_engine(tmp_path, tick_ms=50, auto_restart=True, auto_restart_wait_s=5,
                               idle_limit_ticks=12)
    assert engine.start(dry=True)
    try:
        assert engine.finish(True) is True
        started = time.monotonic()
        assert _wait(lambda: not engine.running, timeout=4.0)
        elapsed = time.monotonic() - started
    finally:
        engine.stop()
    assert elapsed < 3.0, f"finish waited on the auto-restart delay: {elapsed:.2f}s"
    assert engine.stats.restarts == 0
    assert "idle limit reached" in engine.stats.stop_reason
    texts = _texts(log)
    assert "finish requested — this run will stop on its own" in texts
    assert any("finish requested — stopping after this run (idle limit reached" in t for t in texts)
    assert not any("auto-restarted" in t for t in texts)


def test_finish_cuts_the_auto_restart_wait_short(tmp_path):
    engine, log = _demo_engine(tmp_path, tick_ms=50, auto_restart=True, auto_restart_wait_s=8,
                               idle_limit_ticks=2)
    assert engine.start(dry=True)
    try:
        assert _wait(lambda: any("auto-restart in 8s — idle limit reached" in t for t in _texts(log))), (
            f"engine never entered the auto-restart delay: {_texts(log)}"
        )
        pressed = time.monotonic()
        assert engine.finish(True) is True
        assert _wait(lambda: not engine.running, timeout=3.0)
        elapsed = time.monotonic() - pressed
    finally:
        engine.stop()
    assert elapsed < 1.5, f"finish sat out the auto-restart delay: {elapsed:.2f}s"
    assert engine.stats.restarts == 0
    assert "idle limit reached" in engine.stats.stop_reason
    assert any("finish requested — stopping after this run" in t for t in _texts(log))


def test_start_clears_an_old_finish_flag(tmp_path):
    engine, log = _demo_engine(tmp_path, tick_ms=80, auto_restart=True, auto_restart_wait_s=0,
                               idle_limit_ticks=0)
    assert engine.start(dry=True)
    try:
        assert engine.finish(True) is True
        assert engine.finishing is True
    finally:
        engine.stop()
    assert engine.start(dry=True)
    try:
        assert engine.finishing is False
        assert engine.finish(True) is True
        assert engine.finishing is True
    finally:
        engine.stop()
    assert any("finish requested — this run will stop on its own" in t for t in _texts(log))


# -- full auto: finish after the pass --------------------------------------


class _FakeStats:
    stop_reason = "idle limit reached (3 ticks with nothing to fire)"


class _FakeEngine:
    def __init__(self) -> None:
        self.running = False
        self.finishing = False
        self.stats = _FakeStats()


class _FakeDevice:
    connected = True

    def foreground_package(self):
        return "com.devsisters.ck"


class _FakeLog:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def info(self, msg: str) -> None:
        self.lines.append(msg)

    def warn(self, msg: str) -> None:
        self.lines.append(msg)


class _FakeState:
    def __init__(self) -> None:
        self.engine = _FakeEngine()
        self.device = _FakeDevice()
        self.log = _FakeLog()
        self.config = Config()
        self.starts = 0

    def engine_run_routine(self):
        self.starts += 1
        self.engine.running = True
        return {"running": True}


def test_full_auto_stops_after_the_pass_when_finish_is_requested(tmp_path):
    state = _FakeState()
    now = 1_000.0
    driver = FullAutoDriver(state, clock=lambda: now, day_path=Path(tmp_path) / "day.json")
    driver.start(rounds=1)
    info = driver.tick(now)
    assert info["active"] is True and state.starts == 1 and info["reason"] == "running"
    state.engine.finishing = True
    state.engine.running = False
    done = driver.tick(now + 20)
    assert done["active"] is False
    assert done["reason"] == "finish after this pass"
    assert done["passes"] == 1
    assert any("finish after this pass" in line for line in state.log.lines)


def test_full_auto_keeps_going_when_the_run_was_stopped_by_hand(tmp_path):
    state = _FakeState()
    now = 1_000.0
    driver = FullAutoDriver(state, clock=lambda: now, day_path=Path(tmp_path) / "day.json")
    driver.start(rounds=2)
    driver.tick(now)
    state.engine.running = False
    state.engine.finishing = False
    info = driver.tick(now + 20)
    assert info["active"] is True
    assert "finish after this pass" not in (info["reason"] or "")


# -- state and route ------------------------------------------------------


def test_engine_finish_needs_a_running_engine(tmp_path):
    idle = AppState(tmp_path)
    try:
        with pytest.raises(StateError) as err:
            idle.engine_finish()
        assert "no device connected" in str(err.value)
    finally:
        idle.shutdown()
    state = AppState(tmp_path, demo=True)
    try:
        with pytest.raises(StateError) as err:
            state.engine_finish()
        assert "engine is not running" in str(err.value)
    finally:
        state.shutdown()


def test_state_engine_finish_flag_round_trip(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        state.engine_start(dry=True)
        info = state.engine_finish()
        assert info["running"] is True and info["finishing"] is True
        assert state.snapshot()["engine"]["finishing"] is True
        assert any("finish requested — this run will stop on its own" in ev["text"]
                   for ev in state.log.since(0)[1])
        cleared = state.engine_finish(False)
        assert cleared["running"] is True and cleared["finishing"] is False
        assert state.snapshot()["engine"]["finishing"] is False
        state.engine_stop()
        assert state.snapshot()["engine"]["finishing"] is False
    finally:
        state.shutdown()


def test_finish_route_toggles_the_run(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        idle = client.post("/api/engine/finish", json={})
        assert idle.status_code == 400 and "engine is not running" in idle.json()["detail"]
        state.engine_start(dry=True)
        res = client.post("/api/engine/finish", json={"on": True})
        assert res.status_code == 200
        body = res.json()
        assert body["running"] is True and body["finishing"] is True
        again = client.post("/api/engine/finish", json={"on": False})
        assert again.status_code == 200 and again.json()["finishing"] is False
        state.engine_stop()
        stopped = client.post("/api/engine/finish", json={})
        assert stopped.status_code == 400
    finally:
        state.shutdown()


# -- web UI hooks ---------------------------------------------------------


def test_transport_has_a_finish_button():
    html = _html()
    for hook in (
        'id="btnFinish"',
        'title="let this run end on its own, then stop"',
        'aria-pressed="false"',
        ">Finish</button>",
    ):
        assert hook in html, hook
    js = _js()
    for hook in (
        "finishBusy: false",
        "const finBtn = $('#btnFinish');",
        "finBtn.textContent = eng && eng.finishing ? 'Cancel finish' : 'Finish';",
        "finBtn.setAttribute('aria-pressed', eng && eng.running && eng.finishing ? 'true' : 'false');",
        "pill.textContent = 'finishing';",
        "finishing after this run — it stops on its own",
        "await api('/api/engine/finish', { method: 'POST', body: { on: next } });",
        "engine will stop after this run",
        "finish cancelled — auto-restart stays on",
    ):
        assert hook in js, hook


def test_hidden_window_sleeps_the_preview_and_the_polls():
    js = _js()
    for hook in (
        "streamPaused: false",
        "function sleepPreview()",
        "function wakePreview()",
        "state.streamPaused = true;",
        "stream.removeAttribute('src');",
        "if (!state.streamOn && !state.streamPaused && !document.hidden)",
        "setInterval(() => { if (!document.hidden) pollState(); }, 600);",
        "setInterval(() => { if (!document.hidden) pollEvents(); }, 800);",
        "if (document.hidden) {\n      sleepPreview();\n      return;\n    }\n    wakePreview();",
        "wakePreview();\n    autoCheckUpdate(false);",
    ):
        assert hook in js, hook
    assert "setInterval(pollState, 600);" not in js
    assert "setInterval(pollEvents, 800);" not in js


def test_template_cards_have_a_recapture_button():
    js = _js()
    for hook in (
        'class="btn sm icon ghost tpl-rec"',
        'title="Recapture this template from the live screen"',
        'aria-label="Recapture ${esc(tpl.name)}"',
        "card.querySelector('.tpl-rec').addEventListener('click', () => {",
        "nameField.value = tpl.name;",
        "setView('control');",
        "startCapture();",
    ):
        assert hook in js, hook
    css = _css()
    layer = css[css.index("1.97.0: finish run"):]
    for hook in (
        "#btnFinish.fin { border-color: var(--accent-line); color: var(--amber); background: var(--amber-soft); }",
        ".tpl-rec { color: var(--muted); }",
        ".tpl-rec:hover { color: var(--amber); }",
    ):
        assert hook in layer, hook
    for bad in ("gradient(", "box-shadow", "text-shadow"):
        assert bad not in layer, bad


def test_ui_check_covers_round_197():
    ui = _ui()
    for hook in (
        "finish is disabled while the engine is idle",
        "finish marks the run to stop on its own",
        "cancel finish clears the request",
        "hidden window drops the live preview",
        "visible window polls state and events",
        "hidden window stops the state and event polls",
        "visible window brings the stream and the polls back",
        "recapture from a template card fills the name and opens the crop",
        "recapture replaces the template PNG with the new crop",
    ):
        assert hook in ui, hook


def test_research_note_and_docs_for_1_97_0():
    assert __version__ == "1.107.0"
    assert 'version = "1.107.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.97.0" in changelog and "Hidden preview sleep" in changelog and "Finish this run" in changelog
    assert "Recapture template" in changelog
    assert BUNDLED[0]["version"] == "1.107.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.107.0", "1.106.0", "1.105.0", "1.104.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.90.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.97.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("developer.mozilla.org", "developer.chrome.com", "starlette.io", "github.com"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.107.0.exe" in readme
    assert "What 1.97.0 changes" in readme
    assert "docs/research/round-1.97.0.md" in readme
    assert "engine/finish" in readme
    assert "1.97.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.97.0" in agents
