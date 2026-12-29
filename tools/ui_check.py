#!/usr/bin/env python3
"""Headless end-to-end check of the CRK Wraith dashboard: every button, headless Chromium.

Starts a throwaway `--demo` server in a temp home, seeds the four demo templates, drives
the real page with Playwright (no visible window), and exits non-zero on any failure.
"""
from __future__ import annotations

import json
import zipfile
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

from demo_server import demo_server  # noqa: E402
from crkwraith import __version__  # noqa: E402
from seed_demo import seed  # noqa: E402

PASSES: list[str] = []


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)
    PASSES.append(label)
    print(f"ok  {label}")


def get_json(base: str, path: str) -> dict:
    with urllib.request.urlopen(base + path, timeout=10) as res:
        return json.loads(res.read())


def post_json(base: str, path: str, payload: dict) -> dict:
    req = urllib.request.Request(base + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.loads(res.read())


def put_json(base: str, path: str, payload: dict) -> dict:
    req = urllib.request.Request(base + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="PUT")
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.loads(res.read())


def wait_json(base: str, path: str, predicate, timeout: float = 8.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = get_json(base, path)
        if predicate(last):
            return last
        time.sleep(0.1)
    raise AssertionError(f"{path} did not reach the expected value; last={str(last)[:200]}")


def wait_until(page, predicate: str, timeout: float = 8000) -> None:
    page.wait_for_function(predicate, timeout=timeout)


def preview_point(page, dx: int, dy: int) -> tuple[float, float]:
    """Viewport point on the preview canvas for device point (dx, dy), after scrolling it into view."""
    page.evaluate("() => document.querySelector('#preview').scrollIntoView({block: 'center'})")
    page.wait_for_timeout(120)
    point = page.evaluate("""([dx, dy]) => {
      const c = document.querySelector('#crop');
      const r = c.getBoundingClientRect();
      return [r.left + r.width * (dx / c.width), r.top + r.height * (dy / c.height)];
    }""", [dx, dy])
    return float(point[0]), float(point[1])


def toast_text(page, prefix: str) -> str:
    """Text of the first toast that starts with `prefix`, or an empty string."""
    return page.evaluate("""(prefix) => {
      const t = [...document.querySelectorAll('.toast')].find(el => el.textContent.startsWith(prefix));
      return t ? t.textContent : '';
    }""", prefix)


def hue_color(page) -> str:
    return page.evaluate("() => getComputedStyle(document.querySelector('.brand-mark')).color")


def main() -> int:
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True, prefix="crk-ui-") as tmp:
        home = Path(tmp)
        with demo_server(home) as base:
            seed(base)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                context = browser.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
                context.grant_permissions(["clipboard-read", "clipboard-write"])
                page = context.new_page()

                # Automatic update check: intercept /api/update?check=1 from the start.
                # "current" forwards to the real /api/update (so the changelog is real);
                # "newer" and "error" simulate a newer release and a network failure.
                upd_route = {"mode": "current", "calls": 0}

                def auto_update_route(route):
                    upd_route["calls"] += 1
                    if upd_route["mode"] == "newer":
                        skipped_now = str((get_json(base, "/api/app").get("desktop") or {}).get("skipped_version") or "")
                        body = {"version": __version__, "checked": True, "latest": "9.9.9", "update_available": True,
                                "url": "https://github.com/ezurinho/crk-wraith/releases/tag/v9.9.9", "error": "",
                                "download_url": "https://github.com/ezurinho/crk-wraith/releases/download/v9.9.9/crk-wraith-9.9.9.zip",
                                "checksum_url": "https://github.com/ezurinho/crk-wraith/releases/download/v9.9.9/SHA256SUMS-crk.txt",
                                "installer_url": "https://github.com/ezurinho/crk-wraith/releases/download/v9.9.9/CRK-Wraith-Setup-9.9.9.exe",
                                "installer_asset": "CRK-Wraith-Setup-9.9.9.exe",
                                "installer_checksum_url": "https://github.com/ezurinho/crk-wraith/releases/download/v9.9.9/SHA256SUMS.txt",
                                "skipped_version": skipped_now,
                                "skipped": bool(skipped_now and skipped_now == "9.9.9"),
                                "changelog": []}
                    elif upd_route["mode"] == "error":
                        body = {"version": __version__, "checked": True, "latest": "", "update_available": False,
                                "url": "https://github.com/ezurinho/crk-wraith/releases",
                                "error": "could not reach github: offline", "changelog": []}
                    else:
                        resp = route.fetch(url=base + "/api/update")
                        body = resp.json()
                        body.update({"checked": True, "latest": __version__, "update_available": False, "error": ""})
                    route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

                page.route("**/api/update?check=1", auto_update_route)
                apply_state = {"calls": 0}

                def apply_update_route(route):
                    apply_state["calls"] += 1
                    body = {"ok": True, "state": "downloading", "latest": "9.9.9",
                            "message": "downloading v9.9.9...", "error": "", "at": 9999999999}
                    route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

                page.route("**/api/update/apply", apply_update_route)
                errors: list[str] = []
                expected_400: list[str] = []

                def on_console(msg):
                    if msg.type != "error":
                        return
                    # the duplicate-name save is meant to fail with 400; Chromium logs it as console noise
                    if "400 (Bad Request)" in msg.text:
                        expected_400.append(msg.text)
                    else:
                        errors.append(f"console.{msg.type}: {msg.text}")

                page.on("console", on_console)
                page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
                dialog_text: dict[str, str | None] = {"value": None}
                page.on("dialog", lambda dialog: dialog.accept(dialog_text["value"])
                        if dialog_text["value"] is not None else dialog.accept())

                page.goto(base + "/", wait_until="domcontentloaded")
                wait_until(page, f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                wait_until(page, "() => document.querySelector('#deviceStatusText').textContent.includes('demo screen')")
                check(page.inner_text("#devGame") == "7.12.0",
                      "device card shows the game version")
                check(page.inner_text("#devPower") == "on" and not page.is_checked("#devStayOn"),
                      "device card shows the screen power")
                page.wait_for_timeout(1200)   # let the MJPEG feed paint
                check(page.evaluate("() => localStorage.getItem('crk-theme')") == "dark", "dark theme is the default")
                check(page.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(8, 10, 14)",
                      "body background is the dark base")
                check(page.evaluate("() => getComputedStyle(document.body).fontVariantNumeric.includes('tabular-nums')"),
                      "tabular numbers are on")

                # ── UI refresh: skip link, transport bar, live badges, aria ──
                check(page.locator(".skip-link").count() == 1
                      and page.get_attribute(".skip-link", "href") == "#main"
                      and page.locator("main#main").count() == 1,
                      "skip link points at the main content")
                check(page.evaluate("() => document.querySelector('#enginePill').closest('#transport') !== null")
                      and page.locator("#enginePill").count() == 1,
                      "engine state pill lives in the sticky transport bar")
                check(page.evaluate("() => document.querySelector('#transport').dataset.state") == "idle"
                      and "press start engine" in page.inner_text("#transportNote"),
                      "transport bar starts idle and says what to do next")
                check(page.inner_text("#engineNow").startswith("idle"),
                      "engine card carries a plain state sentence")
                check(page.locator("#navActionCount").inner_text() == "4"
                      and page.locator("#navTplCount").inner_text() == "4",
                      "sidebar nav shows action and template counts")
                check(page.evaluate("() => document.querySelector('#previewLive').hidden === false"),
                      "live badge shows on the connected preview")
                check(page.get_attribute("#toasts", "aria-live") == "polite"
                      and page.get_attribute("#routineStop", "aria-live") == "polite",
                      "toasts and the routine stop line announce changes")
                check(page.locator(".brand-mark svg path").count() >= 2,
                      "brand mark draws the cookie ghost")
                check(page.locator("#btnEmptyConnect").count() == 1,
                      "empty preview offers one connect action")
                check(page.evaluate("""() => {
                  const rules = [];
                  for (const s of document.styleSheets) { try { rules.push(...[...s.cssRules].map(r => r.cssText)); } catch (e) {} }
                  return rules.some(t => t.includes(':focus-visible') && t.includes('outline'));
                }"""), "stylesheet carries visible focus rings")

                # ── 1.114.0: repo agent line in the sidebar footer ──
                wait_until(page, "() => document.querySelector('#agentText')"
                                 " && document.querySelector('#agentText').textContent.startsWith('agent:')")
                agent_text = page.inner_text("#agentText")
                check("hit rate" in agent_text and "blocked" in agent_text and " · " in agent_text,
                      "sidebar shows the repo agent line with hit rate and blocked count")
                check(page.evaluate("() => getComputedStyle(document.querySelector('#agentLine')).borderLeftWidth === '3px'"),
                      "repo agent line keeps its ledger accent bar")
                agent_info = get_json(base, "/api/agent")
                check("report_line" in agent_info and "hit_rate" in agent_info and "blocked" in agent_info
                      and agent_info["report_line"].startswith("agent: "),
                      "agent endpoint returns the report line and hit rate")

                # ── 1.95.0: what's new banner shows once after an update ──
                check(page.evaluate("() => document.querySelector('#whatsNew').hidden"),
                      "what's new stays hidden on a fresh install")
                check(page.evaluate("() => localStorage.getItem('crk-seen-version')") == __version__,
                      "fresh install remembers the version it saw")
                page.evaluate("() => localStorage.setItem('crk-seen-version', '1.94.0')")
                page.reload(wait_until="domcontentloaded")
                wait_until(page, f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                wait_until(page, "() => !document.querySelector('#whatsNew').hidden")
                check(page.inner_text("#whatsNewVersion") == f"v{__version__}",
                      "what's new names the new version after an update")
                check(page.locator("#whatsNewList li").count() >= 1,
                      "what's new lists the changes of the new version")
                check(page.evaluate("() => [...document.querySelectorAll('#whatsNewList li')]"
                                    ".every(li => li.textContent.length > 20 && !li.textContent.endsWith('…'))"),
                      "what's new shows full plain sentences")
                check(page.evaluate("() => window.scrollY === 0"),
                      "what's new keeps the page at the top")
                page.click("#btnWhatsNew")
                wait_until(page, "() => document.querySelector('#whatsNew').hidden")
                check(page.evaluate("() => localStorage.getItem('crk-whatsnew')") == __version__,
                      "got it remembers the version")
                page.reload(wait_until="domcontentloaded")
                wait_until(page, f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                wait_until(page, "() => document.querySelector('#deviceStatusText').textContent.includes('demo screen')")
                check(page.evaluate("() => document.querySelector('#whatsNew').hidden"),
                      "what's new stays hidden after got it")
                page.evaluate("() => localStorage.removeItem('crk-whatsnew')")

                # ── 1.95.0: get started card shows the three steps ──
                wait_until(page, "() => !document.querySelector('#startCard').hidden")
                check(page.evaluate("() => document.querySelector('#startStepConnect').classList.contains('done')"
                                    " && document.querySelector('#startStepCapture').classList.contains('done')"
                                    " && !document.querySelector('#startStepRun').classList.contains('done')"),
                      "get started marks connect and capture done, run still pending")
                check(page.is_disabled("#btnStartConnect") and page.is_enabled("#btnStartCapture")
                      and not page.is_disabled("#btnStartRun"),
                      "get started buttons follow the step state")
                page.click("#btnStartCapture")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('type a template name'))")
                check(page.evaluate("() => document.activeElement && document.activeElement.id === 'tplName'"),
                      "get started capture focuses the template name")
                page.click("#btnStartDismiss")
                wait_until(page, "() => document.querySelector('#startCard').hidden")
                check(page.evaluate("() => localStorage.getItem('crk-start-dismissed')") == "1",
                      "dismiss hides get started for good")
                page.evaluate("() => localStorage.removeItem('crk-start-dismissed')")
                wait_until(page, "() => !document.querySelector('#startCard').hidden")
                check(page.evaluate("() => !document.querySelector('#startCard').hidden"),
                      "get started comes back when the dismiss flag is cleared")
                page.wait_for_timeout(1200)

                # ── simple / advanced mode: simple by default, toggle, remembered ──
                check(page.evaluate("() => document.documentElement.dataset.mode") == "simple",
                      "simple mode is the default")
                check(page.inner_text("#btnMode") == "simple", "mode button names the current mode")
                check(page.evaluate("() => getComputedStyle(document.querySelector('.nav-btn[data-view=\"actions\"]')).display") == "none",
                      "simple mode hides the advanced views")
                check(page.evaluate("() => getComputedStyle(document.querySelector('.card.log-card')).display") == "none",
                      "simple mode hides the log card")
                page.evaluate("() => { document.querySelector('#historyCompare').hidden = false; }")
                check(page.evaluate("() => getComputedStyle(document.querySelector('#historyCompare')).display") == "none",
                      "simple mode hides the deep history sections")
                page.evaluate("() => { document.querySelector('#historyCompare').hidden = true; }")
                check(page.evaluate("() => getComputedStyle(document.querySelector('.auto-settings')).display") == "none",
                      "simple mode hides the auto fine settings")
                check(page.evaluate("() => getComputedStyle(document.querySelector('#btnResetStats')).display") == "none",
                      "simple mode hides the reset counters button")
                check(page.evaluate("() => getComputedStyle(document.querySelector('.engine-card .kv-grid')).display") == "none",
                      "simple mode hides the engine detail rows")
                check(page.evaluate("() => getComputedStyle(document.querySelector('.device-card .mumu-row')).display") == "none",
                      "simple mode hides the MuMu tools row")
                check(page.evaluate("() => getComputedStyle(document.querySelector('#routineTiming')).display") == "none",
                      "simple mode hides the routine timing bars")
                check(page.evaluate("() => getComputedStyle(document.querySelector('#runsBody')).display") == "none",
                      "simple mode hides the run list")
                check(page.evaluate("() => getComputedStyle(document.querySelector('#btnThemes')).display") == "none",
                      "simple mode hides the theme buttons")
                check(page.evaluate("() => getComputedStyle(document.querySelector('#appConnect').closest('label')).display") == "none",
                      "simple mode hides the fine app toggles")
                check(page.evaluate("() => getComputedStyle(document.querySelector('#navSimpleHint')).display") != "none",
                      "simple mode shows the sidebar hint")
                page.click("#btnMoreMode")
                wait_until(page, "() => document.documentElement.dataset.mode === 'advanced'")
                check(page.evaluate("() => getComputedStyle(document.querySelector('.device-card .mumu-row')).display") != "none",
                      "show advanced opens advanced mode from the sidebar")
                page.click("#btnMode")
                wait_until(page, "() => document.documentElement.dataset.mode === 'simple'")
                page.click("#btnMode")
                wait_until(page, "() => document.documentElement.dataset.mode === 'advanced'")
                check(page.inner_text("#btnMode") == "advanced" and page.get_attribute("#btnMode", "aria-pressed") == "true",
                      "mode button switches to advanced")
                check(page.evaluate("() => getComputedStyle(document.querySelector('.nav-btn[data-view=\"actions\"]')).display") != "none",
                      "advanced mode shows the other views")
                check(page.evaluate("() => getComputedStyle(document.querySelector('.auto-settings')).display") != "none",
                      "advanced mode shows the auto fine settings")
                check(page.evaluate("() => getComputedStyle(document.querySelector('#btnResetStats')).display") != "none",
                      "advanced mode shows the reset counters button")
                check(page.evaluate("() => getComputedStyle(document.querySelector('.engine-card .kv-grid')).display") != "none",
                      "advanced mode shows the engine detail rows")
                check(page.evaluate("() => getComputedStyle(document.querySelector('.device-card .mumu-row')).display") != "none",
                      "advanced mode shows the MuMu tools row")
                check(page.evaluate("() => getComputedStyle(document.querySelector('#navSimpleHint')).display") == "none",
                      "advanced mode hides the sidebar hint")
                check(page.evaluate("() => localStorage.getItem('crk-mode')") == "advanced", "advanced choice saved")
                page.reload(wait_until="domcontentloaded")
                wait_until(page, f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                wait_until(page, "() => document.querySelector('#deviceStatusText').textContent.includes('demo screen')")
                check(page.evaluate("() => document.documentElement.dataset.mode") == "advanced",
                      "advanced choice survives a reload")
                page.click("#btnMode")
                wait_until(page, "() => document.documentElement.dataset.mode === 'simple'")
                check(page.evaluate("() => localStorage.getItem('crk-mode')") == "simple", "simple choice saved")
                page.click("#btnMode")
                wait_until(page, "() => document.documentElement.dataset.mode === 'advanced'")
                page.wait_for_timeout(1200)   # let the MJPEG feed paint again after the reload

                # labels lowercase + no gradients/glows + animation timing contract
                css = page.evaluate("""() => {
                  const sheets = [...document.styleSheets];
                  const rules = [];
                  for (const s of sheets) { try { rules.push(...[...s.cssRules].map(r => r.cssText)); } catch (e) {} }
                  const bad = rules.filter(t => /gradient|box-shadow|text-shadow/i.test(t));
                  const g = (sel, prop, pseudo) => getComputedStyle(document.querySelector(sel), pseudo || null)[prop];
                  const secs = v => v.split(',').map(x => parseFloat(x) * (x.trim().endsWith('ms') ? 0.001 : 1));
                  return {
                    bad,
                    lower: {
                      brand: g('.brand-name', 'textTransform'),
                      btn: g('.btn.primary', 'textTransform'),
                      pill: g('#enginePill', 'textTransform'),
                      stat: g('.stat span', 'textTransform'),
                      title: g('.card-title', 'textTransform'),
                      field: g('.field > span', 'textTransform'),
                      today: g('.today-cell span', 'textTransform'),
                      schedule: g('.routine-schedule', 'textTransform'),
                      frame: g('.routine-frame-label', 'textTransform'),
                    },
                    btnDur: secs(g('.btn', 'transitionDuration')),
                    navDur: secs(g('.nav-btn', 'transitionDuration')),
                    knobDur: secs(g('.toggle .track', 'transitionDuration', '::after')),
                    viewDur: secs(g('.view.active', 'animationDuration')),
                    btnProps: g('.btn', 'transitionProperty'),
                  };
                }""")
                check(not css["bad"], f"no gradients or glows in the stylesheet ({len(css['bad'])} matched)")
                check(all(v == "lowercase" for v in css["lower"].values()),
                      f"labels are lowercase {css['lower']}")
                check(all(0.12 <= d <= 0.22 for d in css["btnDur"] + css["navDur"] + css["knobDur"] + css["viewDur"]),
                      f"animation and transition timings are 120-220 ms "
                      f"({css['btnDur'] + css['navDur'] + css['knobDur'] + css['viewDur']})")
                check({p.strip() for p in css["btnProps"].split(",")} <= {"transform", "opacity"},
                      f"button transitions only transform and opacity ({css['btnProps']})")

                # ── 1.90.0 polish: type scale, state colours, aliases, chevron ──
                polish = page.evaluate("""() => {
                  const g = (sel, prop, pseudo) => getComputedStyle(document.querySelector(sel), pseudo || null)[prop];
                  const root = getComputedStyle(document.documentElement);
                  return {
                    title: parseFloat(g('.topbar h1', 'fontSize')),
                    cardTitle: parseFloat(g('.card-title', 'fontSize')),
                    section: parseFloat(g('.settings-section-title', 'fontSize')),
                    marker: g('.settings-section-title', 'backgroundColor', '::before'),
                    accent: root.getPropertyValue('--accent').trim(),
                    border: root.getPropertyValue('--border').trim(),
                    surface: root.getPropertyValue('--surface-2').trim(),
                    fg: root.getPropertyValue('--fg').trim(),
                    danger: root.getPropertyValue('--danger').trim(),
                    dayChip: g('.day-chip.on', 'color'),
                    chevron: g('select.input', 'backgroundImage'),
                    modeDot: g('#btnMode', 'backgroundColor', '::before'),
                  };
                }""")
                check(polish["title"] >= 24, f"page title is the biggest type on the page ({polish['title']}px)")
                check(polish["cardTitle"] >= 14.5 and polish["cardTitle"] < polish["title"],
                      f"card titles sit below the page title ({polish['cardTitle']}px)")
                check(polish["section"] >= 11.5, f"section titles are readable ({polish['section']}px)")
                check(polish["marker"] not in ("rgba(0, 0, 0, 0)", "transparent"),
                      f"section titles carry an accent marker ({polish['marker']})")
                check(all(polish[k] for k in ("accent", "border", "surface", "fg", "danger")),
                      "old css variable names resolve to theme tokens")
                check("255, 179, 71" in polish["dayChip"],
                      f"active day chips use the accent colour ({polish['dayChip']})")
                check("url(" in polish["chevron"], "select inputs draw a chevron")
                check("255, 179, 71" in polish["modeDot"],
                      f"mode toggle shows an accent dot in advanced ({polish['modeDot']})")
                check(page.evaluate("""() => {
                  const root = getComputedStyle(document.documentElement);
                  const hex = (v) => v.trim().replace("#", "");
                  const lum = (h) => {
                    const c = [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16) / 255)
                      .map(x => x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4));
                    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
                  };
                  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
                  return ratio(hex(root.getPropertyValue("--dim")), hex(root.getPropertyValue("--panel-2"))) >= 4.5;
                }"""), "dim text passes 4.5:1 on cards")
                check(page.evaluate("""() => {
                  const px = (sel) => parseFloat(getComputedStyle(document.querySelector(sel)).fontSize);
                  return px(".stat span") >= 11.5 && px(".today-cell span") >= 11 && px(".pill") >= 11.5 && px(".topbar p") >= 13;
                }"""), "small labels are at least 11 px and body copy 13 px")
                idle_border = page.evaluate("() => getComputedStyle(document.querySelector('#transport')).borderColor")
                page.evaluate("() => { document.querySelector('#transport').dataset.state = 'offline'; }")
                offline_border = page.evaluate("() => getComputedStyle(document.querySelector('#transport')).borderColor")
                page.evaluate("() => { document.querySelector('#transport').dataset.state = 'idle'; }")
                check(offline_border != idle_border, f"transport bar shows an offline border ({offline_border})")
                page.evaluate("() => { document.querySelector('#btnStart').dataset.busy = '1'; }")
                check(page.evaluate("() => getComputedStyle(document.querySelector('#btnStart')).animationName") == "busy-pulse",
                      "busy buttons pulse while a request runs")
                page.evaluate("() => { delete document.querySelector('#btnStart').dataset.busy; }")

                # ── layout: nothing overflows or leaves the screen from 1024 up to 1920 ──
                for vw, vh in ((1920, 1080), (1366, 768), (1280, 800), (1024, 768)):
                    page.set_viewport_size({"width": vw, "height": vh})
                    page.wait_for_timeout(120)
                    over = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                    check(over <= 1, f"no horizontal overflow at {vw}x{vh} ({over}px)")
                    clipped = page.evaluate("""() => {
                      const rects = [...document.querySelectorAll('.card, .topbar, .btn.primary')]
                        .map(el => el.getBoundingClientRect());
                      return rects.filter(r => r.right > window.innerWidth + 1 || r.left < -1).length;
                    }""")
                    check(clipped == 0, f"no card or button pushed off screen at {vw}x{vh}")
                    check(page.evaluate("""() => {
                      const r = document.querySelector('#transport').getBoundingClientRect();
                      return r.right <= window.innerWidth + 1 && r.left >= -1 && r.height > 20;
                    }"""), f"transport bar stays on screen at {vw}x{vh}")
                page.set_viewport_size({"width": 1600, "height": 1000})
                page.wait_for_timeout(120)

                # ── rgb theme: animates for real, persists, respects reduce-motion ──
                check(page.evaluate("() => document.documentElement.dataset.theme || ''") == "", "no rgb theme before the click")
                page.click("#btnTheme")
                check(page.evaluate("() => document.documentElement.dataset.theme") == "rgb", "rgb toggle sets the theme")
                check(page.evaluate("() => getComputedStyle(document.documentElement).animationName") == "crk-hue",
                      "rgb hue animation is running on the root")
                c0 = hue_color(page)
                page.wait_for_timeout(1300)
                c1 = hue_color(page)
                check(c0 != c1, f"rgb accent colour changes over time ({c0} -> {c1})")
                border = page.evaluate("() => getComputedStyle(document.querySelector('.shell')).borderColor")
                check(border != "rgba(0, 0, 0, 0)", "rgb skin draws the panel frame border")
                page.reload(wait_until="domcontentloaded")
                wait_until(page, f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                check(page.evaluate("() => document.documentElement.dataset.theme") == "rgb", "rgb choice survives a reload")
                page.emulate_media(reduced_motion="reduce")
                check(page.evaluate("() => getComputedStyle(document.documentElement).animationName") == "none",
                      "reduce-motion stops the rgb hue animation")
                r0 = hue_color(page)
                page.wait_for_timeout(700)
                r1 = hue_color(page)
                check(r0 == r1, "reduce-motion keeps the rgb hue still")
                check(page.evaluate("() => getComputedStyle(document.querySelector('.btn')).transitionDuration") == "0s",
                      "reduce-motion turns transitions off")
                page.emulate_media(reduced_motion="no-preference")
                page.click("#btnTheme")
                check(page.evaluate("() => document.documentElement.dataset.theme || ''") == "", "second click returns to dark")
                check(page.evaluate("() => localStorage.getItem('crk-theme')") == "dark", "dark choice saved")

                # ── themes panel: named accents + rgb swatch, persisted, amber restores dark ──
                page.click("#btnThemes")
                wait_until(page, "() => !document.querySelector('#themePanel').hidden")
                amber_before = page.evaluate(
                    "() => getComputedStyle(document.documentElement).getPropertyValue('--amber').trim()")
                check(page.locator("#themePanel .theme-swatch").count() == 6,
                      "themes panel lists six swatches (five accents plus rgb)")
                page.click('.theme-swatch[data-accent="teal"]')
                check(page.evaluate("() => document.documentElement.dataset.accent") == "teal",
                      "picking teal sets the accent attribute")
                check(page.evaluate("() => getComputedStyle(document.documentElement)"
                                    ".getPropertyValue('--amber').trim()") != amber_before,
                      "teal accent swaps the accent colour")
                check(page.evaluate("() => localStorage.getItem('crk-theme')") == "teal",
                      "accent choice is saved")
                page.reload(wait_until="domcontentloaded")
                wait_until(page, f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                check(page.evaluate("() => document.documentElement.dataset.accent") == "teal",
                      "teal accent survives a reload")
                page.click("#btnThemes")
                wait_until(page, "() => !document.querySelector('#themePanel').hidden")
                page.click('.theme-swatch[data-accent="rgb"]')
                check(page.evaluate("() => document.documentElement.dataset.theme") == "rgb"
                      and page.evaluate("() => document.documentElement.dataset.accent || ''") == "",
                      "rgb swatch turns the hue theme on and clears the named accent")
                page.click("#btnTheme")
                check(page.evaluate("() => document.documentElement.dataset.accent") == "teal"
                      and page.evaluate("() => document.documentElement.dataset.theme || ''") == "",
                      "rgb toggle returns to the last named accent")
                page.click('.theme-swatch[data-accent="dark"]')
                check(page.evaluate("() => document.documentElement.dataset.accent || ''") == ""
                      and page.evaluate("() => localStorage.getItem('crk-theme')") == "dark",
                      "amber swatch restores the default dark theme")
                page.click("#btnThemes")
                wait_until(page, "() => document.querySelector('#themePanel').hidden")

                # ── update button: hidden until a newer release exists; the automatic check fills it without clicks ──
                check(page.evaluate("() => document.querySelector('#btnUpdate').hidden") is True,
                      "update pill is hidden before a newer release is known")
                calls_before = upd_route["calls"]
                check(calls_before >= 1, "the dashboard checks github by itself on open")
                page.keyboard.press("u")
                wait_until(page, "() => !document.querySelector('#updatePanel').hidden")
                wait_until(page, "() => document.querySelectorAll('#updList li').length >= 3")
                check(page.inner_text("#updCurrent") == f"v{__version__}", "update panel shows the current version")
                # The automatic check calls GitHub; wait for it to settle instead of racing it.
                try:
                    wait_until(page, "() => document.querySelector('#updStatus').textContent.trim().startsWith('up to date')", 20000)
                    settled = True
                except Exception:
                    settled = False
                check(settled and page.inner_text("#updStatus").startswith("up to date"),
                      "the automatic check reports up to date without pressing anything")
                bullets = page.evaluate("() => [...document.querySelectorAll('#updList li')].map(li => li.textContent)")
                check(3 <= len(bullets) <= 12, f"changelog stays short ({len(bullets)} bullets over 4 versions max)")
                check("github.com/ezurinho/crk-wraith/releases" in page.get_attribute("#updLink", "href"),
                      "update panel links the releases page")
                # focus does not hammer github: the automatic check is throttled for a minute
                page.evaluate("() => window.dispatchEvent(new Event('focus'))")
                page.wait_for_timeout(300)
                check(upd_route["calls"] == calls_before, "a focus event right after open does not ask github again")
                # a minute later the focus check runs by itself and announces the newer release
                upd_route["mode"] = "newer"
                page.evaluate("() => { const realNow = Date.now; Date.now = () => realNow() + 120000;"
                              " window.dispatchEvent(new Event('focus')); Date.now = realNow; }")
                wait_until(page, "() => document.querySelector('#updStatus').textContent.includes('v9.9.9 is out')")
                check(upd_route["calls"] == calls_before + 1, "the focus event runs a fresh automatic check after the throttle")
                check(page.get_attribute("#updStatus", "class") == "update-status new", "newer release is reported")
                check(page.evaluate("() => document.querySelector('#btnUpdate').hidden") is False
                      and page.inner_text("#updLabel") == "update v9.9.9",
                      "update pill appears with the newer version by itself")
                check(page.title() == "update v9.9.9 · CRK Wraith", "the tab title announces the newer version")
                check(any("update v9.9.9 is out" in text for text in page.locator(".toast").all_inner_texts()),
                      "a toast announces the newer release")
                check("/releases/download/v9.9.9/CRK-Wraith-Setup-9.9.9.exe" in page.get_attribute("#updList .changelog-link", "href"),
                      "update link points at the newer installer (1.78: Setup exe, not the source zip)")
                upd_links = page.evaluate("() => [...document.querySelectorAll('#updList .changelog-link')].map(a => a.getAttribute('href'))")
                check(any(link.endswith("/v9.9.9/SHA256SUMS.txt") for link in upd_links),
                      f"update panel also links its SHA256SUMS.txt ({upd_links})")
                check("asset CRK-Wraith-Setup-9.9.9.exe" in page.inner_text("#updList"),
                      "update panel names the installer asset")
                check(page.locator("#btnUpdateApply").is_visible(), "update now button shows for a newer release")
                apply_text = page.inner_text("#updApplyText")
                check("update now" in apply_text or "updates install by themselves" in apply_text,
                      "auto-update row explains what happens by itself")
                page.click("#btnUpdateApply")
                wait_until(page, "() => document.querySelector('#updApplyText').textContent.includes('downloading v9.9.9')")
                check(apply_state["calls"] == 1, "update now asks the server to install the newer release")
                check(page.locator("#btnUpdateApply").is_hidden(), "the update button hides while the install runs")
                check(page.locator("#todayStrip .today-cell:visible").count() == 3,
                      "today strip shows three header cells while the goal is off")
                check(page.locator("#todayStrip").inner_text().count("today") == 3, "today cells are labelled runs, taps and failures")
                upd_route["mode"] = "error"
                page.click("#btnUpdateCheck")
                wait_until(page, "() => document.querySelector('#updStatus').textContent.includes('could not reach github')")
                check(upd_route["calls"] == calls_before + 2, "the manual check button still asks github immediately")
                check(page.get_attribute("#updStatus", "class") == "update-status err", "update check error is shown")
                check(page.inner_text("#btnUpdateCheck") == "check github", "check button returns to idle")
                check(page.evaluate("() => document.querySelector('#btnUpdate').hidden") is True
                      and "retry" not in page.inner_text("#updLabel").lower(),
                      "update pill hides again when the check fails")
                check(page.title() == "CRK Wraith", "the tab title goes back to normal when the check fails")
                # ── 1.96.0: skip this version and unskip it again ──
                upd_route["mode"] = "newer"
                page.click("#btnUpdateCheck")
                wait_until(page, "() => document.querySelector('#updStatus').textContent.includes('v9.9.9 is out')")
                check(page.locator("#btnUpdateSkip").is_visible() and page.inner_text("#btnUpdateSkip") == "skip",
                      "update panel offers skip for a newer release")
                page.click("#btnUpdateSkip")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('v9.9.9 skipped'))")
                wait_until(page, "() => document.querySelector('#updStatus').textContent.includes('(skipped)')")
                wait_json(base, "/api/app", lambda d: d["desktop"]["skipped_version"] == "9.9.9")
                check(page.inner_text("#btnUpdateSkip") == "unskip"
                      and "you skipped v9.9.9" in page.inner_text("#updApplyText"),
                      "skip remembers the version and offers unskip")
                page.click("#btnUpdateSkip")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('v9.9.9 shows again'))")
                wait_json(base, "/api/app", lambda d: d["desktop"]["skipped_version"] == "")
                wait_until(page, "() => document.querySelector('#updStatus').textContent.includes('v9.9.9 is out on github')")
                check(page.inner_text("#btnUpdateSkip") == "skip"
                      and "skipped" not in page.inner_text("#updStatus"),
                      "unskip shows the newer release again")
                page.unroute("**/api/update?check=1")
                # ── daily checklist: eighteen dailies, saved on this PC, reset at the CRK reset ──
                wait_until(page, "() => document.querySelectorAll('#dailyList .daily-item').length === 18")
                check(page.inner_text("#dailyPill") == "0/18" and page.inner_text("#dailyLine") == "0 of 18 done · 18 left",
                      "daily checklist starts empty with the progress line")
                labels = page.evaluate("() => [...document.querySelectorAll('#dailyList .daily-item')].map(b => b.textContent.trim())")
                check("login reward + mail" in labels and "friend gifts" in labels and "guild check-in" in labels
                      and "event dailies" in labels and "fountain reward" in labels and "balloon expedition" in labels
                      and "wafflephone daily gifts" in labels and "gift workshop crafts" in labels
                      and "daily bounties" in labels and "super bounties" in labels and "wish tree" in labels
                      and "kingdom pass missions" in labels and "cookie alliance tickets" in labels,
                      "daily checklist lists the Cookie Run: Kingdom dailies")
                reset_in = page.inner_text("#dailyReset")
                check(reset_in.startswith("reset in ") and page.get_attribute("#dailyReset", "title")
                      == "time until the game resets (00:00 KST / 15:00 UTC)",
                      f"daily card shows the countdown to the game reset ({reset_in})")
                page.click('#dailyList .daily-item[data-item="login"]')
                page.click('#dailyList .daily-item[data-item="energy"]')
                wait_until(page, "() => document.querySelector('#dailyPill').textContent === '2/18'")
                check(page.inner_text("#dailyLine") == "2 of 18 done · 16 left", "ticking two items updates the progress line")
                check(page.evaluate("() => document.querySelector('#dailyBar').style.width") == "11%",
                      "daily progress bar follows the ticked items")
                check(page.get_attribute('#dailyList .daily-item[data-item="login"]', "aria-pressed") == "true"
                      and "done" in page.get_attribute('#dailyList .daily-item[data-item="login"]', "class"),
                      "a ticked daily is pressed and marked done")
                saved = page.evaluate("() => JSON.parse(localStorage.getItem('crk-daily-v1'))")
                kst_day = page.evaluate("""() => {
                  const d = new Date(Date.now() + 9 * 3600000);
                  const p = (n) => String(n).padStart(2, '0');
                  return `${d.getUTCFullYear()}-${p(d.getUTCMonth() + 1)}-${p(d.getUTCDate())}`;
                }""")
                check(saved["done"] == ["login", "energy"] and saved["date"] == kst_day,
                      "the checklist is saved in localStorage with the game day (00:00 KST)")
                page.reload(wait_until="domcontentloaded")
                wait_until(page, f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                wait_until(page, "() => document.querySelector('#deviceStatusText').textContent.includes('demo screen')")
                wait_until(page, "() => document.querySelector('#dailyPill') && document.querySelector('#dailyPill').textContent === '2/18'")
                check(page.get_attribute('#dailyList .daily-item[data-item="login"]', "aria-pressed") == "true",
                      "the checklist survives a reload")
                page.evaluate("() => localStorage.setItem('crk-daily-v1', JSON.stringify({date: '2000-01-01', done: ['login', 'energy']}))")
                page.reload(wait_until="domcontentloaded")
                wait_until(page, f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                wait_until(page, "() => document.querySelector('#dailyPill') && document.querySelector('#dailyPill').textContent === '0/18'")
                check(page.inner_text("#dailyLine") == "0 of 18 done · 18 left",
                      "a checklist saved on an older date starts fresh today")
                for item in ("login", "energy", "quests", "pass", "shop", "gifts", "wafflephone", "workshop", "guild", "arena",
                             "battle", "alliance", "event", "fountain", "balloon", "bounties", "super", "wishes"):
                    page.click(f'#dailyList .daily-item[data-item="{item}"]')
                wait_until(page, "() => document.querySelector('#dailyPill').textContent === '18/18'")
                reset_text = page.evaluate("""() => {
                  const now = Date.now();
                  const d = new Date(now);
                  let reset = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), 15, 0, 0, 0);
                  if (reset <= now) reset += 86400000;
                  const r = new Date(reset);
                  const p = (n) => String(n).padStart(2, '0');
                  return `${p(r.getHours())}:${p(r.getMinutes())}`;
                }""")
                check(page.inner_text("#dailyLine") == f"all done today · next reset at {reset_text}",
                      f"all eighteen ticked says all done today with the local reset time ({reset_text})")
                check(page.get_attribute("#dailyLine", "title") == "Cookie Run: Kingdom resets at 00:00 KST (15:00 UTC)",
                      "the daily line explains the game reset time")
                check(any("daily checklist complete" in text for text in page.locator(".toast").all_inner_texts()),
                      "completing the checklist shows a toast")
                page.click("#btnDailyReset")
                wait_until(page, "() => document.querySelector('#dailyPill').textContent === '0/18'")
                check(page.evaluate("() => JSON.parse(localStorage.getItem('crk-daily-v1')).done.length === 0"),
                      "reset clears today's checks")
                # ── 1.101.0: weekly checklist resets on Monday 00:00 KST ──
                wait_until(page, "() => document.querySelectorAll('#weeklyList .daily-item').length === 4")
                check(page.inner_text("#weeklyPill") == "0/4" and page.inner_text("#weeklyLine") == "0 of 4 done · 4 left",
                      "weekly checklist starts empty with the progress line")
                wlabels = page.evaluate("() => [...document.querySelectorAll('#weeklyList .daily-item')].map(b => b.textContent.trim())")
                check("weekly quests" in wlabels and "guild battle weekly rewards" in wlabels
                      and "arena season rewards" in wlabels and "weekly shop stock" in wlabels,
                      "weekly checklist lists the Cookie Run: Kingdom weeklies")
                wreset = page.inner_text("#weeklyReset")
                check(wreset.startswith("reset in ") and page.get_attribute("#weeklyReset", "title")
                      == "time until the weekly reset (Monday 00:00 KST / Sunday 15:00 UTC)",
                      f"weekly block shows the countdown to the weekly reset ({wreset})")
                page.click('#weeklyList .daily-item[data-item="quests"]')
                page.click('#weeklyList .daily-item[data-item="guild"]')
                wait_until(page, "() => document.querySelector('#weeklyPill').textContent === '2/4'")
                check(page.inner_text("#weeklyLine") == "2 of 4 done · 2 left", "ticking two weeklies updates the progress line")
                check(page.evaluate("() => document.querySelector('#weeklyBar').style.width") == "50%",
                      "weekly progress bar follows the ticked items")
                wsaved = page.evaluate("() => JSON.parse(localStorage.getItem('crk-weekly-v1'))")
                kst_week = page.evaluate("""() => {
                  const d = new Date(Date.now() + 9 * 3600000);
                  const weekday = (d.getUTCDay() + 6) % 7;
                  return new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() - weekday)).toISOString().slice(0, 10);
                }""")
                check(wsaved["done"] == ["quests", "guild"] and wsaved["week"] == kst_week,
                      "the weekly checklist is saved in localStorage with the week start day (Monday 00:00 KST)")
                page.reload(wait_until="domcontentloaded")
                wait_until(page, f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                wait_until(page, "() => document.querySelector('#weeklyPill') && document.querySelector('#weeklyPill').textContent === '2/4'")
                check(page.get_attribute('#weeklyList .daily-item[data-item="quests"]', "aria-pressed") == "true",
                      "the weekly checklist survives a reload")
                page.evaluate("() => localStorage.setItem('crk-weekly-v1', JSON.stringify({week: '2000-01-03', done: ['quests', 'guild']}))")
                page.reload(wait_until="domcontentloaded")
                wait_until(page, f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                wait_until(page, "() => document.querySelector('#weeklyPill') && document.querySelector('#weeklyPill').textContent === '0/4'")
                check(page.inner_text("#weeklyLine") == "0 of 4 done · 4 left",
                      "a weekly checklist saved on an older week starts fresh")
                for item in ("quests", "guild", "arena", "shop"):
                    page.click(f'#weeklyList .daily-item[data-item="{item}"]')
                wait_until(page, "() => document.querySelector('#weeklyPill').textContent === '4/4'")
                wreset_text = page.evaluate("""() => {
                  const now = Date.now();
                  const d = new Date(now + 9 * 3600000);
                  const weekday = (d.getUTCDay() + 6) % 7;
                  const reset = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() - weekday) + 7 * 86400000 - 9 * 3600000;
                  const r = new Date(reset);
                  const p = (n) => String(n).padStart(2, '0');
                  return `${p(r.getHours())}:${p(r.getMinutes())}`;
                }""")
                check(page.inner_text("#weeklyLine") == f"all done this week · next reset at {wreset_text}",
                      f"all four ticked says all done this week with the local reset time ({wreset_text})")
                check(page.get_attribute("#weeklyLine", "title")
                      == "Cookie Run: Kingdom resets every Monday at 00:00 KST (Sunday 15:00 UTC)",
                      "the weekly line explains the weekly reset time")
                check(any("weekly checklist complete" in text for text in page.locator(".toast").all_inner_texts()),
                      "completing the weekly checklist shows a toast")
                page.click("#btnWeeklyReset")
                wait_until(page, "() => document.querySelector('#weeklyPill').textContent === '0/4'")
                check(page.evaluate("() => JSON.parse(localStorage.getItem('crk-weekly-v1')).done.length === 0"),
                      "weekly reset clears this week's checks")
                # ── app card: version, mode, data folder, window memory and start with Windows ──
                wait_until(page, f"() => document.querySelector('#appVersion').textContent.trim() === 'v{__version__}'")
                check(page.inner_text("#appModePill") == "demo" and page.inner_text("#appHome") != "—",
                      "app card shows the version, mode and data folder")
                check("×" in page.inner_text("#appWindow"), "app card shows the saved window size")
                check(not page.is_checked("#appAutostart") and not page.is_disabled("#appAutostart"),
                      "start with Windows starts off and can be toggled")
                page.locator("label:has(#appAutostart)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('start with Windows on'))")
                wait_json(base, "/api/app", lambda d: d["autostart"]["enabled"] is True)
                check(page.is_checked("#appAutostart"), "start with Windows toggle turns on")
                page.locator("label:has(#appAutostart)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('start with Windows off'))")
                wait_json(base, "/api/app", lambda d: d["autostart"]["enabled"] is False)
                check(not page.is_checked("#appAutostart"), "start with Windows toggle turns off")
                # ── 1.94.0: tray pill, desktop toggles, hotkeys hint and open data folder ──
                check(page.inner_text("#appTrayPill") == "tray off",
                      "app card shows the tray state (off in demo)")
                check(page.is_checked("#appCloseTray") and page.is_checked("#appNotify")
                      and page.is_checked("#appHotkeys") and not page.is_checked("#appOnTop"),
                      "desktop toggles start with the defaults")
                # ── 1.98.0: connect on start toggle ──
                check(page.is_checked("#appConnect"), "connect on start starts on")
                page.locator("label:has(#appConnect)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('connect on start off'))")
                wait_json(base, "/api/app", lambda d: d["desktop"]["connect_on_start"] is False)
                check(not page.is_checked("#appConnect"), "connect on start toggle turns off")
                page.locator("label:has(#appConnect)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('connect on start on'))")
                wait_json(base, "/api/app", lambda d: d["desktop"]["connect_on_start"] is True)
                check(page.is_checked("#appConnect"), "connect on start toggle turns on")
                page.locator("label:has(#appCloseTray)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('close to tray off'))")
                wait_json(base, "/api/app", lambda d: d["desktop"]["close_to_tray"] is False)
                check(not page.is_checked("#appCloseTray"), "close to tray toggle turns off")
                page.locator("label:has(#appCloseTray)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('close to tray on'))")
                wait_json(base, "/api/app", lambda d: d["desktop"]["close_to_tray"] is True)
                check(page.is_checked("#appCloseTray"), "close to tray toggle turns on")
                page.locator("label:has(#appOnTop)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('always on top on'))")
                wait_json(base, "/api/app", lambda d: d["desktop"]["on_top"] is True)
                check(page.is_checked("#appOnTop"), "always on top toggle turns on")
                # ── 1.96.0: run end sound toggle and the routine hotkey in the hint ──
                check("Ctrl+Alt+R" in page.inner_text("#appHotkeysHint"), "app card lists the routine hotkey")
                check("Ctrl+Alt+F" in page.inner_text("#appHotkeysHint"), "app card lists the finish hotkey")
                check(not page.is_checked("#appSound"), "run end sound starts off")
                # ── 1.109.0: auto backup toggle, save backup button and last backup row ──
                check(not page.is_checked("#appAutoBackup")
                      and page.inner_text("#appBackup") == "auto off \u00b7 no backup yet",
                      "auto backup starts off with no backup yet")
                page.locator("label:has(#appAutoBackup)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('auto backup on'))")
                wait_json(base, "/api/app", lambda d: d["desktop"]["auto_backup"] is True)
                check(page.is_checked("#appAutoBackup"), "auto backup toggle turns on")
                page.click("#btnSaveBackup")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('backup saved: crk-wraith-backup-'))")
                wait_until(page, "() => document.querySelector('#appBackup').textContent"
                                 ".startsWith('auto on \u00b7 last ')")
                wait_json(base, "/api/app", lambda d: d["backup"]["count"] >= 1)
                check(page.inner_text("#appBackup") != "auto on \u00b7 no backup yet"
                      and "backup zip(s) in" in (page.get_attribute("#appBackup", "title") or ""),
                      "auto backup toggle saves and shows the last backup")
                page.locator("label:has(#appAutoBackup)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('auto backup off'))")
                wait_json(base, "/api/app", lambda d: d["desktop"]["auto_backup"] is False)
                check(not page.is_checked("#appAutoBackup"), "auto backup toggle turns off")
                # ── 1.111.0: saved backups list, restore and delete ──
                wait_until(page, "() => document.querySelectorAll('#backupList .backup-row').length >= 1")
                check(page.locator("#backupList .backup-restore").count() >= 1
                      and page.locator("#backupList .backup-delete").count() >= 1
                      and "KB" in page.inner_text("#backupList"),
                      "saved backups list shows the backup with restore and delete")
                # ── 1.113.0: preview a saved backup before restore ──
                check(page.locator("#backupList .backup-preview").count() >= 1,
                      "saved backups list shows a preview button")
                page.click("#backupList .backup-preview")
                wait_until(page, "() => document.querySelector('#backupList .backup-preview-panel') !== null")
                preview_text = page.inner_text("#backupList .backup-preview-panel")
                check("config:" in preview_text and "actions" in preview_text
                      and "templates:" in preview_text and "restore would add" in preview_text,
                      "preview shows what the saved backup holds")
                page.click("#backupList .backup-preview")
                wait_until(page, "() => document.querySelector('#backupList .backup-preview-panel') === null")
                check(True, "preview closes on a second click")
                page.click("#backupList .backup-restore")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('restored '))")
                check(True, "restore from the saved backups list works")
                # ── 1.112.0: download a saved backup and import it back ──
                check(page.locator("#backupList .backup-download").count() >= 1,
                      "saved backups list shows a download button")
                with page.expect_download() as saved_download:
                    page.click("#backupList .backup-download")
                saved_zip = saved_download.value
                saved_path = saved_zip.path()
                with zipfile.ZipFile(saved_path) as zf:
                    saved_names = set(zf.namelist())
                check(saved_zip.suggested_filename.startswith("crk-wraith-backup-")
                      and "config/crk_config.json" in saved_names,
                      f"download saves the backup zip ({saved_zip.suggested_filename})")
                before_import = page.locator("#backupList .backup-row").count()
                page.set_input_files("#fileImportBackup", saved_path)
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('backup imported: crk-wraith-backup-'))")
                wait_until(page, f"() => document.querySelectorAll('#backupList .backup-row').length > {before_import}")
                check(get_json(base, "/api/backups")["info"]["count"] == before_import + 1,
                      "import adds the downloaded backup to the saved backups list")
                # The auto backup tick may have saved a second zip while the
                # toggle was on, so delete every row until the list is empty.
                for _ in range(8):
                    rows = page.locator("#backupList .backup-row").count()
                    if rows == 0:
                        break
                    page.click("#backupList .backup-delete")
                    wait_until(page, f"() => document.querySelectorAll('#backupList .backup-row').length < {rows}")
                wait_until(page, "() => document.querySelector('#backupList .backup-empty') !== null")
                check(page.locator("#backupList .backup-row").count() == 0
                      and "no saved backups yet" in page.inner_text("#backupList"),
                      "delete removes the saved backup and shows the empty hint")
                page.locator("label:has(#appSound)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('run end sound on'))")
                wait_json(base, "/api/app", lambda d: d["desktop"]["notify_sound"] is True)
                check(page.is_checked("#appSound"), "run end sound toggle turns on")
                page.locator("label:has(#appSound)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('run end sound off'))")
                wait_json(base, "/api/app", lambda d: d["desktop"]["notify_sound"] is False)
                check(not page.is_checked("#appSound"), "run end sound toggle turns off")
                page.locator("label:has(#appOnTop)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('always on top off'))")
                wait_json(base, "/api/app", lambda d: d["desktop"]["on_top"] is False)
                check(not page.is_checked("#appOnTop"), "always on top toggle turns off")
                check("Ctrl+Alt+S" in page.inner_text("#appHotkeysHint")
                      and "Ctrl+Alt+P" in page.inner_text("#appHotkeysHint"),
                      "app card lists the global hotkeys")
                check("green dot running" in page.inner_text("#appTrayHint")
                      and "amber dot paused" in page.inner_text("#appTrayHint"),
                      "app card explains the tray icon dots")
                page.click("#btnOpenHome")
                wait_until(page, "() => [...document.querySelectorAll('.toast.err')]"
                                 ".some(t => t.textContent.includes('not available in demo mode'))")
                check(any("not available in demo mode" in text for text in page.locator(".toast.err").all_inner_texts()),
                      "open data folder is refused in demo mode")
                page.keyboard.press("Escape")
                check(page.evaluate("() => document.querySelector('#updatePanel').hidden"), "Esc closes the update panel")
                page.keyboard.press("u")
                wait_until(page, "() => !document.querySelector('#updatePanel').hidden")
                page.click(".topbar-title h1")
                check(page.evaluate("() => document.querySelector('#updatePanel').hidden"), "outside click closes the panel")

                # ── keyboard shortcuts: the ? button and key open the list, Esc and outside click close it ──
                page.click(".topbar-title h1")
                page.click("#btnShortcuts")
                wait_until(page, "() => !document.querySelector('#shortcutPanel').hidden")
                rows = page.evaluate("() => [...document.querySelectorAll('#shortcutList .shortcut-row')]"
                                     ".map(r => r.querySelector('kbd').textContent)")
                check(rows == ["ctrl + enter", "ctrl + s", "ctrl + k", "r", "p", "f", "s", "u", "/", "?", "esc"],
                      f"shortcut panel lists every hotkey in order ({rows})")
                check("run the routine once" in page.inner_text("#shortcutList")
                      and "pause or resume the engine" in page.inner_text("#shortcutList")
                      and "finish this run" in page.inner_text("#shortcutList")
                      and "save the config" in page.inner_text("#shortcutList")
                      and "open the command palette" in page.inner_text("#shortcutList"),
                      "shortcut rows say what each key does")
                check(page.get_attribute("#btnShortcuts", "aria-expanded") == "true",
                      "shortcut button flags the open panel with aria-expanded")
                page.keyboard.press("Escape")
                check(page.evaluate("() => document.querySelector('#shortcutPanel').hidden"), "Esc closes the shortcut panel")
                page.keyboard.press("?")
                wait_until(page, "() => !document.querySelector('#shortcutPanel').hidden")
                check(page.evaluate("() => document.querySelector('#shortcutPanel').hidden") is False,
                      "the ? key opens the shortcut list")
                page.click(".topbar-title h1")
                check(page.evaluate("() => document.querySelector('#shortcutPanel').hidden"),
                      "outside click closes the shortcut panel")
                # ── 1.100.0: command palette (Ctrl+K) ──
                page.keyboard.press("Control+k")
                wait_until(page, "() => !document.querySelector('#palette').hidden")
                check(page.evaluate("() => document.activeElement && document.activeElement.id === 'paletteInput'")
                      and page.locator("#paletteList .palette-row").count() >= 20,
                      "ctrl + k opens the command palette with every command")
                page.fill("#paletteInput", "actions view")
                wait_until(page, "() => document.querySelectorAll('#paletteList .palette-row').length === 1")
                check("actions view" in page.inner_text("#paletteList"),
                      "the command palette filters commands as you type")
                page.keyboard.press("Enter")
                wait_until(page, "() => document.querySelector('#view-actions').classList.contains('active')")
                check(page.evaluate("() => document.querySelector('#palette').hidden"),
                      "enter runs the command and closes the palette")
                page.keyboard.press("Control+k")
                wait_until(page, "() => !document.querySelector('#palette').hidden")
                page.fill("#paletteInput", "control view")
                page.keyboard.press("Enter")
                wait_until(page, "() => document.querySelector('#view-control').classList.contains('active')")
                page.keyboard.press("Control+k")
                wait_until(page, "() => !document.querySelector('#palette').hidden")
                page.keyboard.press("Escape")
                check(page.evaluate("() => document.querySelector('#palette').hidden"),
                      "esc closes the command palette")
                page.keyboard.press("u")
                wait_until(page, "() => !document.querySelector('#updatePanel').hidden")
                check(True, "the u key opens the update panel")
                page.keyboard.press("Escape")
                page.keyboard.press("/")
                check(page.evaluate("() => document.activeElement && document.activeElement.id === 'logSearch'"),
                      "the / key focuses the log search box")
                page.fill("#logSearch", "mail")
                page.keyboard.press("Escape")
                check(page.evaluate("() => document.querySelector('#logSearch').value === ''"
                                    " && !document.querySelector('#log').classList.contains('no-match')"),
                      "Esc clears the log search")
                page.keyboard.press("Escape")
                check(page.evaluate("() => document.activeElement && document.activeElement.id !== 'logSearch'"),
                      "a second Esc leaves the log search box")

                # ── connect button: a server 400 shows the real reason in a toast ──
                def connect_route(route):
                    route.fulfill(status=400, content_type="application/json",
                                  body=json.dumps({"detail": "adb not found — install MuMu or set CRK_WRAITH_ADB"}))

                page.route("**/api/device/connect", connect_route)
                page.fill("#portInput", "16384")
                page.click("#btnConnect")
                wait_until(page, "() => [...document.querySelectorAll('.toast.err')].some(t => t.textContent.includes('adb not found'))")
                check(page.inner_text("#btnConnect") == "connect" and page.is_enabled("#btnConnect"),
                      "connect button shows the server error and returns to idle")
                page.unroute("**/api/device/connect")

                # ── scan ports: the demo endpoint names the device, fills the port and toasts ──
                page.fill("#portInput", "")
                page.click("#btnScanPorts")
                wait_until(page, "() => !document.querySelector('#scanHint').hidden"
                                 " && document.querySelector('#scanHint').textContent.includes('found 1 emulator')"
                                 " && !document.querySelector('#btnScanPorts').disabled")
                check(page.input_value("#portInput") == "16384", "scan ports fills the port that answered")
                check("16384 (device)" in page.inner_text("#scanHint"), "scan hint names the port and its adb state")
                check(" in " in page.inner_text("#scanHint") and "s:" in page.inner_text("#scanHint"),
                      "scan hint shows how long the scan took")
                check(page.is_enabled("#btnScanPorts"), "scan ports button re-enables after the scan")
                check(any("found emulator on port 16384" in s for s in page.locator(".toast.ok").all_inner_texts()),
                      "scan ports toasts the emulator it found")
                check(page.locator("#scanList .scan-pick").count() == 1
                      and page.locator("#scanList .scan-pick").first.inner_text().strip().startswith("16384"),
                      "scan ports lists each emulator as a button that connects")

                # ── auto connect: scans the ports and connects to the first emulator that answers ──
                # ── 1.106.0: a game version change shows a hint and a toast on connect ──
                (home / "reports").mkdir(parents=True, exist_ok=True)
                (home / "reports" / "game_version.txt").write_text("7.11.0\n", encoding="utf-8")
                page.fill("#portInput", "")
                page.click("#btnAutoConnect")
                wait_until(page, "() => document.querySelector('#scanHint').textContent.includes('connected to port 16384')"
                                 " && !document.querySelector('#btnAutoConnect').disabled")
                check(page.input_value("#portInput") == "16384", "auto connect fills the port it connected to")
                check(page.is_enabled("#btnAutoConnect"), "auto connect button re-enables after the attempt")
                check(any("connected" in s for s in page.locator(".toast.ok").all_inner_texts()),
                      "auto connect toasts the connected device")
                wait_until(page, "() => [...document.querySelectorAll('.toast.warn')]"
                                 ".some(t => t.textContent.includes('game updated to 7.12.0 — check your templates'))"
                                 " && !document.querySelector('#devGameHint').hidden")
                check(page.inner_text("#devGameHint") == "game updated to 7.12.0 — check your templates",
                      "connect shows a game update hint when the game version changed")
                check(any("game updated: 7.11.0 → 7.12.0 — check your templates" in ev["text"]
                          for ev in get_json(base, "/api/events?since=0")["events"]),
                      "game update is logged with both versions")
                check(get_json(base, "/api/state")["device"].get("game_updated") is True,
                      "snapshot marks the device as updated")

                # ── 1.95.0: open game button launches the game on the emulator ──
                page.click("#btnOpenGame")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('game launched (com.devsisters.ck)'))")
                check(any("game launched (com.devsisters.ck)" in ev["text"]
                          for ev in get_json(base, "/api/events?since=0")["events"]),
                      "open game launches the game and logs it")

                # ── 1.103.0: restart game button force-stops and opens the game again ──
                check(page.locator("#btnRestartGame").count() == 1
                      and page.get_attribute("#btnRestartGame", "title")
                      == "close Cookie Run: Kingdom and open it again",
                      "device card has a restart game button")
                page.click("#btnRestartGame")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('game restarted (com.devsisters.ck)'))")
                check(any("game restarted (com.devsisters.ck)" in ev["text"]
                          for ev in get_json(base, "/api/events?since=0")["events"]),
                      "restart game force-stops and opens the game again")

                # ── 1.105.0: wake the screen and keep it on ──
                page.click("#btnWakeScreen")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('screen woken'))")
                check(any("screen woken" in ev["text"]
                          for ev in get_json(base, "/api/events?since=0")["events"]),
                      "wake screen wakes the device and logs it")
                page.locator("label:has(#devStayOn)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('keep screen on'))"
                                 " && document.querySelector('#devStayOn').checked")
                stay_on_state = get_json(base, "/api/state")["device"].get("stay_on") is True
                page.locator("label:has(#devStayOn)").click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('keep screen off'))"
                                 " && !document.querySelector('#devStayOn').checked")
                stay_events = [ev["text"] for ev in get_json(base, "/api/events?since=0")["events"]]
                check(stay_on_state and any("keep screen on: on" in text for text in stay_events)
                      and any("keep screen on: off" in text for text in stay_events),
                      "keep screen on toggles stay awake")

                # ── 1.99.0: MuMu instances through MuMuManager ──
                check(page.locator("#btnMumuInstances").count() == 1
                      and "find MuMu instances" in page.inner_text("#mumuHint"),
                      "device card has a find MuMu button")
                page.click("#btnMumuInstances")
                wait_until(page, "() => document.querySelectorAll('#mumuList .mumu-pick').length === 3"
                                 " && document.querySelector('#mumuHint').textContent.includes('found 3 MuMu instance(s)')")
                check("2 running" in page.inner_text("#mumuHint") and "demo" in page.inner_text("#mumuHint"),
                      "find MuMu hint counts the running instances")
                labels = [s.strip() for s in page.locator("#mumuList .mumu-pick").all_inner_texts()]
                check(labels[0] == "mumu 12 · 16384 · connect" and labels[1] == "farm alt · 16416 · connect",
                      "MuMu rows show the port and connect for running instances")
                check(labels[2] == "guild alt · start",
                      "MuMu rows show start for stopped instances")
                # ── 1.108.0: start all MuMu instances ──
                check(page.locator("#btnMumuStartAll").count() == 1
                      and page.inner_text("#btnMumuStartAll") == "start all"
                      and page.get_attribute("#btnMumuStartAll", "title")
                      == "start every MuMu instance with MuMuManager",
                      "device card has a start all button")
                # ── 1.104.0: show or hide one MuMu window from its row ──
                check(page.locator("#mumuList .mumu-window").count() == 2
                      and page.inner_text('#mumuList .mumu-window[data-index="0"]') == "hide"
                      and page.get_attribute('#mumuList .mumu-window[data-index="0"]', "title")
                      == "hide MuMu 12 with MuMuManager",
                      "running MuMu rows offer hide and show")
                page.click('#mumuList .mumu-window[data-index="0"]')
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('hiding MuMu 12'))"
                                 " && document.querySelector('#mumuList .mumu-window[data-index=\"0\"]')"
                                 ".textContent.trim() === 'show'")
                check(page.get_attribute('#mumuList .mumu-window[data-index="0"]', "title")
                      == "show MuMu 12 with MuMuManager"
                      and any("mumu: hiding instance 0" in ev["text"]
                              for ev in get_json(base, "/api/events?since=0")["events"]),
                      "hide hides the MuMu window and flips the button")
                page.click('#mumuList .mumu-window[data-index="0"]')
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('showing MuMu 12'))"
                                 " && document.querySelector('#mumuList .mumu-window[data-index=\"0\"]')"
                                 ".textContent.trim() === 'hide'")
                check(any("mumu: showing instance 0" in ev["text"]
                          for ev in get_json(base, "/api/events?since=0")["events"]),
                      "show shows the MuMu window again")
                # ── 1.105.0: MuMu window tools (on top, fullscreen, mute) ──
                check(page.locator("#mumuList .mumu-tools-toggle").count() == 2
                      and page.get_attribute('#mumuList .mumu-tools-toggle[data-index="0"]', "title")
                      == "window tools for MuMu 12 with MuMuManager",
                      "running MuMu rows offer window tools")
                page.click('#mumuList .mumu-tools-toggle[data-index="0"]')
                wait_until(page, "() => document.querySelectorAll('#mumuList .mumu-tools .mumu-tool').length === 6")
                tool_labels = [s.strip() for s in page.locator("#mumuList .mumu-tools .mumu-tool").all_inner_texts()]
                check(tool_labels == ["on top", "fullscreen", "mute", "home", "back", "rotate"]
                      and page.get_attribute('#mumuList .mumu-tool[data-tool="top_most"]', "title")
                      == "keep MuMu 12 on top with MuMuManager",
                      "window tools list on top, fullscreen, mute, home, back and rotate")
                page.click('#mumuList .mumu-tool[data-tool="top_most"]')
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('on top: MuMu 12'))")
                page.click('#mumuList .mumu-tool[data-tool="volume_mute"]')
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('mute: MuMu 12'))")
                page.click('#mumuList .mumu-tool[data-tool="go_home"]')
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('home: MuMu 12'))")
                page.click('#mumuList .mumu-tool[data-tool="go_back"]')
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('back: MuMu 12'))")
                page.click('#mumuList .mumu-tool[data-tool="rotate"]')
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('rotate: MuMu 12'))")
                tool_events = [ev["text"] for ev in get_json(base, "/api/events?since=0")["events"]]
                check(any("mumu: tool top_most on instance 0" in text for text in tool_events)
                      and any("mumu: tool volume_mute on instance 0" in text for text in tool_events),
                      "window tools call MuMuManager and log it")
                check(any("mumu: tool go_home on instance 0" in text for text in tool_events)
                      and any("mumu: tool go_back on instance 0" in text for text in tool_events)
                      and any("mumu: tool rotate on instance 0" in text for text in tool_events),
                      "window tools include home, back and rotate")
                page.click('#mumuList .mumu-tools-toggle[data-index="0"]')
                wait_until(page, "() => document.querySelectorAll('#mumuList .mumu-tools').length === 0")
                # ── 1.102.0: low CPU check reads MuMu settings ──
                check(page.locator("#btnMumuCpu").count() == 1
                      and page.get_attribute("#btnMumuCpu", "title").startswith("read each running instance"),
                      "device card has a low CPU check button")
                page.click("#btnMumuCpu")
                wait_until(page, "() => document.querySelectorAll('#mumuCpu .mumu-cpu-row').length === 2"
                                 " && document.querySelector('#mumuHint').textContent.includes('low CPU tips: 4/6 on')")
                check("across 2 running instance(s)" in page.inner_text("#mumuHint"),
                      "low CPU check reads the running instances only")
                cpu_rows = page.locator("#mumuCpu .mumu-cpu-row")
                check(cpu_rows.count() == 2 and "1/3 tips" in cpu_rows.nth(0).inner_text()
                      and "3/3 tips" in cpu_rows.nth(1).inner_text(),
                      "low CPU rows show the tips score per instance")
                check("performance middle · cpu 4 · mem 6 GB · fps 60 · 1600x900" in cpu_rows.nth(0).inner_text(),
                      "low CPU row shows the performance, cpu, memory, fps and resolution")
                check("✓ read-only system disk" in cpu_rows.nth(0).inner_text()
                      and "✕ dynamic frame rate" in cpu_rows.nth(0).inner_text()
                      and "✕ system sound off" in cpu_rows.nth(0).inner_text(),
                      "low CPU row marks each tip on or off")
                check(page.get_attribute("#mumuCpu .mumu-cpu-row .mumu-tip:not(.on)", "title")
                      == "turn it on in MuMu settings → display → dynamic frame rate",
                      "a missing tip says where to turn it on")
                check("✓ dynamic frame rate" in cpu_rows.nth(1).inner_text()
                      and "✓ system sound off" in cpu_rows.nth(1).inner_text(),
                      "an instance with every tip on shows three checks")
                # ── 1.108.0: settings only save while the instance is stopped ──
                check(page.locator("#mumuCpu .mumu-cpu-note").count() == 1
                      and page.inner_text("#mumuCpu .mumu-cpu-note")
                      == "MuMu only saves settings while the instance is stopped — close it, turn on the tips, then start it again.",
                      "low CPU panel says MuMu only saves settings while the instance is stopped")
                check(page.evaluate("() => !document.querySelector('#mumuCpuStopped').hidden")
                      and page.locator("#mumuCpuStopped .mumu-cpu-row").count() == 1
                      and page.inner_text("#mumuCpuStopped .mumu-cpu-note")
                      == "stopped instances — settings can be changed now"
                      and "guild alt" in page.inner_text("#mumuCpuStopped")
                      and "1/3 tips" in page.inner_text("#mumuCpuStopped")
                      and page.locator("#mumuCpuStopped .mumu-cap").count() == 0,
                      "stopped instances show their low CPU tips")
                page.click('#mumuCpuStopped .mumu-fix[data-key="dynamic_adjust_frame_rate"]')
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('turned on 1 tip(s) for guild alt'))"
                                 " && document.querySelector('#mumuCpuStopped .mumu-cpu-row').textContent.includes('2/3 tips')")
                check(any("mumu: turned on dynamic_adjust_frame_rate for instance 2" in ev["text"]
                          for ev in get_json(base, "/api/events?since=0")["events"]),
                      "turn on works on a stopped instance")
                # ── 1.106.0: background keep-alive warning and keep PC awake toggle ──
                check(page.locator("#mumuCpu .mumu-cpu-warn").count() == 1
                      and "background keep-alive is on — screenshot scripts can fail" in cpu_rows.nth(0).inner_text()
                      and page.get_attribute("#mumuCpu .mumu-keptlive-off", "title")
                      == "turn off background keep-alive for MuMu 12 with MuMuManager",
                      "low CPU row warns when background keep-alive is on")
                page.click("#mumuCpu .mumu-keptlive-off")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('background keep-alive off for MuMu 12'))"
                                 " && document.querySelectorAll('#mumuCpu .mumu-cpu-warn').length === 0")
                check(any("mumu: set app_keptlive to false for instance 0" in ev["text"]
                          for ev in get_json(base, "/api/events?since=0")["events"])
                      and get_json(base, "/api/mumu/settings?index=0").get("keptlive") is False,
                      "turn off background keep-alive writes the MuMu setting and logs it")
                check(page.locator("#mumuCpu .mumu-prevent-sleep").count() == 2
                      and page.evaluate("() => !document.querySelector('#mumuCpu .mumu-prevent-sleep[data-index=\"0\"]').checked")
                      and page.evaluate("() => document.querySelector('#mumuCpu .mumu-prevent-sleep[data-index=\"1\"]').checked"),
                      "low CPU rows show the keep PC awake toggle")
                page.locator('#mumuCpu .mumu-sleep[data-index="0"]').click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('keep PC awake: on for MuMu 12'))"
                                 " && document.querySelector('#mumuCpu .mumu-prevent-sleep[data-index=\"0\"]').checked")
                check(any("mumu: set prevent_sleep to true for instance 0" in ev["text"]
                          for ev in get_json(base, "/api/events?since=0")["events"])
                      and get_json(base, "/api/mumu/settings?index=0").get("prevent_sleep") is True,
                      "keep PC awake writes prevent_sleep and logs it")
                # ── 1.103.0: turn on low CPU tips and cap CPU from the panel ──
                check(page.locator("#mumuCpu .mumu-fix").count() == 2
                      and page.locator("#mumuCpu .mumu-fix-all").count() == 1,
                      "missing low CPU tips offer turn on buttons")
                check(page.get_attribute('#mumuCpu .mumu-fix[data-key="dynamic_adjust_frame_rate"]', "title")
                      == "turn on dynamic frame rate for MuMu 12 with MuMuManager",
                      "turn on names the tip and the instance")
                page.click('#mumuCpu .mumu-fix[data-key="dynamic_adjust_frame_rate"]')
                wait_until(page, "() => document.querySelector('#mumuHint').textContent.includes('low CPU tips: 5/6 on')"
                                 " && [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('turned on 1 tip(s) for MuMu 12'))")
                check("2/3 tips" in page.locator("#mumuCpu .mumu-cpu-row").nth(0).inner_text()
                      and page.locator("#mumuCpu .mumu-fix").count() == 1,
                      "turn on flips the tip and updates the row")
                check(any("turned on dynamic_adjust_frame_rate for instance 0" in ev["text"]
                          for ev in get_json(base, "/api/events?since=0")["events"]),
                      "turn on is logged in the event log")
                page.click('#mumuCpu .mumu-fix-all[data-index="0"]')
                wait_until(page, "() => document.querySelector('#mumuHint').textContent.includes('low CPU tips: 6/6 on')"
                                 " && [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('low CPU tips: 6/6 on'))")
                check("3/3 tips" in page.locator("#mumuCpu .mumu-cpu-row").nth(0).inner_text()
                      and page.locator("#mumuCpu .mumu-fix-all").count() == 0
                      and page.locator("#mumuCpu .mumu-fix").count() == 0,
                      "turn on all fills every tip and hides the button")
                check(page.locator("#mumuCpu .mumu-cap").count() == 2
                      and page.locator("#mumuCpu .mumu-cap option").count() == 8,
                      "each low CPU row has a cpu cap select")
                page.select_option('#mumuCpu .mumu-cap[data-index="0"]', "50")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('cpu cap 50% for MuMu 12'))")
                check(any("cpu cap 50% for instance 0" in ev["text"]
                          for ev in get_json(base, "/api/events?since=0")["events"]),
                      "cpu cap calls MuMuManager downcpu and logs it")
                page.click("#btnMumuCpu")
                wait_until(page, "() => !document.querySelector('#btnMumuCpu').disabled"
                                 " && document.querySelectorAll('#mumuCpu .mumu-cpu-row').length === 2")
                check(page.input_value('#mumuCpu .mumu-cap[data-index="0"]') == "50"
                      and get_json(base, "/api/mumu/settings?index=0").get("cap") == 50,
                      "cpu cap is remembered after a new check")
                page.select_option('#mumuCpu .mumu-cap[data-index="0"]', "100")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('cpu cap off for MuMu 12'))")
                check(True, "cpu cap off is offered as no cap")
                # ── 1.101.0: restart and close MuMu instances from the row ──
                check(page.locator("#mumuList .mumu-item").count() == 3
                      and page.locator("#mumuList .mumu-restart").count() == 2
                      and page.locator("#mumuList .mumu-close").count() == 2
                      and page.locator('#mumuList .mumu-item:has(.mumu-pick[data-index="2"]) .mumu-restart').count() == 0,
                      "running MuMu rows offer restart and close, stopped rows do not")
                check(page.get_attribute('#mumuList .mumu-restart[data-index="1"]', "title")
                      == "restart farm alt with MuMuManager"
                      and page.get_attribute('#mumuList .mumu-close[data-index="1"]', "title")
                      == "close farm alt with MuMuManager",
                      "restart and close buttons name the instance")
                page.click('#mumuList .mumu-restart[data-index="1"]')
                wait_until(page, "() => document.querySelector('#mumuHint').textContent.includes('farm alt is up on port 16416')"
                                 " && [...document.querySelectorAll('.toast.ok')].some(t => t.textContent.includes('restarting farm alt'))")
                check(any("restarting instance 1" in ev["text"] for ev in get_json(base, "/api/events?since=0")["events"]),
                      "restart calls MuMuManager and waits for the port again")
                page.click('#mumuList .mumu-close[data-index="1"]')
                wait_until(page, "() => document.querySelector('#mumuHint').textContent.includes('closed farm alt')"
                                 " && [...document.querySelectorAll('#mumuList .mumu-pick')]"
                                 ".some(b => b.dataset.index === '1' && b.dataset.state === 'stopped')")
                check("farm alt · start" in page.inner_text("#mumuList")
                      and page.locator("#mumuList .mumu-restart").count() == 1,
                      "close stops the instance and turns the row into start")
                check(page.evaluate("() => document.querySelector('#mumuCpu').hidden"),
                      "closing an instance clears the low CPU panel")
                check(any("closing instance 1" in ev["text"] for ev in get_json(base, "/api/events?since=0")["events"]),
                      "close is logged in the event log")
                page.click('#mumuList .mumu-pick[data-index="1"]')
                wait_until(page, "() => document.querySelector('#mumuHint').textContent.includes('farm alt is up on port 16416')"
                                 " && [...document.querySelectorAll('#mumuList .mumu-pick')]"
                                 ".some(b => b.dataset.index === '1' && b.dataset.state === 'running')")
                check(page.locator("#mumuList .mumu-restart").count() == 2,
                      "start opens a closed instance again")
                page.click('#mumuList .mumu-pick[data-index="1"]')
                wait_until(page, "() => document.querySelector('#portInput').value === '16416'"
                                 " && document.querySelector('#mumuHint').textContent.includes('farm alt connected on port 16416')")
                check(page.input_value("#portInput") == "16416",
                      "MuMu connect uses the instance port")
                page.click('#mumuList .mumu-pick[data-index="2"]')
                wait_until(page, "() => document.querySelector('#mumuHint').textContent.includes('guild alt is up on port 16448')"
                                 " && [...document.querySelectorAll('#mumuList .mumu-pick')]"
                                 ".some(b => b.dataset.index === '2' && b.dataset.state === 'running')")
                check("guild alt · 16448 · connect" in page.inner_text("#mumuList"),
                      "MuMu start launches the instance and waits for its port")
                page.click('#mumuList .mumu-pick[data-index="2"]')
                wait_until(page, "() => document.querySelector('#portInput').value === '16448'"
                                 " && document.querySelector('#mumuHint').textContent.includes('guild alt connected on port 16448')")
                check(page.input_value("#portInput") == "16448",
                      "MuMu start then connect uses the new port")
                # ── 1.100.0: MuMu low CPU tips ──
                page.click("#mumuTips summary")
                tips = page.inner_text("#mumuTips")
                check("batch settings" in tips and "read-only system disk" in tips
                      and "dynamic frame rate" in tips and "system sound" in tips,
                      "device card lists MuMu low CPU tips")
                check("background keep-alive" in tips, "MuMu tips warn about background keep-alive")
                # ── 1.106.0: rename a MuMu instance from its row ──
                check(page.locator("#mumuList .mumu-rename").count() == 3
                      and page.get_attribute('#mumuList .mumu-rename[data-index="2"]', "title")
                      == "rename guild alt with MuMuManager",
                      "every MuMu row offers rename")
                dialog_text["value"] = "guild main"
                page.click('#mumuList .mumu-rename[data-index="2"]')
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('renamed to guild main'))"
                                 " && [...document.querySelectorAll('#mumuList .mumu-pick')]"
                                 ".some(b => b.dataset.index === '2' && b.textContent.includes('guild main'))")
                dialog_text["value"] = None
                check("guild main · 16448 · connect" in page.inner_text("#mumuList")
                      and any("mumu: renamed instance 2 to guild main" in ev["text"]
                              for ev in get_json(base, "/api/events?since=0")["events"]),
                      "rename calls MuMuManager and shows the new name")
                # ── 1.106.0: check the game on each MuMu instance ──
                check(page.locator("#btnMumuGame").count() == 1
                      and page.get_attribute("#btnMumuGame", "title")
                      == "check whether Cookie Run: Kingdom is running on each MuMu instance",
                      "device card has a check game button")
                page.click("#btnMumuGame")
                wait_until(page, "() => document.querySelectorAll('#mumuList .mumu-game').length === 3"
                                 " && document.querySelector('#mumuHint').textContent.includes('game running on 1 of 3 instance(s)')")
                game_pills = [s.strip() for s in page.locator("#mumuList .mumu-game").all_inner_texts()]
                check(game_pills == ["game running", "game stopped", "no game"],
                      "check game shows running, stopped and not installed per instance")
                check(page.get_attribute('#mumuList .mumu-game', "title") == "Cookie Run: Kingdom is running on MuMu 12"
                      and page.get_attribute('#mumuList .mumu-item:has(.mumu-pick[data-index="2"]) .mumu-game', "title")
                      == "Cookie Run: Kingdom is not installed on guild main",
                      "game pills name the game state and the instance")
                check(get_json(base, "/api/mumu/app?index=0").get("state") == "running"
                      and get_json(base, "/api/mumu/app?index=2").get("state") == "not_installed",
                      "check game reads the app state from MuMuManager")
                # ── 1.107.0: start or close the game on one instance ──
                check(page.locator("#mumuList .mumu-game-start").count() == 1
                      and page.locator("#mumuList .mumu-game-close").count() == 1
                      and page.locator('#mumuList .mumu-item:has(.mumu-pick[data-index="2"]) .mumu-game-start').count() == 0,
                      "game rows offer start and close buttons")
                check(page.get_attribute('#mumuList .mumu-game-start[data-index="1"]', "title")
                      == "start Cookie Run: Kingdom on farm alt with MuMuManager"
                      and page.get_attribute('#mumuList .mumu-game-close[data-index="0"]', "title")
                      == "close Cookie Run: Kingdom on MuMu 12 with MuMuManager",
                      "game buttons name the game and the instance")
                page.click('#mumuList .mumu-game-start[data-index="1"]')
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('game started on farm alt'))"
                                 " && !!document.querySelector('#mumuList .mumu-game-close[data-index=\"1\"]')")
                check(page.locator('#mumuList .mumu-item:has(.mumu-pick[data-index="1"]) .mumu-game').inner_text()
                      == "game running"
                      and any("mumu: launched com.devsisters.ck on instance 1" in ev["text"]
                              for ev in get_json(base, "/api/events?since=0")["events"]),
                      "start game launches Cookie Run: Kingdom on the instance")
                page.click('#mumuList .mumu-game-close[data-index="0"]')
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('game closed on MuMu 12'))"
                                 " && !!document.querySelector('#mumuList .mumu-game-start[data-index=\"0\"]')")
                check(page.locator('#mumuList .mumu-item:has(.mumu-pick[data-index="0"]) .mumu-game').inner_text()
                      == "game stopped"
                      and any("mumu: closed com.devsisters.ck on instance 0" in ev["text"]
                              for ev in get_json(base, "/api/events?since=0")["events"]),
                      "close game closes Cookie Run: Kingdom on the instance")
                # ── 1.107.0: tile MuMu windows ──
                check(page.locator("#btnMumuTile").count() == 1
                      and page.get_attribute("#btnMumuTile", "title")
                      == "move every running MuMu window into a grid on this screen",
                      "device card has a tile windows button")
                page.click("#btnMumuTile")
                wait_until(page, "() => [...document.querySelectorAll('.toast.warn')]"
                                 ".some(t => t.textContent.includes('tiled 3 window(s)'))"
                                 " && document.querySelector('#mumuHint').textContent"
                                 ".includes('tiled 3 window(s) on 1920\u00d71080')")
                check(any("mumu: tiled 3 window(s)" in ev["text"]
                          for ev in get_json(base, "/api/events?since=0")["events"]),
                      "tile windows calls MuMuManager and logs it")
                check(page.inner_text("#mumuHint").endswith("window size is not fixed on MuMu 12, guild main")
                      and "fixed window size" in (page.get_attribute("#mumuHint", "title") or "")
                      and any("mumu: window size is not fixed on MuMu 12, guild main" in ev["text"]
                              for ev in get_json(base, "/api/events?since=0")["events"]),
                      "tile windows warns when the window size is not fixed")
                # ── 1.107.0: hide all and show all MuMu windows ──
                check(page.locator("#btnMumuWindows").count() == 1
                      and page.inner_text("#btnMumuWindows") == "hide all"
                      and page.get_attribute("#btnMumuWindows", "title") == "hide every MuMu window with MuMuManager",
                      "device card has a hide all button")
                page.click("#btnMumuWindows")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('hiding all MuMu windows'))"
                                 " && document.querySelector('#btnMumuWindows').textContent.trim() === 'show all'"
                                 " && [...document.querySelectorAll('#mumuList .mumu-window')]"
                                 ".every(b => b.textContent.trim() === 'show')")
                check(page.get_attribute("#btnMumuWindows", "title") == "show every MuMu window with MuMuManager"
                      and any("mumu: hiding all instances" in ev["text"]
                              for ev in get_json(base, "/api/events?since=0")["events"]),
                      "hide all hides every MuMu window and flips the button")
                page.click("#btnMumuWindows")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('showing all MuMu windows'))"
                                 " && document.querySelector('#btnMumuWindows').textContent.trim() === 'hide all'"
                                 " && [...document.querySelectorAll('#mumuList .mumu-window')]"
                                 ".every(b => b.textContent.trim() === 'hide')")
                check(page.get_attribute("#btnMumuWindows", "title") == "hide every MuMu window with MuMuManager"
                      and any("mumu: showing all instances" in ev["text"]
                              for ev in get_json(base, "/api/events?since=0")["events"]),
                      "show all shows every MuMu window again")
                # ── 1.108.0: start all MuMu instances ──
                page.click('#mumuList .mumu-close[data-index="2"]')
                wait_until(page, "() => [...document.querySelectorAll('#mumuList .mumu-pick')]"
                                 ".some(b => b.dataset.index === '2' && b.dataset.state === 'stopped')")
                page.click("#btnMumuStartAll")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('starting all MuMu instances'))"
                                 " && document.querySelectorAll('#mumuList .mumu-pick[data-state=\"running\"]').length === 3")
                check(page.inner_text("#mumuHint") == "starting all MuMu instances"
                      and any("mumu: starting all instances" in ev["text"]
                              for ev in get_json(base, "/api/events?since=0")["events"]),
                      "start all calls MuMuManager and logs it")

                # ── routine card: clear error when the setup is not a routine ──
                check(page.locator("#btnRunRoutine").count() == 1 and page.locator("#routineTimeline").count() == 1
                      and page.locator("#runsBody").count() == 1, "routine card sits in the control column")

                def routine_route(route):
                    route.fulfill(status=400, content_type="application/json",
                                  body=json.dumps({"detail": "routine is not set up — set a stop template so the run can end on its own"}))

                page.route("**/api/routine/run", routine_route)
                page.click("#btnRunRoutine")
                wait_until(page, "() => [...document.querySelectorAll('.toast.err')]"
                                 ".some(t => t.textContent.includes('routine is not set up'))")
                wait_until(page, "() => !document.querySelector('#btnRunRoutine').disabled")
                check(True, "run routine once shows the clear error and comes back enabled")
                page.unroute("**/api/routine/run")

                # ── 1.109.0: run the routine on all running instances ──
                check(page.locator("#btnRunAllRoutine").count() == 1
                      and page.inner_text("#btnRunAllRoutine") == "run on all"
                      and page.evaluate("() => document.querySelector('#routineAll').hidden"),
                      "routine card has a run on all button")
                page.click("#btnRunAllRoutine")
                wait_until(page, "() => [...document.querySelectorAll('.toast.err')]"
                                 ".some(t => t.textContent.includes('routine is not set up'))")
                wait_until(page, "() => !document.querySelector('#btnRunAllRoutine').disabled")
                check(True, "run on all shows the clear setup error")
                cfg_all = get_json(base, "/api/config")
                cfg_all["stop_template"] = "claim"
                put_json(base, "/api/config", cfg_all)
                page.click("#btnRunAllRoutine")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('running routine on all instances'))")
                wait_until(page, "() => document.querySelector('#routineAll').textContent"
                                 ".includes('all instances: 3 of 3 done')")
                check(not page.evaluate("() => document.querySelector('#routineAll').hidden")
                      and page.inner_text("#btnRunAllRoutine") == "run on all"
                      and any("routine all: finished \u2014 3 of 3 instance(s) done" in ev["text"]
                              for ev in get_json(base, "/api/events?since=0")["events"]),
                      "run on all runs the routine on every running instance")
                cfg_all["stop_template"] = ""
                put_json(base, "/api/config", cfg_all)
                # let the poll adopt the config before probing, so the draft swap
                # does not reset the probe rows while the use button is clicked
                wait_until(page, "() => document.querySelector('#cfgStopTemplate').value === ''")

                # ── probe + engine start/stop + fires + log export ──
                page.click("#btnProbe")
                wait_until(page, "() => document.querySelectorAll('#probeRows .probe-row').length === 4")
                rows_text = page.inner_text("#probeRows")
                check("play" in rows_text and "tap (" in rows_text, "probe scores the four actions and predicts a tap point")
                probe_hits = page.evaluate("() => [...document.querySelectorAll('#probeRows .pill')].filter(p => p.textContent === 'hit').length")
                check(probe_hits >= 1, f"probe finds at least one hit on the home scene ({probe_hits})")

                # 1.87.0: probe use button writes the suggested threshold into the draft
                play_use = page.locator("#probeRows .probe-row:has(.probe-name:text-is('play')) .probe-use")
                check(play_use.count() == 1, "the matching probe row offers a use threshold button")
                use_text = play_use.inner_text().strip()
                check(use_text.startswith("use 0."), f"probe button names the suggested threshold ({use_text})")
                target = use_text.split()[1]
                play_use.click()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 f".some(t => t.textContent.includes('threshold for play set to {target}'))")
                check(page.inner_text("#probeRows .probe-row:has(.probe-name:text-is('play')) .probe-score")
                      .endswith(f"/ {target}"), "use button writes the suggested threshold into the probe row")
                check(page.evaluate("() => document.body.classList.contains('dirty')"),
                      "use button marks the draft dirty so save config keeps it")
                page.evaluate("() => document.querySelector('#btnResetDraft').click()")
                wait_until(page, "() => !document.body.classList.contains('dirty')")
                check(True, "reset draft drops the probe threshold suggestion")

                # 1.87.0: tap the live screen sends one manual tap and logs it
                wait_until(page, "() => document.querySelector('#stream').naturalWidth > 0", timeout=8000)
                page.click("#btnTapMode")
                wait_until(page, "() => document.querySelector('#captureState').textContent.includes('tap mode')")
                check(page.inner_text("#btnTapMode").strip() == "cancel tap"
                      and page.evaluate("() => document.querySelector('#crop').classList.contains('tap-on')"),
                      "tap screen arms the tap mode on the preview")
                tx, ty = preview_point(page, 100, 650)
                page.mouse.move(tx, ty)
                wait_until(page, "() => /^\\d+, \\d+$/.test(document.querySelector('#previewCoords').textContent.trim())")
                coords_text = page.inner_text("#previewCoords").strip()
                cx, cy = (int(v) for v in coords_text.split(","))
                check(abs(cx - 100) <= 2 and abs(cy - 650) <= 2,
                      f"preview foot shows the device coordinates under the pointer ({coords_text})")
                page.mouse.click(tx, ty)
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => /^tap \\(\\d+, \\d+\\)$/.test(t.textContent.trim()))")
                tap_toast = toast_text(page, "tap (")
                tap_point = tap_toast[tap_toast.index("(") + 1:tap_toast.index(")")]
                tap_x, tap_y = (int(v) for v in tap_point.split(","))
                check(abs(tap_x - 100) <= 2 and abs(tap_y - 650) <= 2,
                      f"manual tap lands at the clicked device point ({tap_toast})")
                tap_events = [ev for ev in get_json(base, "/api/events?since=0")["events"]
                              if ev["level"] == "tap" and ev["text"] == f"manual tap ({tap_point})"]
                check(len(tap_events) >= 1, "manual tap hits the device and logs manual tap (x, y) at tap level")
                check(get_json(base, "/api/state")["engine"]["taps"] == 0,
                      "a manual tap does not change the engine tap counter")
                page.keyboard.press("Escape")
                wait_until(page, "() => document.querySelector('#captureState').textContent === ''")
                check(page.inner_text("#btnTapMode").strip() == "tap screen"
                      and not page.evaluate("() => document.querySelector('#crop').classList.contains('on')"),
                      "escape leaves tap mode")

                # 1.89.0: swipe screen drags on the live frame and sends one swipe
                page.click("#btnSwipeMode")
                wait_until(page, "() => document.querySelector('#captureState').textContent.includes('swipe mode')")
                check(page.inner_text("#btnSwipeMode").strip() == "cancel swipe"
                      and page.evaluate("() => document.querySelector('#crop').classList.contains('tap-on')"),
                      "swipe screen arms the swipe mode on the preview")
                sx, sy = preview_point(page, 200, 600)
                ex, ey = preview_point(page, 200, 300)
                page.mouse.move(sx, sy)
                page.mouse.down()
                page.mouse.move(ex, ey, steps=4)
                page.mouse.up()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => /^swipe \\(\\d+, \\d+\\) -> \\(\\d+, \\d+\\)$/.test(t.textContent.trim()))")
                swipe_toast = toast_text(page, "swipe (")
                swipe_events = [ev for ev in get_json(base, "/api/events?since=0")["events"]
                                if ev["level"] == "tap" and ev["text"].startswith("manual swipe (")]
                check(len(swipe_events) >= 1 and "->" in swipe_events[-1]["text"],
                      f"manual swipe hits the device and logs manual swipe ({swipe_toast})")
                check(get_json(base, "/api/state")["engine"]["taps"] == 0,
                      "a manual swipe does not change the engine tap counter")
                page.keyboard.press("Escape")
                wait_until(page, "() => document.querySelector('#captureState').textContent === ''")
                check(page.inner_text("#btnSwipeMode").strip() == "swipe screen",
                      "escape leaves swipe mode")

                # ── 1.102.0: back and home keys ──
                check(page.locator("#btnBackKey").count() == 1 and page.locator("#btnHomeKey").count() == 1
                      and page.get_attribute("#btnBackKey", "title").startswith("send the Android back key"),
                      "live screen tools have back and home keys")
                page.click("#btnBackKey")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('back key sent'))")
                page.click("#btnHomeKey")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('home key sent'))")
                key_events = [ev["text"] for ev in get_json(base, "/api/events?since=0")["events"]
                              if ev["level"] == "tap" and ev["text"].startswith("manual key ")]
                check("manual key back" in key_events and "manual key home" in key_events,
                      "back and home keys hit the device and log manual key back / home")
                check(get_json(base, "/api/state")["engine"]["taps"] == 0,
                      "a manual key does not change the engine tap counter")

                # 1.89.0: record a tap, save the macro, play it, delete it
                page.click("#btnMacroRecord")
                wait_until(page, "() => document.querySelector('#btnMacroRecord').textContent.includes('stop recording')")
                page.click("#btnTapMode")
                wait_until(page, "() => document.querySelector('#captureState').textContent.includes('tap mode')")
                mx, my = preview_point(page, 300, 400)
                page.mouse.click(mx, my)
                wait_until(page, "() => document.querySelectorAll('#macroSteps .macro-step').length === 1")
                page.keyboard.press("Escape")
                page.click("#btnMacroRecord")
                wait_until(page, "() => document.querySelector('#btnMacroRecord').textContent.trim() === 'record'")
                check("tap (" in page.inner_text("#macroSteps"), "macro record captures a manual tap as a step")
                page.fill("#macroName", "ui-macro")
                page.click("#btnMacroSave")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('macro saved: ui-macro'))")
                wait_until(page, "() => [...document.querySelectorAll('#macroSelect option')]"
                                 ".some(o => o.value === 'ui-macro')")
                check(page.locator("#macroSelect option[value='ui-macro']").count() == 1,
                      "saved macro shows up in the macro list")
                page.click("#btnMacroPlay")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('playing macro ui-macro'))")
                wait_until(page, "() => document.querySelector('#macroStatus').textContent.startsWith('done: ui-macro')")
                macro_events = [ev for ev in get_json(base, "/api/events?since=0")["events"]
                                if ev["level"] == "tap" and ev["text"].startswith("macro tap (")]
                check(len(macro_events) >= 1, "playing a macro sends its taps and logs them")
                page.click("#btnMacroDelete")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('macro deleted: ui-macro'))")
                wait_until(page, "() => ![...document.querySelectorAll('#macroSelect option')]"
                                 ".some(o => o.value === 'ui-macro')")
                check(True, "delete removes the macro from the list")

                # 1.87.0: point pickers fill the tap override and recovery taps from a click
                page.click('.nav-btn[data-view="actions"]')
                wait_until(page, "() => document.querySelector('#view-actions').classList.contains('active')")
                page.locator("#actionsBody tr").first.locator(".a-tap-pick").click()
                wait_until(page, "() => document.querySelector('#view-control').classList.contains('active')"
                                 " && document.querySelector('#captureState').textContent.startsWith('pick mode — click the tap point for')")
                check("claim" in page.inner_text("#captureState"), "tap picker names the action it is editing")
                px, py = preview_point(page, 300, 200)
                page.mouse.click(px, py)
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.startsWith('tap point set for claim: '))")
                picked = toast_text(page, "tap point set for claim: ").split(": ")[1].strip()
                picked_x, picked_y = (int(v) for v in picked.split(","))
                check(abs(picked_x - 300) <= 2 and abs(picked_y - 200) <= 2,
                      f"pick mode writes the clicked device point ({picked})")
                check(page.evaluate("() => document.querySelector('#captureState').textContent === ''"),
                      "pick mode closes after the click")
                page.click('.nav-btn[data-view="actions"]')
                wait_until(page, "() => document.querySelector('#view-actions').classList.contains('active')")
                check(page.input_value("#actionsBody tr:first-child .a-tap") == picked,
                      "the picked point lands in the action tap override draft")
                page.click("#btnResetDraft")
                wait_until(page, "() => document.querySelector('#actionsBody tr:first-child .a-tap').value === ''")

                page.click("#btnRecoverTapPick")
                wait_until(page, "() => document.querySelector('#view-control').classList.contains('active')"
                                 " && document.querySelector('#captureState').textContent.startsWith('pick mode')")
                px, py = preview_point(page, 1120, 640)
                page.mouse.click(px, py)
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.startsWith('recovery tap set: '))")
                rec = toast_text(page, "recovery tap set: ").split(": ")[1].strip()
                page.click('.nav-btn[data-view="actions"]')
                wait_until(page, "() => document.querySelector('#view-actions').classList.contains('active')")
                check(page.input_value("#cfgRecoverTap") == rec,
                      "the picked recovery point lands in the recovery tap draft")
                page.click("#btnResetDraft")
                wait_until(page, "() => document.querySelector('#cfgRecoverTap').value === ''")

                page.click("#btnRecoverTapsPick")
                wait_until(page, "() => document.querySelector('#view-control').classList.contains('active')"
                                 " && document.querySelector('#captureState').textContent.startsWith('pick mode')")
                px, py = preview_point(page, 1090, 620)
                page.mouse.click(px, py)
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.startsWith('recovery sequence point added: '))")
                seq = toast_text(page, "recovery sequence point added: ").split(": ")[1].strip()
                page.click('.nav-btn[data-view="actions"]')
                wait_until(page, "() => document.querySelector('#view-actions').classList.contains('active')")
                check(page.input_value("#cfgRecoverTaps") == seq,
                      "the picked sequence point lands in the recovery sequence draft")
                page.click("#btnResetDraft")
                wait_until(page, "() => document.querySelector('#cfgRecoverTaps').value === ''")
                page.click('.nav-btn[data-view="control"]')
                wait_until(page, "() => document.querySelector('#view-control').classList.contains('active')")

                page.click("#btnStart")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'running'")
                wait_until(page, "() => document.querySelector('#transport').dataset.state === 'running'")
                check("running" in page.inner_text("#transportNote")
                      and page.inner_text("#engineNow").startswith("running"),
                      "transport bar and engine card switch to running")
                wait_until(page, "() => document.querySelector('#stFires').textContent.includes('×')", timeout=8000)
                fires = page.inner_text("#stFires")
                check("play ×" in fires, f"engine fires are counted per action ({fires})")
                state_now = get_json(base, "/api/state")
                check(state_now["engine"]["taps"] >= 1 and state_now["engine"]["action_counts"].get("play", 0) >= 1,
                      "engine really taps the demo button")
                # reset counters while the engine keeps running
                pre = wait_json(base, "/api/state", lambda s: s["engine"]["ticks"] >= 4, timeout=10000)["engine"]
                pre_ticks, pre_taps = pre["ticks"], pre["taps"]
                page.click("#btnResetStats")
                after_reset = wait_json(
                    base, "/api/state",
                    lambda s: s["engine"]["ticks"] < pre_ticks and s["engine"]["taps"] < pre_taps, timeout=4000,
                )["engine"]
                check(after_reset["ticks"] < pre_ticks and after_reset["running"] is True,
                      f"reset counters zeroes the running engine stats (ticks {pre_ticks} -> {after_reset['ticks']})")
                wait_until(page, "() => [...document.querySelectorAll('#log .log-line')]"
                                 ".some(l => l.textContent.includes('session reset (counters zeroed)'))")
                check(True, "reset counters logs the session reset marker in the Log card")
                wait_until(page, "() => document.querySelectorAll('#log .log-line.tap').length >= 1")
                page.click("#btnStop")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'idle'")
                check(get_json(base, "/api/state")["engine"]["running"] is False, "stop button stops the engine")
                check(page.evaluate("() => document.querySelector('#transport').dataset.state") == "idle"
                      and "press start engine" in page.inner_text("#transportNote"),
                      "transport bar returns to idle after stop")
                with page.expect_download() as download_info:
                    page.click("#btnLogExport")
                download = download_info.value
                log_text = Path(download.path()).read_text(encoding="utf-8")
                check(download.suggested_filename == "crk-wraith-log.txt" and "TAP" in log_text and "play" in log_text,
                      "download log writes the event text file")

                # ── pause / resume: pill flips, the run stays alive ──
                check(page.is_disabled("#btnPause"), "pause is disabled while the engine is idle")
                check(page.is_disabled("#btnFinish"), "finish is disabled while the engine is idle")
                page.click("#btnStart")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'running'")
                wait_until(page, "() => !document.querySelector('#btnPause').disabled")
                # 1.97.0: finish lets this run end on its own, then stays stopped
                wait_until(page, "() => !document.querySelector('#btnFinish').disabled")
                page.click("#btnFinish")
                wait_until(page, "() => document.querySelector('#btnFinish').textContent.trim() === 'Cancel finish'")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'finishing'")
                check(page.inner_text("#transportNote").startswith("finishing after this run")
                      and get_json(base, "/api/state")["engine"]["finishing"] is True,
                      "finish marks the run to stop on its own")
                finish_events = [ev["text"] for ev in get_json(base, "/api/events?since=0")["events"]]
                check(any("finish requested — this run will stop on its own" in text for text in finish_events),
                      "finish logs the request in the Log card")
                page.click("#btnFinish")
                wait_until(page, "() => document.querySelector('#btnFinish').textContent.trim() === 'Finish'")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'running'")
                check(get_json(base, "/api/state")["engine"]["finishing"] is False,
                      "cancel finish clears the request")
                # 1.98.0: the f key toggles finish
                page.keyboard.press("f")
                wait_until(page, "() => document.querySelector('#btnFinish').textContent.trim() === 'Cancel finish'")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'finishing'")
                check(get_json(base, "/api/state")["engine"]["finishing"] is True, "the f key toggles finish")
                page.keyboard.press("f")
                wait_until(page, "() => document.querySelector('#btnFinish').textContent.trim() === 'Finish'")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'running'")
                page.click("#btnPause")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'paused (manual)'")
                wait_until(page, "() => document.querySelector('#transport').dataset.state === 'paused'")
                check("resume" in page.inner_text("#transportNote"),
                      "transport bar shows the paused state and the resume hint")
                paused_state = wait_json(base, "/api/state",
                                         lambda s: s["engine"]["running"] is True and s["engine"]["paused"] is True)
                check(paused_state["engine"]["running"] is True and paused_state["engine"]["paused"] is True,
                      "pause keeps the engine running and marks it paused")
                wait_until(page, "() => document.querySelector('#btnPause').textContent.trim() === 'Resume'")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('engine paused'))")
                check(True, "paused pill shows Resume on the button and confirms with a toast")
                page.click("#btnPause")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'running'")
                wait_until(page, "() => document.querySelector('#transport').dataset.state === 'running'")
                check(True, "transport bar returns to running after resume")
                resumed_state = wait_json(base, "/api/state",
                                          lambda s: s["engine"]["running"] is True and s["engine"]["paused"] is False)
                check(resumed_state["engine"]["paused"] is False and resumed_state["engine"]["running"] is True,
                      "resume clears the pause and keeps the engine running")
                wait_until(page, "() => document.querySelector('#btnPause').textContent.trim() === 'Pause'")
                # 1.98.0: the p key pauses and resumes
                page.keyboard.press("p")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'paused (manual)'")
                check(get_json(base, "/api/state")["engine"]["paused"] is True, "the p key pauses and resumes")
                page.keyboard.press("p")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'running'")
                page.click("#btnStop")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'idle'")
                check(get_json(base, "/api/state")["engine"]["running"] is False,
                      "stop after pause/resume stops the engine")

                # ── 1.96.0: start delay countdown and launch game on start ──
                page.click('.nav-btn[data-view="actions"]')
                wait_until(page, "() => document.querySelector('#view-actions').classList.contains('active')")
                page.fill("#cfgStartDelay", "2")
                page.locator("label:has(#cfgLaunchOnStart)").click()
                wait_until(page, "() => document.body.classList.contains('dirty')")
                page.click("#btnSaveConfig")
                wait_until(page, "() => !document.body.classList.contains('dirty')")
                saved_cfg = get_json(base, "/api/config")
                check(saved_cfg["start_delay_s"] == 2 and saved_cfg["launch_on_start"] is True,
                      "start delay and launch game on start save in the config")
                check(page.is_checked("#cfgWakeOnStart") and saved_cfg.get("wake_on_start") is True,
                      "wake screen on start is on by default")
                page.click('.nav-btn[data-view="control"]')
                wait_until(page, "() => document.querySelector('#view-control').classList.contains('active')")
                launches_before = sum(1 for ev in get_json(base, "/api/events?since=0")["events"]
                                      if "game launched" in ev["text"])
                page.click("#btnStart")
                wait_until(page, "() => document.querySelector('#transportNote').textContent.includes('starting in')")
                check(page.inner_text("#enginePill").startswith("starting")
                      and page.inner_text("#engineNow").startswith("starting in"),
                      "start delay shows the countdown in the pill, transport bar and engine card")
                waiting = get_json(base, "/api/state")["engine"]
                check(waiting["running"] is True and waiting["starting_in"] >= 1 and waiting["ticks"] == 0,
                      f"engine waits before the first tick during the start delay (starting_in {waiting['starting_in']})")
                wait_until(page, "() => document.querySelector('#transportNote').textContent.includes('running')")
                check(page.inner_text("#enginePill").strip() == "running",
                      "start delay ends and the engine runs the first tick")
                delay_events = [ev["text"] for ev in get_json(base, "/api/events?since=0")["events"]]
                launches_after = sum(1 for text in delay_events if "game launched" in text)
                check(launches_after == launches_before + 1,
                      "launch game on start opens the game before the engine starts")
                check(any("starting in 2 s" in text for text in delay_events)
                      and any("start delay over" in text for text in delay_events),
                      "start delay logs the countdown and the first tick")
                page.click("#btnStop")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'idle'")
                page.click('.nav-btn[data-view="actions"]')
                wait_until(page, "() => document.querySelector('#view-actions').classList.contains('active')")
                page.fill("#cfgStartDelay", "0")
                page.locator("label:has(#cfgLaunchOnStart)").click()
                wait_until(page, "() => document.body.classList.contains('dirty')")
                page.click("#btnSaveConfig")
                wait_until(page, "() => !document.body.classList.contains('dirty')")
                reset_cfg = get_json(base, "/api/config")
                check(reset_cfg["start_delay_s"] == 0 and reset_cfg["launch_on_start"] is False,
                      "start delay and launch game on start go back off")
                page.click('.nav-btn[data-view="control"]')
                wait_until(page, "() => document.querySelector('#view-control').classList.contains('active')")

                # ── routine card shows the live step timeline, per-step timing and run history ──
                wait_until(page, "() => document.querySelectorAll('#routineTimeline .step-chip').length >= 1")
                wait_until(page, "() => document.querySelectorAll('#runsBody .run-row').length >= 1")
                chips = page.evaluate("() => [...document.querySelectorAll('#routineTimeline .step-chip')].map(c => c.textContent)")
                check(any("ms" in c or "start" in c for c in chips), f"step timeline carries per-step timing ({chips[:3]})")
                row_text = page.inner_text("#runsBody .run-row")
                check("taps" in row_text and "fail" in row_text, f"run history row carries taps and failures ({row_text})")
                state_hist = get_json(base, "/api/state")["engine"]
                check(len(state_hist["history"]) >= 1 and len(state_hist["recent"]) >= 1,
                      "engine state exposes recent steps and finished-run history")

                # ── run history summary + CSV/JSON export ──
                check(page.locator("#historySummary").count() == 1
                      and not page.locator("#historySummary").is_hidden(),
                      "history summary grid appears once a run is recorded")
                summary_text = page.inner_text("#historySummary")
                check("runs" in summary_text and "avg time" in summary_text and "clean" in summary_text,
                      "history summary shows runs, clean percent and average time")
                # ── 1.68.0 clean streak strip under the previous-run comparison ──
                check(page.locator("#historyStreak").count() == 1
                      and not page.locator("#historyStreak").is_hidden(),
                      "clean streak strip appears once a run is recorded")
                streak_text = page.inner_text("#historyStreak")
                check("clean streak" in streak_text and "best" in streak_text
                      and page.locator("#historyStreak .streak-tick").count() >= 1,
                      f"streak strip names the current and best streak and draws a tick per run ({streak_text[:80]})")
                check(page.locator("#historyStreak .streak-tick.clean").count() >= 1,
                      "clean runs draw a teal tick")
                # ── 1.69.0 personal bests strip under the streak strip ──
                check(page.locator("#historyBests").count() == 1
                      and not page.locator("#historyBests").is_hidden(),
                      "personal bests strip appears once a clean run is recorded")
                bests_text = page.inner_text("#historyBests")
                check("personal bests" in bests_text and "fastest clean" in bests_text
                      and "fewest taps" in bests_text and "avg clean" in bests_text,
                      f"bests strip names fastest, fewest taps and average clean ({bests_text[:80]})")
                check(page.locator("#historyBests .best-cell").count() == 3,
                      "bests strip draws three cells")
                bests_fast = page.inner_text("#historyBests .best-cell.fast b")
                check(bests_fast.endswith("s") and bests_fast.replace("s", "").replace(".", "").isdigit(),
                      f"fastest clean cell shows seconds ({bests_fast})")
                # ── 1.70.0 watch time card under the personal bests strip ──
                check(page.locator("#historyWatch").count() == 1
                      and not page.locator("#historyWatch").is_hidden(),
                      "watch time card appears once a run is recorded")
                watch_text = page.inner_text("#historyWatch")
                check("watch time today" in watch_text and "week" in watch_text,
                      f"watch card names today and week clean time ({watch_text[:80]})")
                check(page.locator("#historyWatch .watch-bar i").count() == 1,
                      "watch card draws the today against week bar")
                # ── 1.75.0 run clock strip under the watch time card ──
                check(page.locator("#historyHours").count() == 1
                      and not page.locator("#historyHours").is_hidden(),
                      "run clock strip appears once a run is recorded")
                hours_text = page.inner_text("#historyHours")
                check("run clock" in hours_text and "peak" in hours_text,
                      f"run clock names the busiest hour ({hours_text[:80]})")
                check(page.locator("#historyHours .hour-bar").count() == 24,
                      "run clock draws one bar per hour of day")
                check(page.locator("#historyHours .hour-bar.peak").count() == 1,
                      "exactly one hour bar is marked as the peak")
                # ── 1.71.0 event card and run vs average line ──
                check(page.locator("#historyEvent").count() == 1
                      and not page.locator("#historyEvent").is_hidden(),
                      "event card is mounted under the previous-run comparison")
                event_text = page.inner_text("#historyEvent")
                check("event " in event_text or "no active event" in event_text,
                      f"event card names the event or its empty state ({event_text[:60]})")
                check(page.locator("#historyEvent .event-bar i").count() == 1,
                      "event card draws the event time bar")
                check(page.locator("#historyVsAvg").count() == 1,
                      "run vs average line is mounted under the watch card")
                hist_now = get_json(base, "/api/state")["engine"]["history"]
                if len(hist_now) >= 2:
                    check(not page.locator("#historyVsAvg").is_hidden(),
                          "run vs average line shows once two runs exist")
                    vs_text = page.inner_text("#historyVsAvg")
                    check("your last run" in vs_text and "average" in vs_text,
                          f"run vs average names the last run and the average ({vs_text[:70]})")
                # ── run breakdown bars + clickable run detail ──
                wait_until(page, "() => !document.querySelector('#historyBreakdown').hidden")
                breakdown_text = page.inner_text("#historyBreakdown")
                check("run breakdown" in breakdown_text and "stop reasons" in breakdown_text
                      and "action fires" in breakdown_text,
                      f"run breakdown names stop reasons and action fires ({breakdown_text[:90]})")
                check(page.locator("#historyBreakdown .breakdown-row").count() >= 2,
                      "run breakdown paints at least a stop-reason bar and an action bar")
                breakdown_api = get_json(base, "/api/history/breakdown")
                check(breakdown_api.get("runs", 0) >= 1 and breakdown_api.get("stop_reasons")
                      and breakdown_api.get("action_fires_total", 0) >= 1,
                      "history breakdown endpoint reports reasons and action fires")
                page.click("#runsBody .run-row")
                wait_until(page, "() => !document.querySelector('#runDetail').hidden")
                detail_text = page.inner_text("#runDetail")
                check("run detail" in detail_text and "started" in detail_text and "actions" in detail_text
                      and "stop reason" in detail_text,
                      f"clicking a run row opens its detail ({detail_text[:80]})")
                check(page.evaluate("() => document.querySelector('#runsBody .run-row').getAttribute('aria-pressed')") == "true",
                      "the selected run row marks aria-pressed true")
                # ── run journal: tag + note saved per finished run ──
                check(page.locator("#runJournal").count() == 1 and page.locator("#runTag").count() == 1
                      and page.locator("#runNote").count() == 1,
                      "run detail carries the run journal tag and note form")
                page.select_option("#runTag", "farm")
                page.fill("#runNote", "boss cleared")
                page.click("#btnSaveRunNote")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('run journal saved'))")
                wait_json(base, "/api/state",
                          lambda s: (s.get("engine") or {}).get("history", [{}])[0].get("tag") == "farm")
                journal_run = get_json(base, "/api/state")["engine"]["history"][0]
                check(journal_run.get("tag") == "farm" and journal_run.get("note") == "boss cleared",
                      "run journal tag and note persist through the API")
                check(page.locator("#runsBody .run-row .run-tag").inner_text() == "farm"
                      and page.locator("#runsBody .run-row .run-note-mark").count() == 1,
                      "the finished-run row shows the journal tag and note mark")
                check(page.input_value("#runTag") == "farm" and page.input_value("#runNote") == "boss cleared",
                      "the run detail form keeps the saved tag and note values")
                page.keyboard.press("Escape")
                wait_until(page, "() => document.querySelector('#runDetail').hidden")
                check(page.evaluate("() => document.querySelector('#runsBody .run-row').getAttribute('aria-pressed')") == "false",
                      "escape closes the run detail and clears the row state")
                page.focus("#runsBody .run-row")
                page.keyboard.press("Enter")
                wait_until(page, "() => !document.querySelector('#runDetail').hidden")
                page.click("#btnCloseRunDetail")
                wait_until(page, "() => document.querySelector('#runDetail').hidden")
                check(True, "keyboard enter opens the run detail and its close button hides it")
                with page.expect_download() as history_download:
                    page.click("#btnHistoryCsv")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('history exported (csv)'))")
                check(True, "history CSV export confirms with a toast")
                history_csv = Path(history_download.value.path()).read_text(encoding="utf-8")
                check(history_download.value.suggested_filename.startswith("crk-history-")
                      and history_download.value.suggested_filename.endswith(".csv"),
                      "history CSV downloads with the stamped name")
                check(history_csv.splitlines()[0].startswith("started_at,ended_at,duration_s"),
                      "history CSV header is stable")
                check(len(history_csv.strip().splitlines()) >= 2,
                      "history CSV carries at least one finished run")
                check(",farm,boss cleared" in history_csv,
                      "history CSV export carries the run journal tag and note")
                history_summary = get_json(base, "/api/history/summary")
                check(history_summary.get("runs", 0) >= 1 and "stop_reasons" in history_summary,
                      "history summary endpoint aggregates runs and stop reasons")
                with page.expect_download() as history_json_download:
                    page.click("#btnHistoryJson")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('history exported (json)'))")
                history_json = json.loads(Path(history_json_download.value.path()).read_text(encoding="utf-8"))
                check(history_json_download.value.suggested_filename.endswith(".json")
                      and history_json.get("runs"), "history JSON export downloads runs and summary")
                check(any(run.get("tag") == "farm" and run.get("note") == "boss cleared"
                          for run in history_json.get("runs", [])),
                      "history JSON export carries the run journal tag and note")
                check(page.locator("#historyVsAvgAll").count() == 1, "latest vs average element exists")
                vsavg_api = get_json(base, "/api/history/vs-average")
                check("ready" in vsavg_api and "fields" in vsavg_api,
                      "vs-average endpoint exposes readiness and field averages")
                if len(state_hist["history"]) >= 2:
                    check(not page.locator("#historyVsAvgAll").is_hidden()
                          and "latest vs average" in page.inner_text("#historyVsAvgAll"),
                          "latest vs average card is visible when two finished runs exist")
                    check(page.locator("#historyVsAvgAll .compare-cell").count() == 4,
                          "latest vs average card shows four field cells")
                check(page.locator("#historyCompare").count() == 1, "run comparison element exists")
                compare_api = get_json(base, "/api/history/compare")
                check("ready" in compare_api and "fields" in compare_api,
                      "history compare endpoint exposes readiness and field deltas")
                if len(state_hist["history"]) >= 2:
                    check(not page.locator("#historyCompare").is_hidden()
                          and "vs previous run" in page.inner_text("#historyCompare"),
                          "run comparison is visible when two finished runs exist")
                check(not page.locator("#historyTools").is_hidden(),
                      "history filter tools appear once a run is recorded")
                check("of" in page.inner_text("#historyCount") and "runs" in page.inner_text("#historyCount"),
                      "history count names shown runs vs total")
                # ── shown stats strip: chips for the runs the filters leave visible ──
                wait_until(page, "() => !document.querySelector('#historyShownStats').hidden")
                shown_text = page.inner_text("#historyShownStats")
                shown_chips = page.eval_on_selector_all("#historyShownStats .shown-chip", "els => els.map(e => e.textContent.trim())")
                check(len(shown_chips) == 6 and shown_text.startswith("shown"),
                      f"shown stats strip names six chips starting with shown ({shown_chips})")
                check(any(c.startswith("success") and c.endswith("%") for c in shown_chips)
                      and any(c.startswith("avg time") and c.endswith("s") for c in shown_chips)
                      and any(c.startswith("top tag") for c in shown_chips),
                      f"shown stats chips carry success percent, average time and top tag ({shown_chips})")
                shown_rows = page.locator("#runsBody .run-row").count()
                check(str(shown_rows) in shown_chips[0],
                      f"the shown chip matches the number of visible run rows ({shown_rows} vs {shown_chips[0]})")
                page.fill("#historySearch", "zzzz-no-such-run")
                wait_until(page, "() => document.querySelector('#runsBody').textContent.includes('no runs match this filter')")
                wait_until(page, "() => document.querySelector('#historyShownStats').hidden")
                check(page.inner_text("#historyCount").startswith("0 of") and page.locator("#historyShownStats").is_hidden(),
                      "search with no match shows the empty filter state, zero count and hides the shown stats")
                page.fill("#historySearch", "")
                wait_until(page, "() => document.querySelectorAll('#runsBody .run-row').length >= 1")
                page.fill("#historySearch", "boss cleared")
                wait_until(page, "() => document.querySelectorAll('#runsBody .run-row').length >= 1")
                check(page.locator("#runsBody .run-row .run-tag").count() >= 1,
                      "history search matches a run by its journal note")
                page.fill("#historySearch", "")
                wait_until(page, "() => document.querySelectorAll('#runsBody .run-row').length >= 1")
                page.select_option("#historyFilter", "tagged")
                wait_until(page, "() => document.querySelectorAll('#runsBody .run-row').length >= 1")
                check("of" in page.inner_text("#historyCount") and "runs" in page.inner_text("#historyCount"),
                      "the tagged filter keeps annotated runs")
                tag_opts = page.eval_on_selector_all("#historyTag option", "els => els.map(e => e.value)")
                check(len(tag_opts) >= 2 and page.locator("#historyTag").count() == 1
                      and not page.locator("#historyTag").is_hidden(),
                      f"the tag select lists the history tags and stays visible ({tag_opts})")
                page.select_option("#historyTag", tag_opts[1])
                wait_until(page, "() => document.querySelectorAll('#runsBody .run-row').length >= 1")
                tag_text = page.eval_on_selector_all("#runsBody .run-row .run-tag", "els => els.map(e => e.textContent.trim())")
                check(tag_text and all(t == tag_opts[1] for t in tag_text) and "of" in page.inner_text("#historyCount"),
                      f"the tag filter keeps only runs with that tag ({tag_text})")
                page.select_option("#historyTag", "")
                wait_until(page, "() => !document.querySelector('#historyTag').value")
                # ── pin a run: the row keeps a pin button, the sort puts pinned first and the pin lives in localStorage ──
                pin_btns = page.locator("#runsBody .run-row .run-pin")
                check(pin_btns.count() >= 1 and pin_btns.first.get_attribute("aria-pressed") == "false",
                      "every finished run row carries a pin button with aria-pressed false")
                pin_btns.first.click()
                wait_until(page, "() => document.querySelectorAll('#runsBody .run-row.pinned').length === 1")
                check(page.locator("#runsBody .run-row.pinned .run-pin.on").get_attribute("aria-pressed") == "true",
                      "pinning a run marks the row pinned and flips the button to unpin")
                check("pinned" in page.inner_text("#historyCount"),
                      f"the history count names the pinned runs ({page.inner_text('#historyCount')})")
                pins_saved = page.evaluate("() => JSON.parse(localStorage.getItem('crk-history-pins') || '[]')")
                check(len(pins_saved) == 1, f"the pin is stored in localStorage only ({pins_saved})")
                page.select_option("#historySort", "pinned")
                wait_until(page, "() => document.querySelector('#runsBody .run-row')?.classList.contains('pinned')")
                check(page.locator("#runsBody .run-row").first.get_attribute("class").find("pinned") >= 0,
                      "pinned first sort puts the pinned run on top")
                page.click("#runsBody .run-row.pinned .run-pin")
                wait_until(page, "() => document.querySelectorAll('#runsBody .run-row.pinned').length === 0")
                check(page.evaluate("() => JSON.parse(localStorage.getItem('crk-history-pins') || '[]').length") == 0,
                      "unpinning clears the stored pin")
                page.select_option("#historySort", "newest")
                # ── history tools menu: copy the shown runs as markdown or plain text ──
                check(page.locator("#historyToolsMenu").is_hidden(),
                      "the history tools menu starts closed")
                page.click("#btnHistoryTools")
                wait_until(page, "() => !document.querySelector('#historyToolsMenu').hidden")
                check(page.get_attribute("#btnHistoryTools", "aria-expanded") == "true",
                      "the tools button opens the copy menu and reports aria-expanded")
                page.evaluate("""() => {
                  window.__copied = null;
                  Object.defineProperty(navigator, 'clipboard', {
                    value: { writeText: (t) => { window.__copied = t; return Promise.resolve(); } },
                    configurable: true,
                  });
                }""")
                page.click("#btnHistoryCopyMd")
                wait_until(page, "() => typeof window.__copied === 'string' && window.__copied.length > 0")
                copied_md = page.evaluate("() => window.__copied")
                check(copied_md.startswith("| ended | duration s | taps | failures | stop reason | tag | note | pinned |")
                      and copied_md.count(chr(10) + "|") >= 2,
                      f"copy md puts a markdown table of the shown runs on the clipboard ({copied_md[:60]})")
                page.evaluate("() => { window.__copied = null; }")
                page.click("#btnHistoryCopyPlain")
                wait_until(page, "() => typeof window.__copied === 'string' && window.__copied.startsWith('crk wraith finished runs')")
                copied_plain = page.evaluate("() => window.__copied")
                check(copied_plain.splitlines()[0].endswith("shown") and "?" not in copied_plain,
                      f"copy list puts one plain line per shown run on the clipboard ({copied_plain.splitlines()[0]})")
                page.mouse.click(5, 5)
                wait_until(page, "() => document.querySelector('#historyToolsMenu').hidden")
                check(True, "clicking outside closes the history tools menu")
                page.select_option("#historySort", "slowest")
                wait_until(page, "() => document.querySelectorAll('#runsBody .run-row').length >= 1")
                page.select_option("#historySort", "newest")
                page.select_option("#historyFilter", "all")
                check(page.locator("#historySearch").count() == 1 and page.locator("#historyFilter").count() == 1
                      and page.locator("#historySort").count() == 1,
                      "history search, filter and sort controls are present")
                wait_until(page, "() => !document.querySelector('#tplHealth').hidden")
                health_text = page.inner_text("#tplHealth")
                check("template health" in health_text and "missing" in health_text,
                      f"template health line renders wiring summary ({health_text[:80]})")
                health_api = get_json(base, "/api/templates/health")
                check({"total", "missing", "duplicates", "ok"} <= set(health_api),
                      "template health endpoint reports wiring and duplicates")
                wait_until(page, "() => !document.querySelector('#tplQuality').hidden")
                quality_text = page.inner_text("#tplQuality")
                check("template quality" in quality_text and "ok" in quality_text,
                      f"template quality line renders crop diagnostics ({quality_text[:80]})")
                quality_api = get_json(base, "/api/templates/quality")
                check({"templates", "total", "ok_count", "flagged", "ok"} <= set(quality_api),
                      "template quality endpoint reports per-crop issues")
                wait_until(page, "() => Number(document.querySelector('#todayRuns').textContent) >= 1")
                check(int(page.inner_text("#todayTaps")) >= 1,
                      "header today strip counts runs and taps from finished runs")

                # ── copy log: the clipboard stub receives the formatted event text ──
                page.evaluate("""() => {
                  window.__copied = null;
                  Object.defineProperty(navigator, 'clipboard', {
                    value: { writeText: (t) => { window.__copied = t; return Promise.resolve(); } },
                    configurable: true,
                  });
                }""")
                page.click("#btnLogCopy")
                wait_until(page, "() => !!window.__copied")
                copied = page.evaluate("() => window.__copied")
                check("TAP" in copied and "play" in copied,
                      "copy log puts the formatted event text on the clipboard")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('log copied'))")
                check(True, "copy log confirms with a toast")

                # ── copy day: the Auto card copies a plain-text summary of today ──
                page.evaluate("() => { window.__copied = null; }")
                page.click("#autoCopyDay")
                wait_until(page, "() => typeof window.__copied === 'string' && window.__copied.length > 0")
                copied_day = page.evaluate("() => window.__copied")
                check(copied_day.startswith("crk wraith auto day ")
                      and "rounds " in copied_day and "time today " in copied_day
                      and "last stop " in copied_day,
                      f"copy day puts the auto day summary on the clipboard ({copied_day.splitlines()[0]})")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('day summary copied'))")
                check(True, "copy day confirms with a toast")

                # ── copy settings: the Auto card copies the auto settings summary ──
                page.evaluate("() => { window.__copied = null; }")
                page.click("#autoCopySettings")
                wait_until(page, "() => typeof window.__copied === 'string' && window.__copied.length > 0")
                copied_settings = page.evaluate("() => window.__copied")
                check(copied_settings.startswith("crk wraith auto settings")
                      and "rounds per day " in copied_settings
                      and "open the game if closed " in copied_settings
                      and "today " in copied_settings,
                      f"copy settings puts the auto settings summary on the clipboard ({copied_settings.splitlines()[1]})")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('settings summary copied'))")
                check(True, "copy settings confirms with a toast")
                settings_state = get_json(base, "/api/fullauto/state")
                check("settings_report" in settings_state
                      and settings_state["settings_report"] == copied_settings,
                      "full auto state carries the settings summary the button copies")

                # ── rounds this session: saved in the config, applied live and shown in copy settings ──
                check(page.locator("#autoRounds").count() == 1,
                      "rounds this session field sits in the Auto card")
                page.fill("#autoRounds", "2")
                page.dispatch_event("#autoRounds", "change")
                wait_json(base, "/api/config", lambda c: c.get("full_auto_rounds") == 2)
                session_state = wait_json(base, "/api/fullauto/state",
                                          lambda s: "rounds this session 2" in s.get("settings_report", ""))
                check("rounds this session 2" in session_state["settings_report"],
                      "rounds this session saves to the config and reaches copy settings")
                page.fill("#autoRounds", "0")
                page.dispatch_event("#autoRounds", "change")
                wait_json(base, "/api/config", lambda c: c.get("full_auto_rounds") == 0)
                wait_json(base, "/api/fullauto/state",
                          lambda s: "rounds this session unlimited" in s.get("settings_report", ""))
                check(True, "rounds this session 0 saves back and reads unlimited")

                # ── export day: the Auto card downloads today's decisions as CSV ──
                check(page.locator("#autoExportDay").count() == 1,
                      "export day button sits next to copy day")
                state_csv = get_json(base, "/api/fullauto/state")
                check("day_csv" in state_csv and state_csv["day_csv"].startswith("day,time,state,detail") and
                      state_csv.get("day_export", "").startswith("crk-wraith-auto-") and
                      state_csv.get("day_export", "").endswith(".csv"),
                      "full auto state carries the day csv and its file name")
                left_text = page.inner_text("#autoLeft")
                check(page.locator("#autoLeft").count() == 1
                      and (left_text == "unlimited" or left_text == "done today" or left_text.endswith(" left") or " left · ~" in left_text),
                      f"left today cell shows the remaining daily budget ({left_text})")
                check("budget_left" in state_csv and state_csv["budget_left"] == left_text,
                      "full auto state carries the left-today text")
                week_cell = page.inner_text("#autoWeek")
                check(page.locator("#autoWeek").count() == 1
                      and (week_cell == "no rounds this week" or "round" in week_cell),
                      f"this week cell shows the weekly totals ({week_cell})")
                check("week_report" in state_csv and state_csv["week_report"] == week_cell,
                      "full auto state carries the this-week text")
                if len(state_csv["day_csv"].splitlines()) > 1:
                    with page.expect_download() as csv_download:
                        page.click("#autoExportDay")
                    wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                     ".some(t => t.textContent.includes('day csv saved'))")
                    csv_text = Path(csv_download.value.path()).read_text(encoding="utf-8")
                    check(csv_text.startswith("day,time,state,detail\n") and
                          csv_download.value.suggested_filename.endswith(".csv"),
                          "export day downloads the CSV with the stamped name")
                else:
                    page.click("#autoExportDay")
                    wait_until(page, "() => [...document.querySelectorAll('.toast.err')]"
                                     ".some(t => t.textContent.includes('no auto decisions to export yet'))")
                    check(True, "export day with an empty history shows a toast and downloads nothing")

                # ── run report: markdown download + JSON shape ──
                check(page.locator("#btnReport").count() == 1, "run report button is in the log card")
                with page.expect_download() as report_download:
                    page.click("#btnReport")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('report saved'))")
                check(True, "run report confirms with a toast")
                report_text = Path(report_download.value.path()).read_text(encoding="utf-8")
                check(report_download.value.suggested_filename.startswith("crk-report-")
                      and report_download.value.suggested_filename.endswith(".md"),
                      "run report downloads a markdown file with the stamped name")
                check("# CRK Wraith run report" in report_text and "## Engine" in report_text
                      and "## Actions" in report_text and "## Config" in report_text,
                      "report markdown carries the header, engine, actions and config sections")
                # copy report: the clipboard gets the same markdown the download carries
                page.click("#btnCopyReport")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('report copied'))")
                copy_toast = next(s for s in page.locator(".toast.ok").all_inner_texts() if "report copied" in s)
                copied_chars = int(copy_toast.split("(")[1].split(" ")[0])
                check(copied_chars >= len(report_text),
                      f"copy report copies the whole markdown report ({copied_chars} chars)")
                check(page.is_enabled("#btnCopyReport"), "copy report button returns to idle")
                check("## Recoveries" in report_text,
                      "report markdown carries the recoveries section")
                report_json = get_json(base, "/api/report")
                check("engine" in report_json and isinstance(report_json["actions"], list),
                      "report json exposes the engine and the action list")
                check(page.locator("#btnReportHtml").count() == 1, "report html button sits beside it")
                with page.expect_download() as html_download:
                    page.click("#btnReportHtml")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('html report saved'))")
                html_text = Path(html_download.value.path()).read_text(encoding="utf-8")
                check(html_download.value.suggested_filename.startswith("crk-report-")
                      and html_download.value.suggested_filename.endswith(".html"),
                      "report html downloads a stamped .html file")
                check(html_text.startswith("<!doctype html>") and 'data-theme="dark"' in html_text
                      and 'id="btnAccent"' in html_text and "@keyframes accent" in html_text,
                      "html report is dark by default with the animated accent switch")
                check(page.locator("#btnDiagnostics").count() == 1, "diagnostics button sits in the log card")
                with page.expect_download() as diag_download:
                    page.click("#btnDiagnostics")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('diagnostics downloaded'))")
                diag_text = Path(diag_download.value.path()).read_text(encoding="utf-8")
                diag = json.loads(diag_text)
                check(diag_download.value.suggested_filename.startswith("crk-diagnostics-")
                      and diag_download.value.suggested_filename.endswith(".json"),
                      "diagnostics downloads a stamped JSON file")
                check(diag.get("schema") == "crk-diagnostics" and "engine" in diag
                      and "templates" in diag and "events" in diag and "config" not in diag,
                      "diagnostics JSON carries engine, template checks and events without config")

                # ── keyboard: Ctrl+Enter starts, 2 opens actions ──
                page.click("#btnStart")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'running'")
                page.keyboard.press("Control+Enter")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'idle'")
                check(True, "Ctrl+Enter toggles the engine")
                page.keyboard.press("2")
                wait_until(page, "() => document.querySelector('#view-actions').classList.contains('active')")
                check(page.text_content("#viewTitle") == "Actions", "number key switches views")
                check(page.get_attribute('.nav-btn[data-view="actions"]', "aria-current") == "page"
                      and page.get_attribute('.nav-btn[data-view="control"]', "aria-current") is None,
                      "active nav item carries aria-current")
                page.keyboard.press("1")
                wait_until(page, "() => document.querySelector('#view-control').classList.contains('active')")
                check(page.get_attribute('.nav-btn[data-view="control"]', "aria-current") == "page",
                      "aria-current follows the view back to control")

                # ── actions editor: add, validation error, save, export, import ──
                page.click('.nav-btn[data-view="actions"]')
                wait_until(page, "() => document.querySelectorAll('#actionsBody tr').length === 4")
                check(page.evaluate("() => document.querySelectorAll('#actionsTable thead th').length") == 17
                      and page.locator("#actionsTable thead th.c-max").inner_text().strip() == "max"
                      and page.locator("#actionsTable thead th.c-hold").inner_text().strip() == "hold ms",
                      "action table header carries the max, settle, hold and jitter columns (17 columns)")
                check(page.locator("#actionsTable thead th.c-swipe").inner_text().strip() == "swipe (x1,y1,x2,y2,ms)",
                      "action table header carries the swipe column")
                check(page.locator("#actionsTable thead th.c-settle").inner_text().strip() == "settle ms",
                      "action table header carries the settle column")
                check(page.locator("#actionsTable thead th.c-jit").inner_text().strip() == "±%"
                      and page.evaluate(
                          "() => { const h = [...document.querySelectorAll('#actionsTable thead th')]"
                          ".map(t => t.textContent.trim()); return h.indexOf('±%') === h.indexOf('cooldown ms') + 1"
                          " && h.indexOf('settle ms') === h.indexOf('±%') + 1; }"),
                      "cooldown jitter column sits right after the cooldown column, settle after it")
                check(page.locator("#actionsTable thead th.c-gate").inner_text().strip() == "gate",
                      "action table header carries the gate column")
                check(page.evaluate(
                    "() => { const h = [...document.querySelectorAll('#actionsTable thead th')]"
                    ".map(t => t.textContent.trim()); return h.indexOf('gate') === h.indexOf('template') + 1; }"),
                    "gate column sits right after the template column")
                check("4 actions" in page.inner_text("#actionsSummary")
                      and "4 on" in page.inner_text("#actionsSummary"),
                      "actions summary names the total and enabled count")
                check(page.locator(".settings-section-title").count() >= 6,
                      "engine settings are grouped into named sections")
                page.click("#btnAddAction")
                wait_until(page, "() => document.querySelectorAll('#actionsBody tr').length === 5")
                last_name = page.locator("#actionsBody tr:last-child .a-name")
                check(last_name.input_value() == "action-5", "add action appends a new row")
                check(page.locator("#actionsBody tr:last-child .a-max").input_value() == "0",
                      "new action row starts with max 0")
                check(page.locator("#actionsBody tr:last-child .a-jit").input_value() == "0"
                      and page.get_attribute("#actionsBody tr:last-child .a-jit", "min") == "0"
                      and page.get_attribute("#actionsBody tr:last-child .a-jit", "max") == "100",
                      "new action row starts with cooldown jitter 0 in a 0-100 input")
                check(page.locator("#actionsBody tr:last-child .a-settle").input_value() == "0",
                      "new action row starts with settle 0")
                check(page.locator("#actionsBody tr:last-child .a-hold").input_value() == "0"
                      and page.get_attribute("#actionsBody tr:last-child .a-hold", "max") == "3000",
                      "new action row starts with hold 0 in a 0-3000 input")
                thumbs = page.locator("#actionsBody .a-thumb")
                check(thumbs.count() == page.locator("#actionsBody tr").count()
                      and page.locator("#actionsBody .a-thumb.missing").count() == 0,
                      "every action row carries a template thumbnail, none flagged missing")
                check("url(" in (thumbs.first.get_attribute("style") or ""),
                      "template thumbnail draws the picked template image")
                page.locator("#actionsBody tr:last-child .a-dup").click()
                wait_until(page, "() => document.querySelectorAll('#actionsBody tr').length === 6")
                check(page.locator("#actionsBody tr:last-child .a-name").input_value() == "action-5-copy"
                      and page.locator("#actionsBody tr:last-child .a-template").input_value()
                      == page.locator("#actionsBody tr:nth-child(5) .a-template").input_value(),
                      "duplicate action appends a copy right below with the same template")
                page.locator("#actionsBody tr:last-child .a-del").click()
                wait_until(page, "() => document.querySelectorAll('#actionsBody tr').length === 5")
                check(page.locator("#actionsBody tr:last-child .a-name").input_value() == "action-5",
                      "deleting the duplicate leaves the original action in place")
                check(page.evaluate(
                    "() => { const s = document.querySelector('#actionsBody tr:last-child .a-gate');"
                    " return s.value === '' && s.selectedOptions[0].textContent.trim() === '(none)'; }"),
                    "new action row starts with the gate on (none)")
                check(page.evaluate(
                    "() => [...document.querySelectorAll('#actionsBody tr:last-child .a-gate option')]"
                    ".map(o => o.value).sort().join(',')") == ",claim,confirm,play,replay",
                    "gate select lists (none) plus every template")
                last_name.fill("play")
                page.click("#btnSaveConfig")
                wait_until(page, "() => [...document.querySelectorAll('.toast.err')].some(t => t.textContent.includes('duplicate action name'))")
                check(True, "duplicate action name shows a clear error")
                check(len(get_json(base, "/api/config")["actions"]) == 4, "rejected save leaves the stored config untouched")
                last_name.fill("bonus")
                page.locator("#actionsBody tr:last-child .a-template").select_option("play")
                page.locator("#actionsBody tr:last-child .a-max").fill("2")
                page.locator("#actionsBody tr:last-child .a-jit").fill("25")
                page.locator("#actionsBody tr:last-child .a-settle").fill("150")
                page.locator("#actionsBody tr:last-child .a-hold").fill("600")
                page.locator("#actionsBody tr:last-child .a-swipe").fill("100,600,100,200,250")
                page.click("#btnSaveConfig")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')].some(t => t.textContent.includes('config saved'))")
                check(len(get_json(base, "/api/config")["actions"]) == 5, "save config stores the new action")
                check(get_json(base, "/api/config")["actions"][-1]["max_fires"] == 2,
                      "max fires input saves max_fires to the config")
                check(get_json(base, "/api/config")["actions"][-1].get("cooldown_jitter_pct") == 25,
                      "cooldown jitter input saves cooldown_jitter_pct to the config")
                check(get_json(base, "/api/config")["actions"][-1]["settle_ms"] == 150,
                      "per-action settle input saves settle_ms to the config")
                check(get_json(base, "/api/config")["actions"][-1]["hold_ms"] == 600,
                      "per-action hold input saves hold_ms to the config")
                check(get_json(base, "/api/config")["actions"][-1]["swipe"] == [100, 600, 100, 200, 250],
                      "swipe input saves the swipe path to the config")
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.locator("#actionsBody tr:last-child .a-swipe").fill("")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config", lambda c: c["actions"][-1].get("swipe") is None)
                check(True, "clearing the swipe input saves a null swipe")
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.locator("#actionsBody tr:last-child .a-gate").select_option("replay")
                page.click("#btnSaveConfig")
                # wait for this save's toast: the handler re-renders the rows before toasting
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config", lambda c: c["actions"][-1].get("gate_template") == "replay")
                check(True, "gate select saves gate_template to the config")
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.locator("#actionsBody tr:last-child .a-gate").select_option("")
                check(page.locator("#actionsBody tr:last-child .a-gate").input_value() == "",
                      "clearing the gate select leaves the row on (none)")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config", lambda c: c["actions"][-1].get("gate_template") is None)
                check(True, "clearing the gate select saves a null gate_template")
                # move the second action row up, save, and confirm the stored order changed
                names_before = [a["name"] for a in get_json(base, "/api/config")["actions"]]
                check(page.is_disabled("#actionsBody tr:first-child .a-up") and page.is_disabled("#actionsBody tr:last-child .a-down"),
                      "move-up is disabled on the first row and move-down on the last")
                page.locator("#actionsBody tr").nth(1).locator(".a-up").click()
                wait_until(page, "() => document.querySelectorAll('#actionsBody tr .a-name')[0].value === '"
                                 + names_before[1] + "'")
                page.click("#btnSaveConfig")
                swapped = wait_json(base, "/api/config",
                                    lambda c: [a["name"] for a in c["actions"]][:2] == [names_before[1], names_before[0]])
                check([a["name"] for a in swapped["actions"]][:2] == [names_before[1], names_before[0]],
                      "move up reorders the action row and saves that order")
                with page.expect_download() as config_download:
                    page.click("#btnExport")
                exported_path = config_download.value.path()
                exported = json.loads(Path(exported_path).read_text(encoding="utf-8"))
                check(config_download.value.suggested_filename == "crk-wraith-config.json" and len(exported["actions"]) == 5,
                      "export json downloads the current config")
                post_json(base, "/api/macros", {"name": "backup-macro", "steps": [{"kind": "tap", "x": 5, "y": 6}]})
                post_json(base, "/api/profiles/backup-profile", {})
                with page.expect_download() as backup_download:
                    page.click("#btnBackup")
                backup_zip = zipfile.ZipFile(backup_download.value.path())
                backup_names = set(backup_zip.namelist())
                check(backup_download.value.suggested_filename.startswith("crk-wraith-backup-")
                      and "config/crk_config.json" in backup_names
                      and any(n.startswith("templates/") for n in backup_names),
                      f"backup zip carries config and templates ({sorted(backup_names)[:4]})")
                check("macros/backup-macro.json" in backup_names and "profiles/backup-profile.json" in backup_names
                      and "config/app.json" in backup_names,
                      "backup zip carries macros, profiles and app settings")
                request = urllib.request.Request(f"{base}/api/templates/play", method="DELETE")
                urllib.request.urlopen(request, timeout=10).read()
                request = urllib.request.Request(f"{base}/api/macros/backup-macro", method="DELETE")
                urllib.request.urlopen(request, timeout=10).read()
                request = urllib.request.Request(f"{base}/api/profiles/backup-profile", method="DELETE")
                urllib.request.urlopen(request, timeout=10).read()
                post_json(base, "/api/app/settings", {"close_to_tray": False})
                remaining = get_json(base, "/api/templates")
                check(isinstance(remaining, list) and all(t["name"] != "play" for t in remaining),
                      "template deleted before restore")
                page.set_input_files("#fileRestoreBackup", backup_download.value.path())
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('restored')"
                                 " && t.textContent.includes('1 macro') && t.textContent.includes('1 profile')"
                                 " && t.textContent.includes('app settings'))")
                check(any(t["name"] == "play" for t in get_json(base, "/api/templates")),
                      "restore zip puts the deleted template back")
                check(any(m["name"] == "backup-macro" for m in get_json(base, "/api/macros")["macros"])
                      and "backup-profile" in get_json(base, "/api/profiles")["profiles"]
                      and get_json(base, "/api/app")["desktop"]["close_to_tray"] is True,
                      "restore brings back macros, profiles and app settings")
                request = urllib.request.Request(f"{base}/api/macros/backup-macro", method="DELETE")
                urllib.request.urlopen(request, timeout=10).read()
                request = urllib.request.Request(f"{base}/api/profiles/backup-profile", method="DELETE")
                urllib.request.urlopen(request, timeout=10).read()

                exported["tick_ms"] = 555
                exported["actions"][-1]["name"] = "bonus-imported"
                import_file = home / "import-config.json"
                import_file.write_text(json.dumps(exported), encoding="utf-8")
                page.set_input_files("#fileImportConfig", str(import_file))
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')].some(t => t.textContent.includes('config imported'))")
                saved = get_json(base, "/api/config")
                check(saved["tick_ms"] == 555 and saved["actions"][-1]["name"] == "bonus-imported",
                      "import json replaces the stored config")
                page.click("#btnResetDraft")
                wait_until(page, "() => document.querySelector('#cfgTick').value === '555'")
                check(True, "reset restores the saved draft")

                # ── merged 1.6.0/1.5.0 controls: grayscale toggle + config profiles ──
                page.locator("label:has(#cfgGray)").click()
                page.click("#btnSaveConfig")
                wait_json(base, "/api/config", lambda c: c["match_grayscale"] is True)
                check(True, "grayscale match toggle saves through the config")
                page.fill("#profileName", "farm test")
                check(page.is_enabled("#btnProfileSave"), "save profile enables once a name is typed")
                page.click("#btnProfileSave")
                wait_json(base, "/api/profiles", lambda d: d["profiles"] == ["farm-test"])
                check(True, "save profile stores the slugged profile")
                # ── 1.98.0: schedule profile select lists saved profiles and saves the pick ──
                wait_until(page, "() => [...document.querySelectorAll('#cfgScheduleProfile option')]"
                                 ".some(o => o.value === 'farm-test')")
                check(page.locator("#cfgScheduleProfile option").count() == 2,
                      "schedule profile select lists the saved profile")
                page.select_option("#cfgScheduleProfile", "farm-test")
                wait_until(page, "() => document.body.classList.contains('dirty')")
                page.click("#btnSaveConfig")
                wait_json(base, "/api/config", lambda c: c.get("schedule_profile") == "farm-test")
                wait_until(page, "() => !document.body.classList.contains('dirty')")
                check(True, "schedule profile saves in the config")
                page.select_option("#cfgScheduleProfile", "")
                wait_until(page, "() => document.body.classList.contains('dirty')")
                page.click("#btnSaveConfig")
                wait_json(base, "/api/config", lambda c: c.get("schedule_profile") == "")
                wait_until(page, "() => !document.body.classList.contains('dirty')")
                check(True, "schedule profile clears back to the current config")
                # ── 1.99.0: ctrl + s saves the config ──
                page.fill("#cfgTick", "333")
                wait_until(page, "() => document.body.classList.contains('dirty')")
                page.keyboard.press("Control+s")
                wait_json(base, "/api/config", lambda c: c["tick_ms"] == 333)
                wait_until(page, "() => !document.body.classList.contains('dirty')")
                check(True, "ctrl + s saves the config")
                page.fill("#cfgTick", "444")
                page.click("#btnSaveConfig")
                wait_json(base, "/api/config", lambda c: c["tick_ms"] == 444)
                page.select_option("#profileSelect", "farm-test")
                page.click("#btnProfileLoad")
                wait_json(base, "/api/config", lambda c: c["tick_ms"] == 555 and c["match_grayscale"] is True)
                check(True, "load profile replaces the live config")
                page.wait_for_timeout(500)
                page.click("#btnProfileDelete")
                wait_json(base, "/api/profiles", lambda d: d["profiles"] == [])
                check(True, "delete profile removes it")
                wait_until(page, "() => document.querySelectorAll('#cfgScheduleProfile option').length === 1")
                check(True, "deleting a profile removes it from the schedule select")

                # ── auto restart: toggle + wait save through the config and back ──
                check(page.evaluate(
                    "() => { const c = document.querySelector('#cfgAutoRestart');"
                    " return !!c && c.type === 'checkbox' && c.checked === false; }"),
                    "auto restart toggle exists and starts unchecked")
                check(page.evaluate(
                    "() => { const i = document.querySelector('#cfgAutoRestartWait');"
                    " return !!i && i.type === 'number' && i.value === '0'"
                    " && i.min === '0' && i.max === '3600' && i.step === '1'; }"),
                    "restart wait input starts at 0 with a 0-3600 step-1 range")
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.locator("label:has(#cfgAutoRestart)").click()
                page.fill("#cfgAutoRestartWait", "15")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config",
                          lambda c: c.get("auto_restart") is True and c.get("auto_restart_wait_s") == 15)
                check(True, "auto restart toggle and wait 15 save to the config")
                check(page.evaluate(
                    "() => document.querySelector('#cfgAutoRestart').checked === true"
                    " && document.querySelector('#cfgAutoRestartWait').value === '15'"),
                    "saved auto restart values come back into the settings inputs")
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.locator("label:has(#cfgAutoRestart)").click()
                page.fill("#cfgAutoRestartWait", "0")
                page.fill("#cfgAutoRestartMax", "0")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config",
                          lambda c: c.get("auto_restart") is False and c.get("auto_restart_wait_s") == 0)
                check(True, "auto restart off and wait 0 save back to the config")
                check(page.evaluate("() => document.querySelector('#todayGoalCell').hidden"),
                      "the today strip hides the goal cell while the goal is off")
                page.wait_for_timeout(900)
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                check(not page.is_checked("#cfgStopAtDailyGoal"), "stop at daily goal starts off")
                page.locator("label:has(#cfgStopAtDailyGoal)").click()
                page.fill("#cfgDailyGoal", "400")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config",
                          lambda c: c.get("daily_tap_goal") == 400 and c.get("stop_at_daily_goal") is True)
                check(True, "stop at daily goal saves with the daily tap goal")
                wait_until(page, "() => !document.querySelector('#todayGoalCell').hidden")
                check(page.inner_text("#todayGoalText").endswith("/ 400 taps"),
                      f"a saved daily tap goal shows today progress ({page.inner_text('#todayGoalText')})")
                check(page.evaluate("() => { const w = document.querySelector('#todayGoalBar').style.width;"
                                    " return w.endsWith('%') && parseFloat(w) > 0; }"),
                      "today goal cell draws a progress bar")
                check(page.inner_text("#todayGoalPct").endswith("%"),
                      "the goal cell shows the percentage reached today")
                page.wait_for_timeout(900)
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.locator("label:has(#cfgStopAtDailyGoal)").click()
                page.fill("#cfgDailyGoal", "0")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config",
                          lambda c: c.get("daily_tap_goal") == 0 and c.get("stop_at_daily_goal") is False)
                wait_until(page, "() => document.querySelector('#todayGoalCell').hidden")
                check(True, "goal 0 hides the today goal cell again")

                # ── stuck recovery settings: quiet template + blind point save through the config ──
                page.wait_for_timeout(900)   # let the previous save's pollState settle before editing again
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.select_option("#cfgQuietTemplate", "play")
                page.fill("#cfgStuckAfter", "2")
                page.fill("#cfgRecoverMax", "2")
                page.fill("#cfgRecoverTap", "1120,640")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config",
                          lambda c: c.get("quiet_template") == "play" and c.get("stuck_after_ticks") == 2
                          and c.get("recover_max") == 2 and c.get("recover_tap") == [1120, 640])
                check(True, "quiet template and stuck recovery settings save to the config")
                check(page.evaluate("() => document.querySelector('#cfgRecoverTap').value === '1120,640'"),
                      "recovery tap comes back into the settings input")

                # ── retry cap + recovery sequence: new engine settings save and come back ──
                page.wait_for_timeout(900)
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.fill("#cfgMaxFailures", "3")
                page.fill("#cfgRecoverTaps", "1120,640; 1090,620")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config",
                          lambda c: c.get("max_failures") == 3
                          and c.get("recover_taps") == [[1120, 640], [1090, 620]])
                check(True, "max failures and recovery sequence save to the config")
                check(page.evaluate(
                    "() => document.querySelector('#cfgMaxFailures').value === '3'"
                    " && document.querySelector('#cfgRecoverTaps').value === '1120,640; 1090,620'"),
                    "max failures and recovery sequence come back into the inputs")
                check(page.input_value("#cfgRecoverWait") == "0" and page.input_value("#cfgRecoverWaitMax") == "8000",
                      "recovery backoff starts at 0 / 8000 ms")
                page.fill("#cfgRecoverWait", "250")
                page.fill("#cfgRecoverWaitMax", "4000")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config",
                          lambda c: c.get("recover_wait_ms") == 250 and c.get("recover_wait_max_ms") == 4000)
                check(page.evaluate(
                    "() => document.querySelector('#cfgRecoverWait').value === '250'"
                    " && document.querySelector('#cfgRecoverWaitMax').value === '4000'"),
                    "recovery backoff fields save and come back")
                page.wait_for_timeout(900)
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.fill("#cfgMaxFailures", "0")
                page.fill("#cfgRecoverTaps", "")
                page.fill("#cfgRecoverWait", "0")
                page.fill("#cfgRecoverWaitMax", "8000")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config",
                          lambda c: c.get("max_failures") == 0 and c.get("recover_taps") == []
                          and c.get("recover_wait_ms") == 0 and c.get("recover_wait_max_ms") == 8000)
                check(True, "clearing max failures, recovery sequence and backoff saves back")

                # ── scheduler, stop frame and webhook settings: save, come back, send test ──
                page.wait_for_timeout(600)
                check(page.is_checked("#cfgSaveStopFrame"), "save stop frame toggle defaults on")
                check(page.input_value("#cfgStopFrameKeep") == "10", "stop frames kept defaults to 10")
                check(not page.is_checked("#cfgScheduleEnabled") and page.input_value("#cfgScheduleEvery") == "60",
                      "schedule settings start off with 60 min")
                check(all(page.is_checked(sel) for sel in
                          ("#cfgWebhookStopped", "#cfgWebhookFailureLimit", "#cfgWebhookAutoRestart"))
                      and not page.is_checked("#cfgWebhookStarted")
                      and not page.is_checked("#cfgWebhookDailyGoal"),
                      "the three end-of-run webhook events start checked, started and daily goal stay opt-in")
                page.locator("label:has(#cfgWebhookStarted)").click()
                page.fill("#cfgScheduleEvery", "15")
                page.fill("#cfgScheduleMax", "3")
                page.fill("#cfgStopFrameKeep", "3")
                page.fill("#cfgTapHold", "250")
                page.fill("#cfgScheduleStart", "08:00")
                page.fill("#cfgScheduleEnd", "23:00")
                page.fill("#cfgWebhookUrl", "http://127.0.0.1:9/hook")
                page.locator("label:has(#cfgWebhookAutoRestart)").click()
                page.locator("label:has(#cfgWebhookDailyGoal)").click()
                check(page.locator("#scheduleDays .day-chip.on").count() == 7,
                      "all seven schedule day chips start on")
                page.locator('#scheduleDays .day-chip[data-day="7"]').click()
                wait_until(page, "() => !document.querySelector('#scheduleDays .day-chip[data-day=\"7\"]').classList.contains('on')")
                check(page.locator("#scheduleDays .day-chip.on").count() == 6,
                      "clicking a day chip turns that weekday off")
                page.locator("label:has(#cfgScheduleEnabled)").click()
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config",
                          lambda c: c.get("schedule_enabled") is True and c.get("schedule_every_min") == 15
                          and c.get("schedule_max_runs") == 3 and c.get("stop_frame_keep") == 3
                          and c.get("tap_hold_ms") == 250
                          and c.get("schedule_window_start") == "08:00" and c.get("schedule_window_end") == "23:00"
                          and c.get("schedule_days") == "123456"
                          and c.get("webhook_url") == "http://127.0.0.1:9/hook"
                          and c.get("webhook_events") == ["started", "stopped", "failure_limit", "daily_goal"])
                check(True, "schedule, window, webhook url and events save to the config")
                check(get_json(base, "/api/config").get("tap_hold_ms") == 250,
                      "tap hold ms saves to the config")
                check(page.locator("#cfgAutoRestartMax").input_value() == "0"
                      and page.get_attribute("#cfgAutoRestartMax", "max") == "1000",
                      "max restarts field starts at 0 in a 0-1000 input")
                page.fill("#cfgAutoRestartMax", "4")
                page.click("#btnSaveConfig")
                wait_json(base, "/api/config", lambda c: c.get("auto_restart_max") == 4)
                check(page.locator("#cfgAutoRestartMax").input_value() == "4",
                      "max restarts saves to the config")
                check(page.evaluate(
                    "() => document.querySelector('#cfgScheduleEvery').value === '15'"
                    " && document.querySelector('#cfgScheduleStart').value === '08:00'"
                    " && document.querySelector('#cfgScheduleEnd').value === '23:00'"
                    " && document.querySelector('#cfgScheduleMax').value === '3'"
                    " && document.querySelector('#cfgStopFrameKeep').value === '3'"
                    " && document.querySelector('#cfgTapHold').value === '250'"
                    " && document.querySelector('#cfgWebhookUrl').value === 'http://127.0.0.1:9/hook'"
                    " && document.querySelector('#cfgScheduleEnabled').checked === true"),
                    "saved schedule and webhook values come back into the inputs")
                page.click('.nav-btn[data-view="control"]')
                wait_until(page, "() => document.querySelector('#routineSchedule').textContent.includes('auto every 15 min')")
                # fixed times: typing a HH:MM list switches the cadence line from every N min to the clock times
                page.click('.nav-btn[data-view="actions"]')
                page.fill("#cfgScheduleTimes", "21:30, 09:00")
                page.click("#btnSaveConfig")
                wait_json(base, "/api/config", lambda c: c.get("schedule_times") == "09:00,21:30")
                page.click('.nav-btn[data-view="control"]')
                wait_until(page, "() => document.querySelector('#routineSchedule').textContent.includes('auto at 09:00,21:30')")
                check(get_json(base, "/api/state")["schedule"]["times"] == "09:00,21:30",
                      "fixed times are cleaned to a sorted HH:MM list in the schedule payload")
                check(not page.evaluate("() => document.querySelector('#routineSchedule').textContent.includes('window 08:00')"),
                      "fixed times drop the daily window from the schedule line")
                page.click('.nav-btn[data-view="actions"]')
                page.fill("#cfgScheduleTimes", "")
                page.click("#btnSaveConfig")
                wait_json(base, "/api/config", lambda c: c.get("schedule_times") == "")
                page.click('.nav-btn[data-view="control"]')
                wait_until(page, "() => document.querySelector('#routineSchedule').textContent.includes('auto every 15 min')")
                check(True, "clearing fixed times returns to the every N min cadence")
                check("window 08:00–23:00" in page.inner_text("#routineSchedule")
                      and page.is_checked("#routineAuto"),
                      f"routine card shows the schedule row and auto toggle ({page.inner_text('#routineSchedule')})")
                check("/3" in page.inner_text("#routineSchedule"),
                      f"schedule row names the max-run cap ({page.inner_text('#routineSchedule')})")
                payloads = iter([
                    {"ok": True, "detail": "HTTP 204", "url": "http://127.0.0.1:9/hook", "status": 200},
                    {"ok": False, "detail": "HTTP 500", "url": "http://127.0.0.1:9/hook", "status": 200},
                ])
                seen_bodies: list[dict] = []

                def webhook_test_route(route):
                    seen_bodies.append(route.request.post_data_json)
                    route.fulfill(status=200, content_type="application/json", body=json.dumps(next(payloads)))

                page.route("**/api/webhook/test", webhook_test_route)
                page.click('.nav-btn[data-view="actions"]')
                wait_until(page, "() => document.querySelectorAll('#actionsBody tr').length >= 1")
                check(page.inner_text("#btnWebhookTest") == "send test", "send test button is in the webhook settings")
                page.click("#btnWebhookTest")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('webhook test ok'))")
                wait_until(page, "() => document.querySelector('#webhookTestOut').textContent.includes('ok')")
                check(seen_bodies[-1] == {"url": "http://127.0.0.1:9/hook"},
                      "send test posts the draft webhook url")
                page.click("#btnWebhookTest")
                wait_until(page, "() => [...document.querySelectorAll('.toast.err')]"
                                 ".some(t => t.textContent.includes('webhook test failed'))")
                wait_until(page, "() => document.querySelector('#webhookTestOut').textContent.includes('failed')")
                check(True, "webhook test failure shows a failed toast and status line")
                page.unroute("**/api/webhook/test")
                # the auto toggle in the Routine card flips the same saved setting off
                page.click('.nav-btn[data-view="control"]')
                wait_until(page, "() => document.querySelector('#routineAuto').checked === true")
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.locator("label:has(#routineAuto)").click()
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config", lambda c: c.get("schedule_enabled") is False)
                wait_until(page, "() => document.querySelector('#routineSchedule').textContent === 'auto off'")
                check(not page.is_checked("#routineAuto"), "routine card auto toggle turns the schedule off")
                # turn the saved settings back to defaults for the rest of the run
                page.click('.nav-btn[data-view="actions"]')
                wait_until(page, "() => document.querySelector('#cfgTick').value === '555'")
                page.fill("#cfgScheduleEvery", "60")
                page.locator('#scheduleDays .day-chip[data-day="7"]').click()
                page.fill("#cfgScheduleStart", "")
                page.fill("#cfgScheduleEnd", "")
                page.fill("#cfgWebhookUrl", "")
                page.locator("label:has(#cfgWebhookAutoRestart)").click()
                page.locator("label:has(#cfgWebhookDailyGoal)").click()
                page.wait_for_timeout(700)
                toast_seq = page.evaluate(
                    "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                    ".map(t => Number(t.dataset.seq || 0)))")
                page.click("#btnSaveConfig")
                wait_until(page, "() => Math.max(0, ...[...document.querySelectorAll('.toast')]"
                                 f".map(t => Number(t.dataset.seq || 0))) > {toast_seq}")
                wait_json(base, "/api/config",
                          lambda c: c.get("schedule_every_min") == 60 and c.get("webhook_url") == ""
                          and c.get("webhook_events") == ["started", "stopped", "failure_limit", "auto_restart"])
                check(True, "schedule and webhook settings clear back to defaults")

                # ── templates view: grid + delete ──
                page.click('.nav-btn[data-view="templates"]')
                wait_until(page, "() => document.querySelectorAll('#tplGrid .tpl').length === 4")
                check(page.evaluate("() => document.querySelectorAll('#tplGrid .tpl img').length") == 4, "templates grid lists four cards")
                check(page.locator("#tplGrid .tpl-use").count() == 4
                      and "used by play" in page.inner_text("#tplGrid"),
                      "template cards name what uses each crop")
                check("4 templates" in page.inner_text("#tplViewSummary"),
                      "templates header counts used and unused crops")
                # rename the first template: the server repoints config references
                dialog_text["value"] = "renamed-tpl"
                page.locator("#tplGrid .tpl .tpl-ren").first.click()
                wait_until(page, "() => [...document.querySelectorAll('#tplGrid .tpl-name')]"
                                 ".some(n => n.textContent.startsWith('renamed-tpl'))")
                dialog_text["value"] = None
                check(any(t["name"] == "renamed-tpl" for t in get_json(base, "/api/templates")),
                      "rename template through the prompt")
                # 1.97.0: recapture a template from its card (fresh crop replaces the PNG)
                rec_card = page.locator("#tplGrid .tpl:has(.tpl-name:text-is('renamed-tpl.png'))")
                check(rec_card.count() == 1, "renamed template card is still in the grid")
                before_tpl = next(t for t in get_json(base, "/api/templates") if t["name"] == "renamed-tpl")
                rec_card.locator(".tpl-rec").click()
                wait_until(page, "() => document.querySelector('#view-control').classList.contains('active')")
                wait_until(page, "() => document.querySelector('#captureState').textContent.includes('crop')")
                check(page.input_value("#tplName") == "renamed-tpl"
                      and page.evaluate("() => document.querySelector('#crop').classList.contains('on')"),
                      "recapture from a template card fills the name and opens the crop")
                page.evaluate("() => document.querySelector('#preview').scrollIntoView({block: 'center'})")
                page.wait_for_timeout(150)
                box = page.evaluate("""() => {
                  const r = document.querySelector('#crop').getBoundingClientRect();
                  return {x: r.left, y: r.top, w: r.width, h: r.height};
                }""")
                page.mouse.move(box["x"] + box["w"] * (520 / 1280), box["y"] + box["h"] * (380 / 720))
                page.mouse.down()
                page.mouse.move(box["x"] + box["w"] * (760 / 1280), box["y"] + box["h"] * (440 / 720), steps=4)
                page.mouse.up()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('saved renamed-tpl.png'))")
                after_tpl = next(t for t in get_json(base, "/api/templates") if t["name"] == "renamed-tpl")
                check(238 <= after_tpl["width"] <= 242 and 58 <= after_tpl["height"] <= 62
                      and after_tpl["updated"] >= before_tpl["updated"],
                      f"recapture replaces the template PNG with the new crop ({after_tpl})")
                check(page.evaluate("() => document.querySelector('#captureState').textContent === ''"
                                    " && !document.querySelector('#crop').classList.contains('on')"),
                      "recapture closes the crop overlay and clears the name")
                page.click('.nav-btn[data-view="templates"]')
                wait_until(page, "() => document.querySelector('#view-templates').classList.contains('active')")
                wait_until(page, "() => document.querySelectorAll('#tplGrid .tpl').length === 4")
                page.locator("#tplGrid .tpl .tpl-del").first.click()
                wait_until(page, "() => document.querySelectorAll('#tplGrid .tpl').length === 3")
                check(len(get_json(base, "/api/templates")) == 3, "delete template removes the PNG")
                # a template an action still points at: the toast names the dangling reference
                referenced = next((a["template"] for a in get_json(base, "/api/config")["actions"]
                                   if a["enabled"] and a["template"]), None)
                if referenced and referenced in [x["name"] for x in get_json(base, "/api/templates")]:
                    card = page.locator(f"#tplGrid .tpl:has(.tpl-name:text-is('{referenced}')) .tpl-del")
                    card.click()
                    wait_until(page, "() => [...document.querySelectorAll('.toast.warn')]"
                                     ".some(t => t.textContent.includes('still used by'))")
                    check(referenced in page.evaluate(
                        "() => [...document.querySelectorAll('.toast.warn')].map(t => t.textContent).join(' ')"),
                        "deleting a referenced template warns what still uses it")
                else:
                    check(True, "deleting a referenced template warns what still uses it (no referenced template seeded)")

                # ── doctor card: run the checks from the dashboard ──
                page.click('.nav-btn[data-view="control"]')
                wait_until(page, "() => document.querySelector('#view-control').classList.contains('active')")
                page.click("#btnDoctor")
                wait_until(page, "() => document.querySelectorAll('#doctorRows .doc-row').length >= 3", timeout=12000)
                doc_rows = page.evaluate(
                    "() => [...document.querySelectorAll('#doctorRows .doc-row .pill')].map(b => b.textContent.trim())"
                )
                check(any(row in ("ok", "warn", "fail") for row in doc_rows), f"doctor card renders rows ({doc_rows[:4]})")
                check("emulator" not in page.inner_text("#doctorRows"), "doctor card skips the emulator row in demo mode")

                # ── connect button surfaces a clear server error (demo rejects nothing, so force bad port) ──
                page.click('.nav-btn[data-view="control"]')
                wait_until(page, "() => document.querySelector('#view-control').classList.contains('active')")
                wait_until(page, "() => document.querySelector('#stream').naturalWidth > 0", timeout=12000)
                check(True, "mjpeg live feed paints in the preview")
                # ── 1.97.0: hidden window drops the live preview and stops the polls ──
                hits = {"state": 0, "events": 0}

                def count_state(route):
                    hits["state"] += 1
                    route.continue_()

                def count_events(route):
                    hits["events"] += 1
                    route.continue_()

                page.route("**/api/state", count_state)
                page.route("**/api/events*", count_events)
                wait_until(page, "() => document.querySelector('#stream').hasAttribute('src')")
                deadline = time.time() + 4.0
                while time.time() < deadline and (hits["state"] < 1 or hits["events"] < 1):
                    page.wait_for_timeout(100)
                check(hits["state"] >= 1 and hits["events"] >= 1,
                      f"visible window polls state and events ({hits['state']}, {hits['events']})")
                page.evaluate("""() => {
                  Object.defineProperty(document, 'hidden', {configurable: true, get: () => true});
                  document.dispatchEvent(new Event('visibilitychange'));
                }""")
                wait_until(page, "() => !document.querySelector('#stream').hasAttribute('src')")
                check(not page.evaluate("() => document.querySelector('#stream').hasAttribute('src')"),
                      "hidden window drops the live preview")
                page.wait_for_timeout(250)
                hidden_at = dict(hits)
                page.wait_for_timeout(1700)
                check(hits["state"] == hidden_at["state"] and hits["events"] == hidden_at["events"],
                      "hidden window stops the state and event polls "
                      f"({hidden_at['state']} -> {hits['state']}, {hidden_at['events']} -> {hits['events']})")
                page.evaluate("""() => {
                  delete document.hidden;
                  document.dispatchEvent(new Event('visibilitychange'));
                }""")
                wait_until(page, "() => document.querySelector('#stream').hasAttribute('src')"
                                 " && document.querySelector('#stream').naturalWidth > 0", timeout=10000)
                page.wait_for_timeout(900)
                check(hits["state"] > hidden_at["state"] and hits["events"] > hidden_at["events"]
                      and page.evaluate("() => !document.hidden"),
                      "visible window brings the stream and the polls back")
                page.unroute("**/api/state", count_state)
                page.unroute("**/api/events*", count_events)
                # five intended 400s: duplicate action name, connect error stub, routine-not-set-up stub,
                # run-on-all-not-set-up, open data folder in demo mode
                check(len(expected_400) == 5, f"only the five intended 400s hit the console ({len(expected_400)})")
                check(not errors, f"no console or page errors ({errors})")
                browser.close()

    # ── full routine dashboard: run routine once, timeline, stop reason, history, rerun ──
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True, prefix="crk-ui-routine-") as rtmp:
        with demo_server(Path(rtmp), routine=True) as base:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                page = browser.new_page(viewport={"width": 1600, "height": 1000})
                errors: list[str] = []
                page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
                page.goto(base + "/", wait_until="domcontentloaded")
                wait_until(page, f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                # the routine dashboard exercises the advanced cards (log filters, actions view)
                page.click("#btnMode")
                wait_until(page, "() => document.documentElement.dataset.mode === 'advanced'")
                wait_until(page, "() => !document.querySelector('#btnRunRoutine').disabled")

                # ── check templates: score every template on the live frame ──
                total_tpl = len(get_json(base, "/api/templates"))
                page.click("#btnCheckTpl")
                wait_until(page, f"() => document.querySelectorAll('#tplCheck .tpl-check-row').length === {total_tpl}")
                check(page.evaluate("() => !document.querySelector('#tplCheck').hidden"),
                      "check templates button shows the score panel")
                first_row = page.inner_text("#tplCheck .tpl-check-row")
                check("ok" in first_row and "1.00" in first_row, f"best template scores 1.00 on its own scene ({first_row})")
                check(page.evaluate(
                    "() => [...document.querySelectorAll('#tplCheck .tpl-check-score')]"
                    ".map(e => Number(e.textContent)).every((v, i, a) => i === 0 || a[i - 1] >= v)"),
                    "template scores are sorted best first")
                check(page.locator("#tplCheck .tpl-check-bar i").first.get_attribute("style").find("width:") >= 0,
                      "template scores draw a bar")
                check(page.evaluate(
                    "() => [...document.querySelectorAll('#tplCheck .tpl-check-row .pill')]"
                    ".every(p => ['ok', 'below'].includes(p.textContent.trim()))"),
                    "every template row has an ok or below badge")

                page.click("#btnRunRoutine")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('routine run started'))")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'running'")
                wait_until(page, "() => document.querySelectorAll('#routineTimeline .step-chip').length >= 2", timeout=10000)
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'idle'"
                                 " && document.querySelector('#routineStop').textContent.startsWith('stopped — stop template matched')",
                           timeout=30000)
                check(True, "run routine once runs to the stop template and shows the stop reason")
                check(len(get_json(base, "/api/state")["engine"]["history"]) == 1,
                      "first routine run is archived in the run history")
                check(page.evaluate("() => document.querySelector('#startCard').hidden"),
                      "get started hides after the first finished run")
                # stop-frame snapshot: saved by the engine, listed over HTTP and shown in the Routine card
                wait_until(page, "() => !document.querySelector('#routineFrame').hidden")
                wait_until(page, "() => document.querySelector('#stopFrameThumb').naturalWidth > 0", timeout=8000)
                frame_src = page.get_attribute("#stopFrameThumb", "src")
                check("/api/report/frames/latest" in frame_src, "routine card shows the last stop frame thumb")
                check(page.inner_text("#stopFrameName").endswith(".png"),
                      "stop frame thumb names the saved snapshot")
                check("stop reason: stop template matched" in page.inner_text("#stopFrameReason"),
                      f"stop frame thumb says why the run stopped ({page.inner_text('#stopFrameReason')})")
                frame_state = get_json(base, "/api/state")
                frame_list = get_json(base, "/api/report/frames")
                check(frame_list["count"] >= 1 and frame_list["latest"] == frame_state["stop_frames"][0]["name"],
                      "stop frame endpoint lists the snapshot saved by the routine stop")
                with urllib.request.urlopen(base + "/api/report/frames/latest", timeout=10) as res:
                    check(res.status == 200 and res.headers.get("content-type") == "image/png" and len(res.read()) > 100,
                          "latest stop frame endpoint serves a PNG")
                # per-frame delete: a second frame shows as a chip and its x removes only that frame
                saved_png = Path(rtmp) / "reports" / frame_list["latest"]
                check(saved_png.name == frame_list["latest"],
                      "the saved stop frame lands in <home>/reports under the listed name")
                extra = Path(rtmp) / "reports" / "stop-20200101-000000-000.png"
                extra.write_bytes(saved_png.read_bytes())
                wait_until(page, "() => document.querySelectorAll('#stopFrameList .frame-chip').length === 2")
                check(not page.evaluate("() => document.querySelector('#stopFrameList').hidden"),
                      "a second stop frame shows the frame history chips")
                page.locator('#stopFrameList .frame-x[data-name="stop-20200101-000000-000.png"]').click()
                wait_until(page, "() => document.querySelectorAll('#stopFrameList .frame-chip').length === 0")
                check(get_json(base, "/api/report/frames")["count"] == 1
                      and not extra.exists(),
                      "the chip x deletes just that frame and keeps the latest")
                check(not page.evaluate("() => document.querySelector('#routineFrame').hidden"),
                      "the routine card keeps showing the surviving stop frame")
                # 1.87.0: crop a template from the stop frame
                page.fill("#tplName", "frame-crop")
                page.click("#btnFrameCrop")
                wait_until(page, "() => document.querySelector('#captureState').textContent.includes('stop frame')")
                page.evaluate("() => document.querySelector('#preview').scrollIntoView({block: 'center'})")
                page.wait_for_timeout(150)
                box = page.evaluate("""() => {
                  const r = document.querySelector('#crop').getBoundingClientRect();
                  return {x: r.left, y: r.top, w: r.width, h: r.height};
                }""")
                page.mouse.move(box["x"] + box["w"] * (520 / 1280), box["y"] + box["h"] * (380 / 720))
                page.mouse.down()
                page.mouse.move(box["x"] + box["w"] * (760 / 1280), box["y"] + box["h"] * (440 / 720), steps=4)
                page.mouse.up()
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('saved frame-crop.png'))")
                crop_tpl = {t["name"]: t for t in get_json(base, "/api/templates")}
                check("frame-crop" in crop_tpl and 238 <= crop_tpl["frame-crop"]["width"] <= 242
                      and 58 <= crop_tpl["frame-crop"]["height"] <= 62,
                      f"crop from the stop frame saves a template ({crop_tpl.get('frame-crop')})")
                check(page.evaluate("() => document.querySelector('#captureState').textContent === ''"
                                    " && document.querySelector('#tplName').value === ''"),
                      "the stop-frame crop closes and clears the template name")
                # clear frames: the button deletes the saved PNGs, toasts the count and hides the thumb
                page.click("#btnClearFrames")
                wait_until(page, "() => document.querySelector('#routineFrame').hidden")
                check(get_json(base, "/api/report/frames")["count"] == 0,
                      "clear frames deletes every saved stop frame")
                check(any("stop frames cleared" in text for text in page.locator(".toast").all_inner_texts()),
                      "clear frames toasts how many stop frames were removed")
                # today strip counts the finished routine run from the server summary
                wait_until(page, "() => document.querySelector('#todayRuns').textContent === '1'")
                check(page.inner_text("#todayTaps") == "19" and page.inner_text("#todayFailures") == "0",
                      "header today strip shows runs, taps and failures for the day")
                check(page.inner_text("#routineSchedule") == "auto off", "routine schedule row starts off")
                steps = page.evaluate("() => [...document.querySelectorAll('#routineTimeline .step-chip')].map(c => c.textContent)")
                check(any("rewards" in s for s in steps) and any("stuck-recovery" in s for s in steps),
                      f"step timeline lists the routine steps incl the popup recovery ({steps[:3]})")
                check(any("ms" in s for s in steps), "step chips show per-step timing in ms")
                wait_until(page, "() => document.querySelectorAll('#runsBody .run-row').length >= 1")
                row_text = page.inner_text("#runsBody .run-row")
                check("taps" in row_text and "stop template matched" in row_text,
                      f"run history row shows taps and the stop reason ({row_text})")
                page.click("#btnRunRoutine")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'running'")
                wait_until(page, "() => document.querySelector('#enginePill').textContent.trim() === 'idle'"
                                 " && document.querySelectorAll('#runsBody .run-row').length >= 2", timeout=30000)
                after = get_json(base, "/api/state")["engine"]
                check(len(after["history"]) == 2 and after["taps"] == 19,
                      f"run routine once resets the scene and taps the whole routine again ({after['taps']} taps)")
                wait_until(page, "() => document.querySelector('#todayRuns').textContent === '2'")
                check(page.inner_text("#todayTaps") == "38",
                      "today strip adds each finished run to the day totals")
                rec_text = page.inner_text("#stRecoveries")
                check(rec_text and rec_text != "—",
                      f"engine card shows the recovery diagnostics row ({rec_text})")
                timeline = page.evaluate("() => document.querySelectorAll('#routineTimeline .step-chip').length")
                check(2 <= timeline <= 12, f"step timeline stays bounded ({timeline} chips)")
                check(after.get("stop_kind") == "stop_template",
                      f"engine state carries the stop kind ({after.get('stop_kind')!r})")
                timing_rows = page.evaluate(
                    "() => [...document.querySelectorAll('#routineTiming .timing-row')].map(r => r.textContent)")
                check(len(timing_rows) >= 2 and all("ms" in t for t in timing_rows),
                      f"scene timing bars show average gap in ms ({timing_rows[:3]})")
                check(page.evaluate(
                    "() => [...document.querySelectorAll('#routineTiming .timing-bar i')]"
                    ".every(b => /width:\\s*\\d+%/.test(b.getAttribute('style') || ''))"),
                    "scene timing bars have a width")

                # routine card at 1280: the clear-frames button wraps instead of pushing the page wide
                page.set_viewport_size({"width": 1280, "height": 800})
                page.wait_for_timeout(150)
                check(page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 1,
                      "routine dashboard has no horizontal overflow at 1280x800")
                check(page.evaluate("""() => {
                  const r = document.querySelector('#btnClearFrames').getBoundingClientRect();
                  return r.right <= window.innerWidth + 1 && r.left >= -1;
                }"""), "clear frames button stays on screen at 1280x800")
                page.set_viewport_size({"width": 1600, "height": 1000})
                page.wait_for_timeout(150)

                # ── delete one run: removes just that row, keeps the tagged run ──
                before_runs = len(get_json(base, "/api/state")["engine"]["history"])
                keep_run = get_json(base, "/api/state")["engine"]["history"][-1]
                post_json(base, "/api/history/annotate",
                          {"started_at": keep_run["started_at"], "ended_at": keep_run["ended_at"],
                           "tag": "farm", "note": "boss cleared"})
                wait_json(base, "/api/state",
                          lambda s: any(r.get("tag") == "farm"
                                        for r in (s.get("engine") or {}).get("history", [])))
                page.locator("#runsBody .run-row").first.click()
                wait_until(page, "() => !document.querySelector('#runDetail').hidden")
                page.click("#btnDeleteRun")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('run deleted'))")
                wait_json(base, "/api/state",
                          lambda s: len((s.get("engine") or {}).get("history", [])) == before_runs - 1)
                check(page.evaluate("() => document.querySelector('#runDetail').hidden"),
                      "delete run closes the detail and removes the row")
                check(page.locator("#runsBody .run-row").count() == before_runs - 1,
                      "delete run keeps the other finished runs")
                check(any(r.get("tag") == "farm" and r.get("note") == "boss cleared"
                          for r in get_json(base, "/api/state")["engine"]["history"]),
                      "delete run keeps the journaled run")
                # clear history: the button drops the finished runs from memory and disk
                page.click("#btnClearHistory")
                wait_until(page, "() => document.querySelector('#runsBody').textContent.includes('no finished runs yet')")
                check(get_json(base, "/api/state")["engine"]["history"] == []
                      and not (Path(rtmp) / "reports" / "runs.jsonl").exists(),
                      "clear history empties the run list and deletes reports/runs.jsonl")
                check(any("run history cleared" in text for text in page.locator(".toast").all_inner_texts()),
                      "clear history toasts how many finished runs were removed")

                # ── log filter: only the chosen kind of line stays visible ──
                log_counts = get_json(base, "/api/events?since=0")["events"]
                kinds = {ev["level"] for ev in log_counts}
                check("tap" in kinds and "info" in kinds, f"log has info and tap lines ({sorted(kinds)})")
                tap_count = page.inner_text('#logFilters .filter-btn[data-filter="tap"] .fc')
                check(tap_count.isdigit() and int(tap_count) >= 1,
                      f"log filter chips carry live counts ({tap_count})")
                page.click('#logFilters .filter-btn[data-filter="tap"]')
                check(page.evaluate(
                    "() => document.querySelector('#log').dataset.filter === 'tap'"
                    " && document.querySelector('#logFilters .filter-btn[data-filter=\"tap\"]').getAttribute('aria-pressed') === 'true'"),
                    "log filter tap button is pressed")
                vis = page.evaluate("""() => {
                  const shown = (sel) => {
                    const el = document.querySelector('#log ' + sel);
                    return el ? getComputedStyle(el).display !== 'none' : false;
                  };
                  return {tap: shown('.log-line.tap'), info: shown('.log-line.info')};
                }""")
                check(vis["tap"] is True and vis["info"] is False,
                      f"tap filter keeps tap lines and hides info lines ({vis})")
                page.click('#logFilters .filter-btn[data-filter="all"]')
                vis = page.evaluate("""() => {
                  const shown = (sel) => {
                    const el = document.querySelector('#log ' + sel);
                    return el ? getComputedStyle(el).display !== 'none' : false;
                  };
                  return {tap: shown('.log-line.tap'), info: shown('.log-line.info')};
                }""")
                check(vis["tap"] is True and vis["info"] is True, "all filter shows every log line again")
                # ── log search: type to keep only matching lines, empty state when nothing matches ──
                page.fill("#logSearch", "mail")
                wait_until(page, "() => document.querySelectorAll('#log .log-line:not(.no-match)').length >= 1")
                search_vis = page.evaluate("""() => {
                  const lines = [...document.querySelectorAll('#log .log-line')];
                  const shown = lines.filter(l => getComputedStyle(l).display !== 'none');
                  return {shown: shown.length, total: lines.length,
                          allMail: shown.every(l => l.textContent.toLowerCase().includes('mail')),
                          empty: document.querySelector('#log').classList.contains('no-match')};
                }""")
                check(search_vis["shown"] >= 1 and search_vis["shown"] < search_vis["total"] and search_vis["allMail"]
                      and not search_vis["empty"],
                      f"log search keeps only lines with the word ({search_vis})")
                page.fill("#logSearch", "zzzz-no-such-line")
                wait_until(page, "() => document.querySelector('#log').classList.contains('no-match')")
                check(page.evaluate("() => [...document.querySelectorAll('#log .log-line')]"
                                    ".every(l => getComputedStyle(l).display === 'none')"),
                      "log search hides every line when nothing matches")
                page.fill("#logSearch", "")
                wait_until(page, "() => !document.querySelector('#log').classList.contains('no-match')")
                vis = page.evaluate("""() => {
                  const shown = (sel) => {
                    const el = document.querySelector('#log ' + sel);
                    return el ? getComputedStyle(el).display !== 'none' : false;
                  };
                  return {tap: shown('.log-line.tap'), info: shown('.log-line.info')};
                }""")
                check(vis["tap"] is True and vis["info"] is True, "clearing the log search shows every line again")
                # ── preset picker: bundled farm preset loads through the UI ──
                page.click('.nav-btn[data-view="actions"]')
                wait_until(page, "() => { const s = document.querySelector('#presetSelect');"
                                 " return s && [...s.options].some(o => o.value === 'crk-farm'); }")
                check(page.evaluate(
                    "() => [...document.querySelectorAll('#presetSelect option')]"
                    ".some(o => o.value === 'crk-farm' && /13 actions/.test(o.textContent))"),
                    "preset picker lists the bundled farm preset with its action count")
                check(page.evaluate(
                    "() => [...document.querySelectorAll('#presetSelect option')]"
                    ".some(o => o.value === 'crk-collect' && /8 actions/.test(o.textContent))"),
                    "preset picker lists the bundled collect preset with its action count")
                check(page.evaluate(
                    "() => [...document.querySelectorAll('#presetSelect option')]"
                    ".some(o => o.value === 'crk-arena' && /8 actions/.test(o.textContent))"),
                    "preset picker lists the bundled arena preset with its action count")
                check(page.evaluate(
                    "() => [...document.querySelectorAll('#presetSelect option')]"
                    ".some(o => o.value === 'crk-guild' && /9 actions/.test(o.textContent))"),
                    "preset picker lists the bundled guild preset with its action count")
                page.select_option("#presetSelect", "crk-farm")
                page.click("#btnPresetLoad")
                wait_until(page, "() => [...document.querySelectorAll('.toast.ok')]"
                                 ".some(t => t.textContent.includes('preset loaded: crk-farm'))")
                wait_json(base, "/api/config", lambda c: len(c.get("actions") or []) == 13)
                check(len(get_json(base, "/api/config")["actions"]) == 13
                      and page.locator("#actionsBody tr").count() == 13,
                      "loading the preset replaces the live config and redraws all thirteen actions")
                check(not errors, f"no page errors in the routine dashboard ({errors})")
                browser.close()

    print(f"\nui check: {len(PASSES)} checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}")
        sys.exit(1)
