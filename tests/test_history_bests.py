"""crk-wraith 1.69.0: personal bests strip under the clean streak strip."""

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


def test_bests_helpers_exist_and_are_local_only():
    js = _js()
    for hook in ("function personalBests(runs)", "function paintBests(history)",
                 "paintBests(history);", "const box = $('#historyBests');"):
        assert hook in js, hook
    start = js.index("function personalBests(runs)")
    end = js.index("function renderRoutine(eng, dev)")
    body = js[start:end]
    assert "fetch(" not in body and "/api/" not in body, "the bests strip is local only"


def test_bests_read_clean_runs_only_and_break_ties():
    js = _js()
    for hook in ("const clean = list.filter((run) => !String(run.stop_reason || '').trim());",
                 "if (!clean.length) return null;",
                 "if (!fast || dur < fast.duration || (dur === fast.duration && taps < fast.taps)) fast = { duration: dur, taps, at };",
                 "if (!lean || taps < lean.taps || (taps === lean.taps && dur < lean.duration)) lean = { taps, duration: dur, at };",
                 "return { count: clean.length, fast, lean, avg: total / clean.length };"):
        assert hook in js, hook


def test_bests_render_three_cells_and_hide_when_empty():
    js = _js()
    for hook in ("const best = personalBests(history);",
                 "if (!best) {", "box.hidden = true;", "box.innerHTML = '';",
                 "['fastest clean', `${best.fast.duration.toFixed(1)}s`, `${best.fast.taps} taps`, 'fast', clockText(best.fast.at)],",
                 "['fewest taps', `${best.lean.taps}`, `${best.lean.duration.toFixed(1)}s`, 'lean', clockText(best.lean.at)],",
                 "['avg clean', `${best.avg.toFixed(1)}s`, `${best.count} runs`, 'avg', ''],",
                 "<span>personal bests</span>"):
        assert hook in js, hook


def test_bests_element_sits_below_the_streak_strip():
    html = _html()
    assert 'id="historyBests" hidden' in html
    assert html.index('id="historyStreak"') < html.index('id="historyBests"')
    assert html.index('id="historyBests"') < html.index('id="historyBreakdown"')


def test_bests_css_animates_180ms_and_honours_reduced_motion():
    css = _css()
    assert ".history-bests[hidden] { display: none; }" in css
    assert ".history-bests:not([hidden]) { animation: step-in 180ms ease-out; }" in css
    assert ".bests-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }" in css
    assert ".best-cell.fast b { color: var(--teal); }" in css
    assert ".best-cell.lean b { color: var(--amber); }" in css
    reduced = [line for line in css.splitlines() if line.startswith("@media (prefers-reduced-motion: reduce)") and ".history-bests" in line]
    assert reduced and ".history-bests:not([hidden]), .best-cell { animation: none; transition: none; }" in reduced[0]


def test_bundled_changelog_starts_with_1_69_0():
    assert len(next(e for e in BUNDLED if e["version"] == "1.72.0")["bullets"]) == 1
    assert any(e["version"] == "1.71.0" for e in BUNDLED)
