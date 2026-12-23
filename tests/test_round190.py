"""crk-wraith 1.90.0: dashboard polish (type, surfaces, states, small screens).

- The 1.90.0 CSS layer at the end of `web/style.css` sets the type scale,
  calmer surfaces, flat routine sections and the state colours.
- Old variable names (`--accent`, `--border`, `--surface-2`, `--fg`,
  `--danger`) resolve to the theme tokens, and every `var()` has a definition.
- Laptop and phone rules keep numbers readable and the top bar on screen.
- `tools/render_dashboard.py` restores the top bar before the Control shot
  and hides it for the Auto card shot.
"""

from __future__ import annotations

import re
from pathlib import Path

from crkwraith import __version__
from crkwraith.changelog import BUNDLED

ROOT = Path(__file__).resolve().parent.parent


def _css() -> str:
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def _layer() -> str:
    css = _css()
    start = css.index("1.90.0: cockpit polish")
    return css[start:]


def test_polish_layer_hooks():
    layer = _layer()
    for hook in (
        ".topbar h1 { font-size: 26px;",
        ".card-title { font-size: 15px;",
        ".settings-section-title::before {",
        ".transport[data-state=\"offline\"] {",
        ".btn[data-busy=\"1\"] {",
        "@keyframes busy-pulse {",
        ".auto-card:has(#fullAuto:checked) {",
        ".day-chip.on { border-color: var(--amber);",
        "select.input {",
        "background-image: url(\"data:image/svg+xml,",
        ".history-compare, .history-event, .history-streak, .history-bests, .history-watch,",
        ".run-row:hover, .run-row:focus-visible { opacity: 1; background: var(--panel-2); transform: translateX(2px); }",
    ):
        assert hook in layer, hook


def test_no_banned_effects_in_polish_layer():
    layer = _layer().lower()
    for bad in ("gradient(", "box-shadow", "text-shadow"):
        assert bad not in layer, bad


def test_every_css_variable_is_defined():
    css = _css()
    used = set(re.findall(r"var\((--[a-zA-Z0-9-]+)", css))
    defined = set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", css))
    assert used - defined == set()


def test_old_variable_aliases_point_at_theme_tokens():
    layer = _layer()
    for alias in (
        "--accent: var(--amber);",
        "--border: var(--line);",
        "--surface-2: var(--panel-2);",
        "--fg: var(--text);",
        "--danger: var(--red);",
    ):
        assert alias in layer, alias


def test_responsive_rules_keep_laptops_and_phones_readable():
    layer = _layer()
    laptop = layer[layer.index("@media (max-width: 1500px)"):layer.index("@media (max-width: 1320px)")]
    assert ".history-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); }" in laptop
    assert ".compare-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }" in laptop
    assert ".auto-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }" in laptop
    assert ".compare-cell b { white-space: normal; overflow-wrap: anywhere; }" in laptop
    tablet = layer[layer.index("@media (max-width: 860px)"):layer.index("@media (max-width: 640px)")]
    assert ".shell { grid-template-columns: 1fr; }" in tablet
    assert ".side-foot { padding: 0; border-radius: 0; }" in tablet
    phone = layer[layer.index("@media (max-width: 560px)"):]
    assert ".side-foot { display: none; }" in phone
    assert ".today-strip { width: 100%; }" in phone
    assert ".transport-actions { width: 100%; margin-left: 0; }" in phone
    assert ".transport-actions .btn { flex: 1 1 auto; }" in phone


def test_states_and_motion_stay_flat_and_short():
    layer = _layer()
    assert ".btn.primary:hover { opacity: 0.94; transform: translateY(-1px); }" in layer
    assert ".btn.primary:active { transform: translateY(0) scale(0.99); }" in layer
    assert ".btn[data-busy=\"1\"] { opacity: 0.7; cursor: progress; animation: busy-pulse 900ms ease-in-out infinite; }" in layer
    assert ".transport[data-state=\"running\"] { border-color: var(--accent-line); background: color-mix(in srgb, var(--amber) 5%, var(--panel)); }" in layer
    assert ".dirty .savebar { border-color: var(--amber); background: color-mix(in srgb, var(--amber) 4%, var(--panel)); }" in layer
    assert "transition: opacity 160ms ease, transform 160ms ease;" in layer


def test_render_script_shows_the_topbar_in_control_and_auto_shots():
    script = (ROOT / "tools" / "render_dashboard.py").read_text(encoding="utf-8")
    assert script.count('page.screenshot(path=str(OUT / f"control-{tag}.png"))') == 1
    assert "def _hide_chrome(page, hidden: bool) -> None:" in script
    assert "['.topbar', '.skip-link', '.toasts']" in script
    assert script.index("routine-{tag}.png") < script.index("control-{tag}.png")
    control_block = script[script.index("routine-{tag}.png"):script.index("control-{tag}.png")]
    assert "_hide_chrome(page, False)" in control_block and "window.scrollTo(0, 0)" in control_block
    auto_block = script[script.index("auto_card.scroll_into_view_if_needed()"):script.index("auto-{tag}.png")]
    assert "_hide_chrome(page, True)" in auto_block


def test_simple_mode_keeps_the_basics_and_advanced_shows_all():
    layer = _layer()
    assert ".btn.mode-btn::before {" in layer
    assert '.btn.mode-btn[aria-pressed="true"]::before { background: var(--amber); }' in layer
    simple = layer[layer.index(':root[data-mode="simple"] .history-compare'):]
    for sel in (
        ':root[data-mode="simple"] .history-compare',
        ':root[data-mode="simple"] .history-vsavg',
        ':root[data-mode="simple"] .history-event',
        ':root[data-mode="simple"] .history-streak',
        ':root[data-mode="simple"] .history-bests',
        ':root[data-mode="simple"] .history-watch',
        ':root[data-mode="simple"] .history-hours',
        ':root[data-mode="simple"] .history-breakdown',
        ':root[data-mode="simple"] .history-tools',
        ':root[data-mode="simple"] .routine-history-tools',
        ':root[data-mode="simple"] .run-journal',
        ':root[data-mode="simple"] .auto-settings',
        ':root[data-mode="simple"] .auto-history',
        ':root[data-mode="simple"] #autoExportDay',
        ':root[data-mode="simple"] #autoCopyDay',
        ':root[data-mode="simple"] #autoCopySettings',
        ':root[data-mode="simple"] #btnResetStats',
        ':root[data-mode="simple"] .hotkey-hint',
    ):
        assert sel in simple, sel
    assert "display: none !important;" in simple
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "const MODE_KEY = 'crk-mode';" in js
    assert "localStorage.setItem(MODE_KEY, next);" in js
    assert "localStorage.getItem(MODE_KEY) || 'simple';" in js
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'id="btnMode"' in html and 'aria-pressed="false"' in html


def test_ui_check_covers_the_polish():
    ui = (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")
    for hook in (
        "page title is the biggest type on the page",
        "card titles sit below the page title",
        "section titles carry an accent marker",
        "old css variable names resolve to theme tokens",
        "active day chips use the accent colour",
        "select inputs draw a chevron",
        "mode toggle shows an accent dot in advanced",
        "transport bar shows an offline border",
        "busy buttons pulse while a request runs",
        "simple mode hides the deep history sections",
        "simple mode hides the auto fine settings",
        "simple mode hides the reset counters button",
        "advanced mode shows the auto fine settings",
        "advanced mode shows the reset counters button",
    ):
        assert hook in ui, hook


def test_research_note_exists():
    note = ROOT / "docs" / "research" / "round-1.90.0.md"
    assert note.is_file()
    text = note.read_text(encoding="utf-8")
    assert "adminlte.io" in text and "vercel.com/geist/colors" in text and "m2.material.io" in text


def test_version_and_docs_for_1_90_0():
    assert __version__ == "1.105.0"
    assert 'version = "1.105.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.90.0" in changelog and "Dashboard polish" in changelog
    assert BUNDLED[0]["version"] == "1.105.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.105.0", "1.104.0", "1.103.0", "1.102.0"]
    assert len(BUNDLED) == 12
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.105.0.exe" in readme
    assert "What 1.90.0 changes" in readme
    assert "docs/research/round-1.90.0.md" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "1.90.0" in agents
