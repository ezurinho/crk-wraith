"""Routine scheduler: clock windows, state machine with a fake clock, HTTP toggle."""
from __future__ import annotations

import time
from datetime import datetime

from fastapi.testclient import TestClient

from crkwraith.engine import EngineStats
from crkwraith.scheduler import in_window, next_eligible_at, parse_hhmm, seconds_to_window
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError


class FakeEngine:
    def __init__(self) -> None:
        self.running_flag = False
        self.paused = False
        self.stats = EngineStats()
        self.reset_calls = 0

    @property
    def running(self) -> bool:
        return self.running_flag

    def start(self, dry: bool = False) -> bool:
        self.running_flag = True
        self.stats.running = True
        return True

    def stop(self, timeout: float = 4.0) -> None:
        self.running_flag = False
        self.stats.running = False

    def reset_state(self) -> None:
        self.reset_calls += 1

    def history(self) -> list[dict]:
        return []


def make_state(tmp_path, **cfg):
    state = AppState(tmp_path, demo=True)
    state.scheduler_stop()
    fake = FakeEngine()
    state.engine = fake
    calls: list[float] = []

    def starter():
        calls.append(time.time())
        fake.running_flag = True
        fake.stats.running = True

    state.engine_run_routine = starter
    if cfg:
        state.set_config({**state.config_json(), **cfg})
    return state, fake, calls


def local_ts(hour: int, minute: int = 0) -> float:
    return datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()


# -- pure clock helpers ---------------------------------------------------


def test_parse_hhmm_reads_clock_or_blank():
    assert parse_hhmm("08:00") == 480
    assert parse_hhmm(" 23:59 ") == 1439
    assert parse_hhmm("") is None
    assert parse_hhmm(None) is None


def test_in_window_day_overnight_and_blank():
    assert in_window(local_ts(9), "", "") is True
    assert in_window(local_ts(9), "08:00", "23:00") is True
    assert in_window(local_ts(7, 59), "08:00", "23:00") is False
    assert in_window(local_ts(23), "08:00", "23:00") is False       # half-open end
    assert in_window(local_ts(23), "22:00", "06:00") is True        # overnight
    assert in_window(local_ts(5, 30), "22:00", "06:00") is True
    assert in_window(local_ts(6), "22:00", "06:00") is False
    assert in_window(local_ts(12), "22:00", "06:00") is False


def test_seconds_to_window_and_next_eligible():
    morning = local_ts(7)                                           # 07:00 local
    assert seconds_to_window(morning, "08:00", "10:00") == 3600.0
    assert seconds_to_window(local_ts(9), "08:00", "10:00") == 0.0
    jump = next_eligible_at(morning, "08:00", "10:00")
    assert jump == morning + 3600.0
    assert in_window(jump, "08:00", "10:00") is True
    assert next_eligible_at(local_ts(9), "08:00", "10:00") == local_ts(9)
    # overnight: noon waits until 22:00 the same day
    assert seconds_to_window(local_ts(12), "22:00", "06:00") == 10 * 3600.0


# -- scheduler state machine with a fake clock ----------------------------


def test_schedule_tick_starts_when_due_then_arms_after_the_run(tmp_path):
    state, fake, calls = make_state(tmp_path, schedule_enabled=True, schedule_every_min=5)
    t0 = state._next_run_at
    assert t0 is not None, "enabling the schedule must arm a first run"
    res = state.schedule_tick(t0 + 0.1)
    assert len(calls) == 1 and fake.running is True
    assert res["next_run_in_s"] is None                              # running now
    assert state.schedule_tick(t0 + 120)["next_run_in_s"] is None    # still running: no second start
    assert len(calls) == 1
    fake.running_flag = False                                        # run finished
    res = state.schedule_tick(t0 + 200)
    assert len(calls) == 1
    assert res["next_run_in_s"] == 300                               # next run 5 min after it ended
    assert state.schedule_tick(t0 + 499)["next_run_in_s"] == 1
    assert len(calls) == 1
    res = state.schedule_tick(t0 + 500)
    assert len(calls) == 2 and fake.running is True
    assert res["next_run_in_s"] is None


def test_auto_toggle_off_clears_the_timer(tmp_path):
    state, fake, calls = make_state(tmp_path, schedule_enabled=True, schedule_every_min=5)
    t0 = state._next_run_at
    res = state.schedule_tick(t0 + 1)
    assert len(calls) == 1
    fake.running_flag = False
    state.schedule_tick(t0 + 10)
    assert state._schedule_json()["next_run_in_s"] is not None
    state.set_config({**state.config_json(), "schedule_enabled": False})
    res = state._schedule_json()
    assert res["enabled"] is False and res["next_run_in_s"] is None and res["next_run_at"] is None
    state.schedule_tick(t0 + 10_000)
    assert len(calls) == 1


def test_max_runs_disarms_the_schedule_after_the_cap(tmp_path):
    state, fake, calls = make_state(tmp_path, schedule_enabled=True, schedule_every_min=5,
                                    schedule_max_runs=2)
    t0 = state._next_run_at
    assert state._schedule_json()["max_runs"] == 2 and state._schedule_json()["runs_done"] == 0
    assert state.schedule_tick(t0 + 1)["runs_done"] == 1
    assert len(calls) == 1
    fake.running_flag = False
    state.schedule_tick(t0 + 10)
    assert state.schedule_tick(t0 + 500)["runs_done"] == 2
    assert len(calls) == 2
    fake.running_flag = False
    res = state.schedule_tick(t0 + 1000)
    assert res["runs_done"] == 2 and res["cap_reached"] is True
    assert res["next_run_at"] is None and res["next_run_in_s"] is None
    assert len(calls) == 2, "the cap must hold the schedule until it is re-armed"
    events = [ev["text"] for ev in state.log.since(0)[1]]
    assert any("schedule: max runs reached (2) — disarmed" in text for text in events), events


def test_cap_resets_when_the_schedule_is_rearmed(tmp_path):
    state, fake, calls = make_state(tmp_path, schedule_enabled=True, schedule_every_min=5,
                                    schedule_max_runs=1)
    t0 = state._next_run_at
    state.schedule_tick(t0 + 1)
    fake.running_flag = False
    assert state.schedule_tick(t0 + 500)["cap_reached"] is True
    state.set_config({**state.config_json(), "schedule_enabled": False})
    state.set_config({**state.config_json(), "schedule_enabled": True})
    res = state._schedule_json()
    assert res["runs_done"] == 0 and res["cap_reached"] is False
    assert state.schedule_tick(state._next_run_at + 1)["runs_done"] == 1
    assert len(calls) == 2


def test_stop_resets_the_timer_to_a_full_interval(tmp_path):
    state, fake, calls = make_state(tmp_path, schedule_enabled=True, schedule_every_min=5)
    t0 = state._next_run_at
    state.schedule_tick(t0 + 1)
    assert fake.running is True
    state.engine_stop()
    armed = state._next_run_at
    assert armed is not None and armed >= time.time() + 295
    assert state.schedule_tick(time.time() + 5)["next_run_in_s"] > 280
    assert len(calls) == 1


def test_window_holds_the_start_until_it_opens(tmp_path):
    state, fake, calls = make_state(tmp_path, schedule_enabled=True, schedule_every_min=60,
                                    schedule_window_start="08:00", schedule_window_end="10:00")
    morning = local_ts(7) - 1800                                     # 06:30 local, before the window
    state._next_run_at = morning
    res = state.schedule_tick(morning + 1)
    assert calls == []
    assert res["in_window"] is False
    assert 5300 <= res["next_run_in_s"] <= 5400                    # waits for 08:00 (90 min from 06:30)
    assert res["next_run_at"] == local_ts(8)
    # once the window is open and the timer is overdue, the next pass starts the routine
    res = state.schedule_tick(local_ts(8) + 30)
    assert len(calls) == 1
    assert res["in_window"] is True


def test_window_blocks_a_run_outside_hours_without_dropping_it(tmp_path):
    state, fake, calls = make_state(tmp_path, schedule_enabled=True, schedule_every_min=60,
                                    schedule_window_start="08:00", schedule_window_end="10:00")
    state._next_run_at = local_ts(8) - 500                           # overdue before the window opens
    assert state.schedule_tick(local_ts(7, 59))["next_run_in_s"] == 60
    assert calls == []
    assert state.schedule_tick(local_ts(8))["in_window"] is True
    assert len(calls) == 1


def test_blocked_routine_retries_later_and_warns_once(tmp_path):
    state, fake, calls = make_state(tmp_path, schedule_enabled=True, schedule_every_min=5)
    state._next_run_at = local_ts(12)

    def blocked():
        raise StateError("routine is not set up — missing templates: x")

    state.engine_run_routine = blocked
    res = state.schedule_tick(local_ts(12))
    assert res["blocked"] == "routine is not set up — missing templates: x"
    assert state._next_run_at == local_ts(12) + 30
    assert res["next_run_in_s"] == 30
    state.schedule_tick(local_ts(12) + 30)
    assert state._next_run_at == local_ts(12) + 60
    warnings = [ev["text"] for ev in state.log.since(0)[1] if "schedule: routine not started" in ev["text"]]
    assert len(warnings) == 1, warnings
    assert not fake.running


def test_running_engine_when_schedule_is_enabled_arms_after_it_ends(tmp_path):
    state, fake, calls = make_state(tmp_path)
    fake.running_flag = True
    state.set_config({**state.config_json(), "schedule_enabled": True, "schedule_every_min": 5})
    assert state._next_run_at is None                                # not due while a manual run is going
    res = state.schedule_tick(time.time())
    assert res["next_run_in_s"] is None and calls == []
    fake.running_flag = False
    base = time.time()
    res = state.schedule_tick(base)
    assert calls == [] and res["next_run_in_s"] == 300


# -- HTTP: toggle through PUT /api/config and let the real scheduler run ------


def test_http_schedule_toggle_runs_the_routine_and_arms_the_next(tmp_path):
    state = AppState(tmp_path, routine=True)
    app = create_app(state)
    with TestClient(app) as client:
        snap = client.get("/api/state").json()
        assert snap["schedule"]["enabled"] is False
        assert snap["schedule"]["every_min"] == 60
        assert snap["schedule"]["next_run_in_s"] is None
        cfg = client.get("/api/config").json()
        cfg.update({"schedule_enabled": True, "schedule_every_min": 5})
        res = client.put("/api/config", json=cfg)
        assert res.status_code == 200 and res.json()["schedule_enabled"] is True
        # the routine run on a loaded CI runner can take longer than 15 s
        deadline = time.time() + 45.0
        snap = client.get("/api/state").json()
        while time.time() < deadline and not (snap["engine"]["history"] and snap["schedule"]["next_run_in_s"]):
            time.sleep(0.1)
            snap = client.get("/api/state").json()
        assert snap["engine"]["history"], "the scheduler never ran the routine"
        assert snap["engine"]["history"][0]["stop_reason"].startswith("stop template matched")
        sched = snap["schedule"]
        assert sched["enabled"] is True and sched["in_window"] is True
        assert sched["next_run_in_s"] is not None and 250 <= sched["next_run_in_s"] <= 300
        events = [ev["text"] for ev in client.get("/api/events?since=0").json()["events"]]
        assert any("schedule: routine started" in text for text in events), events
        assert snap["today"]["runs"] == 1, snap["today"]
        assert snap["today"]["taps"] == 19, snap["today"]
        assert snap["today"]["failures"] == 0
        assert snap["stop_frames"], "the scheduled routine stop must leave a stop frame"
        frame_res = client.get("/api/report/frames/latest")
        assert frame_res.status_code == 200
        assert frame_res.headers["content-type"] == "image/png"


def test_cap_counter_survives_a_restart(tmp_path):
    state, fake, calls = make_state(tmp_path, schedule_enabled=True, schedule_every_min=5,
                                    schedule_max_runs=1)
    state.schedule_tick(state._next_run_at + 1)
    assert len(calls) == 1 and state._scheduled_runs == 1
    assert (tmp_path / "reports" / "schedule.json").is_file()
    again = AppState(tmp_path, demo=True)
    again.scheduler_stop()
    assert again._scheduled_runs == 1, "the automatic-run counter is read back from reports/schedule.json"
    sched = again._schedule_json()
    assert sched["runs_done"] == 1 and sched["max_runs"] == 1 and sched["cap_reached"] is True
    again.engine = FakeEngine()
    again.engine_run_routine = lambda: calls.append(time.time())
    res = again.schedule_tick(time.time() + 10_000)
    assert res["cap_reached"] is True and len(calls) == 1, "the cap holds across the restart"


def test_schedule_counter_file_falls_back_to_zero_when_unreadable(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "schedule.json").write_text("{not json", encoding="utf-8")
    state = AppState(tmp_path, demo=True)
    state.scheduler_stop()
    assert state._scheduled_runs == 0
    events = [ev["text"] for ev in state.log.since(0)[1]]
    assert any("schedule counter unreadable" in text for text in events), events


def test_day_allowed_and_in_window_respect_the_weekday_mask():
    from crkwraith.scheduler import clean_days, day_allowed

    monday = local_ts(10)
    iso = str(datetime.fromtimestamp(monday).isoweekday())
    allowed = "".join(day for day in "1234567" if day != iso)
    assert day_allowed(monday, iso) is True
    assert day_allowed(monday, allowed) is False
    assert in_window(monday, "", "", iso) is True
    assert in_window(monday, "", "", allowed) is False
    assert clean_days("") == "1234567" and clean_days("7,3,3,x") == "37"


def test_schedule_tick_skips_off_days_and_arms_the_next_one(tmp_path):
    state, fake, calls = make_state(tmp_path, schedule_enabled=True, schedule_every_min=5)
    t0 = state._next_run_at
    iso = str(datetime.fromtimestamp(t0).isoweekday())
    off_day = "".join(day for day in "1234567" if day != iso)
    state.set_config({**state.config_json(), "schedule_days": off_day})
    res = state.schedule_tick(t0 + 1)
    assert calls == [] and fake.running is False, "an off day never fires the routine"
    assert res["day_allowed"] is False and res["days"] == off_day
    assert res["next_run_in_s"] is not None and res["next_run_in_s"] > 0

    state.set_config({**state.config_json(), "schedule_days": "1234567"})
    assert state.schedule_tick(t0 + 2)["day_allowed"] is True
    assert len(calls) == 1 and fake.running is True


# -- fixed clock times ------------------------------------------------------


def test_parse_and_clean_times_drop_junk_and_sort():
    from crkwraith.scheduler import clean_times, parse_times

    assert parse_times("21:30, 09:00;09:00, junk, 24:00, 7") == [540, 1290]
    assert clean_times("21:30, 09:00;09:00, junk") == "09:00,21:30"
    assert clean_times("") == "" and clean_times(None) == ""
    many = ",".join(f"{h:02d}:00" for h in range(24)) + ",23:30"
    assert len(parse_times(clean_times(many))) == 24


def test_next_clock_at_picks_the_next_allowed_minute():
    from crkwraith.scheduler import next_clock_at

    base = datetime(2026, 12, 15, 10, 0, 0)          # Tuesday
    times = [9 * 60, 21 * 60 + 30]
    same_day = datetime.fromtimestamp(next_clock_at(base.timestamp(), times))
    assert same_day == datetime(2026, 12, 15, 21, 30, 0)
    later = datetime.fromtimestamp(next_clock_at(datetime(2026, 12, 15, 22, 0, 0).timestamp(), times))
    assert later == datetime(2026, 12, 16, 9, 0, 0)
    # Saturday only: from a Sunday noon the next 09:00 slot is Saturday the 26th
    sunday = datetime(2026, 12, 20, 12, 0, 0)
    saturday = datetime.fromtimestamp(next_clock_at(sunday.timestamp(), times, "6"))
    assert saturday == datetime(2026, 12, 26, 9, 0, 0)
    assert next_clock_at(base.timestamp(), []) is None


def test_schedule_json_reports_the_next_fixed_time(tmp_path):
    state = AppState(tmp_path, demo=True)
    state.scheduler_stop()
    moment = datetime(2026, 12, 15, 10, 0, 0).timestamp()
    state.set_config({**state.config.to_json(), "schedule_enabled": True, "schedule_times": "21:30,09:00"})
    sched = state._schedule_json(now=moment)
    assert sched["times"] == "09:00,21:30"
    nxt = datetime.fromtimestamp(sched["next_run_at"])
    assert nxt == datetime(2026, 12, 15, 21, 30, 0)
    assert sched["next_run_in_s"] > 0


def test_fixed_times_wait_for_the_clock_instead_of_firing_now(tmp_path):
    state, fake, calls = make_state(tmp_path, schedule_enabled=True, schedule_times="09:00,21:30")
    state.device.connected = True
    state._next_run_at = None            # arm from the fake clock, not from the wall clock
    tuesday = datetime(2026, 12, 15, 10, 0, 0).timestamp()
    res = state.schedule_tick(tuesday)
    assert res["next_run_in_s"] > 0 and calls == []
    state.schedule_tick(datetime(2026, 12, 15, 21, 30, 5).timestamp())
    assert len(calls) == 1 and fake.running_flag is True
