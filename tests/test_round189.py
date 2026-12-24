"""crk-wraith 1.89.0: swipe (manual + per-action), macros, scan picker, cleanup.

- `Device.swipe` sends `input swipe` clamped to the screen; `POST /api/device/swipe`
  sends one manual swipe from the dashboard and refuses while the engine runs.
- The live screen gets a `swipe screen` mode: drag on the frame to swipe.
- An action can carry `swipe: [x1, y1, x2, y2, ms]`; when it matches, the engine
  swipes instead of tapping. Probe rows carry `swipe` and the start point.
- Macros: record taps and swipes from the live screen, save them under a name in
  `<home>/macros/<name>.json`, and play them back with loops and speed.
- After a port scan, every emulator that answered shows as a button that connects.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__
from crkwraith.adb import AdbError, Device
from crkwraith.changelog import BUNDLED
from crkwraith.config import ActionSpec, Config
from crkwraith.demo import BUTTONS
from crkwraith.engine import FrameHub
from crkwraith.macros import MAX_STEPS, MacroStore, clean_step, clean_steps, run_macro, step_text
from crkwraith.probe import probe_actions
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError
from crkwraith.templates import TemplateStore

ROOT = Path(__file__).resolve().parent.parent


class _BrokenSwipeDevice:
    connected = True
    size = (1280, 720)

    def swipe(self, x1, y1, x2, y2, ms=300):
        raise AdbError(f"swipe ({x1}, {y1}) -> ({x2}, {y2}) failed: offline")


class _TapOnlyDevice:
    def __init__(self) -> None:
        self.connected = True
        self.size = (1280, 720)
        self.taps: list[tuple[int, int]] = []

    def tap(self, x, y) -> None:
        self.taps.append((int(x), int(y)))


class _FakeMacroDevice:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def tap(self, x, y) -> None:
        self.calls.append(("tap", int(x), int(y)))

    def swipe(self, x1, y1, x2, y2, ms=300) -> None:
        self.calls.append(("swipe", int(x1), int(y1), int(x2), int(y2), int(ms)))


def test_device_swipe_clamps_and_logs(tmp_path):
    state = AppState(tmp_path, demo=True)
    device = state.device
    res = state.device_swipe(200, 600, 200, 200, 350)
    assert res == {"ok": True, "x1": 200, "y1": 600, "x2": 200, "y2": 200, "ms": 350}
    assert device.swipes[-1] == (200, 600, 200, 200, 350)
    events = state.log.since(0)[1]
    assert any(e["level"] == "tap" and e["text"] == "manual swipe (200, 600) -> (200, 200) · 350 ms"
               for e in events)

    clamped = state.device_swipe(-50, 99999, 5000, -10, 99999)
    assert (clamped["x1"], clamped["y1"], clamped["x2"], clamped["y2"]) == (0, 719, 1279, 0)
    assert clamped["ms"] == 5000
    assert device.swipes[-1] == (0, 719, 1279, 0, 5000)
    assert state.device_swipe(10, 10, 10, 100, 0)["ms"] == 300


def test_device_swipe_refuses_while_engine_runs_and_without_device(tmp_path):
    state = AppState(tmp_path, demo=True)
    state.engine.start(dry=True)
    try:
        with pytest.raises(StateError) as err:
            state.device_swipe(100, 500, 100, 200)
        assert "engine is running" in str(err.value)
        state.engine.pause()
        assert state.device_swipe(100, 500, 100, 200)["ok"] is True
        state.engine.resume()
    finally:
        state.engine.stop(timeout=8.0)
    state.device = None
    with pytest.raises(StateError) as err:
        state.device_swipe(100, 500, 100, 200)
    assert "no device connected" in str(err.value)


def test_device_swipe_route_errors_and_adb_failure(tmp_path):
    state = AppState(tmp_path, demo=True)
    app = create_app(state)
    with TestClient(app) as client:
        res = client.post("/api/device/swipe", json={"x1": 640, "y1": 600, "x2": 640, "y2": 200, "ms": 250})
        assert res.status_code == 200
        assert res.json() == {"ok": True, "x1": 640, "y1": 600, "x2": 640, "y2": 200, "ms": 250}
        assert state.device.swipes[-1] == (640, 600, 640, 200, 250)

        state.engine.start(dry=True)
        try:
            busy = client.post("/api/device/swipe", json={"x1": 1, "y1": 2, "x2": 3, "y2": 4})
            assert busy.status_code == 400 and "engine is running" in busy.json()["detail"]
        finally:
            state.engine.stop(timeout=8.0)

        state.device = _BrokenSwipeDevice()
        failed = client.post("/api/device/swipe", json={"x1": 1, "y1": 2, "x2": 3, "y2": 4})
        assert failed.status_code == 502 and "offline" in failed.json()["detail"]
        assert any(e["level"] == "error" and "manual swipe failed" in e["text"] for e in state.log.since(0)[1])

        tap_only = _TapOnlyDevice()
        state.device = tap_only
        fallback = client.post("/api/device/swipe", json={"x1": 50, "y1": 60, "x2": 50, "y2": 10})
        assert fallback.status_code == 200 and tap_only.taps == [(50, 60)]
        assert any(e["text"] == "manual tap (50, 60)" for e in state.log.since(0)[1])

        state.device = None
        off = client.post("/api/device/swipe", json={"x1": 1, "y1": 2, "x2": 3, "y2": 4})
        assert off.status_code == 400 and "no device connected" in off.json()["detail"]
        bad = client.post("/api/device/swipe", json={"x1": "nope", "y1": 1, "x2": 3, "y2": 4})
        assert bad.status_code == 422


def test_adb_device_swipe_sends_input_swipe():
    device = Device("adb.exe", 16384)
    device.size = (1280, 720)
    calls: list[tuple] = []
    device.shell = lambda *args, timeout=15.0: calls.append(args) or ""
    device.swipe(100, 200, 300, 400, 250)
    assert calls == [("input", "swipe", "100", "200", "300", "400", "250")]
    device.swipe(-5, 9999, 5000, -20, 0)
    assert calls[-1] == ("input", "swipe", "0", "719", "1279", "0", "1")
    device.swipe(10, 10, 20, 20, 99999)
    assert calls[-1][-1] == "10000"


def test_frame_hub_swipe_falls_back_to_tap():
    device = _TapOnlyDevice()
    hub = FrameHub(device)
    hub.swipe(10, 20, 30, 40, 200)
    assert device.taps == [(10, 20)]


def test_action_swipe_config_round_trip_and_clamp():
    spec = ActionSpec.from_json({"name": "scroll", "template": "mail", "swipe": "100,600,100,200"})
    norm = spec.normalised()
    assert norm.swipe == [100, 600, 100, 200, 300]
    assert norm.to_json()["swipe"] == [100, 600, 100, 200, 300]

    spec2 = ActionSpec.from_json({"name": "scroll", "template": "mail", "swipe": [-5, 600, 100, 200, 99999]})
    assert spec2.normalised().swipe == [0, 600, 100, 200, 5000]

    cfg = Config.from_json({"actions": [{"name": "scroll", "template": "mail", "swipe": [10, 20, 30, 40, 0]}]})
    assert cfg.actions[0].swipe == [10, 20, 30, 40, 1]
    again = Config.from_json(cfg.to_json())
    assert again.actions[0].swipe == [10, 20, 30, 40, 1]

    plain = Config.from_json({"actions": [{"name": "tap", "template": "play"}]})
    assert plain.actions[0].swipe is None
    assert plain.to_json()["actions"][0]["swipe"] is None

    for bad in ([1, 2, 3], [1, 2, 3, 4, 5, 6], "1,2,3", [1, 2, "x", 4]):
        with pytest.raises(ValueError):
            ActionSpec.from_json({"name": "bad", "template": "t", "swipe": bad}).normalised()


def test_engine_fires_swipe_instead_of_tap(tmp_path):
    state = AppState(tmp_path, demo=True)
    frame = state.frame()
    x, y, w, h = BUTTONS["play"][:4]
    ok, buf = cv2.imencode(".png", frame[y:y + h, x:x + w])
    assert ok
    state.store.save_png("play", buf.tobytes())
    cfg = Config.from_json({
        "tick_ms": 150,
        "confidence": 0.85,
        "actions": [{"name": "scroll", "template": "play", "threshold": 0.85,
                     "cooldown_ms": 60000, "swipe": [100, 600, 100, 200, 250]}],
    })
    state.set_config(cfg.to_json())
    state.engine.start(dry=False)
    try:
        deadline = time.time() + 8.0
        while time.time() < deadline and not state.device.swipes:
            time.sleep(0.05)
    finally:
        state.engine.stop(timeout=8.0)
    assert state.device.swipes, "the engine should fire the swipe"
    assert state.device.swipes[0] == (100, 600, 100, 200, 250)
    assert state.device.taps == []
    events = state.log.since(0)[1]
    assert any(e["level"] == "tap" and "swipe (100, 600) -> (100, 200) · 250 ms" in e["text"] for e in events)
    stats = state.engine.stats
    assert stats.taps >= 1 and stats.action_counts.get("scroll", 0) >= 1


def test_probe_reports_swipe_target(tmp_path):
    screen = np.full((720, 1280, 3), 20, dtype=np.uint8)
    rng = np.random.default_rng(5)
    patch = rng.integers(0, 255, (48, 120, 3), dtype=np.uint8)
    screen[400:448, 500:620] = patch
    store = TemplateStore(tmp_path / "templates")
    ok, buf = cv2.imencode(".png", patch)
    assert ok
    store.save_png("button", buf.tobytes())
    cfg = Config(actions=[
        ActionSpec(name="scroll", template="button", threshold=0.9, swipe=[100, 600, 100, 200, 250]),
        ActionSpec(name="tap", template="button", threshold=0.9),
    ]).normalised()
    rows = {r["name"]: r for r in probe_actions(screen, cfg, store)}
    assert rows["scroll"]["swipe"] == [100, 600, 100, 200, 250]
    assert rows["scroll"]["point"] == [100, 600]
    assert rows["scroll"]["hits"] == 1
    assert rows["tap"]["swipe"] is None
    assert rows["tap"]["point"] == [560, 424]


def test_macro_store_round_trip_and_validation(tmp_path):
    store = MacroStore(tmp_path / "macros")
    assert store.list() == []
    saved = store.save("Daily Mail!", [
        {"kind": "tap", "x": 640, "y": 508},
        {"kind": "swipe", "x": 100, "y": 600, "x2": 100, "y2": 200, "ms": 250, "delay_ms": 400},
    ])
    assert saved == {"name": "daily-mail", "steps": 2}
    rows = store.list()
    assert [r["name"] for r in rows] == ["daily-mail"] and rows[0]["steps"] == 2
    steps = store.load("daily-mail")
    assert steps[0] == {"kind": "tap", "x": 640, "y": 508, "delay_ms": 0}
    assert steps[1] == {"kind": "swipe", "x": 100, "y": 600, "x2": 100, "y2": 200, "ms": 250, "delay_ms": 400}
    assert step_text(steps[0]) == "tap (640, 508)"
    assert step_text(steps[1]) == "swipe (100, 600) -> (100, 200) · 250 ms"

    clamped = clean_step({"kind": "swipe", "x": -10, "y": 99999, "x2": 5, "y2": 6,
                          "ms": 99999, "delay_ms": 999999})
    assert clamped == {"kind": "swipe", "x": 0, "y": 8191, "x2": 5, "y2": 6, "ms": 5000, "delay_ms": 60000}

    with pytest.raises(ValueError):
        clean_step({"kind": "jump", "x": 1, "y": 2})
    with pytest.raises(ValueError):
        clean_step({"kind": "tap", "x": "nope", "y": 2})
    with pytest.raises(ValueError):
        clean_steps([{"kind": "tap", "x": 1, "y": 2}] * (MAX_STEPS + 1))
    with pytest.raises(ValueError):
        store.save("empty", [])
    with pytest.raises(ValueError):
        store.load("missing")
    assert store.delete("daily-mail") is True
    assert store.delete("daily-mail") is False
    assert store.list() == []


def test_run_macro_taps_swipes_and_delays():
    device = _FakeMacroDevice()
    waits: list[float] = []
    steps = clean_steps([
        {"kind": "tap", "x": 10, "y": 20},
        {"kind": "swipe", "x": 1, "y": 2, "x2": 3, "y2": 4, "ms": 250, "delay_ms": 400},
    ])
    seen: list[tuple[int, int]] = []
    result = run_macro(device, steps, loops=2, speed=2.0, sleep=waits.append,
                       on_step=lambda loop, index, step: seen.append((loop, index)))
    assert result == {"steps": 4, "loops": 2, "stopped": False, "error": ""}
    assert device.calls == [("tap", 10, 20), ("swipe", 1, 2, 3, 4, 250)] * 2
    assert waits == [0.2, 0.2]          # 400 ms / speed 2, once per loop
    assert seen == [(0, 0), (0, 1), (1, 0), (1, 1)]


def test_run_macro_stops_on_error_and_stop_event():
    class _Boom:
        def tap(self, x, y):
            raise AdbError("offline")

    steps = clean_steps([{"kind": "tap", "x": 1, "y": 2}])
    result = run_macro(_Boom(), steps, sleep=lambda seconds: None)
    assert result["steps"] == 0 and "offline" in result["error"] and result["stopped"] is False

    device = _FakeMacroDevice()
    stop = threading.Event()
    stop.set()
    result = run_macro(device, steps, stop=stop)
    assert result["stopped"] is True and result["steps"] == 0 and device.calls == []


def test_macro_routes_save_play_stop_delete(tmp_path):
    state = AppState(tmp_path, demo=True)
    app = create_app(state)
    with TestClient(app) as client:
        saved = client.post("/api/macros", json={
            "name": "mail",
            "steps": [{"kind": "tap", "x": 640, "y": 508},
                      {"kind": "swipe", "x": 100, "y": 600, "x2": 100, "y2": 200}],
        })
        assert saved.status_code == 200
        assert saved.json()["macro"] == {"name": "mail", "steps": 2}
        assert [m["name"] for m in saved.json()["macros"]] == ["mail"]

        listed = client.get("/api/macros").json()
        assert listed["macros"][0]["name"] == "mail" and listed["macro"]["playing"] is False

        played = client.post("/api/macros/mail/play", json={"loops": 1, "speed": 4.0})
        assert played.status_code == 200
        deadline = time.time() + 5.0
        while time.time() < deadline and state.macro_status()["playing"]:
            time.sleep(0.02)
        status = state.macro_status()
        assert status["playing"] is False and status["steps_done"] == 2 and status["error"] == ""
        assert state.device.taps[-1] == (640, 508)
        assert state.device.swipes[-1] == (100, 600, 100, 200, 300)
        events = state.log.since(0)[1]
        assert any(e["level"] == "tap" and e["text"] == "macro tap (640, 508)" for e in events)
        assert any(e["text"] == "macro swipe (100, 600) -> (100, 200) · 300 ms" for e in events)
        assert any("macro done (2 steps)" in e["text"] for e in events)

        stopped = client.post("/api/macros/stop")
        assert stopped.status_code == 200 and stopped.json()["playing"] is False

        bad = client.post("/api/macros", json={"name": "bad", "steps": [{"kind": "jump"}]})
        assert bad.status_code == 400
        missing = client.post("/api/macros/nope/play")
        assert missing.status_code == 400 and "no macro named nope" in missing.json()["detail"]

        deleted = client.delete("/api/macros/mail")
        assert deleted.status_code == 200 and deleted.json()["macros"] == []
        assert client.delete("/api/macros/mail").status_code == 404


def test_macro_play_refuses_while_engine_runs(tmp_path):
    state = AppState(tmp_path, demo=True)
    state.save_macro("mail", [{"kind": "tap", "x": 10, "y": 10}])
    state.engine.start(dry=True)
    try:
        with pytest.raises(StateError) as err:
            state.play_macro("mail")
        assert "engine is running" in str(err.value)
        state.engine.pause()
        state.play_macro("mail", loops=1, speed=4.0)
        deadline = time.time() + 5.0
        while time.time() < deadline and state.macro_status()["playing"]:
            time.sleep(0.02)
        assert state.macro_status()["steps_done"] == 1
        state.engine.resume()
    finally:
        state.engine.stop(timeout=8.0)


def test_ui_hooks_for_swipe_macros_and_scan_picker():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    check = (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")

    for hook in ('id="btnSwipeMode"', 'class="c-swipe"', 'id="macroCard"', 'id="btnMacroRecord"',
                 'id="macroSteps"', 'id="macroName"', 'id="btnMacroSave"', 'id="macroSelect"',
                 'id="btnMacroPlay"', 'id="btnMacroStop"', 'id="btnMacroDelete"', 'id="scanList"'):
        assert hook in html, hook
    assert html.index('id="btnTapMode"') < html.index('id="btnSwipeMode"') < html.index('id="btnCapture"')

    for hook in (
        "function startSwipeMode()",
        "function sendManualSwipe(x1, y1, x2, y2, ms)",
        "api('/api/device/swipe', { method: 'POST', body: { x1, y1, x2, y2, ms } })",
        "state.swipeMode = true;",
        "if (state.swipeMode) redrawCrop();",
        "function drawSwipeMark(mark)",
        "if (mode === 'swipe') return 'Drag on the screen to swipe · Esc cancels';",
        "swipe mode — drag on the screen to swipe (Esc cancels)",
        "recordMacroStep({ kind: 'tap', x: res.x, y: res.y });",
        "recordMacroStep({ kind: 'swipe', x: res.x1, y: res.y1, x2: res.x2, y2: res.y2, ms: res.ms });",
        "function renderMacros(snap)",
        "function recordMacroStep(step)",
        "api('/api/macros', { method: 'POST', body: { name, steps: state.macroSteps } })",
        "api(`/api/macros/${encodeURIComponent(name)}/play`, { method: 'POST', body: { loops: 1, speed: 1 } })",
        "api('/api/macros/stop', { method: 'POST' })",
        "api(`/api/macros/${encodeURIComponent(name)}`, { method: 'DELETE' })",
        "function renderScanList(rows)",
        "class=\"btn sm ghost scan-pick",
        "action.swipe = [Number(match[1]), Number(match[2]), Number(match[3]), Number(match[4])];",
        "swipe (${r.swipe[0]}, ${r.swipe[1]}) -> (${r.swipe[2]}, ${r.swipe[3]})",
    ):
        assert hook in js, hook

    for hook in (".c-swipe {", ".macro-row {", ".macro-step {", ".scan-list {", ".btn.rec {"):
        assert hook in css, hook

    for hook in ("btnSwipeMode", "btnMacroRecord", "btnMacroSave", "btnMacroPlay", "scan-pick", "a-swipe"):
        assert hook in check, hook


def test_fullauto_lost_window_check_is_not_duplicated():
    source = (ROOT / "crkwraith" / "fullauto.py").read_text(encoding="utf-8")
    assert source.count('plan.stop("game window lost")') == 1


def test_version_and_docs_for_1_89_0():
    assert __version__ == "1.109.0"
    assert 'version = "1.109.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.89.0" in changelog and "Swipe" in changelog and "Macros" in changelog
    assert BUNDLED[0]["version"] == "1.109.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.109.0", "1.108.0", "1.107.0", "1.106.0"]
    assert len(BUNDLED) == 12
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "POST | `/api/device/swipe`" in readme
    assert "CRK-Wraith-Setup-1.109.0.exe" in readme
    assert "What 1.89.0 changes" in readme
    assert "swipe screen" in readme and "Macros" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "device_swipe" in agents and "macros.py" in agents
    assert (ROOT / "docs" / "research" / "round-1.89.0.md").is_file()
