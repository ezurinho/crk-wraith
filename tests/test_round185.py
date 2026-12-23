"""crk-wraith 1.85.0: rounds this session in the Auto card.

The Auto card gains a `rounds this session` field (0 = until you turn it off).
It is saved in the config as `full_auto_rounds` (0..1000), the full auto toggle
no longer sends a hardcoded `{rounds: 0}` so the saved limit is honoured, and
saving Auto card settings now applies them to the running top bot at once
(daily budget, open the game if closed, session round limit). Copy settings
adds a `rounds this session unlimited|N` line built by `settings_text()`.
"""

from __future__ import annotations

import datetime
import tempfile
from pathlib import Path

from crkwraith import __version__
from crkwraith.config import Config
from crkwraith.fullauto import (APP_PACKAGE, PHASES, FullAutoDriver, FullAutoPlan,
                                session_label, settings_text)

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


def test_session_label_clamps_and_names_unlimited():
    assert session_label(0) == "unlimited"
    assert session_label(None) == "unlimited"
    assert session_label(-4) == "unlimited"
    assert session_label("bad") == "unlimited"  # type: ignore[arg-type]
    assert session_label(5) == "5"
    assert session_label("7") == "7"  # type: ignore[arg-type]
    assert session_label(99999) == "1000"


def test_settings_text_carries_the_session_line():
    assert settings_text(10, 2, 600.0, True, 5) == (
        "crk wraith auto settings\n"
        "rounds per day 10 · open the game if closed yes\n"
        "rounds this session 5\n"
        "today 2 / 10 · 8 left · ~40m\n"
    )
    assert settings_text(0, 0, 0.0, False, 0).splitlines()[2] == "rounds this session unlimited"
    assert settings_text(0, 0, 0.0, True, "junk").splitlines()[2] == "rounds this session unlimited"  # type: ignore[arg-type]
    assert settings_text(5, 0, 0.0, True, 12).splitlines()[2] == "rounds this session 12"


def test_driver_status_carries_the_saved_session_limit():
    day = datetime.datetime(2026, 12, 22, 12, 0).timestamp()
    with tempfile.TemporaryDirectory() as tmp:
        state = FakeState()
        driver = FullAutoDriver(state, clock=lambda: day, day_path=Path(tmp) / "day.json")
        assert driver.status()["settings_report"].splitlines()[2] == "rounds this session unlimited"
        driver.plan.rounds = 3
        info = driver.status()
        assert info["rounds"] == 3
        assert info["settings_report"].splitlines()[2] == "rounds this session 3"
        assert info["settings_report"] == settings_text(0, 0, 0.0, True, 3)


def test_plan_with_session_limit_stops_after_that_round():
    plan = FullAutoPlan(rounds=1)
    plan.rounds = 1
    plan.start(10.0)
    for index, _phase in enumerate(PHASES):
        plan.next_at = 0.0
        wrapped = plan.done_pass(10.0 + index)
        if not wrapped:
            assert plan.active
    assert wrapped is True
    assert plan.active is False
    assert plan.round == 1
    assert plan.reason == "finished 1 round"


def test_config_round_trips_the_session_limit_and_clamps():
    cfg = Config(full_auto_rounds=7)
    assert Config.from_json(cfg.to_json()).full_auto_rounds == 7
    assert Config.from_json({"full_auto_rounds": 99999}).full_auto_rounds == 1000
    assert Config.from_json({"full_auto_rounds": -3}).full_auto_rounds == 0
    assert Config.from_json({"full_auto_rounds": "bad"}).full_auto_rounds == 0
    assert Config.from_json({}).full_auto_rounds == 0


def test_set_config_applies_auto_settings_to_the_running_driver(tmp_path):
    from crkwraith.state import AppState

    state = AppState(tmp_path, demo=True)
    try:
        raw = state.config_json()
        raw.update(full_auto_daily_rounds=3, full_auto_launch=False, full_auto_rounds=2)
        state.set_config(raw)
        driver = state.fullauto
        assert driver is not None
        assert driver.plan.daily_rounds == 3
        assert driver._launch_enabled is False
        assert driver.plan.rounds == 2
        assert driver.status()["settings_report"].splitlines()[2] == "rounds this session 2"
        # A config save that does not touch the session limit keeps an explicit start override.
        state.fullauto_start(rounds=1)
        assert driver.plan.rounds == 1
        raw = state.config_json()
        raw["full_auto_daily_rounds"] = 4
        state.set_config(raw)
        assert driver.plan.rounds == 1
        assert driver.plan.daily_rounds == 4
        raw = state.config_json()
        raw["full_auto_rounds"] = 6
        state.set_config(raw)
        assert driver.plan.rounds == 6
        state.fullauto_stop()
    finally:
        if state.engine is not None:
            state.engine.stop(timeout=8.0)


def test_api_fullauto_start_without_body_uses_the_saved_session_limit():
    from fastapi.testclient import TestClient

    from crkwraith.server import create_app
    from crkwraith.state import AppState

    state = AppState(Path(tempfile.mkdtemp(prefix="crk185s-")), routine=True)
    try:
        client = TestClient(create_app(state))
        raw = state.config_json()
        raw["full_auto_rounds"] = 4
        state.set_config(raw)
        started = client.post("/api/fullauto/start").json()
        assert started["active"] is True
        assert started["rounds"] == 4
        assert started["settings_report"].splitlines()[2] == "rounds this session 4"
        stopped = client.post("/api/fullauto/stop", json={}).json()
        assert stopped["active"] is False
        explicit = client.post("/api/fullauto/start", json={"rounds": 2}).json()
        assert explicit["active"] is True and explicit["rounds"] == 2
        client.post("/api/fullauto/stop", json={})
    finally:
        if state.engine is not None:
            state.engine.stop(timeout=8.0)


def test_auto_card_has_session_field_and_toggle_honours_it():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    check = (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    assert 'id="autoRounds"' in html
    assert "<span>Rounds this session (0 = until you turn it off)</span>" in html
    assert html.index('id="autoDailyRounds"') < html.index('id="autoRounds"') < html.index('id="autoLaunch"')
    assert "if (session && document.activeElement !== session) session.value = cfg.full_auto_rounds ?? 0;" in app
    assert "saveAutoConfig({ full_auto_rounds: n });" in app
    assert "body: on ? { rounds: 0 }" not in app
    assert "const info = await api(on ? '/api/fullauto/start' : '/api/fullauto/stop', { method: 'POST' });" in app
    assert "await refreshFullAuto();" in app
    assert ".auto-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));" in css
    assert html.index('class="auto-fields"') < html.index('id="autoDailyRounds"') < html.index('id="autoRounds"') < html.index('class="toggle auto-launch"')
    assert "autoRounds" in check and "full_auto_rounds" in check
    assert __version__ == "1.106.0"


if __name__ == "__main__":
    test_session_label_clamps_and_names_unlimited()
    test_settings_text_carries_the_session_line()
    test_driver_status_carries_the_saved_session_limit()
    test_plan_with_session_limit_stops_after_that_round()
    test_config_round_trips_the_session_limit_and_clamps()
    test_set_config_applies_auto_settings_to_the_running_driver(Path(tempfile.mkdtemp(prefix="crk185-")))
    test_api_fullauto_start_without_body_uses_the_saved_session_limit()
    test_auto_card_has_session_field_and_toggle_honours_it()
    print("round185 ok")
