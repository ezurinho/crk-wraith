"""Tests for the full routine proof: routine device, config, seeding and the run itself."""
from __future__ import annotations

import itertools
import time

from crkwraith.config import Config
from crkwraith.routine import (
    BASE_ACTIONS,
    EXPECTED_ACTIONS,
    RECOVER_POINT,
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
    assert cfg.quiet_template == "battle"
    assert cfg.require_package == "com.devsisters.ck"
    assert cfg.stuck_after_ticks == 2 and cfg.recover_max == 2
    assert cfg.recover_tap == list(RECOVER_POINT)
    assert cfg.recover_taps == [] and cfg.recovery_points() == [list(RECOVER_POINT)]
    assert cfg.max_failures == 0
    assert all(action.settle_ms == 0 for action in cfg.actions)
    by_name = {a.name: a for a in cfg.actions}
    assert by_name["rewards"].tap_all is True
    assert by_name["ready"].confirm_ticks == 2
    assert by_name["confirm"].require_gone is True
    assert by_name["confirm"].cooldown_ms == 0
    assert by_name["mail-claim"].require_gone is True
    assert by_name["mail-close"].require_gone is True
    # the settle floor must outlast the tick period, otherwise it proves nothing
    assert cfg.post_tap_ms > cfg.tick_ms
    assert by_name["tickets-empty"].enabled is False


def test_routine_config_without_mail_has_only_base_actions():
    cfg = Config.from_json(routine_config(mail=False))
    assert [a.name for a in cfg.actions if a.enabled] == list(BASE_ACTIONS)
    assert cfg.quiet_template == "battle"


def test_routine_templates_are_distinct_crops_of_their_scenes():
    device = RoutineDevice()
    urls = template_data_urls(device)
    assert set(urls) == set(ROUTINE_CROPS)
    assert len(set(urls.values())) == len(ROUTINE_CROPS)


def test_routine_device_walks_the_scenes_in_order():
    device = RoutineDevice(max_loops=1, mail=False, popup_rounds=set())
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


def test_routine_device_walks_popup_and_mail_scenes():
    device = RoutineDevice(max_loops=2, mail=True, popup_rounds={0})
    assert device.scene == "home"
    device.tap(640, 508)                                # play
    device.capture()
    device.capture()
    device.capture()                                    # battle x2 -> ready
    assert device.scene == "ready"
    ready = ROUTINE_CROPS["ready"][1]
    device.tap(ready[0] + 10, ready[1] + 10)
    claim = ROUTINE_CROPS["claim"][1]
    device.tap(claim[0] + 10, claim[1] + 10)
    confirm = ROUTINE_CROPS["confirm"][1]
    device.tap(confirm[0] + 10, confirm[1] + 10)       # lag 1
    assert device.scene == "reward"
    device.capture()                                    # lagged capture still shows reward
    assert device.scene == "reward"
    device.capture()                                    # lag ends -> popup
    assert device.scene == "popup"
    rx, ry = RECOVER_POINT
    device.tap(rx, ry)
    assert device.scene == "mail" and device.mail_claimed is False
    mail_claim = ROUTINE_CROPS["mail-claim"][1]
    device.tap(mail_claim[0] + 10, mail_claim[1] + 10)
    assert device.mail_claimed is True and device.scene == "mail"
    # a second tap on the claim spot (button gone) does nothing
    device.tap(mail_claim[0] + 10, mail_claim[1] + 10)
    assert device.mail_claimed is True and device.scene == "mail"
    mail_close = ROUTINE_CROPS["mail-close"][1]
    device.tap(mail_close[0] + 10, mail_close[1] + 10)
    assert device.scene == "home" and device.loops == 1
    assert [tr["to"] for tr in device.transitions] == ["battle", "ready", "result", "reward", "popup", "mail", "home"]


def test_routine_state_seeds_itself_on_first_start(tmp_path):
    state = AppState(tmp_path, demo=True, routine=True)
    assert isinstance(state.device, RoutineDevice)
    assert {t.name for t in state.store.list()} == set(ROUTINE_CROPS)
    assert state.config.stop_template == "tickets-empty"
    assert state.config.quiet_template == "battle"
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
    # 9 taps per round + the one blind recovery tap on the round-2 unknown popup
    assert len(taps) == 19
    assert report["stats"]["recoveries"] == 1
    recovery = [t for t in taps if t["button"] == "recovery"]
    assert len(recovery) == 1 and recovery[0]["scene"] == "popup" and recovery[0]["loop"] == 1
    assert (recovery[0]["x"], recovery[0]["y"]) == RECOVER_POINT
    # the quiet battle screen never triggers recovery and is not counted as missing
    assert not [t for t in taps if t["scene"] == "battle"]
    assert report["stats"]["missing"] == []
    # tap_all: the three reward tiles are cleared in one tick (same millisecond window)
    first_batch = [t for t in taps if t["loop"] == 0 and t["scene"] == "home"][:3]
    assert len({(t["x"], t["y"]) for t in first_batch}) == 3
    assert max(t["t"] for t in first_batch) - min(t["t"] for t in first_batch) < 0.05
    # mail popup: claim-all once, then close, every round
    for loop in (0, 1):
        claim = [t for t in taps if t["button"] == "mail-claim" and t["loop"] == loop]
        close = [t for t in taps if t["button"] == "mail-close" and t["loop"] == loop]
        assert len(claim) == 1 and len(close) == 1 and claim[0]["t"] < close[0]["t"]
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
    # transition order includes the recovered popup and the mail popup
    assert [tr["to"] for tr in report["transitions"]] == [
        "battle", "ready", "result", "reward", "mail", "home",
        "battle", "ready", "result", "reward", "popup", "mail", "empty",
    ]
    # step timeline and finished-run history
    recent = report["stats"]["recent"]
    assert 0 < len(recent) <= 12
    assert recent[-1]["action"] == "mail-close"


def test_recovery_tap_is_bounded_and_stops_when_exhausted():
    started = time.monotonic()
    report = run_routine(max_loops=1, popup_rounds={0}, timeout=15.0,
                         config_overrides={"recover_tap": [10, 10], "recover_max": 1})
    assert time.monotonic() - started < 15.0
    assert report["ok"] is False
    assert report["scene"] == "popup"
    assert report["stats"]["stop_reason"] == "stuck recovery exhausted (1 taps)"
    assert report["stats"]["recoveries"] == 1
    popup_taps = [t for t in report["taps"] if t["scene"] == "popup"]
    assert len(popup_taps) == 1 and popup_taps[0]["button"] is None
    assert any("stopping — stuck recovery exhausted (1 taps)" in ev["text"] for ev in report["events"])
    # no idle tick explosion before the recovery trip: the popup waited stuck_after_ticks then tapped
    popup_caps = [c for c in report["captures"] if c["scene"] == "popup"]
    assert len(popup_caps) >= 3


def test_routine_without_mail_skips_mail_actions():
    report = run_routine(max_loops=1, mail=False, popup_rounds=set(), timeout=15.0)
    assert report["ok"] is True
    assert len(report["taps"]) == 7
    assert report["stats"]["action_counts"] == {name: 1 for name in BASE_ACTIONS}
    assert "mail" not in [c["scene"] for c in report["captures"]]


def test_without_require_gone_the_lagged_capture_double_taps_confirm():
    cfg = routine_config(1)
    for action in cfg["actions"]:
        if action["name"] == "confirm":
            action["require_gone"] = False
    started = time.monotonic()
    report = run_routine(max_loops=1, timeout=30.0, config_overrides=cfg, popup_rounds=set())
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
    # a missing recovery budget is rejected too
    no_recovery = dict(report, popup_rounds=[0])
    assert any("recoveries" in f for f in validate_routine(no_recovery))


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
        assert engine["taps"] == 19 and engine["failures"] == 0 and engine["recoveries"] == 1
        assert len(engine["history"]) == 1 and engine["history"][0]["taps"] == 19
        assert engine["history"][0]["stop_reason"].startswith("stop template matched (tickets-empty")
        recent = engine["recent"]
        assert len(recent) == 12
        assert recent[-1]["action"] == "mail-close"
        assert any(step["action"] == "stuck-recovery" and step["taps"] == 1 for step in recent)
        events = client.get("/api/events?since=0").json()["events"]
        assert sum(1 for ev in events if ev["level"] == "tap") == 19
        assert any(ev["text"].startswith("rewards · score ") and ev["text"].endswith(" · x3")
                   for ev in events)
        assert any("stopping — stop template matched (tickets-empty" in ev["text"] for ev in events)
        assert any(ev["text"].startswith("stuck-recovery · tap (1120, 640)") for ev in events)


def test_routine_run_button_api_runs_twice_and_guards_bad_setup(tmp_path):
    """POST /api/routine/run: resets the routine scene so the button works again and again."""
    from fastapi.testclient import TestClient

    from crkwraith.server import create_app

    state = AppState(tmp_path, demo=True, routine=True)
    with TestClient(create_app(state)) as client:
        for attempt in range(2):
            res = client.post("/api/routine/run")
            assert res.status_code == 200 and res.json()["running"] is True
            deadline = time.time() + 30.0
            snap = client.get("/api/state").json()
            while time.time() < deadline and snap["engine"]["running"]:
                time.sleep(0.05)
                snap = client.get("/api/state").json()
            engine = snap["engine"]
            assert engine["running"] is False
            assert engine["stop_reason"].startswith("stop template matched (tickets-empty, score ")
            assert engine["taps"] == 19, f"attempt {attempt + 1}: {engine['taps']} taps"
            assert len(engine["history"]) == attempt + 1
        # a second press while the engine runs is refused with a clear message
        assert state.engine_run_routine()  # starts fresh again
        snap = state.snapshot()
        assert snap["engine"]["running"] is True
        try:
            state.engine_run_routine()
            raise AssertionError("expected StateError while running")
        except Exception as exc:
            assert "already running" in str(exc)
        state.engine_stop()
    # plain demo (no stop template): clear 400, never a runaway loop
    demo_home = tmp_path / "plain"
    plain = AppState(demo_home, demo=True)
    with TestClient(create_app(plain)) as client:
        res = client.post("/api/routine/run")
        assert res.status_code == 400
        assert "routine is not set up — set a stop template" in res.json()["detail"]
        # stop template set but template PNG missing: names the missing templates
        cfg = plain.config.to_json()
        cfg["stop_template"] = "tickets-empty"
        cfg["actions"] = [{"name": "play", "template": "play"}]
        plain.set_config(cfg)
        res = client.post("/api/routine/run")
        assert res.status_code == 400
        assert "missing templates: play, tickets-empty" in res.json()["detail"]
    plain.shutdown()
