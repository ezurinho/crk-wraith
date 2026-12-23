"""crk-wraith 1.76.0: full self-driving loop (kingdom, missions, gifts, arena, stages, collect, level up, repeat)."""

from __future__ import annotations

from pathlib import Path

from crkwraith import __version__
from crkwraith.changelog import BUNDLED
from crkwraith.fullauto import FullAutoDriver, FullAutoPlan, PHASES
from crkwraith.state import AppState

ROOT = Path(__file__).resolve().parent.parent


class FakeStats:
    stop_reason = "tickets-empty"


class FakeEngine:
    def __init__(self) -> None:
        self.running = False
        self.stats = FakeStats()
        self.starts = 0


class FakeDevice:
    connected = True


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
        self.config = type("Cfg", (), {"full_auto": False})()
        self.fail = False

    def engine_run_routine(self):
        if self.fail:
            raise RuntimeError("routine is not set up — missing templates: play")
        self.engine.starts += 1
        self.engine.running = True
        return {"running": True}


def test_plan_walks_every_chore_in_order_and_repeats():
    plan = FullAutoPlan(wait_s=2.0)
    plan.start(100.0)
    seen = []
    now = 100.0
    for _ in range(len(PHASES) * 2):
        assert plan.due(now)
        seen.append(plan.phase())
        plan.done_pass(now)
        now = plan.next_at
    assert seen == list(PHASES) * 2
    assert plan.round == 3
    assert plan.passes == len(PHASES) * 2
    assert plan.active


def test_plan_stops_after_bounded_rounds():
    plan = FullAutoPlan(rounds=2, wait_s=0.0)
    plan.start(0.0)
    for i in range(len(PHASES) * 2):
        plan.done_pass(float(i))
    assert not plan.active
    assert plan.reason == "finished 2 rounds"
    assert plan.phase() is None
    assert plan.status()["passes"] == len(PHASES) * 2


def test_driver_starts_one_pass_waits_for_it_and_moves_on():
    state = FakeState()
    driver = FullAutoDriver(state, wait_s=3.0, clock=lambda: 10.0)
    status = driver.start()
    assert status["active"] and status["phase"] == "kingdom" and status["round"] == 1
    status = driver.tick(10.0)
    assert state.engine.starts == 1 and status["awaiting"] is True
    # engine still running: never starts a second pass
    status = driver.tick(11.0)
    assert state.engine.starts == 1 and status["phase"] == "kingdom"
    state.engine.running = False
    status = driver.tick(12.0)
    assert status["phase"] == "missions" and status["passes"] == 1 and status["awaiting"] is False
    # wait_s has not passed yet
    driver.tick(13.0)
    assert state.engine.starts == 1
    driver.tick(15.0)
    assert state.engine.starts == 2
    assert any("pass 1 done (tickets-empty)" in line for line in state.log.lines)


def test_driver_waits_for_device_and_retries_after_an_error():
    state = FakeState()
    driver = FullAutoDriver(state, wait_s=1.0, clock=lambda: 5.0)
    driver.start()
    state.device.connected = False
    status = driver.tick(5.0)
    assert status["reason"] == "waiting for a device" and state.engine.starts == 0
    state.device.connected = True
    state.fail = True
    status = driver.tick(6.0)
    assert status["reason"].startswith("waiting: routine is not set up")
    assert driver.tick(6.5)["awaiting"] is False
    state.fail = False
    status = driver.tick(8.0)   # 1.77.0: the retry waits the backoff (max(wait_s, 2 s))
    assert state.engine.starts == 1 and status["awaiting"] is True


def test_driver_stop_and_status_are_clean():
    state = FakeState()
    driver = FullAutoDriver(state)
    driver.start()
    status = driver.stop()
    assert status["active"] is False and status["reason"] == "stopped by hand"
    assert "full auto off" in state.log.lines


def test_state_fullauto_start_stop_and_persist_in_config():
    import tempfile

    home = Path(tempfile.mkdtemp(prefix="crk176-"))
    state = AppState(home, routine=True)
    state.device.reset_scene()
    status = state.fullauto_start(rounds=1)
    assert status["active"] is True and status["phase"] == "kingdom"
    cfg = state.config.to_json()
    assert cfg["full_auto"] is True
    # the routine pass started for real on the demo device; let it finish, then the plan moves on
    if state.engine is not None:
        state.engine.stop(timeout=8.0)
    status = state.fullauto_status()
    assert status["phase"] in PHASES
    status = state.fullauto_stop()
    assert status["active"] is False
    assert state.config.full_auto is False
    # full_auto on in the saved config resumes by itself at boot
    state.config.full_auto = True
    state.config.save(state.config_path)
    again = AppState(home, routine=True)
    assert again.fullauto_status()["active"] is True
    again.fullauto_stop()


def test_server_routes_for_fullauto():
    import tempfile

    from fastapi.testclient import TestClient

    from crkwraith.server import create_app

    state = AppState(Path(tempfile.mkdtemp(prefix="crk176s-")), routine=True)
    client = TestClient(create_app(state))
    body = client.get("/api/fullauto/state").json()
    assert body["active"] is False and body["phases"] == list(PHASES)
    started = client.post("/api/fullauto/start", json={"rounds": 1}).json()
    assert started["active"] is True
    stopped = client.post("/api/fullauto/stop").json()
    assert stopped["active"] is False
    if state.engine is not None:
        state.engine.stop(timeout=8.0)


def test_web_has_the_full_auto_toggle():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    assert 'id="fullAuto"' in html
    assert 'id="fullAutoState"' in html
    assert html.index('id="fullAutoState"') > html.index('id="routineSchedule"')
    for hook in ("/api/fullauto/start", "/api/fullauto/stop", "/api/fullauto/state", "paintFullAuto", "function fullAutoOn"):
        assert hook in js, hook
    assert "/* 1.76.0: full auto toggle */" in css
    assert ".full-auto-state" in css
    assert "#fullAutoState" in js


def _ver(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def test_version_and_bundled_changelog_start_with_1_76_0():
    assert _ver(__version__) >= _ver("1.76.0")
    assert BUNDLED[0]["version"] == __version__
    entry_176 = next(e for e in BUNDLED if e["version"] == "1.76.0")
    assert any("full auto" in b.lower() for b in entry_176["bullets"])
    assert "1.77.0" in [e["version"] for e in BUNDLED]
