"""Probe: score every action against one frame, through probe_actions and POST /api/probe."""
import base64

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from crkwraith.config import ActionSpec, Config
from crkwraith.demo import BUTTONS
from crkwraith.probe import check_templates, probe_actions
from crkwraith.server import create_app
from crkwraith.state import AppState
from crkwraith.templates import TemplateStore

ENTRY_KEYS = {"name", "template", "threshold", "enabled", "missing", "score", "hit", "hits", "point", "swipe", "suggested"}


# -- probe_actions on a synthetic frame -----------------------------------

def synthetic(tmp_path):
    """Screen with a noisy patch at x 500..620, y 400..448 (centre 560, 424)."""
    screen = np.full((720, 1280, 3), 20, dtype=np.uint8)
    rng = np.random.default_rng(11)
    patch = rng.integers(0, 255, (48, 120, 3), dtype=np.uint8)
    screen[400:448, 500:620] = patch
    store = TemplateStore(tmp_path / "templates")
    ok, buf = cv2.imencode(".png", patch)
    assert ok
    store.save_png("button", buf.tobytes())
    return screen, store


def test_probe_actions_reports_every_action_in_config_order(tmp_path):
    screen, store = synthetic(tmp_path)
    cfg = Config(actions=[
        ActionSpec(name="ghost", template="ghost", threshold=0.8),
        ActionSpec(name="visible", template="button", threshold=0.9),
        ActionSpec(name="off", template="button", threshold=0.9, enabled=False),
    ]).normalised()
    results = probe_actions(screen, cfg, store)
    assert [r["name"] for r in results] == ["ghost", "visible", "off"]
    for entry in results:
        assert set(entry) == ENTRY_KEYS

    ghost, visible, off = results
    assert ghost["missing"] is True
    assert ghost["score"] == 0.0
    assert ghost["hit"] is False
    assert ghost["point"] is None
    assert ghost["template"] == "ghost"
    assert ghost["threshold"] == 0.8
    assert ghost["suggested"] is None

    assert visible["missing"] is False
    assert visible["score"] > 0.99
    assert visible["hit"] is True
    assert visible["point"] == [560, 424]
    assert visible["enabled"] is True
    assert visible["suggested"] == round(min(0.999, visible["score"] - 0.05), 2)

    # disabled actions are still scored — the dashboard shows what an action would do
    assert off["enabled"] is False
    assert off["hit"] is True


def test_probe_actions_honours_roi(tmp_path):
    screen, store = synthetic(tmp_path)
    cfg = Config(actions=[
        ActionSpec(name="in-roi", template="button", threshold=0.9, roi=[480, 380, 200, 120]),
        ActionSpec(name="out-roi", template="button", threshold=0.9, roi=[0, 0, 300, 300]),
        ActionSpec(name="tiny-roi", template="button", threshold=0.9, roi=[480, 380, 40, 40]),
    ]).normalised()
    results = {r["name"]: r for r in probe_actions(screen, cfg, store)}
    assert results["in-roi"]["hit"] is True
    assert results["in-roi"]["score"] > 0.99
    assert results["in-roi"]["point"] == [560, 424]
    assert results["out-roi"]["hit"] is False
    assert results["out-roi"]["score"] < 0.9
    # ROI smaller than the template cannot match at all
    assert results["tiny-roi"]["hit"] is False
    assert results["tiny-roi"]["score"] == 0.0
    assert results["tiny-roi"]["point"] is None
    assert results["tiny-roi"]["missing"] is False


def test_probe_actions_threshold_boundary(tmp_path):
    screen, store = synthetic(tmp_path)
    cfg = Config(actions=[
        ActionSpec(name="easy", template="button", threshold=0.5),
        ActionSpec(name="strict", template="button", threshold=0.999),
    ]).normalised()
    results = {r["name"]: r for r in probe_actions(screen, cfg, store)}
    assert results["easy"]["hit"] is True
    assert results["strict"]["score"] >= 0.999
    assert results["strict"]["hit"] is True


# -- POST /api/probe ------------------------------------------------------

@pytest.fixture()
def client(tmp_path):
    state = AppState(tmp_path, demo=True)
    app = create_app(state)
    with TestClient(app) as test_client:
        test_client.state = state
        test_client.tmp_path = tmp_path
        yield test_client


def crop_png(frame: np.ndarray, name: str) -> str:
    x, y, w, h = BUTTONS[name][:4]
    crop = frame[y:y + h, x:x + w]
    ok, buf = cv2.imencode(".png", crop)
    assert ok
    return "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode()


def demo_frame(client) -> np.ndarray:
    res = client.get("/api/frame")
    assert res.status_code == 200
    return cv2.imdecode(np.frombuffer(res.content, np.uint8), cv2.IMREAD_COLOR)


def test_api_probe_scores_actions_against_the_live_frame(client):
    # crop from the raw demo frame, not the JPEG /api/frame — probe scores the raw capture
    frame = client.state.device.capture()
    res = client.post("/api/templates", json={"name": "play", "png": crop_png(frame, "play")})
    assert res.status_code == 200

    cfg = {
        "confidence": 0.85,
        "tick_ms": 150,
        "template_width": 1280,
        "actions": [
            {"name": "play", "template": "play", "threshold": 0.85, "cooldown_ms": 150},
            {"name": "ghost", "template": "ghost", "threshold": 0.8},
            {"name": "roi-miss", "template": "play", "threshold": 0.85, "roi": [0, 0, 200, 200]},
            {"name": "off-play", "template": "play", "threshold": 0.85, "enabled": False},
        ],
    }
    assert client.put("/api/config", json=cfg).status_code == 200

    res = client.post("/api/probe")
    assert res.status_code == 200
    body = res.json()
    assert set(body) == {"results"}
    results = body["results"]
    assert [r["name"] for r in results] == ["play", "ghost", "roi-miss", "off-play"]
    for entry in results:
        assert set(entry) == ENTRY_KEYS

    play, ghost, roi_miss, off_play = results

    assert play["missing"] is False
    assert play["hit"] is True
    assert play["score"] > 0.99
    bx, by, bw, bh = BUTTONS["play"][:4]
    px, py = play["point"]
    assert bx <= px <= bx + bw and by <= py <= by + bh
    assert play["threshold"] == 0.85
    assert play["enabled"] is True
    assert play["suggested"] == round(min(0.999, play["score"] - 0.05), 2)

    assert ghost["missing"] is True
    assert ghost["score"] == 0.0
    assert ghost["hit"] is False
    assert ghost["point"] is None
    assert ghost["suggested"] is None

    assert roi_miss["missing"] is False
    assert roi_miss["hit"] is False
    assert roi_miss["score"] < 0.85

    assert off_play["enabled"] is False
    assert off_play["hit"] is True

    # probing must never tap
    assert client.state.device.taps == []


def test_api_probe_without_a_device_returns_400(tmp_path):
    state = AppState(tmp_path, demo=False)
    assert state.device is None
    app = create_app(state)
    with TestClient(app) as offline:
        res = offline.post("/api/probe")
        assert res.status_code == 400
        assert "no device" in res.json()["detail"]
        # the README path: /api/probe on an idle install must not 500
        assert offline.get("/api/state").json()["engine"] is None


# -- v1.4: hits count and tap_all point -----------------------------------

PROBE_BOXES = [(80, 60), (500, 60), (900, 300)]      # three copies of one 60x40 crop


def three_copy_setup(tmp_path):
    rng = np.random.default_rng(41)
    crop = rng.integers(0, 255, (40, 60, 3), dtype=np.uint8)
    screen = np.full((720, 1280, 3), 20, dtype=np.uint8)
    for x, y in PROBE_BOXES:
        screen[y:y + 40, x:x + 60] = crop
    store = TemplateStore(tmp_path / "templates")
    ok, buf = cv2.imencode(".png", crop)
    assert ok
    store.save_png("tag", buf.tobytes())
    centres = [(x + 30, y + 20) for x, y in PROBE_BOXES]
    return screen, store, centres


def test_probe_tap_all_reports_every_hit_and_ignores_the_tap_override(tmp_path):
    screen, store, centres = three_copy_setup(tmp_path)
    cfg = Config(actions=[
        ActionSpec(name="all", template="tag", threshold=0.9, tap_all=True,
                   tap=[11, 22], offset=[5, -4]),
    ]).normalised()
    entry = probe_actions(screen, cfg, store)[0]
    assert entry["hit"] is True
    assert entry["hits"] == 3
    expected = [(cx + 5, cy - 4) for cx, cy in centres]
    assert tuple(entry["point"]) in expected, entry["point"]
    assert entry["point"] != [11, 22]


def test_probe_normal_action_reports_one_hit_and_honours_the_tap_override(tmp_path):
    screen, store, centres = three_copy_setup(tmp_path)
    cfg = Config(actions=[
        ActionSpec(name="fixed", template="tag", threshold=0.9, tap=[11, 22]),
        ActionSpec(name="centre", template="tag", threshold=0.9, offset=[5, -4]),
    ]).normalised()
    results = {r["name"]: r for r in probe_actions(screen, cfg, store)}
    fixed, centre = results["fixed"], results["centre"]
    assert fixed["hit"] is True
    assert fixed["hits"] == 1
    assert fixed["point"] == [11, 22]
    assert centre["hit"] is True
    assert centre["hits"] == 1
    assert tuple(centre["point"]) in [(cx + 5, cy - 4) for cx, cy in centres], centre["point"]


def test_probe_miss_and_missing_template_report_zero_hits(tmp_path):
    _screen, store, _centres = three_copy_setup(tmp_path)
    blank = np.full((720, 1280, 3), 20, dtype=np.uint8)
    cfg = Config(actions=[
        ActionSpec(name="miss", template="tag", threshold=0.9),
        ActionSpec(name="ghost", template="ghost", threshold=0.9),
        ActionSpec(name="ghost-all", template="ghost", threshold=0.9, tap_all=True),
    ]).normalised()
    results = {r["name"]: r for r in probe_actions(blank, cfg, store)}
    assert results["miss"]["hit"] is False
    assert results["miss"]["hits"] == 0
    assert results["ghost"]["missing"] is True
    assert results["ghost"]["hits"] == 0
    assert results["ghost"]["point"] is None
    assert results["ghost-all"]["missing"] is True
    assert results["ghost-all"]["hits"] == 0


# -- v1.6: match_grayscale ------------------------------------------------

def test_probe_actions_grayscale_uses_luminance_only(tmp_path):
    # noise crop template, screen holds the same pattern as its grayscale copy
    rng = np.random.default_rng(61)
    crop = rng.integers(0, 255, (30, 40, 3), dtype=np.uint8)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    screen = np.full((180, 320, 3), 24, dtype=np.uint8)
    screen[60:90, 80:120] = np.dstack([gray, gray, gray])

    store = TemplateStore(tmp_path / "templates")
    ok, buf = cv2.imencode(".png", crop)
    assert ok
    store.save_png("play", buf.tobytes())

    gray_cfg = Config(match_grayscale=True, actions=[
        ActionSpec(name="play", template="play", threshold=0.9),
    ]).normalised()
    colour_cfg = Config(match_grayscale=False, actions=[
        ActionSpec(name="play", template="play", threshold=0.9),
    ]).normalised()

    gray_entry = probe_actions(screen, gray_cfg, store)[0]
    colour_entry = probe_actions(screen, colour_cfg, store)[0]

    assert gray_entry["hit"] is True
    assert gray_entry["score"] >= gray_cfg.actions[0].threshold
    assert gray_entry["score"] > 0.99
    assert gray_entry["point"] == [100, 75]
    assert gray_entry["missing"] is False

    assert colour_entry["hit"] is False
    assert colour_entry["score"] < colour_cfg.actions[0].threshold
    assert colour_entry["score"] < gray_entry["score"]
    assert colour_entry["missing"] is False


# -- check_templates: score every stored template on one frame -------------

def test_check_templates_scores_every_template_best_first(tmp_path):
    screen, store = synthetic(tmp_path)
    cfg = Config(confidence=0.95, actions=[]).normalised()
    # a second template that is not on the screen at all
    other = np.random.default_rng(22).integers(0, 255, (30, 40, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".png", other)
    assert ok
    store.save_png("ghost", buf.tobytes())
    rows = check_templates(screen, cfg, store)
    assert [r["name"] for r in rows] == ["button", "ghost"]
    button, ghost = rows
    assert set(button) == {"name", "score", "ok", "point"}
    assert button["score"] > 0.99 and button["ok"] is True
    assert button["point"] == [560, 424]
    assert ghost["ok"] is False and ghost["score"] < 0.95
    assert rows == sorted(rows, key=lambda r: (-r["score"], r["name"]))


def test_check_templates_uses_confidence_threshold_and_grayscale(tmp_path):
    screen, store = synthetic(tmp_path)
    # a slightly damaged copy of the patch: high score, but below a strict threshold
    noisy = screen[400:448, 500:620].copy()
    noisy[::4, :, :] = 0
    ok, buf = cv2.imencode(".png", noisy)
    assert ok
    store.save_png("almost", buf.tobytes())
    strict = Config(confidence=0.999, match_grayscale=True, actions=[]).normalised()
    rows = {r["name"]: r for r in check_templates(screen, strict, store)}
    assert set(rows) == {"button", "almost"}
    assert rows["button"]["score"] > 0.99 and rows["button"]["ok"] is True
    assert rows["almost"]["ok"] is False and rows["almost"]["score"] > 0.5
    loose = Config(confidence=0.4, match_grayscale=True, actions=[]).normalised()
    rows = {r["name"]: r for r in check_templates(screen, loose, store)}
    assert rows["almost"]["ok"] is True and rows["button"]["ok"] is True


def test_check_templates_is_empty_without_templates(tmp_path):
    empty = TemplateStore(tmp_path / "templates")
    rows = check_templates(np.zeros((180, 320, 3), np.uint8), Config(actions=[]).normalised(), empty)
    assert rows == []
