"""crk-wraith 1.77.0: autonomous top bot (attach without relaunch, game wait, lost window,
daily budget, decision history), Auto card in Simple and Advanced, and the update e2e
(download, SHA-256, swap, restart keeping user data)."""

from __future__ import annotations

import hashlib
import http.server
import json
import socketserver
import threading
import zipfile
from pathlib import Path

from crkwraith import __version__
from crkwraith import changelog as cl
from crkwraith.config import Config
from crkwraith.desktop import seed_home
from crkwraith.fullauto import APP_PACKAGE, FullAutoDriver, FullAutoPlan, LOST_WINDOW_LIMIT_S, PHASES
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
        self.fail = False

    def engine_run_routine(self):
        if self.fail:
            raise RuntimeError("routine is not set up — missing templates: play")
        self.engine.starts += 1
        self.engine.running = True
        return {"running": True}


def _finish_pass(state: FakeState, driver: FullAutoDriver, now: float) -> dict:
    state.engine.running = False
    return driver.tick(now)


def test_top_bot_attaches_to_running_game_without_launching():
    state = FakeState(FakeDevice(APP_PACKAGE))
    driver = FullAutoDriver(state, clock=lambda: 1000.0)
    started = driver.start(0)
    assert started["state"] == "starting"
    info = driver.tick(1000.0)
    assert state.engine.starts == 1
    assert state.device.launches == [], "game already in front: must never launch it"
    assert info["state"] == "playing" and info["awaiting"] is True
    assert "kingdom" in info["last_decision"]
    # a second tick while the pass runs never starts a second pass
    assert driver.tick(1001.0)["awaiting"] is True
    assert state.engine.starts == 1


def test_top_bot_walks_all_chores_counts_rounds_and_saves_the_day(tmp_path):
    day = tmp_path / "fullauto_day.json"
    state = FakeState(FakeDevice(APP_PACKAGE))
    driver = FullAutoDriver(state, wait_s=0.0, clock=lambda: 1000.0, day_path=day)
    driver.start(0)
    now = 1000.0
    driver.tick(now)
    seen = []
    for _ in range(len(PHASES)):
        seen.append(driver.status()["phase"])
        info = _finish_pass(state, driver, now)
        now += 1.0
        if info["active"]:
            driver.tick(now)
    assert seen == list(PHASES)
    info = driver.status()
    assert info["rounds_today"] == 1
    assert info["round"] == 2
    saved = json.loads(day.read_text(encoding="utf-8"))
    assert saved["rounds"] == 1
    assert any(item["state"] == "playing" for item in info["history"])


def test_top_bot_opens_game_only_when_another_app_is_in_front():
    device = FakeDevice("com.android.launcher3")
    state = FakeState(device)
    driver = FullAutoDriver(state, clock=lambda: 500.0)
    driver.start(0)
    first = driver.tick(500.0)
    assert first["state"] == "waiting_game"
    assert len(device.launches) == 1 and "monkey" in device.launches[0]
    assert APP_PACKAGE in device.launches[0]
    assert "open sent" in first["last_decision"]
    # inside the wait window nothing else is sent
    assert driver.tick(501.0)["state"] == "playing"  # device reports the game now
    assert len(device.launches) == 1
    assert state.engine.starts == 1


def test_top_bot_does_not_repeat_the_open_while_waiting():
    device = FakeDevice("com.android.launcher3")
    device.shell = lambda *a: device.launches.append(a)  # opening does not bring the game up
    state = FakeState(device)
    driver = FullAutoDriver(state, clock=lambda: 500.0)
    driver.start(0)
    driver.tick(500.0)
    for t in (501.0, 505.0, 509.0):
        info = driver.tick(t)
        assert info["state"] == "waiting_game"
    assert len(device.launches) == 1
    assert state.engine.starts == 0


def test_top_bot_stops_when_the_game_window_is_lost():
    device = FakeDevice("com.android.launcher3")
    device.shell = lambda *a: device.launches.append(a)
    state = FakeState(device)
    driver = FullAutoDriver(state, clock=lambda: 500.0)
    driver.start(0)
    driver.tick(500.0)
    info = driver.tick(500.0 + LOST_WINDOW_LIMIT_S + 1.0)
    assert info["active"] is False and info["state"] == "stopped"
    assert info["reason"] == "game window lost"


def test_top_bot_with_open_game_off_waits_without_launching():
    device = FakeDevice("com.android.launcher3")
    state = FakeState(device)
    driver = FullAutoDriver(state, clock=lambda: 500.0)
    driver._launch_enabled = False
    driver.start(0)
    info = driver.tick(500.0)
    assert info["state"] == "waiting_game" and device.launches == []
    assert "auto open is off" in info["next_action"]


def test_top_bot_stops_at_the_daily_round_budget_and_remembers_it(tmp_path):
    day = tmp_path / "fullauto_day.json"
    state = FakeState(FakeDevice(APP_PACKAGE))
    driver = FullAutoDriver(state, wait_s=0.0, clock=lambda: 1000.0, day_path=day)
    driver.start(0, daily_rounds=1)
    now = 1000.0
    driver.tick(now)
    for _ in range(len(PHASES)):
        _finish_pass(state, driver, now)
        now += 1.0
        driver.tick(now)
    info = driver.status()
    assert info["active"] is False
    assert info["reason"] == "daily budget reached (1 round today)"
    assert info["rounds_today"] == 1 and info["daily_rounds"] == 1
    # a second driver (restart) on the same day reads the saved count and refuses another round
    state2 = FakeState(FakeDevice(APP_PACKAGE))
    driver2 = FullAutoDriver(state2, wait_s=0.0, clock=lambda: 2000.0, day_path=day)
    driver2.start(0, daily_rounds=1)
    info2 = driver2.tick(2000.0)
    assert info2["active"] is False and info2["rounds_today"] == 1
    assert info2["reason"] == "daily budget reached (1 round today)"
    assert state2.engine.starts == 0


def test_top_bot_backs_off_when_the_routine_cannot_start():
    state = FakeState(FakeDevice(APP_PACKAGE))
    state.fail = True
    driver = FullAutoDriver(state, wait_s=0.0, clock=lambda: 100.0)
    driver.start(0)
    waits = []
    now = 100.0
    for _ in range(4):
        info = driver.tick(now)
        assert info["state"] == "retrying"
        waits.append(round(driver.plan.next_at - now))
        now = driver.plan.next_at
    assert waits == [2, 5, 15, 15]
    assert any("retry in 2 s" in line for line in state.log.lines)


def test_plan_status_has_the_auto_card_fields():
    plan = FullAutoPlan()
    plan.start(5.0)
    plan.note("playing", "pass 1 started — kingdom (round 1)", 5.0)
    st = plan.status()
    for key in ("state", "next_action", "last_decision", "history", "rounds_today", "daily_rounds", "awaiting"):
        assert key in st or key == "awaiting"
    assert st["history"][-1]["detail"].startswith("pass 1 started")
    plan.note("playing", "pass 1 started — kingdom (round 1)", 6.0)
    assert len(plan.history) == 1, "the same decision is not logged twice"


def test_config_round_trips_the_top_bot_settings(tmp_path):
    cfg = Config(full_auto=True, full_auto_daily_rounds=4, full_auto_launch=False)
    again = Config.from_json(cfg.to_json())
    assert again.full_auto_daily_rounds == 4 and again.full_auto_launch is False
    raw = Config(full_auto_daily_rounds=99999, full_auto_launch="no").to_json()
    assert Config.from_json(raw).full_auto_daily_rounds == 1000
    assert Config.from_json(raw).full_auto_launch is False


def test_state_fullauto_start_uses_the_saved_daily_budget(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        raw = state.config_json()
        raw.update(full_auto_daily_rounds=2, full_auto_launch=True)
        state.set_config(raw)
        info = state.fullauto_start(daily_rounds=2)
        assert info["daily_rounds"] == 2
        assert state.fullauto_status()["daily_rounds"] == 2
        state.fullauto_stop()
        assert state.fullauto_status()["active"] is False
    finally:
        state.shutdown()


def test_auto_card_is_visible_in_simple_and_advanced():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    start = html.index('id="autoCard"')
    tag = html.rfind("<div", 0, start)
    card_open = html[tag:html.index(">", tag)]
    assert "data-adv" not in card_open, "the Auto card must show in Simple too"
    for ident in ('id="fullAuto"', 'id="fullAutoState"', 'id="autoPill"', 'id="autoToday"', 'id="autoRound"',
                  'id="autoPasses"', 'id="autoPhase"', 'id="autoState"', 'id="autoNext"', 'id="autoLast"',
                  'id="autoHistory"', 'id="autoDailyRounds"', 'id="autoLaunch"'):
        assert ident in html, ident
    assert html.index('id="fullAutoState"') > html.index('id="routineSchedule"')
    for hook in ("paintFullAuto", "autoPill", "autoHistory", "autoNext", "autoLast", "saveAutoConfig", "full_auto_daily_rounds", "full_auto_launch"):
        assert hook in js, hook
    assert ".auto-history-row" in css and "160ms" in css and "prefers-reduced-motion" in css


def test_version_is_current_and_changelog_has_the_section():
    assert __version__ != "1.76.0"
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## {__version__}" in text
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"v{__version__}" in readme or f"CRK-Wraith-Setup-{__version__}.exe" in readme


# -- update end to end: download, SHA-256, swap, restart keeping user data ----
def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _release_server(tmp: Path):
    name = "crk-wraith-1.77.0.zip"
    payload = tmp / name
    with zipfile.ZipFile(payload, "w") as zf:
        zf.writestr("CRK Wraith.exe", "new exe 1.77.0")
        zf.writestr("_internal/version.txt", "1.77.0")
    sums = f"{_sha(payload.read_bytes())}  {name}\n".encode()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            return

        def do_GET(self):
            body = payload.read_bytes() if self.path.endswith(".zip") else sums
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    base = f"http://127.0.0.1:{port}/"
    return httpd, f"{base}{name}", f"{base}SHA256SUMS.txt", name, _sha(payload.read_bytes())


def test_update_download_verifies_sha256_then_swaps_and_keeps_data(tmp_path):
    httpd, zip_url, sums_url, name, digest = _release_server(tmp_path)
    try:
        program = tmp_path / "program"
        program.mkdir()
        (program / "CRK Wraith.exe").write_text("old exe 1.76.0", encoding="utf-8")
        data = tmp_path / "crk-wraith-data"
        (data / "config").mkdir(parents=True)
        (data / "config" / "crk_config.json").write_text('{"full_auto_daily_rounds": 3}', encoding="utf-8")
        (data / "templates").mkdir()
        (data / "templates" / "play.png").write_bytes(b"png")
        (data / "reports").mkdir()
        (data / "reports" / "runs.jsonl").write_text('{"taps": 5}\n', encoding="utf-8")

        result = cl.download_and_verify(zip_url, sums_url, tmp_path / "dl")
        assert result["ok"] is True and result["sha256"] == digest and result["asset"] == name
        assert result["bytes"] == (tmp_path / name).stat().st_size

        swapped = cl.swap_program(result["path"], program)
        assert swapped["ok"] is True
        assert (program / "CRK Wraith.exe").read_text(encoding="utf-8") == "new exe 1.77.0"
        assert (program / "_internal" / "version.txt").read_text(encoding="utf-8") == "1.77.0"

        # update / restart: seed_home fills only missing files, so user data stays as it was
        copied = seed_home(data)
        assert (data / "config" / "crk_config.json").read_text(encoding="utf-8") == '{"full_auto_daily_rounds": 3}'
        assert (data / "templates" / "play.png").read_bytes() == b"png"
        assert (data / "reports" / "runs.jsonl").read_text(encoding="utf-8") == '{"taps": 5}\n'
        assert all("crk_config.json" not in c for c in copied)
        state = AppState(data, demo=True)
        try:
            assert state.config.full_auto_daily_rounds == 3
        finally:
            state.shutdown()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_update_download_rejects_a_tampered_archive(tmp_path):
    httpd, zip_url, sums_url, name, digest = _release_server(tmp_path)
    try:
        bad = tmp_path / "bad"
        bad.mkdir()
        (bad / "SHA256SUMS.txt").write_text(f"{'0' * 64}  {name}\n", encoding="utf-8")

        class BadHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def do_GET(self):
                body = (tmp_path / name).read_bytes() if self.path.endswith(".zip") else (bad / "SHA256SUMS.txt").read_bytes()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        httpd2 = socketserver.TCPServer(("127.0.0.1", 0), BadHandler)
        threading.Thread(target=httpd2.serve_forever, daemon=True).start()
        port2 = httpd2.server_address[1]
        try:
            result = cl.download_and_verify(f"http://127.0.0.1:{port2}/{name}", f"http://127.0.0.1:{port2}/SHA256SUMS.txt", tmp_path / "dl2")
            assert result["ok"] is False
            assert "sha256" in result["error"].lower()
            assert not (tmp_path / "dl2" / name).exists(), "a tampered download is never kept"
        finally:
            httpd2.shutdown()
            httpd2.server_close()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_update_info_carries_the_zip_and_checksum_urls(monkeypatch):
    stale = cl._LATEST_CACHE["at"]
    cl.clear_update_cache()
    try:
        def fake_latest(timeout=4.0):
            return {"ok": True, "latest": "9.9.9", "url": "https://example.invalid/rel", "via": "api",
                    "download_url": "https://example.invalid/crk-wraith-9.9.9.zip",
                    "checksum_url": "https://example.invalid/SHA256SUMS.txt", "asset": "crk-wraith-9.9.9.zip"}

        monkeypatch.setattr(cl, "check_latest", fake_latest)
        info = cl.update_info(check=True)
        assert info["update_available"] is True
        assert info["download_url"].endswith("crk-wraith-9.9.9.zip")
        assert info["checksum_url"].endswith("SHA256SUMS.txt")
        assert info["asset"] == "crk-wraith-9.9.9.zip"
    finally:
        cl.clear_update_cache()
        cl._LATEST_CACHE["at"] = stale


def test_top_bot_launch_backoff_holds_when_tick_uses_the_constructor_clock():
    device = FakeDevice("com.android.launcher3")
    device.shell = lambda *a: device.launches.append(a)   # opening does not bring the game up
    state = FakeState(device)
    clock = [500.0]
    driver = FullAutoDriver(state, clock=lambda: clock[0])
    driver.start(0)
    info = None
    for step in range(13):          # 3.25 s of 0.25 s scheduler ticks, no explicit now
        clock[0] = 500.0 + step * 0.25
        info = driver.tick()
    assert len(device.launches) == 1, f"launch backoff ignored: {len(device.launches)} launches"
    assert info["active"] is True and info["state"] == "waiting_game"
    assert state.engine.starts == 0
