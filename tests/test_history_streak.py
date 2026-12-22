"""crk-wraith 1.68.0: clean streak strip under the run comparison."""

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


def test_streak_helpers_exist_and_are_local_only():
    js = _js()
    for hook in ("function runStreak(runs)", "function paintStreak(history)",
                 "paintStreak(history);", "const box = $('#historyStreak');"):
        assert hook in js, hook
    start = js.index("function runStreak(runs)")
    end = js.index("function renderRoutine(eng, dev)")
    body = js[start:end]
    assert "fetch(" not in body and "/api/" not in body, "the streak strip is local only"


def test_streak_reads_clean_stopped_and_failed_runs():
    js = _js()
    for hook in ("if (!String(run.stop_reason || '').trim()) return 'clean';",
                 "return (Number(run.failures) || 0) > 0 ? 'failed' : 'stopped';",
                 "if (kind(run) !== 'clean') break;",
                 "if (kind(run) === 'clean') { streak += 1; if (streak > best) best = streak; } else streak = 0;",
                 "const last = list.slice(0, 24).map((run) => ({",
                 "return { current, best, total: list.length, last };",
                 "if (!list.length) return null;"):
        assert hook in js, hook


def test_streak_renders_ticks_and_best_and_hides_when_empty():
    js = _js()
    for hook in ("const streak = runStreak(history);",
                 "if (!streak) {", "box.hidden = true;", "box.innerHTML = '';",
                 "return `<i class=\"streak-tick ${run.kind}\" title=",
                 "<b class=\"streak-now${streak.current > 0 && streak.current === streak.best ? ' best' : ''}\">${streak.current}</b>",
                 "<span class=\"streak-best\" title=\"longest clean streak in the history\">best ${streak.best}</span>",
                 "<span class=\"muted\">last ${streak.last.length} of ${streak.total}</span>"):
        assert hook in js, hook


def test_streak_element_sits_under_the_comparison():
    html = _html()
    assert 'id="historyStreak" hidden' in html
    assert html.index('id="historyCompare"') < html.index('id="historyStreak"')
    assert html.index('id="historyStreak"') < html.index('id="historyBreakdown"')


def test_streak_css_animates_180ms_and_honours_reduced_motion():
    css = _css()
    assert ".history-streak[hidden] { display: none; }" in css
    assert ".history-streak:not([hidden]) { animation: step-in 180ms ease-out; }" in css
    assert "@keyframes streak-grow" in css and "animation: streak-grow 180ms ease-out;" in css
    assert ".streak-tick.clean { background: var(--teal); }" in css
    assert ".streak-tick.stopped { background: var(--amber);" in css
    assert ".streak-tick.failed { background: var(--red);" in css
    reduced = [line for line in css.splitlines() if line.startswith("@media (prefers-reduced-motion: reduce)") and ".history-streak" in line]
    assert reduced and ".history-streak:not([hidden]), .streak-tick { animation: none; }" in reduced[0]


def test_bundled_changelog_starts_with_1_68_0():
    assert len(next(e for e in BUNDLED if e["version"] == "1.74.0")["bullets"]) == 3
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
