"""crk-wraith 1.64.0: tag filter for finished runs and filtered csv, json and markdown export."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from crkwraith.report import filter_history, render_history_csv, summarize_history
from crkwraith.server import create_app
from crkwraith.state import AppState

ROOT = Path(__file__).resolve().parent.parent

RUNS = [
    {"started_at": 1.0, "ended_at": 20.0, "duration_s": 19.0, "taps": 5, "failures": 0,
     "stop_reason": "", "tag": "farm", "note": "first clear"},
    {"started_at": 30.0, "ended_at": 60.0, "duration_s": 30.0, "taps": 9, "failures": 2,
     "stop_reason": "no match", "tag": "arena", "note": ""},
    {"started_at": 70.0, "ended_at": 80.0, "duration_s": 10.0, "taps": 3, "failures": 1,
     "stop_reason": "timeout", "tag": "farm", "note": "boss cleared"},
]


def test_filter_history_matches_the_tag_exactly_and_case_insensitively():
    assert [run["started_at"] for run in filter_history(RUNS, tag="farm")] == [1.0, 70.0]
    assert [run["started_at"] for run in filter_history(RUNS, tag=" FARM ")] == [1.0, 70.0]
    assert filter_history(RUNS, tag="far") == []
    assert filter_history(RUNS, tag="event") == []
    assert filter_history(RUNS) == RUNS


def test_filter_history_searches_reason_tag_and_note():
    assert [run["started_at"] for run in filter_history(RUNS, q="boss")] == [70.0]
    assert [run["started_at"] for run in filter_history(RUNS, q="timeout")] == [70.0]
    assert [run["started_at"] for run in filter_history(RUNS, tag="farm", q="first")] == [1.0]
    assert filter_history(RUNS, tag="arena", q="boss") == []
    assert filter_history([None, "junk", RUNS[1]], q="arena") == [RUNS[1]]


def test_filtered_exports_carry_only_the_matching_runs(tmp_path):
    state = AppState(tmp_path, demo=True)
    with TestClient(create_app(state)) as client:
        assert state.engine.merge_history(RUNS) == 3
        full = client.get("/api/history/export?format=csv").text
        assert len(full.splitlines()) == 4
        farm = client.get("/api/history/export?format=csv&tag=farm")
        assert farm.status_code == 200 and farm.headers["content-type"].startswith("text/csv")
        assert len(farm.text.splitlines()) == 3
        assert "first clear" in farm.text and "boss cleared" in farm.text
        assert "no match" not in farm.text

        data = client.get("/api/history/export?format=json&tag=farm&q=boss").json()
        assert [run["started_at"] for run in data["runs"]] == [70.0]
        assert data["summary"]["runs"] == 1
        assert data["filter"] == {"tag": "farm", "q": "boss"}

        md = client.get("/api/history/export?format=md&tag=arena").text
        assert md.startswith("# CRK Wraith history")
        assert "no match" in md and "boss cleared" not in md
        assert md.count("\n| 2") + md.count("\n| 3") == 0

        unfiltered = client.get("/api/history/export?format=json").json()
        assert "filter" not in unfiltered and len(unfiltered["runs"]) == 3

        empty = client.get("/api/history/export?format=csv&tag=event")
        assert empty.status_code == 200 and len(empty.text.splitlines()) == 1
        assert render_history_csv([]) == empty.text


def test_summary_over_filtered_rows_matches_the_export(tmp_path):
    rows = filter_history(RUNS, tag="farm")
    assert summarize_history(rows)["runs"] == 2
    assert summarize_history(rows)["taps_total"] == 8
    state2 = AppState(tmp_path, demo=True)
    with TestClient(create_app(state2)) as client:
        state2.engine.merge_history(RUNS)
        assert client.get("/api/history/export?format=json&tag=farm").json()["summary"] == summarize_history(rows)


def test_tag_select_hooks_exist_in_the_dashboard():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert 'id="historyTag"' in html and 'aria-label="Filter finished runs by tag"' in html
    assert html.index('id="historyTag"') < html.index('id="historySort"')
    for hook in ("function historyTags(", "function syncHistoryTag(", "historyTags(history)",
                 "'historyTag'", "if (ctrl.tag && tag.toLowerCase() !== ctrl.tag) return false;",
                 "params.set('tag', ctrl.tag)", "params.set('q', ctrl.q)"):
        assert hook in js, hook
    from crkwraith.changelog import BUNDLED
    assert BUNDLED[0]["version"] == "1.64.0" and len(BUNDLED[0]["bullets"]) == 2
