"""crk-wraith 1.81.0: export day in the Auto card.

The Auto card header has an `export day` button. It downloads a CSV of today's
auto decisions (day, time, state, detail). The CSV comes from `day_csv()` in
`crkwraith/fullauto.py` and travels in the full auto status as `day_csv` with
the file name in `day_export`, so the button never builds text from the DOM.
"""

from __future__ import annotations

import datetime
import tempfile
from pathlib import Path

from crkwraith import __version__
from crkwraith.fullauto import APP_PACKAGE, FullAutoDriver, FullAutoPlan, day_csv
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


def test_day_csv_header_and_rows():
    at = datetime.datetime(2026, 12, 21, 9, 5, 7).timestamp()
    csv = day_csv("2026-12-21", [
        {"at": at, "state": "in_round", "detail": "tapping play, again"},
        {"at": at + 3, "state": "stopped", "detail": 'say "hi"'},
    ])
    lines = csv.splitlines()
    assert lines[0] == "day,time,state,detail"
    assert lines[1] == '2026-12-21,09:05:07,in_round,"tapping play again"'
    assert lines[2] == "2026-12-21,09:05:10,stopped,\"say 'hi'\""
    assert csv.endswith("\n")


def test_day_csv_empty_and_junk():
    assert day_csv("2026-12-21", []) == "day,time,state,detail\n"
    assert day_csv("", None) == "day,time,state,detail\n"
    junk = day_csv("2026-12-21", ["x", None, {"at": "bad", "state": "", "detail": None}])
    assert junk.splitlines()[1] == '2026-12-21,-,-,""'


def test_plan_status_carries_day_csv():
    day = datetime.datetime(2026, 12, 21, 12, 0).timestamp()
    plan = FullAutoPlan()
    plan.start(day)
    plan.daily_rounds = 4
    plan.count_round(day + 1.0)
    plan.done_pass(day + 2.0)
    plan.stop("game window lost")
    st = plan.status()
    assert st["day_csv"] == day_csv(st["day"], st["history"])
    assert st["day_csv"].startswith("day,time,state,detail\n")
    assert len(st["day_csv"].splitlines()) == len(st["history"]) + 1
    assert st["day_export"] == f"crk-wraith-auto-{st['day']}.csv"


def test_driver_status_keeps_export_after_restart():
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
        assert info["day_csv"] == day_csv(info["day"], info["history"])
        assert info["day_export"].startswith("crk-wraith-auto-")
        assert info["day_export"].endswith(".csv")


def test_auto_card_has_export_day_button_and_version():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check = (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")
    assert 'id="autoExportDay"' in html
    assert ">export day</button>" in html
    assert html.index('id="autoExportDay"') < html.index('id="autoCopyDay"') < html.index('id="autoPill"')
    assert "fullAutoInfo.day_csv" in app
    assert "fullAutoInfo.day_export" in app
    assert "day csv saved" in app
    assert "text/csv" in app
    assert "autoExportDay" in check
    assert __version__ == "1.106.0"


if __name__ == "__main__":
    test_day_csv_header_and_rows()
    test_day_csv_empty_and_junk()
    test_plan_status_carries_day_csv()
    test_driver_status_keeps_export_after_restart()
    test_auto_card_has_export_day_button_and_version()
    print("round181 ok")
