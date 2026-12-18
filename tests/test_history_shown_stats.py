"""crk-wraith 1.66.0: shown stats strip under the history tools row."""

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


def test_shown_stats_helpers_exist_and_are_local_only():
    js = _js()
    for hook in ("function shownStats(runs)", "function paintShownStats(runs, historyLength)",
                 "paintShownStats(shown, history.length);", "const box = $('#historyShownStats');"):
        assert hook in js, hook
    start = js.index("function shownStats(runs)")
    end = js.index("function renderRoutine(eng, dev)")
    body = js[start:end]
    assert "fetch(" not in body and "/api/" not in body, "shown stats are local only"


def test_shown_stats_read_the_visible_runs():
    js = _js()
    for hook in ("const clean = list.filter((run) => !String(run.stop_reason || '').trim()).length;",
                 "const totalDur = list.reduce((sum, run) => sum + (Number(run.duration_s) || 0), 0);",
                 "const totalTaps = list.reduce((sum, run) => sum + (Number(run.taps) || 0), 0);",
                 "success: Math.round((clean / list.length) * 100),",
                 "avgTime: (totalDur / list.length).toFixed(1),",
                 "avgTaps: (totalTaps / list.length).toFixed(1),",
                 "topTag: top ? top[0] : '',",
                 "pinned: list.filter(isPinned).length,",
                 "if (!list.length) return null;",
                 "if (!stats || !historyLength) {"):
        assert hook in js, hook


def test_shown_stats_chips_render_with_empty_state():
    js = _js()
    for hook in ("['shown', String(stats.shown), false],",
                 "['success', `${stats.success}%`, true],",
                 "['avg time', `${stats.avgTime}s`, false],",
                 "['avg taps', stats.avgTaps, false],",
                 "['top tag', stats.topTag ? `#${stats.topTag} x${stats.topTagCount}` : 'none', false],",
                 "['pinned', String(stats.pinned), false],",
                 "box.hidden = true;", "box.hidden = false;",
                 "class=\"shown-chip${ok && stats.success === 100 ? ' ok' : ''}\""):
        assert hook in js, hook


def test_shown_stats_element_sits_in_the_history_tools_row():
    html = _html()
    assert 'id="historyShownStats" hidden' in html
    assert html.index('id="historyCount"') < html.index('id="historyShownStats"')
    assert html.index('id="historyShownStats"') < html.index('id="btnHistoryCopyMd"')


def test_shown_stats_css_animates_in_160ms_and_honours_reduced_motion():
    css = _css()
    assert ".history-shown:not([hidden]) { animation: step-in 160ms ease-out; }" in css
    assert ".history-shown[hidden] { display: none; }" in css
    reduced = [line for line in css.splitlines() if line.startswith("@media (prefers-reduced-motion: reduce)") and ".history-breakdown" in line]
    assert reduced and ".history-shown:not([hidden]) { animation: none; }" in reduced[0]
    assert ".history-shown .shown-chip.ok { color: var(--amber); border-color: var(--amber); }" in css


def test_bundled_changelog_names_1_66_0_with_two_short_bullets():
    # The bundled list keeps the four newest releases (1.70.0 down to 1.67.0);
    # the 1.66.0 shown-stats entry stays in CHANGELOG.md.
    assert BUNDLED[0]["version"] == "1.71.0" and BUNDLED[-1]["version"] == "1.68.0"
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## 1.66.0", 1)[1].split("\n## ", 1)[0].split("### Tests", 1)[0]
    bullets = [line for line in section.splitlines() if line.startswith("- ")]
    assert len(bullets) == 2
    assert "shown" in bullets[0]
