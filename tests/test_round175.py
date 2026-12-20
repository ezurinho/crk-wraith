"""crk-wraith 1.75.0: run clock strip (finished runs by local hour of day)."""

from __future__ import annotations

from pathlib import Path

from crkwraith import __version__
from crkwraith.changelog import BUNDLED

ROOT = Path(__file__).resolve().parent.parent


def _js():
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html():
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css():
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _ui():
    return (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")


def test_run_clock_strip_is_mounted_under_the_watch_card():
    html = _html()
    assert 'id="historyHours"' in html
    assert html.index('id="historyWatch"') < html.index('id="historyHours"') < html.index('id="historyVsAvg"')


def test_run_clock_helpers_are_local_only_and_bounded():
    js = _js()
    for hook in (
        "function runHours(runs)",
        "const counts = new Array(24).fill(0);",
        "const hour = new Date(at * 1000).getHours();",
        "if (!total) return null;",
        "function hourLabel(h)",
        "function runHoursLine(runs)",
        "return `peak ${hourLabel(r.peak)} (${r.peakCount} ${r.peakCount === 1 ? 'run' : 'runs'})`;",
        "function paintHours(history)",
        "const box = $('#historyHours');",
        "paintWatch(history);\n    paintHours(history);\n    paintVsAvg(history);",
    ):
        assert hook in js, hook
    block = js[js.index("function runHours(runs)"):js.index("// 1.71.0: current in-game event card")]
    assert "fetch(" not in block and "api(" not in block, "run clock must not hit the network"


def test_run_clock_draws_one_bar_per_hour_and_marks_the_peak():
    js = _js()
    block = js[js.index("function paintHours(history)"):js.index("// 1.71.0: current in-game event card")]
    for hook in (
        "const nowHour = new Date().getHours();",
        "const top = Math.max(1, r.peakCount);",
        "h === r.peak ? ' peak' : ''",
        "h === nowHour ? ' now' : ''",
        "role=\"img\"",
        "box.dataset.peak = String(r.peak);",
        "box.dataset.total = String(r.total);",
    ):
        assert hook in block, hook


def test_run_clock_styles_and_motion_contract():
    css = _css()
    for hook in (
        "/* 1.75.0: run clock strip */",
        ".history-hours[hidden] { display: none; }",
        ".history-hours:not([hidden]) { animation: step-in 180ms ease-out; }",
        ".hours-bars { display: grid; grid-template-columns: repeat(24, minmax(0, 1fr));",
        ".hour-bar.peak {",
        ".hour-bar.now {",
    ):
        assert hook in css, hook
    reduce_block = css[css.index("@media (prefers-reduced-motion: reduce)"):]
    assert ".history-hours:not([hidden]), .hour-bar { animation: none; transition: none; }" in reduce_block


def test_ui_check_covers_the_run_clock_strip():
    ui = _ui()
    for hook in (
        'page.locator("#historyHours").count() == 1',
        '"run clock" in hours_text and "peak" in hours_text',
        'page.locator("#historyHours .hour-bar").count() == 24',
        'page.locator("#historyHours .hour-bar.peak").count() == 1',
    ):
        assert hook in ui, hook


def test_version_and_bundled_changelog_start_with_1_75_0():
    assert tuple(int(x) for x in __version__.split(".")) >= (1, 75, 0)
    entry = next(e for e in BUNDLED if e["version"] == "1.75.0")
    assert any("run clock" in b for b in entry["bullets"])
