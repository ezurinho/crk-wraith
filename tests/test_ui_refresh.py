"""UI refresh: transport bar, skip link, focus rings, usage badges, live counts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _html():
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _js():
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _css():
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def test_head_declares_dark_scheme_and_theme_colour():
    html = _html()
    assert '<meta name="color-scheme" content="dark">' in html
    assert '<meta name="theme-color" content="#080a0e">' in html
    assert 'class="skip-link" href="#main"' in html
    assert '<main class="main" id="main">' in html


def test_transport_bar_holds_state_and_controls():
    html = _html()
    assert 'id="transport"' in html
    assert html.count('id="enginePill"') == 1
    start = html.index('id="transport"')
    block = html[start:html.index("</header>", start)]
    for ident in ('id="enginePill"', 'id="transportNote"', 'id="dryToggle"', 'id="btnStop"',
                  'id="btnPause"', 'id="btnStart"', 'id="transportLast"', 'id="transportFps"'):
        assert ident in block, ident
    assert html.index('id="transport"') < html.index('id="view-control"')
    js = _js()
    for hook in ("function setTransport(eng, dev)", "setTransport(eng, dev);",
                 "bar.dataset.state = stateName;", "const note = $('#transportNote');",
                 "const now = $('#engineNow');"):
        assert hook in js, hook


def test_brand_mark_is_the_cookie_ghost():
    html = _html()
    start = html.index('class="brand-mark"')
    block = html[start:html.index("</div>", start)]
    assert "<svg" in block and "<path" in block and "<circle" in block
    assert "M11 31V17a9 9 0 0 1 18 0v14" in block


def test_nav_carries_live_badges_and_aria_current():
    html = _html()
    assert 'id="navEngineDot"' in html and 'id="navActionCount"' in html and 'id="navTplCount"' in html
    js = _js()
    assert "btn.setAttribute('aria-current', 'page');" in js
    assert "navActions.textContent = String(((snap.config || {}).actions || []).length);" in js
    assert "navTpls.textContent = String((snap.templates || []).length);" in js


def test_focus_rings_and_skip_link_styles():
    css = _css()
    assert ".skip-link {" in css and ".skip-link:focus { transform: translateY(0); }" in css
    assert ":where(a, button, input, select, textarea, [tabindex]):focus-visible {" in css
    assert "outline: 2px solid var(--amber);" in css
    assert "color-scheme: dark;" in css


def test_no_gradients_or_glows_in_the_refresh_layer():
    css = _css()
    for bad in ("gradient(", "box-shadow", "text-shadow"):
        assert bad not in css.lower(), bad


def test_settings_are_grouped_into_named_sections():
    html = _html()
    for title in ("timing", "matching and focus", "failures and recovery",
                  "auto restart", "schedule and daily goal", "stop frame and webhook"):
        assert f'<div class="settings-section-title">{title}</div>' in html, title
    assert html.count('class="settings-section"') == 6
    css = _css()
    assert ".settings-section-title {" in css
    assert ".table th { position: sticky; top: 0;" in css
    assert ".savebar { position: sticky; bottom: 12px;" in css


def test_templates_show_usage_badges_and_summary():
    html = _html()
    assert 'id="tplViewSummary"' in html
    js = _js()
    for hook in ("function templateUsage(name)", "const used = usage.get(tpl.name) || [];",
                 "const useText = used.length ? `used by ${used.join(', ')}` : 'unused';",
                 "summary.textContent = list.length", 'class="tpl-use${used.length ? \' on\' : \'\'}"'):
        assert hook in js, hook


def test_live_counts_for_log_filters_daily_bar_and_today_goal():
    html = _html()
    assert 'id="dailyBar"' in html and 'id="todayGoalBar"' in html
    js = _js()
    for hook in ("function updateLogCounts()", "badge.className = 'fc';",
                 "updateLogCounts();", "bar.style.width = `${Math.round((day.done.length / DAILY_ITEMS.length) * 100)}%`;",
                 "if (bar) bar.style.width = `${Math.max(0, Math.min(100, pct))}%`;",
                 "function setNum(sel, value)", "el.classList.add('bump');"):
        assert hook in js, hook


def test_aria_live_and_icon_labels():
    html = _html()
    assert 'id="toasts" role="status" aria-live="polite"' in html
    assert 'id="routineStop" role="status" aria-live="polite"' in html
    assert 'aria-label="keyboard shortcuts"' in html
    js = _js()
    assert 'aria-label="Rename ${esc(tpl.name)}"' in js
    assert 'aria-label="Delete ${esc(tpl.name)}"' in js


def test_ui_check_covers_the_refresh():
    ui = (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")
    for hook in ("skip link points at the main content",
                 "engine state pill lives in the sticky transport bar",
                 "transport bar starts idle and says what to do next",
                 "transport bar and engine card switch to running",
                 "transport bar shows the paused state and the resume hint",
                 "template cards name what uses each crop",
                 "log filter chips carry live counts",
                 "daily progress bar follows the ticked items"):
        assert hook in ui, hook
