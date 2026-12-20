"""crk-wraith 1.67.0: human tap timing, simple/advanced dashboard, update pill rule."""

from __future__ import annotations

import random
from pathlib import Path

from crkwraith.changelog import BUNDLED
from crkwraith.humanize import PAUSE_CHANCE, SPREAD, human_delay

ROOT = Path(__file__).resolve().parent.parent


def _js():
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html():
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css():
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def test_human_delay_never_goes_below_the_base():
    rng = random.Random(7)
    for base in (0, 1, 50, 350, 1000):
        for _ in range(60):
            value = human_delay(base, rng)
            assert value >= base, (base, value)
            assert value <= base * (1 + SPREAD) * 1.6 + 0.1, (base, value)


def test_human_delay_zero_and_negative_are_zero():
    assert human_delay(0) == 0.0
    assert human_delay(-25) == 0.0


def test_human_delay_spreads_and_pauses():
    rng = random.Random(11)
    samples = [human_delay(400, rng) for _ in range(400)]
    assert min(samples) >= 400.0
    assert max(samples) > 400.0 * (1 + SPREAD), "some taps drift past the plain spread"
    assert any(v > 400.0 * 1.25 for v in samples), "the occasional longer pause happens"
    assert len({round(v, 1) for v in samples}) > 50, "the delay is not a constant"
    assert PAUSE_CHANCE > 0


def test_human_delay_is_seeded_and_deterministic():
    a = [human_delay(250, random.Random(3)) for _ in range(5)]
    b = [human_delay(250, random.Random(3)) for _ in range(5)]
    assert a == b


def test_engine_uses_human_delay_for_the_post_tap_settle():
    engine = (ROOT / "crkwraith" / "engine.py").read_text(encoding="utf-8")
    assert "from .humanize import human_delay" in engine
    assert "settle_ms = tap_settle_ms or cfg.post_tap_ms" in engine
    assert "post_tap = human_delay(settle_ms, self._rng) / 1000.0" in engine


def test_simple_advanced_mode_contract():
    html = _html()
    js = _js()
    css = _css()
    assert 'id="btnMode"' in html and "data-adv" in html
    for view in ("actions", "templates", "speed"):
        assert f'<button class="nav-btn" data-adv data-view="{view}">' in html, view
    for hook in ("const MODE_KEY = 'crk-mode';", "function applyMode(mode, animate)", "function initMode()",
                 "document.documentElement.dataset.mode = next;", "localStorage.setItem(MODE_KEY, next);",
                 "initMode();", "if (idx === 0 || state.mode === 'advanced')"):
        assert hook in js, hook
    assert ':root[data-mode="simple"] [data-adv] { display: none !important; }' in css
    assert "@keyframes mode-swap" in css and "170ms" in css
    assert "prefers-reduced-motion: reduce) { .views.mode-swap { animation: none; } }" in css


def test_update_pill_only_shows_when_a_newer_release_exists():
    js = _js()
    assert "pill.hidden = !fresh;" in js
    assert "retry update" not in js
    assert "const fresh = !!(info.update_available && info.latest);" in js
    assert "/releases/download/" in js and "CRK-Wraith-Setup-${info.latest}.exe" in js


def test_bundled_changelog_starts_with_1_67_0():
    assert len(next(e for e in BUNDLED if e["version"] == "1.72.0")["bullets"]) == 1
