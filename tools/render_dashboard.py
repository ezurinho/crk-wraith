#!/usr/bin/env python3
"""Render the dark CRK Wraith dashboard at 1920x1080, 1366x768 and 1280x800 with a live routine run.

Starts a throwaway --routine server in a temp home (the full farm routine: reward tiles,
battle, ready, claim, confirm, mail popup, unknown popup recovery, out-of-tickets stop),
drives headless Chromium (no visible window), lets one full pass finish so the Routine card
shows the step timeline, stop reason and run history, and writes PNGs under docs/renders/.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

from demo_server import demo_server  # noqa: E402
from crkwraith import __version__  # noqa: E402

OUT = ROOT / "docs" / "renders"
SIZES = ((1920, 1080, "1920x1080"), (1440, 900, "1440x900"), (1366, 768, "1366x768"), (1280, 800, "1280x800"), (390, 844, "390x844"))


def seed_runs(home: Path) -> None:
    """Seed clean runs earlier today and in the last week so the streak, bests and watch cards show."""
    import json
    import time

    reports = home / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    now = time.time()
    day = 86400
    rows = [
        {"started_at": now - 7 * day - 240, "ended_at": now - 7 * day, "duration_s": 240.0, "ticks": 40, "taps": 22,
         "failures": 0, "reconnects": 0, "recoveries": 0, "stop_reason": "", "action_counts": {"claim": 2}},
        {"started_at": now - 3 * day - 4200, "ended_at": now - 3 * day, "duration_s": 4200.0, "ticks": 600, "taps": 140,
         "failures": 0, "reconnects": 0, "recoveries": 0, "stop_reason": "", "action_counts": {"claim": 5}},
        {"started_at": now - 5400, "ended_at": now - 3600, "duration_s": 3600.0, "ticks": 520, "taps": 120,
         "failures": 0, "reconnects": 0, "recoveries": 0, "stop_reason": "", "action_counts": {"claim": 4}},
        {"started_at": now - 1800, "ended_at": now - 900, "duration_s": 900.0, "ticks": 130, "taps": 30,
         "failures": 0, "reconnects": 0, "recoveries": 0, "stop_reason": "", "action_counts": {"claim": 1}},
    ]
    (reports / "runs.jsonl").write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    (reports / "game_version.txt").write_text("7.11.0\n", encoding="utf-8")


def seed_event(base: str) -> None:
    """Set an active event window on the running demo server so the event card shows."""
    import datetime
    import json
    import urllib.request

    with urllib.request.urlopen(base + "/api/config", timeout=5) as res:
        cfg = json.loads(res.read().decode("utf-8"))
    now = datetime.datetime.now()
    cfg["event_name"] = "Winter Fest"
    cfg["event_from"] = (now - datetime.timedelta(hours=10)).strftime("%Y-%m-%d %H:%M")
    cfg["event_to"] = (now + datetime.timedelta(days=1, hours=6)).strftime("%Y-%m-%d %H:%M")
    req = urllib.request.Request(base + "/api/config", data=json.dumps(cfg).encode("utf-8"),
                                 method="PUT", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as res:
        res.read()


def _hide_chrome(page, hidden: bool) -> None:
    """Hide the sticky top bar, the skip link and toasts so element shots stay clean."""
    page.evaluate(
        "(hidden) => { for (const sel of ['.topbar', '.skip-link', '.toasts']) {"
        " const el = document.querySelector(sel); if (el) el.style.visibility = hidden ? 'hidden' : ''; } }",
        hidden,
    )


def main() -> int:
    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True, prefix="crk-render-") as tmp:
        seed_runs(Path(tmp))
        with demo_server(Path(tmp), routine=True) as base:
            seed_event(base)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                for width, height, tag in SIZES:
                    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
                    page = context.new_page()
                    page.goto(base + "/", wait_until="domcontentloaded")
                    page.wait_for_function(f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                    if tag in ("1920x1080", "390x844"):
                        # 1.95.0: what's new banner after an update (seen version differs from the running one)
                        page.evaluate("() => localStorage.setItem('crk-seen-version', '1.94.0')")
                        page.reload(wait_until="domcontentloaded")
                        page.wait_for_function(f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                        page.wait_for_function("() => !document.querySelector('#whatsNew').hidden")
                        page.wait_for_function("() => document.querySelector('#stream').naturalWidth > 0", timeout=15000)
                        page.wait_for_timeout(200)
                        page.screenshot(path=str(OUT / f"whatsnew-{tag}.png"))
                        page.click("#btnWhatsNew")
                        page.wait_for_function("() => document.querySelector('#whatsNew').hidden")
                    page.wait_for_function("() => document.querySelector('#stream').naturalWidth > 0", timeout=15000)
                    page.click("#btnMode")
                    page.wait_for_function("() => document.documentElement.dataset.mode === 'advanced'")
                    page.click("#btnProbe")
                    page.wait_for_function("() => document.querySelectorAll('#probeRows .probe-row').length >= 4", timeout=8000)
                    page.click("#btnRunRoutine")
                    page.wait_for_function("() => document.querySelector('#enginePill').textContent.trim() === 'running'")
                    page.wait_for_function(
                        "() => document.querySelector('#enginePill').textContent.trim() === 'idle'"
                        " && !document.querySelector('#stReason').hidden", timeout=30000)
                    page.wait_for_function("() => document.querySelectorAll('#runsBody .run-row').length >= 1", timeout=5000)
                    page.click("#btnRunAllRoutine")
                    page.wait_for_function(
                        "() => document.querySelector('#routineAll').textContent.includes('all instances: 2 of 2 done')",
                        timeout=8000)
                    page.wait_for_timeout(350)
                    if tag in ("1920x1080", "390x844"):
                        page.click("#btnMode")
                        page.wait_for_function("() => document.documentElement.dataset.mode === 'simple'")
                        page.wait_for_timeout(200)
                        page.evaluate("() => window.scrollTo(0, 0)")
                        page.wait_for_timeout(120)
                        if page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth"):
                            raise SystemExit(f"horizontal overflow on simple at {tag}")
                        page.screenshot(path=str(OUT / f"simple-{tag}.png"))
                        page.click("#btnMode")
                        page.wait_for_function("() => document.documentElement.dataset.mode === 'advanced'")
                        page.wait_for_timeout(200)
                    page.evaluate("() => window.scrollTo(0, 0)")
                    page.wait_for_timeout(120)
                    overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
                    if overflow:
                        raise SystemExit(f"horizontal overflow at {tag}")
                    routine_card = page.locator(".card", has=page.locator("#historyBreakdown"))
                    routine_card.scroll_into_view_if_needed()
                    page.wait_for_timeout(120)
                    _hide_chrome(page, True)
                    routine_card.screenshot(path=str(OUT / f"routine-{tag}.png"))
                    _hide_chrome(page, False)
                    page.evaluate("() => window.scrollTo(0, 0)")
                    page.wait_for_timeout(120)
                    page.screenshot(path=str(OUT / f"control-{tag}.png"))
                    if tag in ("1920x1080", "1440x900", "390x844"):
                        for item in ("login", "energy", "quests"):
                            page.click(f'#dailyList .daily-item[data-item="{item}"]')
                        for item in ("quests", "guild"):
                            page.click(f'#weeklyList .daily-item[data-item="{item}"]')
                        page.wait_for_timeout(150)
                        daily_card = page.locator("#dailyCard")
                        daily_card.scroll_into_view_if_needed()
                        page.wait_for_timeout(120)
                        _hide_chrome(page, True)
                        daily_card.screenshot(path=str(OUT / f"daily-{tag}.png"))
                        _hide_chrome(page, False)
                        page.evaluate("() => window.scrollTo(0, 0)")
                        page.wait_for_timeout(120)
                        page.click("#btnSaveBackup")
                        page.wait_for_function(
                            "() => document.querySelector('#appBackup').textContent.includes('last ')", timeout=8000)
                        app_card = page.locator("#appCard")
                        app_card.scroll_into_view_if_needed()
                        page.wait_for_timeout(120)
                        _hide_chrome(page, True)
                        app_card.screenshot(path=str(OUT / f"app-{tag}.png"))
                        _hide_chrome(page, False)
                        page.evaluate("() => window.scrollTo(0, 0)")
                        page.wait_for_timeout(120)
                    if tag in ("1920x1080", "390x844"):
                        page.click("#btnConnect")
                        page.wait_for_function("() => !document.querySelector('#devGameHint').hidden", timeout=8000)
                        page.click("#btnMumuInstances")
                        page.wait_for_function("() => document.querySelectorAll('#mumuList .mumu-pick').length === 3", timeout=8000)
                        page.click("#btnMumuCpu")
                        page.wait_for_function("() => document.querySelectorAll('#mumuCpu .mumu-cpu-row').length === 2", timeout=8000)
                        page.click("#btnMumuGame")
                        page.wait_for_function("() => document.querySelectorAll('#mumuList .mumu-game').length === 3", timeout=8000)
                        page.click("#mumuTips summary")
                        page.click('#mumuList .mumu-tools-toggle[data-index="0"]')
                        page.wait_for_function("() => document.querySelectorAll('#mumuList .mumu-tools .mumu-tool').length === 6", timeout=8000)
                        page.wait_for_timeout(150)
                        device_card = page.locator(".device-card")
                        device_card.scroll_into_view_if_needed()
                        page.wait_for_timeout(120)
                        _hide_chrome(page, True)
                        device_card.screenshot(path=str(OUT / f"mumu-{tag}.png"))
                        _hide_chrome(page, False)
                        page.evaluate("() => window.scrollTo(0, 0)")
                        page.wait_for_timeout(120)
                    page.click("#runsBody .run-row")
                    page.wait_for_function("() => !document.querySelector('#runDetail').hidden && !!document.querySelector('#runNote')")
                    page.select_option("#runTag", "farm")
                    page.fill("#runNote", "boss cleared")
                    page.click("#btnSaveRunNote")
                    page.wait_for_function("() => [...document.querySelectorAll('.toast.ok')]"
                                            ".some(t => t.textContent.includes('run journal saved'))")
                    page.wait_for_timeout(280)
                    _hide_chrome(page, True)
                    routine_card.scroll_into_view_if_needed()
                    routine_card.screenshot(path=str(OUT / f"journal-{tag}.png"))
                    page.keyboard.press("Escape")
                    _hide_chrome(page, False)
                    page.evaluate("() => window.scrollTo(0, 0)")
                    # 1.77.0: Auto card — turn the top bot on briefly and capture the card
                    page.evaluate("() => fetch('/api/fullauto/start', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({rounds: 0})})")
                    page.wait_for_function("() => ['playing', 'waiting', 'retrying'].includes((document.querySelector('#autoPill') || {}).textContent.trim())", timeout=8000)
                    page.wait_for_timeout(500)
                    auto_card = page.locator("#autoCard")
                    auto_card.scroll_into_view_if_needed()
                    page.wait_for_timeout(200)
                    _hide_chrome(page, True)
                    auto_card.screenshot(path=str(OUT / f"auto-{tag}.png"))
                    _hide_chrome(page, False)
                    page.evaluate("() => fetch('/api/fullauto/stop', {method: 'POST'})")
                    page.wait_for_timeout(300)
                    page.evaluate("() => fetch('/api/engine/stop', {method: 'POST'})")
                    page.wait_for_timeout(400)
                    page.click('.nav-btn[data-view="actions"]')
                    page.evaluate("() => window.scrollTo(0, 0)")
                    page.wait_for_timeout(250)
                    if page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth"):
                        raise SystemExit(f"horizontal overflow on actions at {tag}")
                    page.screenshot(path=str(OUT / f"actions-{tag}.png"))
                    if tag == "1920x1080":
                        page.click('.nav-btn[data-view="control"]')
                        page.click("#btnTheme")
                        page.wait_for_timeout(1500)
                        page.evaluate("() => window.scrollTo(0, 0)")
                        page.wait_for_timeout(120)
                        page.screenshot(path=str(OUT / f"rgb-{tag}.png"))
                        page.click("#btnTheme")
                        page.wait_for_timeout(150)
                        page.keyboard.press("Control+k")
                        page.wait_for_function("() => !document.querySelector('#palette').hidden", timeout=4000)
                        page.fill("#paletteInput", "connect")
                        page.wait_for_timeout(150)
                        page.screenshot(path=str(OUT / f"palette-{tag}.png"))
                        page.keyboard.press("Escape")
                    print(f"rendered {tag}: control, routine, auto, journal, actions" + (", simple" if tag in ("1920x1080", "390x844") else "") + (", daily, app" if tag in ("1920x1080", "1440x900", "390x844") else "") + (", mumu" if tag in ("1920x1080", "390x844") else "") + (", rgb" if tag == "1920x1080" else "") + (", palette" if tag == "1920x1080" else ""))
                    context.close()
                browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
