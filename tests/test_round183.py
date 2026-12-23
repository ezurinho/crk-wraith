"""crk-wraith 1.83.0: copy settings in the Auto card.

The Auto card header has a `copy settings` button. It copies a plain-text
summary of the auto settings: rounds per day, open the game if closed, and the
day so far with the same budget text the left today cell shows. The text comes
from `settings_text()` in `crkwraith/fullauto.py` and travels in the full auto
status as `settings_report`, so the page never builds it from the DOM.
"""

from __future__ import annotations

import datetime
import tempfile
from pathlib import Path

from crkwraith import __version__
from crkwraith.config import Config
from crkwraith.fullauto import APP_PACKAGE, FullAutoDriver, settings_text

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


def test_settings_text_full_day_and_switches():
    text = settings_text(10, 2, 600.0, True)
    assert text == (
        "crk wraith auto settings\n"
        "rounds per day 10 · open the game if closed yes\n"
        "rounds this session unlimited\n"
        "today 2 / 10 · 8 left · ~40m\n"
    )


def test_settings_text_unlimited_launch_off_and_done():
    assert settings_text(0, 3, 500.0, False) == (
        "crk wraith auto settings\n"
        "rounds per day unlimited · open the game if closed no\n"
        "rounds this session unlimited\n"
        "today 3 / unlimited · unlimited\n"
    )
    assert settings_text(4, 4, 600.0, True).splitlines()[3] == "today 4 / 4 · done today"
    assert settings_text(6, 1, 0.0, True).splitlines()[3] == "today 1 / 6 · 5 left"


def test_settings_text_clamps_junk():
    junk = settings_text("x", "-4", "oops", True)  # type: ignore[arg-type]
    assert junk.splitlines()[1] == "rounds per day unlimited · open the game if closed yes"
    assert junk.splitlines()[2] == "rounds this session unlimited"
    assert junk.splitlines()[3] == "today 0 / unlimited · unlimited"
    junk2 = settings_text(None, None, None, False)  # type: ignore[arg-type]
    assert junk2.splitlines()[1].endswith("open the game if closed no")
    # The day line always matches the left today cell text.
    assert settings_text(10, 2, 600.0, True).splitlines()[3].endswith("8 left · ~40m")


def test_driver_status_carries_settings_report():
    day = datetime.datetime(2026, 12, 22, 12, 0).timestamp()
    with tempfile.TemporaryDirectory() as tmp:
        state = FakeState(FakeDevice(APP_PACKAGE))
        driver = FullAutoDriver(state, clock=lambda: day, day_path=Path(tmp) / "day.json")
        driver.plan.daily_rounds = 5
        driver._launch_enabled = False
        info = driver.status()
        assert info["settings_report"] == settings_text(5, 0, 0.0, False)
        assert info["settings_report"].startswith("crk wraith auto settings\n")
        assert "open the game if closed no" in info["settings_report"]


def test_auto_card_has_copy_settings_and_version():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check = (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")
    assert 'id="autoCopySettings"' in html
    assert ">copy settings</button>" in html
    assert html.index('id="autoCopyDay"') < html.index('id="autoCopySettings"') < html.index('id="autoPill"')
    assert "fullAutoInfo.settings_report" in app
    assert "settings summary copied" in app
    assert "autoCopySettings" in check and "settings_report" in check
    assert __version__ == "1.105.0"


if __name__ == "__main__":
    test_settings_text_full_day_and_switches()
    test_settings_text_unlimited_launch_off_and_done()
    test_settings_text_clamps_junk()
    test_driver_status_carries_settings_report()
    test_auto_card_has_copy_settings_and_version()
    print("round183 ok")
