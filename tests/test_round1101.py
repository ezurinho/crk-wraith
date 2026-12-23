"""crk-wraith 1.101.0: MuMu instance restart and close, weekly checklist, doctor MuMuManager check."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from crkwraith import __version__, doctor, mumu
from crkwraith.changelog import BUNDLED
from crkwraith.server import create_app
from crkwraith.state import AppState, StateError

ROOT = Path(__file__).resolve().parent.parent


def _js() -> str:
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html() -> str:
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui() -> str:
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


# -- MuMuManager control calls ---------------------------------------------


def test_control_instance_runs_restart_and_shutdown(monkeypatch):
    calls = []

    def fake_run(args, timeout=8.0):
        calls.append((args, timeout))
        return 0, "ok"

    monkeypatch.setattr(mumu, "_run", fake_run)
    ok, detail = mumu.control_instance(1, "restart", manager="C:/MuMu/MuMuManager.exe")
    assert ok is True and detail == "ok"
    assert calls[0][0] == ["C:/MuMu/MuMuManager.exe", "control", "-v", "1", "restart"]
    assert calls[0][1] == 15.0
    ok, detail = mumu.control_instance("2", "shutdown", manager="C:/MuMu/MuMuManager.exe", timeout=9.0)
    assert ok is True
    assert calls[1][0] == ["C:/MuMu/MuMuManager.exe", "control", "-v", "2", "shutdown"]
    assert calls[1][1] == 9.0
    assert mumu.control_instance(1, "launch", manager="C:/MuMu/MuMuManager.exe") == (False, "unknown action: launch")
    assert mumu.control_instance(1, "restart", manager="") == (False, "MuMuManager not found")
    assert len(calls) == 2


def test_control_instance_errors_come_back_as_text(monkeypatch):
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (1, "first line\nlast line"))
    ok, detail = mumu.control_instance(1, "restart", manager="C:/MuMu/MuMuManager.exe")
    assert ok is False and detail == "last line"
    monkeypatch.setattr(mumu, "_run", lambda args, timeout=8.0: (2, ""))
    assert mumu.control_instance(1, "shutdown", manager="C:/MuMu/MuMuManager.exe") == (False, "exit code 2")


def test_demo_instances_closed_and_started():
    rows = mumu.demo_instances()
    assert [r["state"] for r in rows] == ["running", "running", "stopped"]
    rows = mumu.demo_instances(closed={"1"})
    assert rows[1]["state"] == "stopped" and rows[1]["port"] == 0 and rows[1]["running"] is False
    assert rows[0]["state"] == "running"
    rows = mumu.demo_instances(started={"2"})
    assert rows[2]["state"] == "running" and rows[2]["port"] == 16448
    rows = mumu.demo_instances(started={"2"}, closed={"2"})
    assert rows[2]["state"] == "stopped" and rows[2]["port"] == 0


# -- state -----------------------------------------------------------------


def test_state_mumu_restart_and_shutdown_demo(tmp_path):
    state = AppState(tmp_path, demo=True)
    try:
        res = state.mumu_shutdown(1)
        assert res == {"ok": True, "index": "1", "demo": True}
        rows = state.mumu_instances()["instances"]
        assert rows[1]["state"] == "stopped" and rows[1]["port"] == 0
        assert any("mumu: closing instance 1" in ev["text"] for ev in state.log.since(0)[1])
        res = state.mumu_restart(1)
        assert res == {"ok": True, "index": "1", "demo": True}
        rows = state.mumu_instances()["instances"]
        assert rows[1]["state"] == "running" and rows[1]["port"] == 16416
        assert any("mumu: restarting instance 1" in ev["text"] for ev in state.log.since(0)[1])
        state.mumu_shutdown(2)
        assert state.mumu_instances()["instances"][2]["state"] == "stopped"
        state.mumu_launch(2)
        assert state.mumu_instances()["instances"][2]["state"] == "running"
        for bad in (-1, "nope"):
            for call in (state.mumu_restart, state.mumu_shutdown):
                try:
                    call(bad)  # type: ignore[arg-type]
                    raise AssertionError("bad index must raise")
                except StateError:
                    pass
    finally:
        state.shutdown()


def test_state_mumu_restart_and_shutdown_real(monkeypatch, tmp_path):
    state = AppState(tmp_path)
    try:
        seen = []

        def fake_control(index, action, manager=None, timeout=15.0):
            seen.append((index, action))
            return True, "ok"

        monkeypatch.setattr(mumu, "control_instance", fake_control)
        assert state.mumu_restart(1) == {"ok": True, "index": "1"}
        assert state.mumu_shutdown(2) == {"ok": True, "index": "2"}
        assert seen == [("1", "restart"), ("2", "shutdown")]
        assert any("mumu: restarting instance 1" in ev["text"] for ev in state.log.since(0)[1])
        assert any("mumu: closing instance 2" in ev["text"] for ev in state.log.since(0)[1])
        monkeypatch.setattr(mumu, "control_instance", lambda *a, **k: (False, "no such instance"))
        try:
            state.mumu_restart(9)
            raise AssertionError("restart failure must raise")
        except StateError as exc:
            assert "no such instance" in str(exc)
        assert any("mumu: could not restart instance 9" in ev["text"] for ev in state.log.since(0)[1])
        try:
            state.mumu_shutdown(9)
            raise AssertionError("shutdown failure must raise")
        except StateError as exc:
            assert "no such instance" in str(exc)
        assert any("mumu: could not close instance 9" in ev["text"] for ev in state.log.since(0)[1])
    finally:
        state.shutdown()


def test_mumu_restart_and_shutdown_routes(tmp_path):
    state = AppState(tmp_path, demo=True)
    client = TestClient(create_app(state))
    try:
        res = client.post("/api/mumu/restart", json={"index": 1})
        assert res.status_code == 200 and res.json()["ok"] is True
        res = client.post("/api/mumu/shutdown", json={"index": 1})
        assert res.status_code == 200 and res.json()["ok"] is True
        assert client.post("/api/mumu/restart", json={"index": -1}).status_code == 400
        assert client.post("/api/mumu/shutdown", json={"index": -1}).status_code == 400
        assert client.post("/api/mumu/restart", json={"index": "x"}).status_code == 422
        assert client.post("/api/mumu/shutdown", json={"index": "x"}).status_code == 422
        rows = client.get("/api/mumu/instances").json()["instances"]
        assert rows[1]["state"] == "stopped"
    finally:
        state.shutdown()


# -- doctor ----------------------------------------------------------------


def test_doctor_check_mumu_ok_and_warn(monkeypatch):
    monkeypatch.setattr(mumu, "find_manager", lambda: "C:/MuMu/MuMuManager.exe")
    rows = doctor.check_mumu()
    assert len(rows) == 1 and rows[0].name == "mumu" and rows[0].status == "ok"
    assert "C:/MuMu/MuMuManager.exe" in rows[0].detail
    monkeypatch.setattr(mumu, "find_manager", lambda: "")
    rows = doctor.check_mumu()
    assert rows[0].status == "warn" and "MuMuManager not found" in rows[0].detail
    assert "CRK_WRAITH_MUMU_MANAGER" in rows[0].hint


def test_doctor_run_checks_includes_mumu(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor, "detect_adb", lambda: None)
    monkeypatch.setattr(mumu, "find_manager", lambda: "")
    rows = doctor.run_checks(tmp_path, probe_device=False)
    mumu_rows = [r for r in rows if r.name == "mumu"]
    assert len(mumu_rows) == 1 and mumu_rows[0].status == "warn"
    monkeypatch.setattr(mumu, "find_manager", lambda: "C:/MuMu/MuMuManager.exe")
    rows = doctor.run_checks(tmp_path, probe_device=False)
    mumu_rows = [r for r in rows if r.name == "mumu"]
    assert len(mumu_rows) == 1 and mumu_rows[0].status == "ok"


# -- web UI hooks ----------------------------------------------------------


def test_ui_hooks_for_round_1101():
    html = _html()
    for hook in ('id="weeklyBlock"', 'id="weeklyReset"', 'id="weeklyPill">0/4<', 'id="btnWeeklyReset"',
                 'id="weeklyLine"', 'id="weeklyBar"', 'id="weeklyList"', 'aria-label="weekly checklist"',
                 "Weekly checklist"):
        assert hook in html, hook
    js = _js()
    for hook in (
        "const WEEKLY_KEY = 'crk-weekly-v1'",
        "const WEEKLY_ITEMS = [",
        "function weeklyStartKst(nowMs)",
        "function weeklyResetAt(nowMs)",
        "function weeklyResetInText(nowMs)",
        "function weeklyDay(nowMs)",
        "function paintWeekly(nowMs)",
        "function refreshWeekly()",
        "paintWeekly();",
        "setInterval(refreshWeekly, 60000);",
        "weekly checklist complete",
        "weekly checklist reset",
        "mumu-restart",
        "mumu-close",
        "api('/api/mumu/restart', { method: 'POST', body: { index: Number(index) } })",
        "api('/api/mumu/shutdown', { method: 'POST', body: { index: Number(index) } })",
        "mumu-item",
        "closed ${name} — press start to open it again",
        "restart ${name} with MuMuManager",
        "close ${name} with MuMuManager",
    ):
        assert hook in js, hook
    assert chr(0) not in js
    css = _css()
    for hook in (".mumu-item {", ".weekly-block {", ".weekly-head {", ".weekly-title {"):
        assert hook in css, hook


def test_weekly_checklist_has_four_items_and_kst_week():
    js = _js()
    start = js.index("const WEEKLY_ITEMS = [")
    end = js.index("];", start)
    block = js[start:end]
    items = [line.strip() for line in block.splitlines() if line.strip().startswith("['")]
    assert len(items) == 4, items
    order = [item.split("'")[1] for item in items]
    assert order == ["quests", "guild", "arena", "shop"]
    assert "['quests', 'weekly quests']," in block
    assert "['guild', 'guild battle weekly rewards']," in block
    assert "['arena', 'arena season rewards']," in block
    assert "['shop', 'weekly shop stock']," in block
    assert "now + 9 * 3600000" in js
    assert "(d.getUTCDay() + 6) % 7" in js
    assert "+ 7 * 86400000 - 9 * 3600000" in js
    assert "Monday 00:00 KST / Sunday 15:00 UTC" in js
    assert "Cookie Run: Kingdom resets every Monday at 00:00 KST (Sunday 15:00 UTC)" in js


def test_ui_check_covers_round_1101():
    ui = _ui()
    for hook in (
        "weekly checklist starts empty with the progress line",
        "weekly checklist lists the Cookie Run: Kingdom weeklies",
        "weekly block shows the countdown to the weekly reset",
        "ticking two weeklies updates the progress line",
        "weekly progress bar follows the ticked items",
        "the weekly checklist is saved in localStorage with the week start day (Monday 00:00 KST)",
        "the weekly checklist survives a reload",
        "a weekly checklist saved on an older week starts fresh",
        "all four ticked says all done this week with the local reset time",
        "the weekly line explains the weekly reset time",
        "completing the weekly checklist shows a toast",
        "weekly reset clears this week's checks",
        "running MuMu rows offer restart and close, stopped rows do not",
        "restart and close buttons name the instance",
        "restart calls MuMuManager and waits for the port again",
        "close stops the instance and turns the row into start",
        "close is logged in the event log",
        "start opens a closed instance again",
    ):
        assert hook in ui, hook


def test_render_script_ticks_weeklies():
    script = (ROOT / "tools" / "render_dashboard.py").read_text(encoding="utf-8")
    assert '#weeklyList .daily-item[data-item="{item}"]' in script


def test_research_note_and_docs_for_1_101_0():
    assert __version__ == "1.105.0"
    assert 'version = "1.105.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.101.0" in changelog and "Weekly checklist" in changelog
    assert "MuMu instance restart" in changelog and "MuMuManager" in changelog
    assert BUNDLED[0]["version"] == "1.105.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.105.0", "1.104.0", "1.103.0", "1.102.0"]
    assert len(BUNDLED) == 12
    assert not any(e["version"] == "1.95.0" for e in BUNDLED)
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
    note = ROOT / "docs" / "research" / "round-1.101.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    for source in ("mumu.163.com", "mumuplayer.com", "gamertagmythras", "cookierun.wiki"):
        assert source in text, source
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.105.0.exe" in readme
    assert "What 1.101.0 changes" in readme
    assert "docs/research/round-1.101.0.md" in readme
    assert "1.105.0" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.105.0" in agents
