"""crk-wraith 1.84.0: this week in the Auto card.

The Auto card has a `this week` cell with the week's activity since Monday:
rounds, passes and auto time. The text comes from `week_text()` in
`crkwraith/fullauto.py` and travels in the full auto status as `week_report`.
The plan counts rounds, passes and time per ISO week, and the day file keeps
those counters across restarts on another day of the same week.
"""

from __future__ import annotations

import datetime
import tempfile
from pathlib import Path

from crkwraith import __version__
from crkwraith.config import Config
from crkwraith.fullauto import APP_PACKAGE, FullAutoDriver, FullAutoPlan, week_text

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
    def __init__(self) -> None:
        self.engine = FakeEngine()
        self.device = FakeDevice()
        self.log = FakeLog()
        self.config = Config()

    def engine_run_routine(self):
        self.engine.starts += 1
        self.engine.running = True
        return {"running": True}


def test_week_text_with_all_parts():
    assert week_text(12, 34, 7800.0) == "12 rounds · 34 passes · 2h 10m"
    assert week_text(3, 5, 45.0) == "3 rounds · 5 passes · 45s"


def test_week_text_singular_and_partial_parts():
    assert week_text(1, 1, 0.0) == "1 round · 1 pass"
    assert week_text(2, 0, 0.0) == "2 rounds"
    assert week_text(0, 4, 120.0) == "4 passes · 2m"
    assert week_text(0, 0, 90.0) == "1m"


def test_week_text_empty_and_junk():
    assert week_text(0, 0, 0.0) == "no rounds this week"
    assert week_text("x", None, "oops") == "no rounds this week"  # type: ignore[arg-type]
    assert week_text(-5, -2, -10.0) == "no rounds this week"
    assert week_text("2", "3", "600") == "2 rounds · 3 passes · 10m"  # type: ignore[arg-type]


def test_plan_counts_week_and_resets_on_a_new_week():
    monday = datetime.datetime(2026, 12, 21, 10, 0).timestamp()
    sunday = datetime.datetime(2026, 12, 27, 23, 0).timestamp()
    next_monday = datetime.datetime(2026, 12, 28, 0, 5).timestamp()
    plan = FullAutoPlan()
    plan.start(monday)
    plan.count_round(monday)
    plan.done_pass(monday)
    plan._last_tick = monday
    plan.credit_time(monday + 10)
    assert plan.week_rounds == 1 and plan.week_passes == 1
    assert 9.5 <= plan.week_seconds <= 10.5
    week_one = plan.status()
    assert week_one["week"] == "2026-W52"
    assert week_one["week_report"] == "1 round · 1 pass · 10s"
    # Sunday night is the same ISO week: the counters stay.
    plan.credit_time(sunday)
    assert plan.week_rounds == 1
    # Monday 00:05 starts a new week: the weekly counters reset, the day resets too.
    plan.count_round(next_monday)
    info = plan.status()
    assert info["week"] == "2026-W53"
    assert info["week_rounds"] == 1 and info["week_passes"] == 0
    assert info["week_report"].startswith("1 round")


def test_driver_keeps_week_counters_across_days_and_exposes_report():
    monday = datetime.datetime(2026, 12, 21, 12, 0).timestamp()
    tuesday = datetime.datetime(2026, 12, 22, 9, 0).timestamp()
    with tempfile.TemporaryDirectory() as tmp:
        day_path = Path(tmp) / "day.json"
        state = FakeState()
        driver = FullAutoDriver(state, clock=lambda: monday, day_path=day_path)
        driver._load_day(monday)
        driver.plan.start(monday)
        driver.plan.count_round(monday)
        driver.plan.done_pass(monday)
        driver.plan._last_tick = monday
        driver.plan.credit_time(monday + 20)
        driver._save_day()
        assert driver.status()["week_report"] == "1 round · 1 pass · 20s"

        # Restart on Tuesday of the same week: the day counters start over,
        # the week counters carry on.
        driver2 = FullAutoDriver(FakeState(), clock=lambda: tuesday, day_path=day_path)
        driver2._load_day(tuesday)
        info = driver2.status()
        assert info["rounds_today"] == 0 and info["passes_today"] == 0
        assert info["week_rounds"] == 1 and info["week_passes"] == 1
        assert info["week_report"] == "1 round · 1 pass · 20s"

        # Next week: the old file is ignored for the week too.
        next_week = datetime.datetime(2026, 12, 28, 9, 0).timestamp()
        driver3 = FullAutoDriver(FakeState(), clock=lambda: next_week, day_path=day_path)
        driver3._load_day(next_week)
        assert driver3.status()["week_report"] == "no rounds this week"


def test_auto_card_has_this_week_and_version():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check = (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")
    assert 'id="autoWeek"' in html
    assert "<span>this week</span>" in html
    assert html.index('id="autoLeft"') < html.index('id="autoWeek"')
    assert "fullAutoInfo.week_report" not in app  # painted from the state payload
    assert "f.week_report || 'no rounds this week'" in app
    assert "autoWeek" in check and "week_report" in check
    assert __version__ == "1.100.0"


def test_update_reads_keep_the_newest_answer():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "let updateSeq = 0;" in app
    assert app.count("if (my !== updateSeq) return") == 2
    assert "const my = ++updateSeq;" in app
    # The checked automatic read must win over the cached one on boot.
    assert app.index("async function autoCheckUpdate") > app.index("async function loadUpdate")


if __name__ == "__main__":
    test_week_text_with_all_parts()
    test_week_text_singular_and_partial_parts()
    test_week_text_empty_and_junk()
    test_plan_counts_week_and_resets_on_a_new_week()
    test_driver_keeps_week_counters_across_days_and_exposes_report()
    test_auto_card_has_this_week_and_version()
    test_update_reads_keep_the_newest_answer()
    print("round184 ok")
