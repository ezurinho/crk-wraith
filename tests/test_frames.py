"""Stop-frame snapshots: saving, pruning, serving, report and today summary."""
from __future__ import annotations

import time
from datetime import datetime

import cv2
import numpy as np
from fastapi.testclient import TestClient

from crkwraith.engine import EngineStats
from crkwraith.report import build_report, render_markdown
from crkwraith.routine import seed_routine
from crkwraith.server import create_app
from crkwraith.state import AppState


def sample_frame(w: int = 160, h: int = 90, colour=(40, 180, 250)) -> np.ndarray:
    frame = np.zeros((h, w, 3), np.uint8)
    frame[10:40, 20:90] = colour
    return frame


def decode_png(blob: bytes) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(blob, np.uint8), cv2.IMREAD_COLOR)
    assert image is not None
    return image


# -- saving + pruning -----------------------------------------------------


def test_save_stop_frame_writes_png_and_prunes_to_last_ten(tmp_path):
    state = AppState(tmp_path, demo=True)
    base = datetime(2026, 12, 15, 10, 0, 0).timestamp()
    keep = state.config.stop_frame_keep
    names = []
    for i in range(keep + 2):
        names.append(state.save_stop_frame(sample_frame(colour=(i * 10 % 255, 80, 200)),
                                           "stop template matched", now=base + i))
    assert all(name and name.startswith("stop-") and name.endswith(".png") for name in names)
    assert len(set(names)) == len(names)
    files = sorted(path.name for path in (tmp_path / "reports").glob("stop-*.png"))
    assert len(files) == keep
    assert files == sorted(names[-keep:])                      # oldest two were pruned
    frames = state.list_stop_frames()
    assert len(frames) == keep
    assert [frame["name"] for frame in frames] == sorted(names[-keep:], reverse=True)
    assert all(frame["url"].startswith("/api/report/frames/") for frame in frames)
    saved = (tmp_path / "reports" / names[-1])
    image = decode_png(saved.read_bytes())
    assert image.shape[:2] == (90, 160)
    events = [ev["text"] for ev in state.log.since(0)[1]]
    assert sum(1 for text in events if text.startswith("stop frame saved: ")) == keep + 2
    assert any("stop template matched" in text for text in events if text.startswith("stop frame saved: "))


def test_same_millisecond_gets_a_suffix_instead_of_overwriting(tmp_path):
    state = AppState(tmp_path, demo=True)
    when = datetime(2026, 12, 15, 10, 0, 0, 500_000).timestamp()
    first = state.save_stop_frame(sample_frame(), "r", now=when)
    second = state.save_stop_frame(sample_frame(), "r", now=when)
    assert first != second and second.endswith("-2.png")
    assert len(state.list_stop_frames()) == 2


def test_save_stop_frame_ignores_none_and_respects_the_toggle(tmp_path):
    state = AppState(tmp_path, demo=True)
    assert state.save_stop_frame(None, "x") is None
    assert state.list_stop_frames() == []
    cfg = state.config_json()
    cfg["save_stop_frame"] = False
    state.set_config(cfg)
    state._on_stop_frame(sample_frame(), "stop template matched")
    assert state.list_stop_frames() == []
    assert not (tmp_path / "reports").exists() or not any((tmp_path / "reports").glob("*.png"))
    cfg["save_stop_frame"] = True
    state.set_config(cfg)
    state._on_stop_frame(sample_frame(), "stop template matched")
    assert len(state.list_stop_frames()) == 1


# -- serving ---------------------------------------------------------------


def test_frames_endpoints_list_latest_and_bounded_names(tmp_path):
    state = AppState(tmp_path, demo=True)
    with TestClient(create_app(state)) as client:
        empty = client.get("/api/report/frames")
        assert empty.status_code == 200
        assert empty.json() == {"frames": [], "count": 0, "latest": None}
        assert client.get("/api/report/frames/latest").status_code == 404
        assert client.get("/api/report/frames/nope.png").status_code == 404
        assert client.get("/api/report/frames/..%2Fcrk_config.json").status_code == 404

        state.save_stop_frame(sample_frame(colour=(10, 20, 240)), "stop template matched",
                              now=datetime(2026, 12, 15, 10, 0, 0).timestamp())
        state.save_stop_frame(sample_frame(colour=(240, 20, 10)), "idle limit reached",
                              now=datetime(2026, 12, 15, 10, 5, 0).timestamp())
        listing = client.get("/api/report/frames")
        assert listing.status_code == 200 and listing.headers["cache-control"] == "no-store"
        body = listing.json()
        assert body["count"] == 2
        assert [frame["name"] for frame in body["frames"]] == sorted((f["name"] for f in body["frames"]), reverse=True)
        assert body["latest"] == body["frames"][0]["name"]
        assert body["frames"][0]["bytes"] > 100

        latest = client.get("/api/report/frames/latest")
        assert latest.status_code == 200 and latest.headers["content-type"] == "image/png"
        image = decode_png(latest.content)
        assert image.shape[:2] == (90, 160)
        by_name = client.get(body["frames"][1]["url"])
        assert by_name.status_code == 200 and decode_png(by_name.content).shape[:2] == (90, 160)

        snap = client.get("/api/state").json()
        assert [frame["name"] for frame in snap["stop_frames"]] == [frame["name"] for frame in body["frames"]]

        report = client.get("/api/report").json()
        assert [frame["name"] for frame in report["stop_frames"]] == [frame["name"] for frame in body["frames"]]
        md = client.get("/api/report?format=md").text
        assert "## Stop frames" in md and body["latest"] in md
        assert f"| last stop frame | {body['latest']} |" in md


def test_stop_frame_path_rejects_bad_names(tmp_path):
    state = AppState(tmp_path, demo=True)
    name = state.save_stop_frame(sample_frame(), "r")
    assert state.stop_frame_path(name) is not None
    for bad in ("", "evil.png", "stop-1.png", "stop-20261215-100000-123.txt", "../crk_config.json",
                "stop-20261215-100000-123/../../crk_config.json"):
        assert state.stop_frame_path(bad) is None, bad


def test_report_includes_stop_frames_even_when_missing():
    snap = {"version": "1.18.0", "device": {"connected": True, "demo": True, "width": 1280, "height": 720},
            "engine": {"running": False, "ticks": 0, "taps": 0}, "actions": [], "config": {}}
    report = build_report(snap)
    assert report["stop_frames"] == []
    md = render_markdown(report)
    assert "| last stop frame | - |" in md
    assert "## Stop frames" in md and "No stop frames saved." in md


# -- engine + state end to end ---------------------------------------------


def test_routine_stop_template_saves_one_frame_and_manual_stop_saves_none(tmp_path):
    state = AppState(tmp_path, routine=True)
    state.scheduler_stop()
    device = state.device
    seed_routine(state, max_loops=1, mail=False, popup_rounds=set())
    seed_cfg = state.config_json()
    seed_cfg["tick_ms"] = 120
    seed_cfg["post_tap_ms"] = 150
    seed_cfg["max_runtime_s"] = 15
    state.set_config(seed_cfg)
    device.reset_scene()
    assert state.engine_start(dry=False)["running"] is True
    deadline = time.time() + 12.0
    while time.time() < deadline and state.engine.running:
        time.sleep(0.05)
    assert not state.engine.running
    frames = state.list_stop_frames()
    assert len(frames) == 1, frames
    assert frames[0]["name"].startswith("stop-")
    path = tmp_path / "reports" / frames[0]["name"]
    assert path.is_file()
    image = decode_png(path.read_bytes())
    assert image.shape[:2] == (720, 1280)
    snap = state.snapshot()
    assert snap["stop_frames"][0]["name"] == frames[0]["name"]
    events = [ev["text"] for ev in state.log.since(0)[1]]
    assert any(text.startswith(f"stop frame saved: {frames[0]['name']}") for text in events)

    # a manual stop (new dry run, stopped by hand) must not add a stop frame
    cfg = state.config_json()
    cfg["stop_template"] = ""
    cfg["save_stop_frame"] = True
    state.set_config(cfg)
    device.reset_scene()
    assert state.engine_start(dry=True)["running"] is True
    time.sleep(0.35)
    state.engine_stop()
    assert [frame["name"] for frame in state.list_stop_frames()] == [frames[0]["name"]]


# -- today summary ----------------------------------------------------------


class TodayEngine:
    def __init__(self, history, running=False, stats=None):
        self._history = history
        self.running = running
        self.paused = False
        self.stats = stats or EngineStats()
        self.stats.running = running

    def history(self):
        return list(self._history)


def test_today_summary_counts_history_plus_a_live_run_only(tmp_path):
    state = AppState(tmp_path, demo=True)
    state.scheduler_stop()
    now = datetime(2026, 12, 15, 15, 30, 0)
    today_ts = datetime(2026, 12, 15, 9, 0, 0).timestamp()
    yesterday_ts = datetime(2026, 12, 14, 23, 59, 0).timestamp()
    history = [
        {"ended_at": today_ts, "taps": 19, "failures": 0},
        {"ended_at": today_ts + 600, "taps": 7, "failures": 2},
        {"ended_at": yesterday_ts, "taps": 99, "failures": 5},
    ]
    state.engine = TodayEngine(history, running=False, stats=EngineStats(taps=7, failures=2))
    dead = state._today_summary(now=now)
    assert dead == {"date": "2026-12-15", "runs": 2, "taps": 26, "failures": 2,
                    "tap_goal": 0, "goal_pct": 0}

    live_stats = EngineStats(running=True, started_at=datetime(2026, 12, 15, 15, 0, 0).timestamp(), taps=4, failures=1)
    state.engine = TodayEngine(history, running=True, stats=live_stats)
    live = state._today_summary(now=now)
    assert live == {"date": "2026-12-15", "runs": 3, "taps": 30, "failures": 3,
                    "tap_goal": 0, "goal_pct": 0}

    # a run that started yesterday does not count into today while it crosses midnight
    old = TodayEngine([], running=True, stats=EngineStats(running=True, started_at=yesterday_ts, taps=8, failures=0))
    state.engine = old
    assert state._today_summary(now=now) == {"date": "2026-12-15", "runs": 0, "taps": 0,
                                             "failures": 0, "tap_goal": 0, "goal_pct": 0}


def test_state_snapshot_exposes_today_and_schedule_defaults(tmp_path):
    state = AppState(tmp_path, demo=True)
    snap = state.snapshot()
    assert snap["today"]["date"] == datetime.now().date().isoformat()
    assert snap["today"]["runs"] == 0 and snap["today"]["taps"] == 0 and snap["today"]["failures"] == 0
    assert snap["schedule"] == {
        "enabled": False, "every_min": 60, "times": "", "window_start": "", "window_end": "",
        "days": "1234567", "day_allowed": True,
        "in_window": True, "next_run_at": None, "next_run_in_s": None,
        "runs_done": 0, "max_runs": 0, "cap_reached": False,
    }
    assert snap["stop_frames"] == []


def test_clear_stop_frames_endpoint_removes_every_png(tmp_path):
    state = AppState(tmp_path, demo=True)
    with TestClient(create_app(state)) as client:
        assert client.delete("/api/report/frames").json() == {"removed": 0, "count": 0}
        when = datetime(2026, 12, 15, 10, 0, 0).timestamp()
        state.save_stop_frame(sample_frame(colour=(10, 20, 240)), "stop template matched", now=when)
        state.save_stop_frame(sample_frame(colour=(240, 20, 10)), "idle limit reached", now=when + 60)
        assert state.list_stop_frames() and len(state.list_stop_frames()) == 2
        cleared = client.delete("/api/report/frames")
        assert cleared.status_code == 200 and cleared.headers["cache-control"] == "no-store"
        assert cleared.json() == {"removed": 2, "count": 0}
        assert client.get("/api/report/frames").json() == {"frames": [], "count": 0, "latest": None}
        assert client.get("/api/report/frames/latest").status_code == 404
        events = [ev["text"] for ev in state.log.since(0)[1]]
        assert any("stop frames cleared (2)" in text for text in events), events


def test_stop_frame_keep_setting_changes_pruning_and_listing(tmp_path):
    state = AppState(tmp_path, demo=True)
    state.set_config({**state.config_json(), "stop_frame_keep": 3})
    base = datetime(2026, 12, 15, 11, 0, 0).timestamp()
    names = [state.save_stop_frame(sample_frame(colour=(i * 20 % 255, 60, 180)), "manual",
                                   now=base + i) for i in range(5)]
    files = sorted(path.name for path in (tmp_path / "reports").glob("stop-*.png"))
    assert files == sorted(names[-3:]), files
    assert [frame["name"] for frame in state.list_stop_frames()] == sorted(names[-3:], reverse=True)


def test_stop_frame_reason_sidecar_is_listed_pruned_and_cleared(tmp_path):
    state = AppState(tmp_path, demo=True)
    base = datetime(2026, 12, 15, 12, 0, 0).timestamp()
    first = state.save_stop_frame(sample_frame(), "idle limit reached", now=base)
    second = state.save_stop_frame(sample_frame(), "stop template matched", now=base + 1)
    third = state.save_stop_frame(sample_frame(), reason="", now=base + 2)
    frames = state.list_stop_frames()
    assert frames[0]["name"] == third and "reason" not in frames[0]
    reasons = {frame["name"]: frame.get("reason") for frame in frames}
    assert reasons[first] == "idle limit reached" and reasons[second] == "stop template matched"
    assert (tmp_path / "reports" / first).with_suffix(".json").is_file()
    state.set_config({**state.config_json(), "stop_frame_keep": 2})
    state.save_stop_frame(sample_frame(), "failure limit", now=base + 3)
    assert not (tmp_path / "reports" / first).with_suffix(".json").exists(), "pruned frame takes its sidecar"
    assert state.clear_stop_frames() >= 1
    assert list((tmp_path / "reports").glob("stop-*.json")) == []


def test_delete_one_stop_frame_endpoint_removes_png_and_sidecar(tmp_path):
    from fastapi.testclient import TestClient

    from crkwraith.server import create_app

    state = AppState(tmp_path, demo=True)
    base = datetime(2026, 12, 15, 12, 0, 0).timestamp()
    first = state.save_stop_frame(sample_frame(), "stop template matched", now=base)
    second = state.save_stop_frame(sample_frame(), "idle limit reached", now=base + 1)
    with TestClient(create_app(state)) as client:
        res = client.delete(f"/api/report/frames/{first}")
        assert res.status_code == 200 and res.json() == {"removed": first, "count": 1}
        assert not (tmp_path / "reports" / first).exists()
        assert not (tmp_path / "reports" / first).with_suffix(".json").exists()
        names = [frame["name"] for frame in client.get("/api/report/frames").json()["frames"]]
        assert names == [second]
        assert client.delete(f"/api/report/frames/{first}").status_code == 404
        assert client.delete("/api/report/frames/../config.json").status_code == 404


def test_today_summary_reports_the_daily_tap_goal_progress(tmp_path):
    state = AppState(tmp_path, demo=True)
    state.scheduler_stop()
    state.config = state.config.normalised()
    state.config.daily_tap_goal = 40
    now = datetime(2026, 12, 15, 15, 30, 0)
    state.engine = TodayEngine(
        [{"ended_at": datetime(2026, 12, 15, 9, 0, 0).timestamp(), "taps": 30, "failures": 0}],
        running=False, stats=EngineStats(taps=0, failures=0))
    summary = state._today_summary(now=now)
    assert summary["taps"] == 30 and summary["tap_goal"] == 40 and summary["goal_pct"] == 75

    state.engine = TodayEngine(
        [{"ended_at": datetime(2026, 12, 15, 9, 0, 0).timestamp(), "taps": 90, "failures": 0}],
        running=False, stats=EngineStats(taps=0, failures=0))
    assert state._today_summary(now=now)["goal_pct"] == 100


def test_prune_ignores_unrelated_stop_pngs_and_orders_collision_suffix(tmp_path):
    state = AppState(tmp_path, demo=True)
    cfg = state.config_json()
    cfg["stop_frame_keep"] = 2
    state.set_config(cfg)
    reports = tmp_path / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "stop-0-notes.png").write_bytes(b"keep me")
    when = datetime(2026, 12, 15, 10, 0, 0, 500_000).timestamp()
    first = state.save_stop_frame(sample_frame(), "r", now=when)
    second = state.save_stop_frame(sample_frame(), "r", now=when)   # -2 suffix, newer
    third = state.save_stop_frame(sample_frame(), "r", now=when + 1)
    assert first.endswith(".png") and second.endswith("-2.png")
    assert (reports / "stop-0-notes.png").is_file(), "prune must only touch stop frame names"
    names = [frame["name"] for frame in state.list_stop_frames()]
    assert names == [third, second]
