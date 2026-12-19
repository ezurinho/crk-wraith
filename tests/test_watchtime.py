"""crk-wraith 1.70.0: watch time card under the personal bests strip."""

from __future__ import annotations

from pathlib import Path

from crkwraith.changelog import BUNDLED

ROOT = Path(__file__).resolve().parent.parent


def _js():
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html():
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css():
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def test_watch_helpers_exist_and_are_local_only():
    js = _js()
    for hook in ("function watchFmt(seconds)", "function dayKeyOf(epochSec)",
                 "function watchTime(runs, nowMs)", "function watchTimeLine(runs, nowMs)",
                 "function paintWatch(history)", "paintWatch(history);",
                 "const box = $('#historyWatch');"):
        assert hook in js, hook
    start = js.index("function watchFmt(seconds)")
    end = js.index("function renderRoutine(eng, dev)")
    body = js[start:end]
    assert "fetch(" not in body and "/api/" not in body, "the watch card is local only"


def test_watch_time_counts_clean_runs_in_the_last_seven_days():
    js = _js()
    for hook in ("if (String(run.stop_reason || '').trim()) continue;",
                 "const sec = Number(run.duration_s) || 0;",
                 "const at = Number(run.ended_at) || 0;",
                 "if (sec <= 0 || at <= 0) continue;",
                 "if (at * 1000 < weekStart) continue;",
                 "const weekStart = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 6).getTime();",
                 "if (dayKeyOf(at) === todayKey) { today += sec; todayRuns += 1; }",
                 "return { today, week, todayRuns, weekRuns };"):
        assert hook in js, hook


def test_watch_line_formats_hours_minutes_and_empty_state():
    js = _js()
    for hook in ("return h > 0 ? `${h}h ${String(m).padStart(2, '0')}m` : `${totalMin}m`;",
                 "const t = w.today > 0 ? watchFmt(w.today) : '\\u2014';",
                 "const wk = w.week > 0 ? watchFmt(w.week) : '\\u2014';",
                 "return `watch time today ${t} \\u00b7 week ${wk}`;",
                 "if (!w.weekRuns) {", "box.hidden = true;", "box.innerHTML = '';",
                 "<div class=\"watch-head\"><span>${esc(watchTimeLine(history, Date.now()))}</span>",
                 "box.dataset.today = String(Math.round(w.today));",
                 "box.dataset.week = String(Math.round(w.week));"):
        assert hook in js, hook


def test_watch_element_sits_under_the_bests_strip():
    html = _html()
    assert 'id="historyWatch" hidden' in html
    assert html.index('id="historyBests"') < html.index('id="historyWatch"')
    assert html.index('id="historyWatch"') < html.index('id="historyBreakdown"')


def test_watch_css_animates_180ms_and_honours_reduced_motion():
    css = _css()
    assert ".history-watch[hidden] { display: none; }" in css
    assert ".history-watch:not([hidden]) { animation: step-in 180ms ease-out; }" in css
    assert ".watch-bar i { display: block; height: 100%;" in css
    assert "transition: width 180ms ease;" in css
    reduced = [line for line in css.splitlines()
               if line.startswith("@media (prefers-reduced-motion: reduce)") and ".history-watch" in line]
    assert reduced and ".history-watch:not([hidden]) { animation: none; }" in reduced[0]
    assert ".watch-bar i { transition: none; }" in reduced[0]


def test_bundled_changelog_starts_with_1_70_0():
    assert len(next(e for e in BUNDLED if e["version"] == "1.72.0")["bullets"]) == 1
    assert any(e["version"] == "1.72.0" for e in BUNDLED)
