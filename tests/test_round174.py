"""crk-wraith 1.74.0: automatic update check and the daily checklist card."""

from __future__ import annotations

from pathlib import Path

from crkwraith import changelog
from crkwraith.changelog import BUNDLED

ROOT = Path(__file__).resolve().parent.parent


def _js():
    return (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _html():
    return (ROOT / "web" / "index.html").read_text(encoding="utf-8")


def _css():
    return (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def test_auto_update_check_runs_on_open_interval_and_focus():
    js = _js()
    for hook in (
        "const UPDATE_EVERY_MS = 10 * 60 * 1000;",
        "const UPDATE_FOCUS_GAP_MS = 60 * 1000;",
        "async function autoCheckUpdate(force = false)",
        "const info = await api('/api/update?check=1');",
        "if (!force && now - updateAutoAt < UPDATE_FOCUS_GAP_MS) return null;",
        "toast(`update v${info.latest} is out · open update`, 'ok');",
        "autoCheckUpdate(true);",
        "setInterval(() => { if (!document.hidden) autoCheckUpdate(false); }, UPDATE_EVERY_MS);",
        "window.addEventListener('focus', () => autoCheckUpdate(false));",
        "document.addEventListener('visibilitychange', () => {",
        "if (document.hidden) {",
        "sleepPreview();",
        "wakePreview();",
        "autoCheckUpdate(false);",
        "if (info && info.update_available && info.latest && info.latest !== updateAnnounced) {",
        "document.title = fresh ? `update v${info.latest} · CRK Wraith` : 'CRK Wraith';",
    ):
        assert hook in js, hook
    boot = js[js.index("/* ── boot ──"):]
    assert boot.index("autoCheckUpdate(true);") < boot.index(
        "setInterval(() => { if (!document.hidden) autoCheckUpdate(false); }, UPDATE_EVERY_MS);")
    assert "if (state.updateBusy) return null;" in js


def test_update_cache_serves_a_recent_answer_without_calling_github_again(monkeypatch):
    changelog.clear_update_cache()
    calls = {"n": 0}

    def fake_check_latest():
        calls["n"] += 1
        return {"ok": True, "latest": "9.9.9", "url": "https://example.test/v9.9.9", "via": "api",
                "download_url": "https://example.test/crk-wraith-9.9.9.zip", "checksum_url": "",
                "asset": "crk-wraith-9.9.9.zip"}

    monkeypatch.setattr(changelog, "check_latest", fake_check_latest)
    first = changelog.update_info(check=True, use_cache=True)
    second = changelog.update_info(check=True, use_cache=True)
    assert calls["n"] == 1, "the second automatic check within the TTL uses the cache"
    assert first["update_available"] is True and first["latest"] == "9.9.9"
    assert second["update_available"] is True and second.get("cached") is True
    assert second["asset"] == "crk-wraith-9.9.9.zip"
    # without the cache flag every call asks github again (manual "check github")
    third = changelog.update_info(check=True)
    assert calls["n"] == 2 and not third.get("cached")
    changelog.clear_update_cache()


def test_update_cache_never_stores_a_failed_check(monkeypatch):
    changelog.clear_update_cache()
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            return {"ok": False, "error": "could not reach github: offline"}
        return {"ok": True, "latest": "9.9.9", "url": "https://example.test/v9.9.9"}

    monkeypatch.setattr(changelog, "check_latest", flaky)
    first = changelog.update_info(check=True, use_cache=True)
    assert first["error"] == "could not reach github: offline"
    second = changelog.update_info(check=True, use_cache=True)
    assert second["update_available"] is True and calls["n"] == 2
    changelog.clear_update_cache()


def test_update_cache_expires_after_the_ttl(monkeypatch):
    changelog.clear_update_cache()
    calls = {"n": 0}

    def fake():
        calls["n"] += 1
        return {"ok": True, "latest": "9.9.9", "url": "https://example.test/v9.9.9"}

    monkeypatch.setattr(changelog, "check_latest", fake)
    changelog.update_info(check=True, use_cache=True)
    monkeypatch.setattr(changelog, "CACHE_TTL_S", 0.0)
    changelog.update_info(check=True, use_cache=True)
    assert calls["n"] == 2
    changelog.clear_update_cache()


def test_update_info_without_the_cache_flag_keeps_the_old_behaviour(monkeypatch):
    changelog.clear_update_cache()
    calls = {"n": 0}

    def fake():
        calls["n"] += 1
        return {"ok": True, "latest": "9.9.9", "url": "https://example.test/v9.9.9"}

    monkeypatch.setattr(changelog, "check_latest", fake)
    a = changelog.update_info(check=True)
    b = changelog.update_info(check=True)
    assert calls["n"] == 2 and "cached" not in a and "cached" not in b
    changelog.clear_update_cache()


def test_daily_checklist_card_is_in_the_dashboard():
    html = _html()
    for hook in ('id="dailyCard"', 'id="dailyPill"', 'id="btnDailyReset"', 'id="dailyList"', 'id="dailyLine"',
                 "Daily checklist", "resets every day, saved on this PC"):
        assert hook in html, hook
    # it sits between the Routine card and the advanced-only Probe card, so Simple mode shows it too
    assert html.index('id="dailyCard"') < html.index('<div class="card" data-adv>')
    lead = html[html.rindex("<div", 0, html.index('id="dailyCard"')):html.index('id="dailyCard"')]
    assert "data-adv" not in lead


def test_daily_checklist_helpers_are_local_only_and_reset_with_the_date():
    js = _js()
    for hook in (
        "const DAILY_KEY = 'crk-daily-v1';",
        "function dailyDay(nowMs)",
        "function dailyNormalize(raw, nowMs)",
        "function loadDaily(nowMs)",
        "function saveDaily(day)",
        "function dailyLine(done)",
        "function toggleDaily(id, nowMs)",
        "function paintDaily(nowMs)",
        "function refreshDaily()",
        "localStorage.getItem(DAILY_KEY)",
        "localStorage.setItem(DAILY_KEY, JSON.stringify(day))",
        "raw.date === today",
        "all done today · next reset at ${dailyResetText()}",
        "daily checklist complete",
        "daily checklist reset",
        "setInterval(refreshDaily, 60000);",
    ):
        assert hook in js, hook
    start = js.index("const DAILY_KEY")
    end = js.index("if ($('#dailyList'))")
    body = js[start:end]
    assert "fetch(" not in body and "/api/" not in body, "the checklist is local only"
    for item in ("login", "energy", "quests", "pass", "shop", "gifts", "wafflephone", "workshop", "guild", "arena",
                 "battle", "alliance", "event", "fountain", "balloon", "bounties", "super", "wishes"):
        assert f"['{item}'," in body, item
    assert 'id="dailyPill">0/18<' in _html()


def test_daily_checklist_has_accessible_buttons_and_motion_contract():
    js = _js()
    assert "aria-pressed=\"${on ? 'true' : 'false'}\"" in js
    assert "class=\"daily-item${on ? ' done' : ''}\"" in js
    css = _css()
    for hook in (".daily-item {", "transition: border-color 160ms ease", ".daily-item:hover",
                 ".daily-item.done .daily-box", ".daily-item:focus-visible",
                 "@media (prefers-reduced-motion: reduce)"):
        assert hook in css, hook
    block = css[css.index("/* 1.74.0: daily checklist card */"):]
    assert ".daily-item, .daily-box { transition: none; }" in block
    assert ".daily-item:hover { transform: none; }" in block


def test_bundled_changelog_includes_1_74_0():
    assert any(entry["version"] == "1.74.0" for entry in BUNDLED)
    assert len(BUNDLED) >= 4
    assert [e["version"] for e in BUNDLED][:4] == ["1.104.0", "1.103.0", "1.102.0", "1.101.0"]
    text = " ".join(next(e for e in BUNDLED if e["version"] == "1.74.0")["bullets"]).lower()
    assert "automatic update check" in text and "daily checklist" in text
    assert any(e["version"] == "1.74.0" for e in BUNDLED)
