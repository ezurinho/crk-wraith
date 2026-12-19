import pytest
from fastapi.testclient import TestClient

from crkwraith.report import CONFIG_KEYS, build_report, render_markdown
from crkwraith.server import create_app
from crkwraith.state import AppState


@pytest.fixture()
def state(tmp_path):
    return AppState(tmp_path, demo=True)


@pytest.fixture()
def client(tmp_path):
    state = AppState(tmp_path, demo=True)
    app = create_app(state)
    with TestClient(app) as test_client:
        test_client.state = state
        yield test_client


def hand_snap(actions=None, engine=None, config=None):
    if actions is None:
        actions = [
            {
                "name": "tap|once",
                "template": "btn|play",
                "enabled": True,
                "threshold": 0.85,
                "cooldown_ms": 400,
                "confirm_ticks": 2,
                "max_fires": 3,
                "require_gone": True,
                "tap_all": True,
            },
            {
                "name": "farm",
                "template": "ready",
                "enabled": False,
                "threshold": 0.9,
                "cooldown_ms": 1500,
                "confirm_ticks": 1,
                "max_fires": 2,
                "require_gone": False,
                "tap_all": False,
            },
        ]
    if config is None:
        config = {"tick_ms": 250, "confidence": 0.8, "stop_template": "stop"}
    return {
        "version": "1.13.0",
        "device": {
            "demo": False,
            "connected": True,
            "serial": "emulator-5554",
            "port": 5555,
            "width": 1280,
            "height": 720,
        },
        "engine": engine,
        "templates": [{"name": "btn|play"}, {"name": "ready"}],
        "config": {"actions": actions, **config},
    }


# -- build_report --------------------------------------------------------


def test_build_report_collects_fires_parked_and_keeps_generated_at():
    snap = hand_snap(
        engine={
            "running": False,
            "action_counts": {"tap|once": 2, "farm": 2},
            "parked": ["farm"],
        },
        config={"tick_ms": 250, "confidence": None, "stop_template": ""},
    )
    report = build_report(snap, generated_at="2026-01-02T03:04:05")

    assert report["generated_at"] == "2026-01-02T03:04:05"
    assert report["version"] == "1.13.0"
    assert report["device"] == {
        "demo": False,
        "connected": True,
        "serial": "emulator-5554",
        "port": 5555,
        "width": 1280,
        "height": 720,
    }
    assert report["templates"] == ["btn|play", "ready"]

    once, farm = report["actions"]
    assert once["fires"] == 2
    assert once["parked"] is False
    assert farm["fires"] == 2
    assert farm["parked"] is True
    assert set(once) == {
        "name",
        "template",
        "enabled",
        "threshold",
        "cooldown_ms",
        "confirm_ticks",
        "max_fires",
        "gate_template",
        "hold_ms",
        "require_gone",
        "tap_all",
        "fires",
        "parked",
    }

    # config subset keeps only CONFIG_KEYS; missing keys land as None
    assert set(report["config"]) == set(CONFIG_KEYS)
    assert report["config"]["tick_ms"] == 250
    assert report["config"]["confidence"] is None
    assert report["config"]["stop_template"] == ""


def test_build_report_missing_engine_is_empty_dict_and_markdown_says_so():
    snap = hand_snap(engine=None)
    report = build_report(snap, generated_at="2026-01-02T03:04:05")
    assert report["engine"] == {}

    md = render_markdown(report)
    assert "No engine in this session." in md
    assert "## Engine" not in md


def test_render_markdown_escapes_pipes_and_blanks():
    snap = hand_snap(
        engine={"running": False, "action_counts": {"tap|once": 2, "farm": 2}, "parked": ["farm"]},
        config={"tick_ms": 250, "confidence": None, "stop_template": ""},
    )
    md = render_markdown(build_report(snap, generated_at="2026-01-02T03:04:05"))

    action_row = next(line for line in md.splitlines() if line.startswith("| tap\\|once |"))
    assert "btn\\|play" in action_row
    assert "| 2 |" in action_row          # fires

    farm_row = next(line for line in md.splitlines() if line.startswith("| farm |"))
    cells = [c.strip() for c in farm_row.strip("|").split("|")]
    # action, template, gate, on, fires, max, parked, threshold, cooldown, confirm, gone, all
    assert cells[2] == "-"                # no gate set
    assert cells[3] == "no"
    assert cells[4] == "2"
    assert cells[5] == "2"
    assert cells[6] == "yes"              # max_fires=2 with count 2 -> parked

    # None / "" config values render as -
    assert "| confidence | - |" in md
    assert "| stop_template | - |" in md
    assert "| tick_ms | 250 |" in md


def test_render_markdown_empty_actions_says_no_actions_configured():
    snap = hand_snap(actions=[])
    md = render_markdown(build_report(snap, generated_at="2026-01-02T03:04:05"))
    assert "No actions configured." in md
    assert "| action | template |" not in md


# -- render_markdown -----------------------------------------------------


def test_render_markdown_header_sections_and_engine_field_lines():
    snap = hand_snap(
        engine={
            "running": True,
            "dry": True,
            "paused": False,
            "uptime": 123.4,
            "ticks": 17,
            "taps": 3,
            "idle": 5,
            "fps": 59.4,
            "failures": 7,
            "reconnects": 9,
            "stop_reason": "idle limit",
            "last_action": "play",
            "last_score": 0.913,
            "last_target": "play",
            "last_error": "nothing",
        },
    )
    md = render_markdown(build_report(snap, generated_at="2026-01-02T03:04:05"))

    assert md.startswith("# CRK Wraith run report")
    assert "## Engine" in md
    assert "## Actions" in md
    assert "## Config" in md

    for line in (
        "| state | running (dry run) |",
        "| uptime | 123.4 s |",
        "| ticks | 17 |",
        "| taps | 3 |",
        "| idle ticks | 5 |",
        "| fps | 59.4 |",
        "| failures | 7 |",
        "| reconnects | 9 |",
        "| stop reason | idle limit |",
        "| last action | play |",
        "| last score | 0.913 |",
        "| last target | play |",
        "| last error | nothing |",
    ):
        assert line in md, line


def test_render_markdown_paused_state_wins_over_running():
    snap = hand_snap(engine={"running": True, "paused": True, "taps": 1})
    md = render_markdown(build_report(snap, generated_at="2026-01-02T03:04:05"))
    assert "| state | paused (waiting for package) |" in md

    manual = render_markdown(build_report(hand_snap(engine={"running": True, "paused": True, "paused_manual": True}),
                                          generated_at="2026-01-02T03:04:05"))
    assert "| state | paused (manual) |" in manual

    idle = render_markdown(build_report(hand_snap(engine={"running": False}), generated_at="2026-01-02T03:04:05"))
    assert "| state | idle |" in idle


def test_render_markdown_escapes_pipes_in_engine_cells():
    snap = hand_snap(engine={"running": False, "last_error": "bad | value", "stop_reason": "a|b"})
    md = render_markdown(build_report(snap, generated_at="2026-01-02T03:04:05"))
    assert "| last error | bad \\| value |" in md
    assert "| stop reason | a\\|b |" in md
    assert "| last action | - |" in md
    assert "| last target | - |" in md


# -- AppState ------------------------------------------------------------


def test_state_report_matches_config_and_reports_demo_engine(state):
    snap = state.snapshot()
    report = state.report()

    assert [a["name"] for a in report["actions"]] == [a["name"] for a in snap["config"]["actions"]]
    assert report["templates"] == [t["name"] for t in snap["templates"]]
    assert report["device"]["demo"] is True
    assert report["device"]["connected"] is True
    assert (report["device"]["width"], report["device"]["height"]) == (1280, 720)

    engine = report["engine"]
    assert engine, "demo session should carry an engine dict"
    assert engine["running"] is False
    assert engine["ticks"] == 0
    assert engine["taps"] == 0
    assert engine["failures"] == 0
    assert engine["action_counts"] == {}

    md = state.report_markdown()
    assert isinstance(md, str)
    assert md.startswith("# CRK Wraith run report")
    assert "## Engine" in md


# -- HTTP API ------------------------------------------------------------


def test_api_report_json_shape_and_no_store(client):
    res = client.get("/api/report")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"

    body = res.json()
    for key in ("generated_at", "version", "device", "engine", "actions"):
        assert key in body, (key, sorted(body))
    assert body["version"] == client.get("/api/state").json()["version"]
    assert body["generated_at"]
    assert body["device"]["demo"] is True
    assert [a["name"] for a in body["actions"]] == [
        a["name"] for a in client.get("/api/config").json()["actions"]
    ]
    assert body["config"]["tick_ms"] == client.get("/api/config").json()["tick_ms"]


def test_api_report_markdown_download(client):
    res = client.get("/api/report?format=md")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/markdown")
    assert res.text.startswith("# CRK Wraith run report")
    disposition = res.headers["content-disposition"]
    assert "crk-report-" in disposition
    assert ".md" in disposition


def test_api_report_markdown_accepts_markdown_and_uppercase(client):
    for variant in ("markdown", "MARKDOWN", "MD"):
        res = client.get(f"/api/report?format={variant}")
        assert res.status_code == 200, variant
        assert res.headers["content-type"].startswith("text/markdown"), variant
        assert res.text.startswith("# CRK Wraith run report"), variant

def test_build_report_carries_schedule_and_today():
    snap = hand_snap(engine={"running": False})
    snap["schedule"] = {"enabled": True, "every_min": 15, "window_start": "08:00", "window_end": "23:00",
                        "in_window": True, "next_run_at": 100.0, "next_run_in_s": 42,
                        "runs_done": 2, "max_runs": 3, "cap_reached": False}
    snap["today"] = {"date": "2026-01-02", "runs": 2, "taps": 38, "failures": 0}
    report = build_report(snap, generated_at="2026-01-02T03:04:05")
    assert report["schedule"]["runs_done"] == 2 and report["schedule"]["max_runs"] == 3
    assert report["schedule"]["cap_reached"] is False
    assert report["today"] == {"date": "2026-01-02", "runs": 2, "taps": 38, "failures": 0}
    md = render_markdown(report)
    assert "## Schedule" in md and "## Today" in md
    for line in ("| enabled | yes |", "| every | 15 min |", "| window | 08:00-23:00 |",
                 "| runs done | 2 |", "| max runs | 3 |", "| cap reached | no |", "| next run | 42 s |",
                 "| date | 2026-01-02 |", "| runs | 2 |", "| taps | 38 |", "| failures | 0 |"):
        assert line in md, line


def test_render_markdown_schedule_defaults_to_any_time_and_dashes():
    snap = hand_snap(engine={"running": False})
    md = render_markdown(build_report(snap, generated_at="2026-01-02T03:04:05"))
    assert "| window | any time |" in md
    assert "| runs done | - |" in md and "| max runs | - |" in md
    assert "| cap reached | no |" in md


def test_cli_report_prints_markdown_and_exits(tmp_path, capsys):
    from crkwraith.cli import main

    code = main(["--report", "--home", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 0
    assert "# CRK Wraith run report" in out
    assert "## Actions" in out and "## Schedule" in out and "## Today" in out


def test_cli_report_json_prints_a_parseable_report(tmp_path, capsys):
    import json

    from crkwraith.cli import main

    code = main(["--report-json", "--home", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 0
    payload = json.loads(out)
    assert payload["version"] and "schedule" in payload and "today" in payload
    assert payload["engine"]["running"] is False
    assert payload["today"]["runs"] == 0 and payload["templates"] == []


def test_cli_report_shows_persisted_history_runs(tmp_path, capsys):
    import json
    import time

    from crkwraith.cli import main

    reports = tmp_path / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    row = {"started_at": time.time() - 30, "ended_at": time.time() - 10, "duration_s": 20.0,
           "taps": 7, "ticks": 12, "failures": 0, "stop_reason": "manual", "dry": False,
           "action_counts": {"play": 7}}
    (reports / "runs.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    code = main(["--report-json", "--home", str(tmp_path)])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["engine"]["history"] and payload["engine"]["history"][0]["taps"] == 7
    assert payload["today"]["runs"] == 1 and payload["today"]["taps"] == 7


def test_report_history_table_lists_finished_runs_newest_first_and_caps_at_ten():
    runs = [{"duration_s": float(i), "taps": i, "ticks": i + 1, "failures": 0,
             "stop_reason": f"reason-{i}", "dry": i == 0, "started_at": 1000 + i, "ended_at": 1000 + i + 1}
            for i in range(12)]
    snap = hand_snap(engine={"running": False, "history": list(reversed(runs))})
    report = build_report(snap, generated_at="2026-01-02T03:04:05")
    assert len(report["history"]) == 10
    assert report["history"][0]["stop_reason"] == "reason-11"
    assert report["history"][0] == {"duration_s": 11.0, "taps": 11, "ticks": 12,
                                    "failures": 0, "stop_reason": "reason-11", "dry": False}
    md = render_markdown(report)
    assert "## History" in md
    assert "| stop reason | duration (s) | taps | ticks | failures | dry | tag | note |" in md
    assert "| reason-11 | 11.0 | 11 | 12 | 0 | no | - | - |" in md
    assert "reason-1 " not in md, "only the newest ten runs belong in the sheet"


def test_report_history_empty_says_no_runs_and_one_dry_run_reads_yes():
    snap = hand_snap(engine={"running": False})
    md = render_markdown(build_report(snap))
    assert "No finished runs recorded yet." in md
    snap = hand_snap(engine={"running": False, "history": [
        {"duration_s": 5.0, "taps": 0, "ticks": 3, "failures": 2, "stop_reason": "failure limit", "dry": True}]})
    md = render_markdown(build_report(snap))
    assert "| failure limit | 5.0 | 0 | 3 | 2 | yes | - | - |" in md


def test_history_summary_and_csv_aggregate_and_quote():
    from crkwraith.report import render_history_csv, summarize_history

    runs = [
        {"started_at": 100, "ended_at": 112, "duration_s": 12.0, "ticks": 20, "taps": 4,
         "failures": 1, "reconnects": 0, "recoveries": 2, "stop_reason": ""},
        {"started_at": 200, "ended_at": 218, "duration_s": 18.0, "ticks": 30, "taps": 8,
         "failures": 2, "reconnects": 1, "recoveries": 0, "stop_reason": "out, of tickets"},
    ]
    summary = summarize_history(runs)
    assert summary["runs"] == 2
    assert summary["clean_runs"] == 1 and summary["clean_pct"] == 50.0
    assert summary["duration_s_avg"] == 15.0
    assert summary["taps_avg"] == 6.0
    assert summary["failures_total"] == 3 and summary["recoveries_total"] == 2
    assert summary["top_stop_reason"] == "stopped by hand" or summary["top_stop_reason"] == "out, of tickets"
    assert summarize_history([])["runs"] == 0 and summarize_history([])["clean_pct"] == 0.0
    csv_text = render_history_csv(runs)
    lines = csv_text.strip().splitlines()
    assert lines[0] == "started_at,ended_at,duration_s,ticks,taps,failures,reconnects,recoveries,stop_reason,tag,note"
    assert len(lines) == 3
    assert '"out, of tickets"' in lines[2]
    assert "T" in lines[2] and lines[2].endswith(',18.0,30,8,2,1,0,"out, of tickets",,')


def test_run_journal_tag_and_note_reach_reports_and_exports():
    from crkwraith.report import render_history_csv
    from crkwraith.report_html import render_html

    runs = [{"started_at": 100, "ended_at": 112, "duration_s": 12.0, "ticks": 20, "taps": 4,
             "failures": 1, "reconnects": 0, "recoveries": 2, "stop_reason": "",
             "tag": "farm", "note": "boss cleared, no item"}]
    snap = hand_snap(engine={"running": False, "history": runs})
    report = build_report(snap, generated_at="2026-01-02T03:04:05")
    assert report["history"][0]["tag"] == "farm"
    assert report["history"][0]["note"] == "boss cleared, no item"
    md = render_markdown(report)
    assert "| - | 12.0 | 4 | 20 | 1 | no | farm | boss cleared, no item |" in md
    html = render_html(report)
    assert "farm" in html and "boss cleared, no item" in html and "<th>tag</th><th>note</th>" in html
    csv_lines = render_history_csv(runs).strip().splitlines()
    assert csv_lines[1].endswith(',farm,"boss cleared, no item"')
    assert render_history_csv([{"started_at": 1, "ended_at": 2, "note": 'a "quoted" note', "tag": "test"}]).splitlines()[1].endswith(',test,"a ""quoted"" note"')


def test_render_html_is_a_standalone_dark_page_with_themes_and_changelog():
    from crkwraith.report import build_report
    from crkwraith.report_html import render_html

    snap = {
        "version": "9.9.9",
        "config": {"actions": [{"name": "a<b>", "template": "play", "threshold": 0.9, "hold_ms": 20}],
                  "tick_ms": 250, "confidence": 0.85, "schedule_enabled": True, "schedule_days": "12345"},
        "engine": {"running": True, "ticks": 12, "taps": 4, "failures": 1, "stop_reason": "",
                   "action_counts": {"a<b>": 3},
                   "history": [{"started_at": 10.0, "duration_s": 30.0, "taps": 5, "failures": 0,
                                "stop_reason": ""}]},
        "device": {"width": 1280, "height": 720},
        "schedule": {"every_min": 15, "days": "12345", "window_start": "08:00", "window_end": "23:00",
                     "runs_done": 1, "max_runs": 3},
        "today": {"runs": 2, "taps": 9, "failures": 0},
        "templates": [],
    }
    html = render_html(build_report(snap, "2026-12-16T10:00:00"))
    assert html.startswith("<!doctype html>") and html.rstrip().endswith("</html>")
    assert 'data-theme="dark" data-accent="amber"' in html
    assert '@keyframes accent' in html and 'prefers-reduced-motion' in html
    assert 'id="btnAccent"' in html and "order = ['amber','teal','lime','sky','rose','rgb']" in html
    assert 'id="btnWhatsNew"' in html and "what's new" in html
    assert "v9.9.9" in html and "2026-12-16T10:00:00" in html
    assert "a&lt;b&gt;" in html, "action names are html-escaped"
    assert "every 15 min" in html and "days 12345" in html and "window 08:00-23:00" in html
    assert "No finished runs yet." not in html and "<table>" in html
    assert "http://" not in html and "https://" not in html, "the page loads no remote asset"


def test_report_html_endpoint_streams_a_stamped_attachment(client):
    res = client.get("/api/report?format=HTML")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    assert res.headers["cache-control"] == "no-store"
    assert 'filename="crk-report-' in res.headers["content-disposition"]
    assert res.text.startswith("<!doctype html>") and "CRK Wraith report" in res.text
    assert client.get("/api/report").json()["version"], "the default stays json"


def test_compare_latest_runs_needs_two_runs_and_marks_trends():
    from crkwraith.report import compare_latest_runs

    assert compare_latest_runs([])["ready"] is False
    assert compare_latest_runs([{"duration_s": 3}])["runs"] == 1
    runs = [
        {"duration_s": 10.0, "taps": 4, "failures": 2, "recoveries": 0, "stop_reason": ""},
        {"duration_s": 12.5, "taps": 8, "failures": 1, "recoveries": 3, "stop_reason": "out of tickets"},
    ]
    cmp = compare_latest_runs(runs)
    assert cmp["ready"] is True and cmp["runs"] == 2
    assert cmp["fields"]["duration_s"] == {"latest": 10.0, "previous": 12.5, "delta": -2.5, "trend": "better"}
    assert cmp["fields"]["taps"] == {"latest": 4, "previous": 8, "delta": -4, "trend": "better"}
    assert cmp["fields"]["failures"] == {"latest": 2, "previous": 1, "delta": 1, "trend": "worse"}
    assert cmp["fields"]["recoveries"] == {"latest": 0, "previous": 3, "delta": -3, "trend": "better"}
    assert cmp["latest_reason"] == "stopped by hand"
    assert cmp["previous_reason"] == "out of tickets"


def test_compare_latest_runs_handles_same_and_junk_values():
    from crkwraith.report import compare_latest_runs

    cmp = compare_latest_runs([{"duration_s": "bad", "taps": None}, {"duration_s": 0, "taps": 0}])
    assert cmp["ready"] is True
    assert cmp["fields"]["duration_s"]["trend"] == "same"
    assert cmp["fields"]["taps"]["trend"] == "same"


def test_cli_report_html_prints_the_standalone_page(tmp_path, capsys):
    from crkwraith.cli import main

    code = main(["--report-html", "--home", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 0
    assert out.startswith("<!doctype html>") and out.rstrip().endswith("</html>")
    assert 'data-theme="dark"' in out and "CRK Wraith report" in out


def test_recoveries_section_lists_taps_in_markdown_and_html():
    from crkwraith.report import build_report, render_markdown
    from crkwraith.report_html import render_html

    snap = {
        "version": "1.51.0",
        "config": {"actions": []},
        "engine": {"running": False, "history": [], "recovery_log": [
            {"at": 1700000000.0, "x": 10, "y": 20, "attempt": 1, "backoff_ms": 500, "stuck_ticks": 3,
             "resolved": True},
            {"at": 1700000060.0, "x": 640, "y": 360, "attempt": 2, "backoff_ms": 1500, "stuck_ticks": 9,
             "resolved": False},
        ]},
        "device": {}, "schedule": {}, "today": {}, "templates": [], "stop_frames": [],
    }
    report = build_report(snap, "2026-12-16T10:00:00")
    md = render_markdown(report)
    assert "## Recoveries" in md
    assert "| time | tap | attempt | backoff ms | stuck ticks | resolved |" in md
    assert "(640, 360) | 2 | 1500 | 9 | no" in md
    assert "(10, 20) | 1 | 500 | 3 | yes" in md
    html = render_html(report)
    assert "<h2>Recoveries</h2>" in html and "(640, 360)" in html

    empty = render_markdown(build_report({**snap, "engine": {"running": False, "history": []}}, "2026-12-16T10:00:00"))
    assert "## Recoveries" in empty and "No recovery taps this run." in empty


def test_history_breakdown_groups_reasons_and_actions():
    from crkwraith.report import breakdown_history

    runs = [
        {"stop_reason": "out of tickets", "action_counts": {"play": 3, "claim": 1}},
        {"stop_reason": "", "action_counts": {"play": 2, "claim": 0, "junk": "x"}},
        {"stop_reason": "  ", "action_counts": None},
    ]
    res = breakdown_history(runs)
    assert res["runs"] == 3
    assert res["action_fires_total"] == 6
    assert [(row["reason"], row["count"], row["share"]) for row in res["stop_reasons"]] == [
        ("stopped by hand", 2, 66.7), ("out of tickets", 1, 33.3)]
    assert res["actions"] == [
        {"name": "play", "fires": 5, "runs": 2, "share": 83.3},
        {"name": "claim", "fires": 1, "runs": 1, "share": 16.7},
    ]
    empty = breakdown_history([])
    assert empty == {"runs": 0, "stop_reasons": [], "actions": [], "action_fires_total": 0}
    assert breakdown_history(["junk", {"started_at": 1}])["runs"] == 1


def test_build_diagnostics_bundle_is_honest_and_secret_free():
    from crkwraith.report import build_diagnostics

    snap = {
        "version": "9.9.9", "device": {"demo": True}, "templates": [{"name": "a"}],
        "engine": {"running": False, "taps": 7, "history": [{"started_at": 1.0, "duration_s": 2.0, "taps": 7}],
                   "action_counts": {"a": 1}, "config": {"webhook_url": "secret"}},
        "schedule": {"enabled": True, "next_run_in_s": 42}, "today": {"runs": 1},
        "config": {"webhook_url": "https://secret"},
    }
    health = {"total": 1, "ok": True}
    quality = {"total": 1, "ok": True}
    events = [{"seq": i, "text": f"line {i}"} for i in range(100)]
    res = build_diagnostics(snap, health, quality, events, "2026-12-16T10:00:00")
    assert res["schema"] == "crk-diagnostics" and res["version"] == "9.9.9"
    assert res["generated_at"] == "2026-12-16T10:00:00"
    assert res["templates"] == {"count": 1, "health": health, "quality": quality}
    assert res["engine"]["taps"] == 7 and "config" not in res["engine"]
    assert "config" not in res and "secret" not in str(res)
    assert len(res["events"]) == 80 and res["events"][0]["seq"] == 20
    assert res["history"]["runs"] == 1
    assert res["schedule"]["next_run_in_s"] == 42


def test_report_shows_fixed_times_and_tap_goal_progress():
    from crkwraith.report_html import render_html

    snap = hand_snap(engine={"running": False})
    snap["schedule"] = {"enabled": True, "every_min": 60, "times": "09:00,21:30",
                        "window_start": "", "window_end": "", "in_window": True,
                        "runs_done": 0, "max_runs": 0, "cap_reached": False}
    snap["today"] = {"date": "2026-01-02", "runs": 1, "taps": 30, "failures": 0,
                     "tap_goal": 40, "goal_pct": 75}
    snap["config"] = {**snap.get("config", {}), "schedule_times": "09:00,21:30", "daily_tap_goal": 40}
    report = build_report(snap, generated_at="2026-01-02T03:04:05")
    md = render_markdown(report)
    assert "| times | 09:00,21:30 |" in md
    assert "| tap goal | 75% (30 / 40) |" in md
    html = render_html(report)
    assert "tap goal 30/40" in html and "75%" in html
    assert "at 09:00,21:30 · days" in html
    assert "schedule_times" in html and "daily_tap_goal" in html

    plain = build_report(hand_snap(engine={"running": False}), generated_at="2026-01-02T03:04:05")
    plain_md = render_markdown(plain)
    plain_html = render_html(plain)
    assert "| times |" not in plain_md and "| tap goal |" not in plain_md
    assert "<span>tap goal" not in plain_html and "every 0 min · days" in plain_html


def test_compare_latest_vs_average_compares_newest_with_older_runs():
    from crkwraith.report import compare_latest_vs_average

    assert compare_latest_vs_average([]) == {"ready": False, "runs": 0, "fields": {}}
    only = compare_latest_vs_average([{"duration_s": 5, "taps": 2}])
    assert only["ready"] is False and only["runs"] == 1
    runs = [
        {"duration_s": 10.0, "taps": 5, "failures": 0, "recoveries": 1},
        {"duration_s": 20.0, "taps": 8, "failures": 2, "recoveries": 0},
        {"duration_s": 30.0, "taps": 12, "failures": 4, "recoveries": 1},
    ]
    cmp = compare_latest_vs_average(runs)
    assert cmp["ready"] is True
    assert cmp["runs"] == 3
    assert cmp["older"] == 2
    assert cmp["fields"]["duration_s"] == {"latest": 10.0, "average": 25.0, "delta": -15.0, "trend": "better"}
    assert cmp["fields"]["taps"] == {"latest": 5, "average": 10, "delta": -5, "trend": "better"}
    assert cmp["fields"]["failures"] == {"latest": 0, "average": 3, "delta": -3, "trend": "better"}
    assert cmp["fields"]["recoveries"] == {"latest": 1, "average": 0.5, "delta": 0.5, "trend": "worse"}
    worse = compare_latest_vs_average([{"duration_s": 40}, {"duration_s": 10}])
    assert worse["fields"]["duration_s"] == {"latest": 40.0, "average": 10.0, "delta": 30.0, "trend": "worse"}
    junk = compare_latest_vs_average([{"duration_s": "x", "taps": None}, {"duration_s": None, "taps": "4"}])
    assert junk["ready"] is True
    assert junk["fields"]["duration_s"]["delta"] == 0


def test_history_vs_average_endpoint_returns_comparison(tmp_path):
    state = AppState(tmp_path, demo=True)
    with TestClient(create_app(state)) as client:
        state.engine.merge_history([
            {"started_at": 1.0, "ended_at": 11.0, "duration_s": 20.0, "taps": 9, "failures": 2, "recoveries": 1},
            {"started_at": 20.0, "ended_at": 30.0, "duration_s": 10.0, "taps": 4, "failures": 0, "recoveries": 0},
        ])
        data = client.get("/api/history/vs-average").json()
        assert data["ready"] is True
        assert data["older"] == 1
        assert data["fields"]["duration_s"]["average"] == 20.0
        assert data["fields"]["duration_s"]["latest"] == 10.0
        assert data["fields"]["duration_s"]["trend"] == "better"
        assert client.get("/api/history/vs-average").headers["cache-control"] == "no-store"


def test_vs_average_card_hooks_exist_in_the_dashboard():
    root = __import__("pathlib").Path(__file__).resolve().parent.parent
    html = (root / "web" / "index.html").read_text(encoding="utf-8")
    js = (root / "web" / "app.js").read_text(encoding="utf-8")
    assert 'class="history-compare" id="historyVsAvgAll" hidden' in html
    assert html.index('id="historyCompare"') < html.index('id="historyVsAvgAll"') < html.index('id="historyVsAvg"')
    for hook in ("function vsAverageAll(", "function paintVsAvgAll(", "paintVsAvgAll(history);", "latest vs average"):
        assert hook in js, hook
    assert "lower is better" in js and "older ${cmp.older === 1 ? 'run' : 'runs'}" in js
