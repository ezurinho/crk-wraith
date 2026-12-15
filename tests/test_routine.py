"""Tests for the full routine proof: routine device, config, seeding and the run itself."""
from __future__ import annotations

import itertools
import time

from crkwraith.config import Config
from crkwraith.routine import (
    EXPECTED_ACTIONS,
    ROUTINE_CROPS,
    RoutineDevice,
    routine_config,
    run_routine,
    template_data_urls,
    validate_routine,
)
from crkwraith.state import AppState


def test_routine_config_validates_and_makes_post_tap_bind():
    cfg = Config.from_json(routine_config())
    assert [a.name for a in cfg.actions if a.enabled] == list(EXPECTED_ACTIONS)
    assert cfg.stop_template == "tickets-empty"
    assert cfg.require_package == "com.devsisters.ck"
    by_name = {a.name: a for a in cfg.actions}
    assert by_name["rewards"].tap_all is True
    assert by_name["ready"].confirm_ticks == 2
    assert by_name["confirm"].require_gone is True
    assert by_name["confirm"].cooldown_ms == 0
    # the settle floor must outlast the tick period, otherwise it proves nothing
    assert cfg.post_tap_ms > cfg.tick_ms
    assert by_name["tickets-empty"].enabled is False


def test_routine_templates_are_distinct_crops_of_their_scenes():
    device = RoutineDevice()
    urls = template_data_urls(device)
    assert set(urls) == set(ROUTINE_CROPS)
    assert len(set(urls.values())) == len(ROUTINE_CROPS)


def test_routine_device_walks_the_scenes_in_order():
    device = RoutineDevice(max_loops=1)
    device.capture()                                    # home
    device.tap(640, 508)                                # play -> battle
    device.capture()
    device.capture()
    assert device.scene == "battle"
    device.capture()
    assert device.scene == "ready"
    device.tap(*[ROUTINE_CROPS["ready"][1][0] + 10, ROUTINE_CROPS["ready"][1][1] + 10])
    assert device.scene == "result"
    claim = ROUTINE_CROPS["claim"][1]
    device.tap(claim[0] + 10, claim[1] + 10)
    assert device.scene == "reward"
    confirm = ROUTINE_CROPS["confirm"][1]
    device.tap(confirm[0] + 10, confirm[1] + 10)
    device.capture()                                    # one lagged reward capture
    assert device.scene == "reward"
    device.capture()                                    # out-of-tickets dialog
    assert device.scene == "empty"
    assert [tr["to"] for tr in device.transitions] == ["battle", "ready", "result", "reward", "empty"]
    device.reset_scene()
    assert device.scene == "home" and device.loops == 0 and not device.capture_log


def test_routine_state_seeds_itself_on_first_start(tmp_path):
    state = AppState(tmp_path, demo=True, routine=True)
    assert isinstance(state.device, RoutineDevice)
    assert {t.name for t in state.store.list()} == set(ROUTINE_CROPS)
    assert state.config.stop_template == "tickets-empty"
    assert state.config.template_width == 1280
    state.shutdown()


def test_whole_routine_runs_start_to_finish():
    report = run_routine(max_loops=2, timeout=30.0)
    assert report["failures"] == []
    assert report["ok"] is True
    assert report["timed_out"] is False
    assert report["loops"] == 2 and report["scene"] == "empty"
    assert report["stats"]["action_counts"] == {name: 2 for name in EXPECTED_ACTIONS}
    taps = report["taps"]
    assert len(taps) == 14
    # tap_all: the three reward tiles are cleared in one tick (same millisecond window)
    first_batch = [t for t in taps if t["loop"] == 0 and t["scene"] == "home"][:3]
    assert len({(t["x"], t["y"]) for t in first_batch}) == 3
    assert max(t["t"] for t in first_batch) - min(t["t"] for t in first_batch) < 0.05
    # confirm_ticks = 2: every ready tap had at least two matching captures before it
    for tap in (t for t in taps if t["button"] == "ready"):
        seen = [c for c in report["captures"] if c["scene"] == "ready" and c["t"] <= tap["t"]]
        assert len(seen) >= 2
    # require_gone + lag: exactly one confirm tap per round, yet a lagged reward capture followed it
    for tap in (t for t in taps if t["button"] == "confirm"):
        lagged = [c for c in report["captures"]
                  if c["t"] > tap["t"] and c["scene"] == "reward" and c["loop"] == tap["loop"]]
        assert len(lagged) >= 1
    assert sum(1 for t in taps if t["button"] == "confirm") == 2
    # post_tap_ms binds: the capture after a tap waits longer than the tick period
    settle = report["config"]["post_tap_ms"] / 1000.0
    for prev, cap in itertools.pairwise(report["captures"]):
        between = [t for t in taps if prev["t"] < t["t"] <= cap["t"]]
        if between:
            gap = cap["t"] - max(t["t"] for t in between)
            assert gap >= settle - 0.03
            assert gap > report["config"]["tick_ms"] / 1000.0
    assert report["stats"]["stop_reason"].startswith("stop template matched (tickets-empty, score ")
    assert report["stats"]["failures"] == 0


def test_without_require_gone_the_lagged_capture_double_taps_confirm():
    cfg = routine_config(1)
    for action in cfg["actions"]:
        if action["name"] == "confirm":
            action["require_gone"] = False
    started = time.monotonic()
    report = run_routine(max_loops=1, timeout=30.0, config_overrides=cfg)
    assert time.monotonic() - started < 30.0
    assert report["stats"]["action_counts"]["confirm"] == 2      # the lag caused a second tap
    assert report["failures"], "validation should reject the double tap"
    assert report["ok"] is False


def test_validate_flags_a_broken_stop():
    report = run_routine(max_loops=1, timeout=30.0)
    assert report["ok"] is True
    broken = dict(report)
    broken["stats"] = {**report["stats"], "stop_reason": "max runtime reached (20s)"}
    fails = validate_routine(broken)
    assert any("stop_reason" in f for f in fails)
    broken_scene = dict(report, scene="reward")
    assert any("final scene" in f for f in validate_routine(broken_scene))


def test_cli_parser_accepts_routine_flag():
    from crkwraith.cli import build_parser

    args = build_parser().parse_args(["--routine", "--no-browser"])
    assert args.routine is True
    assert args.demo is False


def test_routine_over_the_http_api(tmp_path):
    """The same routine started through the dashboard API: POST /api/engine/start, poll, stop."""
    from fastapi.testclient import TestClient

    from crkwraith.server import create_app

    state = AppState(tmp_path, demo=True, routine=True)
    state.store.list()                                   # templates seeded on first start
    with TestClient(create_app(state)) as client:
        started = client.post("/api/engine/start", json={"dry": False})
        assert started.status_code == 200 and started.json()["running"] is True
        deadline = time.time() + 30.0
        snap = client.get("/api/state").json()
        while time.time() < deadline and snap["engine"]["running"]:
            time.sleep(0.05)
            snap = client.get("/api/state").json()
        engine = snap["engine"]
        assert engine["running"] is False
        assert engine["stop_reason"].startswith("stop template matched (tickets-empty, score ")
        assert engine["action_counts"] == {name: 2 for name in EXPECTED_ACTIONS}
        assert engine["taps"] == 14 and engine["failures"] == 0
        events = client.get("/api/events?since=0").json()["events"]
        assert sum(1 for ev in events if ev["level"] == "tap") == 14
        assert any(ev["text"].startswith("rewards · score ") and ev["text"].endswith(" · x3")
                   for ev in events)
        assert any("stopping — stop template matched (tickets-empty" in ev["text"] for ev in events)
