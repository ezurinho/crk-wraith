"""crk-wraith 1.71.0: current event card and last run against the average."""
from __future__ import annotations

import datetime
from pathlib import Path

from crkwraith.changelog import BUNDLED
from crkwraith.config import Config
from crkwraith.state import AppState

ROOT = Path(__file__).resolve().parent.parent


def _js():
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html():
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css():
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def test_event_config_round_trips_through_json():
    cfg = Config()
    cfg.event_name = "Winter Fest"
    cfg.event_from = "2026-12-18 00:00"
    cfg.event_to = "2026-12-20 00:00"
    raw = cfg.to_json()
    assert raw["event_name"] == "Winter Fest" and raw["event_to"] == "2026-12-20 00:00"
    again = Config.from_json(raw)
    assert again.event_name == "Winter Fest"
    assert again.event_from == "2026-12-18 00:00"
    assert again.event_to == "2026-12-20 00:00"
    assert Config().event_name == ""


def test_event_summary_covers_none_active_upcoming_and_ended(tmp_path):
    st = AppState(tmp_path, demo=True)
    assert st._event_summary()["state"] == "none"
    assert st._event_summary()["active"] is False
    now = datetime.datetime(2026, 12, 18, 12, 0)
    st.config.event_name = "Winter Fest"
    st.config.event_from = "2026-12-18 00:00"
    st.config.event_to = "2026-12-20 00:00"
    active = st._event_summary(now)
    assert active["active"] is True and active["state"] == "active"
    assert 0.2 < active["progress"] < 0.3
    assert active["remaining_s"] == 36 * 3600
    future = st._event_summary(datetime.datetime(2026, 12, 17, 12, 0))
    assert future["active"] is False and future["state"] == "upcoming" and future["remaining_s"] == 12 * 3600
    ended = st._event_summary(datetime.datetime(2026, 12, 21, 0, 0))
    assert ended["active"] is False and ended["state"] == "ended" and ended["progress"] == 1.0


def test_snapshot_carries_the_event_block(tmp_path):
    st = AppState(tmp_path, demo=True)
    st.config.event_name = "Winter Fest"
    st.config.event_to = (datetime.datetime.now() + datetime.timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
    snap = st.snapshot()
    assert snap["event"]["name"] == "Winter Fest"
    assert snap["event"]["active"] is True


def test_event_card_and_vs_average_helpers_are_local_only():
    js = _js()
    for hook in ("function eventCard(ev)", "function paintEvent(ev)", "paintEvent(snap.event);",
                 "function runVsAverage(runs)", "function paintVsAvg(history)", "paintVsAvg(history);",
                 "const box = $('#historyEvent');", "const box = $('#historyVsAvg');"):
        assert hook in js, hook
    start = js.index("function eventLeft(seconds)")
    end = js.index("function renderRoutine(eng, dev)")
    body = js[start:end]
    assert "fetch(" not in body and "/api/" not in body
    assert "no active event" in body
    assert "faster than your average" in body and "slower than your average" in body
    assert "same pace as your average" in body


def test_event_and_vs_average_elements_sit_in_the_history_card():
    html = _html()
    assert 'id="historyEvent" hidden' in html and 'id="historyVsAvg" hidden' in html
    assert html.index('id="historyCompare"') < html.index('id="historyEvent"') < html.index('id="historyStreak"')
    assert html.index('id="historyWatch"') < html.index('id="historyVsAvg"') < html.index('id="historyBreakdown"')


def test_css_animates_180ms_and_honours_reduced_motion():
    css = _css()
    assert ".history-event:not([hidden]) { animation: step-in 180ms ease-out; }" in css
    assert ".history-vsavg:not([hidden]) { animation: step-in 180ms ease-out; }" in css
    assert ".event-bar i { display: block; height: 100%; border-radius: 3px; background: var(--amber); transition: width 180ms ease; }" in css
    reduced = [line for line in css.splitlines() if line.startswith("@media (prefers-reduced-motion: reduce)") and ".history-event" in line]
    assert reduced and ".history-event:not([hidden]), .history-event.active .event-dot, .history-vsavg:not([hidden]) { animation: none; }" in reduced[0]


def test_update_panel_links_the_asset_and_checksum():
    js = _js()
    assert "const zipUrl = (fresh && (info.installer_url || info.download_url))" in js
    assert "info.checksum_url" in js and "info.installer_checksum_url" in js and "SHA256SUMS" in js
    assert "check the SHA-256" in js


def test_bundled_changelog_starts_with_1_71_0():
    assert len(next(e for e in BUNDLED if e["version"] == "1.74.0")["bullets"]) == 3
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
