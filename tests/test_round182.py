"""crk-wraith 1.82.0: left today in the Auto card.

The Auto card has a `left today` cell: rounds left in the daily budget plus an
estimate of the time to finish from today's pace (`6 left · ~14m`). The text
comes from `budget_text()` in `crkwraith/fullauto.py` and travels in the full
auto status as `budget_left`, so the page never builds it from the DOM.
"""

from __future__ import annotations

import datetime
import tempfile
from pathlib import Path

from crkwraith import __version__
from crkwraith.fullauto import APP_PACKAGE, FullAutoDriver, FullAutoPlan, budget_text
from crkwraith.config import Config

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


def test_budget_text_units_and_pace():
    assert budget_text(2, 10, 600.0) == "8 left · ~40m"
    assert budget_text(0, 10, 0.0) == "10 left"
    assert budget_text(1, 10, 3600.0) == "9 left · ~9h"
    assert budget_text(9, 10, 3600.0) == "1 left · ~6m"
    assert budget_text(1, 10, 100.0) == "9 left · ~15m"
    assert budget_text(2, 10, 30.0) == "8 left · ~2m"


def test_budget_text_unlimited_done_and_junk():
    assert budget_text(3, 0, 500.0) == "unlimited"
    assert budget_text(3, 10, 0.0) == "7 left"
    assert budget_text(10, 10, 500.0) == "done today"
    assert budget_text(12, 10, 500.0) == "done today"
    junk = budget_text("x", "-4", 100.0)  # type: ignore[arg-type]
    assert junk == "unlimited"
    junk2 = budget_text(-3, "bad", "oops")  # type: ignore[arg-type]
    assert junk2 == "unlimited"
    assert budget_text(1, "3", 120.0) == "2 left · ~4m"
    assert budget_text(0, 5, -20.0) == "5 left"


def test_plan_status_carries_budget_left():
    day = datetime.datetime(2026, 12, 21, 12, 0).timestamp()
    plan = FullAutoPlan()
    plan.start(day)
    plan.daily_rounds = 4
    plan.credit_time(day + 10.0)
    plan.credit_time(day + 30.0)
    plan.count_round(day + 31.0)
    st = plan.status()
    assert st["rounds_today"] == 1 and st["seconds_today"] == 30.0
    assert st["budget_left"] == budget_text(st["rounds_today"], st["daily_rounds"], st["seconds_today"])
    assert st["budget_left"] == "3 left · ~1m"
    plan.daily_rounds = 0
    assert plan.status()["budget_left"] == "unlimited"


def test_driver_status_keeps_budget_left_after_restart():
    day = datetime.datetime(2026, 12, 21, 12, 0).timestamp()
    with tempfile.TemporaryDirectory() as tmp:
        day_file = Path(tmp) / "fullauto_day.json"
        state = FakeState(FakeDevice(APP_PACKAGE))
        driver = FullAutoDriver(state, clock=lambda: day, day_path=day_file)
        driver.plan.daily_rounds = 6
        driver.start(0)
        driver.tick(day)
        driver.tick(day + 10.0)
        driver.stop()
        state2 = FakeState(FakeDevice(APP_PACKAGE))
        driver2 = FullAutoDriver(state2, clock=lambda: day + 100.0, day_path=day_file)
        driver2.plan.daily_rounds = 6
        driver2.start(0)
        info = driver2.status()
        assert "budget_left" in info
        assert info["budget_left"] == budget_text(info["rounds_today"], 6, info["seconds_today"])


def test_auto_card_has_left_today_cell_and_version():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check = (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")
    assert 'id="autoLeft"' in html
    assert "<span>left today</span>" in html
    assert html.index('id="autoSessions"') < html.index('id="autoLeft"') < html.index('id="autoLastStop"')
    assert "f.budget_left" in app
    assert "set('#autoLeft', f.budget_left || 'unlimited');" in app
    assert "autoLeft" in check and "budget_left" in check
    assert __version__ == "1.109.0"


if __name__ == "__main__":
    test_budget_text_units_and_pace()
    test_budget_text_unlimited_done_and_junk()
    test_plan_status_carries_budget_left()
    test_driver_status_keeps_budget_left_after_restart()
    test_auto_card_has_left_today_cell_and_version()
    print("round182 ok")
