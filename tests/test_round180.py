"""crk-wraith 1.80.0: copy day report in the Auto card.

The Auto card header has a `copy day` button. It puts a plain-text summary of
today's auto day on the clipboard: day, rounds against the budget, passes,
time today, sessions and the last stop reason. The text comes from
`day_report()` in `crkwraith/fullauto.py` and travels in the full auto status
as `day_report`, so the button never builds text from the DOM.
"""

from __future__ import annotations

import datetime
import tempfile
from pathlib import Path

from crkwraith import __version__
from crkwraith.fullauto import APP_PACKAGE, FullAutoDriver, FullAutoPlan, day_report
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


def test_day_report_units():
    text = day_report("2026-12-21", 2, 10, 14, 3900.0, 3, "game window lost")
    lines = text.splitlines()
    assert lines[0] == "crk wraith auto day 2026-12-21"
    assert lines[1] == "rounds 2 / 10 · passes 14 · time today 1h 05m · sessions 3"
    assert lines[2] == "last stop game window lost"
    assert text.endswith("\n")


def test_day_report_unlimited_empty_and_junk():
    text = day_report("", 0, 0, 0, 0, 0, "")
    lines = text.splitlines()
    assert lines[0] == "crk wraith auto day -"
    assert lines[1] == "rounds 0 / unlimited · passes 0 · time today 0s · sessions 0"
    assert lines[2] == "last stop nothing stopped yet"
    # junk numbers never break the text
    junk = day_report("2026-12-21", -4, 0, "x", -30, None, None)  # type: ignore[arg-type]
    assert "rounds 0 / unlimited" in junk and "time today 0s" in junk
    assert "last stop nothing stopped yet" in junk


def test_plan_status_carries_day_report():
    plan = FullAutoPlan()
    plan.start(5.0)
    plan.daily_rounds = 4
    plan.count_round(6.0)
    plan.done_pass(7.0)
    plan.stop("game window lost")
    st = plan.status()
    assert st["day_report"] == day_report(st["day"], st["rounds_today"], st["daily_rounds"],
                                           st["passes_today"], st["seconds_today"],
                                           st["sessions_today"], st["last_stop"])
    assert st["day_report"].startswith("crk wraith auto day ")
    assert "rounds 1 / 4" in st["day_report"]
    assert "last stop game window lost" in st["day_report"]
    assert st["day_report"].splitlines()[1].endswith(f"time today {st['time_today']} · sessions 1")


def test_driver_status_carries_day_report_after_restart():
    day = datetime.datetime(2026, 12, 21, 12, 0).timestamp()
    with tempfile.TemporaryDirectory() as tmp:
        day_file = Path(tmp) / "fullauto_day.json"
        state = FakeState(FakeDevice(APP_PACKAGE))
        driver = FullAutoDriver(state, clock=lambda: day, day_path=day_file)
        driver.start(0)
        driver.tick(day)
        driver.tick(day + 10.0)
        driver.stop()
        state2 = FakeState(FakeDevice(APP_PACKAGE))
        driver2 = FullAutoDriver(state2, clock=lambda: day + 100.0, day_path=day_file)
        driver2.start(0)
        info = driver2.status()
        assert info["day_report"] == day_report(info["day"], info["rounds_today"], info["daily_rounds"],
                                                 info["passes_today"], info["seconds_today"],
                                                 info["sessions_today"], info["last_stop"])
        assert "sessions 2" in info["day_report"]
        assert "last stop stopped by hand" in info["day_report"]


def test_auto_card_has_copy_day_button_and_version():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check = (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")
    assert 'id="autoCopyDay"' in html
    assert ">copy day</button>" in html
    assert html.index('id="autoCopyDay"') < html.index('id="autoPill"')
    assert "fullAutoInfo.day_report" in app
    assert "day summary copied" in app
    assert app.index("fullAutoInfo.day_report") < app.index("toast(ok ? 'day summary copied'")
    assert "autoCopyDay" in check
    assert __version__ == "1.102.0"


if __name__ == "__main__":
    test_day_report_units()
    test_day_report_unlimited_empty_and_junk()
    test_plan_status_carries_day_report()
    test_driver_status_carries_day_report_after_restart()
    test_auto_card_has_copy_day_button_and_version()
    print("round180 ok")
