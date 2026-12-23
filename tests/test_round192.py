"""crk-wraith 1.92.0: stop at daily goal, delete one run, reset countdown, / search.

- `stop_at_daily_goal` ends a run when today's taps reach `daily_tap_goal`
  (reason `daily tap goal reached (N/M taps)`, stop kind `daily_goal`).
- `POST /api/history/delete` removes one finished run from memory and
  `reports/runs.jsonl` and keeps the other rows.
- The daily card shows a live `reset in Xh Ym` countdown and adds fountain
  reward, balloon expedition, daily bounties, super bounties and the wish tree (sixteen items).
- `/` focuses the log search and Esc clears it; the daily_goal webhook also
  fires from the scheduler loop when no dashboard is polling.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from crkwraith import __version__
from crkwraith.changelog import BUNDLED
from crkwraith.config import ActionSpec, Config
from crkwraith.engine import Engine, FrameHub, stop_kind
from crkwraith.events import EventLog
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError
from crkwraith.templates import TemplateStore

ROOT = Path(__file__).resolve().parent.parent
BTN = (540, 470, 200, 76)


class OneButtonDevice:
    """Static 1280x720 screen with one bright button, so the play action always matches."""

    def __init__(self) -> None:
        self.size = (1280, 720)
        self.connected = True
        self.adb_path = "fake"
        self.port = 0
        self.serial = "fake"
        self.taps: list[tuple[int, int]] = []

    def connect(self):
        return self.size

    def capture(self, fast: bool = False) -> np.ndarray:
        frame = np.full((720, 1280, 3), 24, dtype=np.uint8)
        x, y, w, h = BTN
        frame[y:y + h, x:x + w] = 200
        frame[y + 10:y + 30, x + 20:x + 120] = 255
        return frame

    def tap(self, x: int, y: int) -> None:
        self.taps.append((x, y))


def _store(tmp_path: Path) -> TemplateStore:
    store = TemplateStore(tmp_path / "templates")
    x, y, w, h = BTN
    crop = OneButtonDevice().capture()[y:y + h, x:x + w]
    ok, buf = cv2.imencode(".png", crop)
    assert ok
    store.save_png("play", buf.tobytes())
    return store


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


def _today(date: str, taps: int, goal: int) -> dict:
    pct = min(100, round(taps * 100 / goal)) if goal > 0 else 0
    return {"date": date, "runs": 1, "taps": taps, "failures": 0, "tap_goal": goal, "goal_pct": pct}


def _wait_until(predicate, timeout: float = 3.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def test_stop_at_daily_goal_config():
    assert Config().stop_at_daily_goal is False
    cfg = Config(daily_tap_goal=50, stop_at_daily_goal=True).normalised()
    assert cfg.stop_at_daily_goal is True and cfg.to_json()["stop_at_daily_goal"] is True
    again = Config.from_json(cfg.to_json())
    assert again.stop_at_daily_goal is True and again.daily_tap_goal == 50
    assert Config.from_json({"stop_at_daily_goal": "true", "actions": []}).stop_at_daily_goal is True
    assert Config.from_json({"stop_at_daily_goal": "0", "actions": []}).stop_at_daily_goal is False
    assert Config.from_json({"stop_at_daily_goal": None, "actions": []}).stop_at_daily_goal is False
    assert Config.from_json({"actions": []}).stop_at_daily_goal is False
    assert Config(stop_at_daily_goal="yes").normalised().stop_at_daily_goal is True


def test_stop_kind_maps_daily_goal():
    assert stop_kind("daily tap goal reached (10/10 taps)") == "daily_goal"
    assert stop_kind("daily tap goal reached (3/10 taps)") == "daily_goal"


def test_stop_at_daily_goal_stops_the_engine(tmp_path):
    cfg = Config(tick_ms=100, daily_tap_goal=10, stop_at_daily_goal=True,
                 actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)]).normalised()
    device = OneButtonDevice()
    events: list[tuple] = []
    engine = Engine(FrameHub(device), _store(tmp_path), EventLog(), lambda: cfg,
                    on_event=lambda *args: events.append(args), taps_today=lambda: 10)
    engine.start()
    assert _wait_until(lambda: not engine.running), "engine ignored stop_at_daily_goal"
    assert engine.stats.stop_reason == "daily tap goal reached (10/10 taps)"
    assert engine.stats.to_json()["stop_kind"] == "daily_goal"
    assert len(device.taps) >= 1
    assert any(ev[0] == "stopped" and ev[1] == "daily tap goal reached (10/10 taps)" for ev in events), events


def test_stop_at_daily_goal_waits_for_the_goal_and_the_toggle(tmp_path):
    action = ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)
    off = Config(tick_ms=100, daily_tap_goal=10, stop_at_daily_goal=False, actions=[action]).normalised()
    engine = Engine(FrameHub(OneButtonDevice()), _store(tmp_path / "off"), EventLog(), lambda: off,
                    taps_today=lambda: 10)
    try:
        engine.start()
        time.sleep(0.45)
        assert engine.running and engine.stats.stop_reason == "", "the toggle is off, so the goal must not stop it"
    finally:
        engine.stop()

    short = Config(tick_ms=100, daily_tap_goal=10, stop_at_daily_goal=True, actions=[action]).normalised()
    engine2 = Engine(FrameHub(OneButtonDevice()), _store(tmp_path / "short"), EventLog(), lambda: short,
                     taps_today=lambda: 4)
    try:
        engine2.start()
        time.sleep(0.45)
        assert engine2.running and engine2.stats.stop_reason == "", "4 of 10 taps is not the goal"
    finally:
        engine2.stop()

    def broken() -> int:
        raise RuntimeError("no today summary")

    engine3 = Engine(FrameHub(OneButtonDevice()), _store(tmp_path / "broken"), EventLog(), lambda: short,
                     taps_today=broken)
    try:
        engine3.start()
        time.sleep(0.45)
        assert engine3.running, "a broken taps_today must not stop the run"
    finally:
        engine3.stop()


def test_state_wires_taps_today_into_the_engine(tmp_path):
    state = AppState(tmp_path, demo=True)
    state.scheduler_stop()
    assert state.engine is not None and state.engine._taps_today is not None
    assert state.engine._taps_today() == state._taps_today()
    assert state._taps_today() == state._today_summary()["taps"]


def test_engine_delete_run_removes_one_row_and_keeps_others(tmp_path):
    path = tmp_path / "runs.jsonl"
    rows = [
        {"started_at": 100.0, "ended_at": 110.0, "duration_s": 10.0, "ticks": 5, "taps": 3, "failures": 0,
         "reconnects": 0, "recoveries": 0, "stop_reason": "", "action_counts": {"play": 1}},
        {"started_at": 200.0, "ended_at": 220.0, "duration_s": 20.0, "ticks": 9, "taps": 7, "failures": 0,
         "reconnects": 0, "recoveries": 0, "stop_reason": "stop template matched (x, score 0.99)",
         "action_counts": {"play": 2}, "tag": "farm", "note": "boss cleared"},
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    engine = Engine(FrameHub(OneButtonDevice()), TemplateStore(tmp_path / "templates"), EventLog(), lambda: Config(),
                    history_path=path)
    removed = engine.delete_run(100.0, 110.0)
    assert removed["taps"] == 3 and removed["action_counts"] == {"play": 1}
    left = engine.history()
    assert len(left) == 1 and left[0]["tag"] == "farm" and left[0]["note"] == "boss cleared"
    saved = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(saved) == 1 and saved[0]["started_at"] == 200.0
    assert engine.delete_run(100.0, 110.0) is None
    with pytest.raises(ValueError):
        engine.delete_run("x", 1)
    assert engine.delete_run(200.0, 220.0)["tag"] == "farm"
    assert engine.history() == []
    assert path.read_text(encoding="utf-8") == ""


def test_state_delete_run_and_route(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    rows = [
        {"started_at": 100.0, "ended_at": 110.0, "duration_s": 10.0, "ticks": 5, "taps": 3, "failures": 0,
         "reconnects": 0, "recoveries": 0, "stop_reason": "", "action_counts": {"play": 1}},
        {"started_at": 200.0, "ended_at": 220.0, "duration_s": 20.0, "ticks": 9, "taps": 7, "failures": 0,
         "reconnects": 0, "recoveries": 0, "stop_reason": "", "action_counts": {"play": 2}},
    ]
    (reports / "runs.jsonl").write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    state = AppState(tmp_path, demo=True)
    state.scheduler_stop()
    app = create_app(state)
    with TestClient(app) as client:
        res = client.post("/api/history/delete", json={"started_at": 100.0, "ended_at": 110.0})
        assert res.status_code == 200
        body = res.json()
        assert body["deleted"]["started_at"] == 100.0 and body["deleted"]["taps"] == 3
        hist = client.get("/api/state").json()["engine"]["history"]
        assert len(hist) == 1 and hist[0]["started_at"] == 200.0
        res = client.post("/api/history/delete", json={"started_at": 100.0, "ended_at": 110.0})
        assert res.status_code == 404
        res = client.post("/api/history/delete", json={"started_at": "abc", "ended_at": 110.0})
        assert res.status_code == 422
        events = [ev["text"] for ev in client.get("/api/events?since=0").json()["events"]]
        assert any("run deleted" in text for text in events)
    with pytest.raises(StateError):
        state.delete_run("x", 1)


def test_delete_run_ui_hooks():
    html = _html()
    js = _js()
    for hook in (
        "async function deleteRun(run, btn)",
        "api('/api/history/delete'",
        "toast('run deleted', 'ok')",
        "setPinned(runKey(run), false);",
        "id=\"btnDeleteRun\"",
        "delete run",
        "run-detail-tools",
    ):
        assert hook in js or hook in html, hook
    css = _css()
    layer = css[css.index("1.92.0: reset countdown"):]
    assert ".run-detail-tools { display: flex; gap: 6px; align-items: center; }" in layer


def test_daily_reset_countdown_hooks():
    js = _js()
    for hook in (
        "function dailyResetIn(nowMs)",
        "function dailyResetInText(nowMs)",
        "if (h > 0) return `reset in ${h}h ${m}m`;",
        "if (m > 0) return `reset in ${m}m`;",
        "return 'reset in <1m';",
        "function paintDailyReset(nowMs)",
        "el.textContent = dailyResetInText(nowMs);",
        "el.title = 'time until the game resets (00:00 KST / 15:00 UTC)';",
        "paintDailyReset(nowMs);",
        "else paintDailyReset();",
    ):
        assert hook in js, hook
    assert 'id="dailyReset"' in _html()
    css = _css()
    layer = css[css.index("1.92.0: reset countdown"):]
    assert ".daily-reset { font-family: var(--mono); font-size: 11px; color: var(--dim);" in layer
    assert "daily card shows the countdown to the game reset" in _ui()


def test_daily_checklist_has_sixteen_items():
    js = _js()
    start = js.index("const DAILY_ITEMS = [")
    end = js.index("];", start)
    block = js[start:end]
    items = [line.strip() for line in block.splitlines() if line.strip().startswith("['")]
    assert len(items) == 17, items
    assert "['fountain', 'fountain reward']," in block and "['balloon', 'balloon expedition']," in block
    assert "['bounties', 'daily bounties']," in block and "['super', 'super bounties']," in block
    assert "['wishes', 'wish tree']," in block
    assert "['wafflephone', 'wafflephone daily gifts']," in block
    assert "['workshop', 'gift workshop crafts']," in block
    assert 'id="dailyPill">0/17<' in _html()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "seventeen Cookie Run: Kingdom dailies" in readme
    assert "fountain reward" in readme and "balloon expedition" in readme
    assert "daily bounties" in readme and "wish tree" in readme


def test_slash_shortcut_focuses_log_search():
    js = _js()
    for hook in (
        "if (ev.key === '/') {",
        "search.focus();",
        "search.select();",
        "['/', 'search the log'],",
        "search.value = '';",
        "logQuery = '';",
        "applyLogSearch();",
        "search.blur();",
    ):
        assert hook in js, hook
    ui = _ui()
    for hook in (
        "the / key focuses the log search box",
        "Esc clears the log search",
        "a second Esc leaves the log search box",
        '["ctrl + enter", "ctrl + s", "ctrl + k", "r", "p", "f", "s", "u", "/", "?", "esc"]',
    ):
        assert hook in ui, hook


def test_goal_tick_sends_daily_goal_without_dashboard(tmp_path):
    state = AppState(tmp_path, demo=True)
    state.scheduler_stop()
    calls: list[tuple] = []
    state.webhook.notify = lambda *args, **kwargs: (calls.append(args), True)[1]
    cfg = state.config_json()
    cfg["webhook_url"] = "http://127.0.0.1:9/hook"
    cfg["webhook_events"] = ["daily_goal"]
    cfg["daily_tap_goal"] = 5
    state.set_config(cfg)
    state._today_summary = lambda now=None: _today("2026-12-22", 5, 5)
    state._goal_tick()
    state._goal_tick()
    assert len(calls) == 1 and calls[0][2] == "daily_goal"
    cfg["daily_tap_goal"] = 0
    state.set_config(cfg)
    state._goal_tick()
    assert len(calls) == 1, "goal 0 sends nothing"
    cfg["daily_tap_goal"] = 5
    cfg["webhook_events"] = ["stopped"]
    state.set_config(cfg)
    state._today_summary = lambda now=None: _today("2026-12-23", 5, 5)
    state._goal_tick()
    assert len(calls) == 1, "daily_goal must be subscribed"
    src = (ROOT / "crkwraith" / "state.py").read_text(encoding="utf-8")
    assert "def _goal_tick(self)" in src and "self._goal_tick()" in src


def test_stop_at_daily_goal_ui_hooks():
    html = _html()
    assert 'id="cfgStopAtDailyGoal"' in html
    assert '<span class="label">stop at goal</span>' in html
    js = _js()
    for hook in (
        "$('#cfgStopAtDailyGoal').checked = cfg.stop_at_daily_goal ?? false;",
        "state.draft.stop_at_daily_goal = ev.target.checked;",
    ):
        assert hook in js, hook
    ui = _ui()
    for hook in (
        "stop at daily goal starts off",
        "stop at daily goal saves with the daily tap goal",
        'c.get("daily_tap_goal") == 400 and c.get("stop_at_daily_goal") is True',
        'c.get("daily_tap_goal") == 0 and c.get("stop_at_daily_goal") is False',
    ):
        assert hook in ui, hook


def test_ui_check_covers_round_192():
    ui = _ui()
    for hook in (
        "all seventeen ticked says all done today with the local reset time",
        "delete run closes the detail and removes the row",
        "delete run keeps the other finished runs",
        "delete run keeps the journaled run",
        "daily card shows the countdown to the game reset",
    ):
        assert hook in ui, hook


def test_research_note_exists():
    note = ROOT / "docs" / "research" / "round-1.92.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("cookierun.wiki", "reddit.com", "github.com", "cookierunkingdom.fandom.com"):
        assert source in text, source


def test_version_and_docs_for_1_92_0():
    assert __version__ == "1.103.0"
    assert 'version = "1.103.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.92.0" in changelog and "Stop at daily goal" in changelog and "Delete one run" in changelog
    assert BUNDLED[0]["version"] == "1.103.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.103.0", "1.102.0", "1.101.0", "1.100.0"]
    assert len(BUNDLED) == 12
    assert any(e["version"] == "1.77.0" for e in BUNDLED) and any(e["version"] == "1.74.0" for e in BUNDLED)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.103.0.exe" in readme
    assert "What 1.92.0 changes" in readme
    assert "docs/research/round-1.92.0.md" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.92.0" in agents
