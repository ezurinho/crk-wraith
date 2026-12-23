"""crk-wraith 1.79.0: day stats in the Auto card.

time today / sessions / last stop on the Auto card, credit_time with a 30 s gap
cap, the day file (reports/fullauto_day.json) keeping rounds, passes, seconds,
sessions and last_stop across a restart and resetting at midnight.
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path

from crkwraith import __version__
from crkwraith.config import Config
from crkwraith.fullauto import APP_PACKAGE, FullAutoDriver, FullAutoPlan, span_text

ROOT = Path(__file__).resolve().parent.parent


class FakeStats:
    stop_reason = "tickets-empty"


class FakeEngine:
    def __init__(self) -> None:
        self.running = False
        self.stats = FakeStats()
        self.starts = 0


class FakeDevice:
    def __init__(self, fg: str | None = APP_PACKAGE) -> None:
        self.connected = True
        self.fg = fg
        self.launches: list[tuple] = []

    def foreground_package(self):
        return self.fg

    def shell(self, *args):
        self.launches.append(args)
        self.fg = APP_PACKAGE
        return ""


class FakeLog:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def info(self, msg: str) -> None:
        self.lines.append(msg)

    def warn(self, msg: str) -> None:
        self.lines.append(msg)


class FakeState:
    def __init__(self, device: FakeDevice | None = None) -> None:
        self.engine = FakeEngine()
        self.device = device or FakeDevice()
        self.log = FakeLog()
        self.config = Config()

    def engine_run_routine(self):
        self.engine.starts += 1
        self.engine.running = True
        return {"running": True}


def test_span_text_units():
    assert span_text(0) == "0s"
    assert span_text(45) == "45s"
    assert span_text(-5) == "0s"
    assert span_text(59.6) == "1m"
    assert span_text(12 * 60) == "12m"
    assert span_text(59 * 60 + 59) == "59m"
    assert span_text(3600) == "1h"
    assert span_text(3600 + 5 * 60) == "1h 05m"
    assert span_text(2 * 3600) == "2h"
    assert span_text(2 * 3600 + 59 * 60 + 30) == "2h 59m"


def test_plan_counts_passes_sessions_and_last_stop():
    plan = FullAutoPlan()
    plan.start(5.0)
    assert plan.sessions_today == 1
    assert plan.passes_today == 0
    plan.done_pass(6.0)
    plan.done_pass(7.0)
    assert plan.passes_today == 2
    plan.stop("game window lost")
    assert plan.last_stop == "game window lost"
    plan.start(8.0)
    assert plan.sessions_today == 2
    st = plan.status()
    assert st["passes_today"] == 2
    assert st["sessions_today"] == 2
    assert st["last_stop"] == "game window lost"
    assert st["time_today"] == span_text(plan.seconds_today)


def test_credit_time_adds_seconds_and_ignores_long_gaps():
    plan = FullAutoPlan()
    plan.start(100.0)
    plan.credit_time(110.0)
    plan.credit_time(120.0)
    assert plan.seconds_today == 20.0
    # a gap longer than 30 s is not counted (laptop slept, process stalled)
    plan.credit_time(200.0)
    assert plan.seconds_today == 20.0
    assert plan._last_tick == 200.0
    # time is counted only while active
    plan.stop("stopped by hand")
    plan.credit_time(210.0)
    assert plan.seconds_today == 20.0
    # an inactive plan does not count either
    idle = FullAutoPlan()
    idle.credit_time(300.0)
    idle.credit_time(305.0)
    assert idle.seconds_today == 0.0


def test_new_day_resets_every_counter():
    plan = FullAutoPlan()
    day1 = datetime.datetime(2026, 12, 20, 10, 0).timestamp()
    day2 = datetime.datetime(2026, 12, 21, 0, 5).timestamp()
    plan.start(day1)
    plan.credit_time(day1 + 12.0)
    plan.done_pass(day1 + 13.0)
    plan.count_round(day1 + 14.0)
    plan.stop("daily budget reached (1 round today)")
    assert plan.seconds_today == 12.0
    assert plan.passes_today == 1 and plan.rounds_today == 1
    assert plan.sessions_today == 1 and plan.last_stop
    plan.start(day2)
    assert plan.day != _day(day1)
    st = plan.status()
    assert st["rounds_today"] == 0
    assert st["passes_today"] == 0
    assert st["seconds_today"] == 0.0
    assert st["time_today"] == "0s"
    assert st["sessions_today"] == 1  # the new session itself
    assert st["last_stop"] == ""


def _day(moment: float) -> str:
    return datetime.date.fromtimestamp(moment).isoformat()


def test_driver_writes_day_file_and_a_restart_resumes_it(tmp_path):
    day = tmp_path / "fullauto_day.json"
    state = FakeState(FakeDevice(APP_PACKAGE))
    driver = FullAutoDriver(state, clock=lambda: 1000.0, day_path=day)
    driver.start(0)
    driver.tick(1000.0)
    driver.tick(1004.0)
    driver.tick(1010.0)
    driver.stop()
    saved = json.loads(day.read_text(encoding="utf-8"))
    assert saved["day"] == _day(1000.0)
    assert saved["sessions"] == 1
    assert saved["seconds"] == 10.0
    assert saved["passes"] == 0
    assert saved["last_stop"] == "stopped by hand"

    state2 = FakeState(FakeDevice(APP_PACKAGE))
    driver2 = FullAutoDriver(state2, clock=lambda: 1100.0, day_path=day)
    driver2.start(0)
    info = driver2.status()
    assert info["sessions_today"] == 2
    assert info["seconds_today"] == 10.0
    assert info["time_today"] == "10s"
    assert info["last_stop"] == "stopped by hand"

    # a different day ignores the old file
    state3 = FakeState(FakeDevice(APP_PACKAGE))
    driver3 = FullAutoDriver(state3, clock=lambda: 1000.0 + 86400.0, day_path=day)
    driver3.start(0)
    info3 = driver3.status()
    assert info3["sessions_today"] == 1
    assert info3["seconds_today"] == 0.0
    assert info3["last_stop"] == ""


def test_auto_card_carries_the_new_cells_and_version():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    for needle in ('id="autoTime"', 'id="autoSessions"', 'id="autoLastStop"'):
        assert needle in html, needle
    assert "<span>time today</span>" in html
    assert "<span>sessions</span>" in html
    assert "<span>last stop</span>" in html
    assert "nothing stopped yet" in html
    assert "set('#autoTime', f.time_today || '0s');" in app
    assert "set('#autoSessions', String(Number(f.sessions_today || 0)));" in app
    assert "set('#autoLastStop', f.last_stop || 'nothing stopped yet');" in app
    assert tuple(int(part) for part in __version__.split(".")) >= (1, 79, 0)


if __name__ == "__main__":
    import tempfile

    test_span_text_units()
    test_plan_counts_passes_sessions_and_last_stop()
    test_credit_time_adds_seconds_and_ignores_long_gaps()
    test_new_day_resets_every_counter()
    with tempfile.TemporaryDirectory() as tmp:
        test_driver_writes_day_file_and_a_restart_resumes_it(Path(tmp))
    test_auto_card_carries_the_new_cells_and_version()
    print("round179 ok")
