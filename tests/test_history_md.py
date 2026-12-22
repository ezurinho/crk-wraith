"""crk-wraith 1.63.0: finished-run history as a markdown sheet + visible update pill contract."""
from __future__ import annotations

from pathlib import Path

from crkwraith.report import render_history_csv, render_history_markdown

ROOT = Path(__file__).resolve().parent.parent


def _runs():
    return [
        {"started_at": 1766000000, "ended_at": 1766000010, "duration_s": 10.0, "taps": 4, "failures": 1,
         "recoveries": 0, "stop_reason": "", "tag": "farm", "note": "boss cleared"},
        {"started_at": 1765990000, "ended_at": 1765990012, "duration_s": 12.5, "taps": 8, "failures": 0,
         "recoveries": 2, "stop_reason": "out of tickets"},
    ]


def test_history_markdown_sheet_has_title_summary_trend_and_table():
    md = render_history_markdown(_runs(), "2026-12-17T10:00:00")
    assert md.startswith("# CRK Wraith history (2 runs)")
    assert "generated 2026-12-17T10:00:00" in md
    assert "- average time:" in md
    assert "- newest vs previous:" in md and "(better)" in md
    assert "| started | duration s | taps | failures | recoveries | stop reason | tag | note |" in md
    assert "| --- | --- | --- | --- | --- | --- | --- | --- |" in md
    assert "farm" in md and "boss cleared" in md and "out of tickets" in md


def test_history_markdown_escapes_pipes_and_handles_no_runs():
    runs = [{"started_at": 1, "duration_s": 1.0, "taps": 1, "failures": 0, "note": "a|b\nc"}]
    md = render_history_markdown(runs, "2026-12-17T10:00:00")
    row = next(line for line in md.splitlines() if line.startswith("| ") and ("a" + chr(92) + "|b") in line)
    assert row.count("|") == 10, row          # 8 columns + 2 edge pipes, escaped pipes do not split cells
    assert chr(92) + "|" in row
    empty = render_history_markdown([], "2026-12-17T10:00:00")
    assert "(0 runs)" in empty and "No finished runs yet." in empty
    assert len(empty.splitlines()) == 5


def test_history_export_route_serves_markdown_and_keeps_csv(tmp_path):
    from fastapi.testclient import TestClient

    from crkwraith.server import create_app
    from crkwraith.state import AppState

    app = create_app(AppState(tmp_path, demo=True))
    with TestClient(app) as client:
        md = client.get("/api/history/export?format=md")
        assert md.status_code == 200
        assert md.headers["content-type"].startswith("text/markdown")
        assert "filename=\"crk-history-" in md.headers["content-disposition"]
        assert md.headers["content-disposition"].endswith('.md"')
        assert md.text.startswith("# CRK Wraith history")
        csv = client.get("/api/history/export?format=csv")
        assert csv.status_code == 200 and csv.text.splitlines()[0].startswith("started_at,ended_at,duration_s")
        assert csv.text == render_history_csv(client.get("/api/history/export?format=json").json()["runs"])


def test_html_report_has_history_links_and_no_external_assets():
    from crkwraith.report import build_report
    from crkwraith.report_html import render_html

    snap = {"engine": {"history": _runs()}, "config": {}, "version": "9.9.9"}
    report = build_report(snap, "2026-12-17T10:00:00")
    report["history_line"] = "2 runs · average 11.2 s · 1 clean"
    html = render_html(report)
    assert 'href="/api/history/export?format=md"' in html
    assert 'href="/api/report?format=md"' in html and 'href="/api/report?format=html"' in html
    assert "2 runs" in html and "1 clean" in html
    assert "http://" not in html and "https://" not in html


def test_update_button_is_a_visible_pill_with_changelog_line_and_download_link():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    # The button lives in the topbar (not inside a menu), carries a status dot and a label span.
    topbar = html[html.index('class="topbar-actions"'):]
    assert 'id="btnUpdate"' in topbar[:1200]
    assert 'upd-dot' in topbar and 'id="updLabel"' in topbar
    assert 'aria-controls="updatePanel"' in topbar
    # States and the short changelog line + link are written by renderUpdate.
    for state in ("'new'", "'ok'", "'err'", "'idle'"):
        assert f"pill.dataset.state = {state}" in js
    assert "pillLabel.textContent = `update v${info.latest}`" in js
    assert "changelog-note" in js and "changelog-link" in js and "download v${esc(info.latest)} from github" in js
    assert ".upd-pill[data-state=\"new\"]" in css and ".update-list .changelog-link" in css
    # The history card has the markdown export next to csv/json.
    assert 'id="btnHistoryMd"' in html and "exportHistory('md')" in js


def test_cli_history_md_prints_the_markdown_history_sheet(tmp_path, capsys):
    import sys

    sys.path.insert(0, str(ROOT))
    from crkwraith import cli

    code = cli.main(["--demo", "--home", str(tmp_path), "--history-md"])
    out = capsys.readouterr().out
    assert code == 0
    assert out.startswith("# CRK Wraith history")
    assert "No finished runs yet." in out or "| started |" in out


def test_history_markdown_summary_reports_real_numbers():
    md = render_history_markdown(_runs(), "2026-12-17T10:00:00")
    assert "- average time: 11.2 s, total taps: 12, total failures: 1, clean runs: 1/2" in md
