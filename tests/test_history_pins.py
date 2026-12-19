"""crk-wraith 1.65.0: pin runs in the journal, pinned-first sort and copy the shown runs."""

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


def test_pin_store_helpers_exist_and_are_local_only():
    js = _js()
    for hook in ("const PIN_KEY = 'crk-history-pins';", "function loadPins()", "function isPinned(run)",
                 "function setPinned(key, on)", "function togglePin(key)", "localStorage.setItem(PIN_KEY",
                 "localStorage.removeItem(PIN_KEY)", "slice(0, 200)"):
        assert hook in js, hook
    start = js.index("const PIN_KEY")
    end = js.index("function historyTags(history)")
    body = js[start:end]
    assert "fetch(" not in body and "/api/" not in body, "pins are local only"


def test_pin_button_is_rendered_with_pressed_state():
    js = _js()
    assert 'class="run-row${selected ? \' selected\' : \'\'}${pinned ? \' pinned\' : \'\'}"' in js
    assert 'class="run-pin${pinned ? \' on\' : \'\'}"' in js
    assert 'data-pin="${esc(runKey(run))}"' in js
    assert "aria-pressed=\"${pinned}\"" in js
    assert ">${pinned ? 'unpin' : 'pin'}</button>" in js
    assert "const pin = ev.target.closest('.run-pin');" in js
    assert "togglePin(pin.dataset.pin);" in js


def test_pinned_first_sort_and_key_include_the_pins():
    js = _js()
    assert "else if (ctrl.sort === 'pinned') {" in js
    assert "Number(isPinned(b)) - Number(isPinned(a))" in js
    assert "ctrl, pinnedRuns]);" in js
    assert "pinnedCount ? ` · ${pinnedCount} pinned` : ''" in js
    html = _html()
    assert '<option value="pinned">pinned first</option>' in html
    assert html.index('value="newest"') < html.index('value="pinned"')
    assert html.index('value="pinned"') < html.index('id="btnHistoryCopyMd"')


def test_clear_history_also_clears_the_pins():
    js = _js()
    idx = js.index("$('#btnClearHistory')")
    block = js[idx:idx + 600]
    assert "pinnedRuns = [];" in block and "localStorage.removeItem(PIN_KEY)" in block


def test_history_copy_menu_is_wired_in_the_dashboard():
    html = _html()
    assert 'id="btnHistoryTools"' in html and 'aria-controls="historyToolsMenu"' in html
    assert 'id="historyToolsMenu" hidden' in html
    assert 'id="btnHistoryCopyMd"' in html and 'id="btnHistoryCopyPlain"' in html
    js = _js()
    for hook in ("function historyCopyText(shown, format)", "async function copyHistory(format)",
                 "function setToolsMenu(open)", "copyHistory('md')", "copyHistory('plain')",
                 "copyText(text)", "no runs match this filter"):
        assert hook in js, hook
    css = _css()
    assert ".history-tools-menu:not([hidden]) { animation: step-in 160ms ease-out; }" in css
    assert "prefers-reduced-motion: reduce" in css and "history-tools-menu:not([hidden]) { animation: none; }" in css
    assert ".run-pin { " in css and "transition: transform 160ms ease-out" in css
    pin_on = css.split(".run-pin.on {")[1][:80]
    assert "var(--amber)" in pin_on, pin_on
    assert "var(--amber)" in css.split(".run-row.pinned {")[1][:80]


def test_bundled_changelog_names_1_65_0_with_two_short_bullets():
    # The bundled list keeps the four newest releases (1.70.0 down to 1.67.0);
    # the 1.65.0 pin entry stays in CHANGELOG.md.
    assert len(next(e for e in BUNDLED if e["version"] == "1.71.0")["bullets"]) == 2
    assert len(BUNDLED) == 4 and len(BUNDLED[-1]["bullets"]) >= 1
    text = (Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.65.0" in text and "Pin finished runs" in text
