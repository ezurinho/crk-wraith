"""crk-wraith 1.87.0: tap the live screen, pick points on the frame, crop from a stop frame, use a probe score.

- `POST /api/device/tap` sends one manual tap (or hold) to the device from the dashboard.
  It clamps to the screen, logs `manual tap (x, y)` at tap level and refuses while the
  engine is tapping (a manual pause lets it through).
- The live screen gets a `tap screen` mode: click the frame to tap, with a marker and
  live coordinates. Point pickers fill an action's tap override and the recovery taps
  from a click on the frame.
- The last stop frame can be cropped into a template: the frame that stopped a run
  becomes a new crop without waiting for the popup to show up live again.
- Probe rows carry `suggested` (score minus 0.05, only when the score is at least 0.5)
  and the dashboard has a `use 0.XX` button that writes it into the draft threshold.
"""

from __future__ import annotations

import base64
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__
from crkwraith.adb import AdbError
from crkwraith.changelog import BUNDLED
from crkwraith.config import ActionSpec, Config
from crkwraith.demo import BUTTONS
from crkwraith.probe import probe_actions, suggest_threshold
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError
from crkwraith.templates import TemplateStore

ROOT = Path(__file__).resolve().parent.parent


class _PressDevice:
    def __init__(self) -> None:
        self.connected = True
        self.size = (1280, 720)
        self.taps: list[tuple[int, int]] = []
        self.presses: list[tuple[int, int, int]] = []

    def tap(self, x: int, y: int) -> None:
        self.taps.append((int(x), int(y)))

    def press(self, x: int, y: int, ms: int = 0) -> None:
        self.presses.append((int(x), int(y), int(ms)))


class _TapOnlyDevice:
    def __init__(self) -> None:
        self.connected = True
        self.size = (1280, 720)
        self.taps: list[tuple[int, int]] = []

    def tap(self, x: int, y: int) -> None:
        self.taps.append((int(x), int(y)))


class _BrokenDevice:
    connected = True
    size = (1280, 720)

    def tap(self, x: int, y: int) -> None:
        raise AdbError(f"tap ({x}, {y}) failed: offline")


def test_device_tap_taps_clamps_and_logs(tmp_path):
    state = AppState(tmp_path, demo=True)
    device = state.device
    assert device.scene == "home"
    res = state.device_tap(640, 508)
    assert res == {"ok": True, "x": 640, "y": 508, "hold_ms": 0}
    assert device.taps[-1] == (640, 508)
    assert device.scene == "result"          # tapping PLAY on the demo home screen moves on
    events = state.log.since(0)[1]
    assert any(e["level"] == "tap" and e["text"] == "manual tap (640, 508)" for e in events)

    clamped = state.device_tap(-40, 99999)
    assert (clamped["x"], clamped["y"]) == (0, 719)
    assert device.taps[-1] == (0, 719)
    assert any(e["text"] == "manual tap (0, 719)" for e in state.log.since(0)[1])


def test_device_tap_refuses_while_engine_runs_and_without_device(tmp_path):
    state = AppState(tmp_path, demo=True)
    state.engine.start(dry=True)
    try:
        with pytest.raises(StateError) as err:
            state.device_tap(100, 100)
        assert "engine is running" in str(err.value)
        state.engine.pause()
        assert state.device_tap(100, 100)["ok"] is True
        state.engine.resume()
    finally:
        state.engine.stop(timeout=8.0)
    state.device = None
    with pytest.raises(StateError) as err:
        state.device_tap(100, 100)
    assert "no device connected" in str(err.value)


def test_device_tap_hold_uses_press_and_falls_back_to_tap(tmp_path):
    state = AppState(tmp_path, demo=True)
    press_device = _PressDevice()
    state.device = press_device
    res = state.device_tap(200, 300, 450)
    assert res["hold_ms"] == 450
    assert press_device.presses == [(200, 300, 450)] and press_device.taps == []
    assert any(e["text"] == "manual hold (200, 300, 450 ms)" for e in state.log.since(0)[1])
    big = state.device_tap(10, 20, 99999)
    assert big["hold_ms"] == 3000 and press_device.presses[-1] == (10, 20, 3000)

    tap_only = _TapOnlyDevice()
    state.device = tap_only
    res = state.device_tap(50, 60, 500)
    assert res["hold_ms"] == 500
    assert tap_only.taps == [(50, 60)]
    assert any(e["text"] == "manual tap (50, 60)" for e in state.log.since(0)[1])


def test_device_tap_route_errors_and_adb_failure(tmp_path):
    state = AppState(tmp_path, demo=True)
    app = create_app(state)
    with TestClient(app) as client:
        res = client.post("/api/device/tap", json={"x": 640, "y": 508})
        assert res.status_code == 200
        assert res.json() == {"ok": True, "x": 640, "y": 508, "hold_ms": 0}
        assert state.device.scene == "result"

        state.engine.start(dry=True)
        try:
            busy = client.post("/api/device/tap", json={"x": 10, "y": 10})
            assert busy.status_code == 400 and "engine is running" in busy.json()["detail"]
        finally:
            state.engine.stop(timeout=8.0)

        state.device = _BrokenDevice()
        failed = client.post("/api/device/tap", json={"x": 10, "y": 10})
        assert failed.status_code == 502 and "offline" in failed.json()["detail"]
        assert any(e["level"] == "error" and "manual tap failed" in e["text"] for e in state.log.since(0)[1])

        state.device = None
        off = client.post("/api/device/tap", json={"x": 10, "y": 10})
        assert off.status_code == 400 and "no device connected" in off.json()["detail"]
        bad = client.post("/api/device/tap", json={"x": "nope", "y": 1})
        assert bad.status_code == 422


def test_suggest_threshold_cases():
    assert suggest_threshold(1.0) == 0.95
    assert suggest_threshold(0.97) == 0.92
    assert suggest_threshold(0.85) == 0.8
    assert suggest_threshold(0.5) == 0.45
    assert suggest_threshold(0.49) is None
    assert suggest_threshold(0.0) is None
    assert suggest_threshold(None) is None
    assert suggest_threshold("junk") is None
    assert suggest_threshold(0.55, margin=0.1) == 0.45


def test_probe_carries_suggested_threshold(tmp_path):
    screen = np.full((720, 1280, 3), 20, dtype=np.uint8)
    rng = np.random.default_rng(3)
    patch = rng.integers(0, 255, (48, 120, 3), dtype=np.uint8)
    screen[400:448, 500:620] = patch
    store = TemplateStore(tmp_path / "templates")
    ok, buf = cv2.imencode(".png", patch)
    assert ok
    store.save_png("button", buf.tobytes())
    cfg = Config(actions=[
        ActionSpec(name="hit", template="button", threshold=0.9),
        ActionSpec(name="ghost", template="ghost", threshold=0.9),
    ]).normalised()
    rows = {r["name"]: r for r in probe_actions(screen, cfg, store)}
    assert rows["hit"]["suggested"] == round(min(0.999, rows["hit"]["score"] - 0.05), 2)
    assert rows["hit"]["suggested"] >= 0.9
    assert rows["ghost"]["suggested"] is None


def test_crop_from_stop_frame_saves_a_template_that_matches(tmp_path):
    state = AppState(tmp_path, demo=True)
    app = create_app(state)
    with TestClient(app) as client:
        frame = state.frame()
        x, y, w, h = BUTTONS["play"][:4]
        state.save_stop_frame(frame, "stop template matched (tickets-empty, score 0.93)")
        latest = client.get("/api/report/frames/latest")
        assert latest.status_code == 200
        png = cv2.imdecode(np.frombuffer(latest.content, np.uint8), cv2.IMREAD_COLOR)
        assert png is not None and png.shape[:2] == frame.shape[:2]
        crop = png[y:y + h, x:x + w]
        ok, buf = cv2.imencode(".png", crop)
        assert ok
        data_url = "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode()
        saved = client.post("/api/templates", json={"name": "play-from-frame", "png": data_url})
        assert saved.status_code == 200
        assert (saved.json()["width"], saved.json()["height"]) == (w, h)
        cfg = client.get("/api/config").json()
        cfg["actions"] = [{"name": "play", "template": "play-from-frame", "threshold": 0.85}]
        assert client.put("/api/config", json=cfg).status_code == 200
        probe = client.post("/api/probe").json()["results"][0]
        assert probe["hit"] is True and probe["score"] > 0.99


def test_ui_hooks_for_tap_pick_crop_and_probe_use():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    check = (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")

    for hook in ('id="btnTapMode"', 'id="previewCoords"', 'id="btnFrameCrop"', 'id="btnCaptureLabel"',
                 'id="btnRecoverTapPick"', 'id="btnRecoverTapsPick"', 'class="pick-cell"'):
        assert hook in html, hook
    assert html.index('id="btnCheckTpl"') < html.index('id="btnTapMode"') < html.index('id="btnCapture"')
    assert html.index('id="btnFrameCrop"') < html.index('id="btnClearFrames"')
    assert html.index('id="previewMeta"') < html.index('id="previewCoords"') < html.index('id="captureState"')

    for hook in (
        "function canvasMode()",
        "const capLabel = $('#btnCaptureLabel');",
        "if (capLabel) capLabel.textContent",
        "function modeHint(mode)",
        "function drawTapMark(mark)",
        "function exitCanvas()",
        "function startTapMode()",
        "function startPickDraw(handle)",
        "function sendManualTap(x, y)",
        "function applyPickFromPoint(p)",
        "function startFrameCrop()",
        "api('/api/device/tap', { method: 'POST', body: { x, y } })",
        "state.tapMode = true;",
        "if (state.tapMode) redrawCrop();",
        "startPickDraw({ kind: 'action-tap', index, name: action.name })",
        "startPickDraw({ kind: 'recover-tap' })",
        "startPickDraw({ kind: 'recover-taps' })",
        "recovery sequence is full (4 points)",
        "state.draft.recover_tap = [p.x, p.y];",
        "state.draft.recover_taps = [...list, [p.x, p.y]];",
        "target.tap = [p.x, p.y];",
        "fetch(`/api/report/frames/latest?t=${Date.now()}`)",
        "state.cropFromFrame = true;",
        "tap mode — click the screen to tap (Esc cancels)",
        "pick mode — click the tap point for ${modeName()} (Esc cancels)",
        "crop mode — drag a box on the stop frame",
        "!state.pickDraw",
        "class=\"btn sm ghost probe-use\"",
        "threshold for ${action.name} set to ${next.toFixed(2)} — save config to keep it",
        "action.threshold = next;",
    ):
        assert hook in js, hook
    assert "exitCrop" not in js and "setCropUi" not in js

    for hook in (".pick-cell {", ".preview canvas.tap-on { cursor: pointer; }", ".probe-use {",
                 ".c-tap { width: 182px; }"):
        assert hook in css, hook

    for hook in ("btnTapMode", "btnFrameCrop", "a-tap-pick", "probe-use", "btnRecoverTapPick"):
        assert hook in check, hook


def test_version_and_docs_for_1_87_0():
    assert __version__ == "1.108.0"
    assert 'version = "1.108.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.87.0" in changelog and "Tap the live screen" in changelog
    assert BUNDLED[0]["version"] == "1.108.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.108.0", "1.107.0", "1.106.0", "1.105.0"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "POST | `/api/device/tap`" in readme
    assert "CRK-Wraith-Setup-1.108.0.exe" in readme
    assert "crop template" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "device_tap" in agents
