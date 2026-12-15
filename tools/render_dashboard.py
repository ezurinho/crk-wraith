#!/usr/bin/env python3
"""Render the dark CRK Wraith dashboard at 1920x1080 and 1366x768 with a live demo feed.

Starts a throwaway --demo server in a temp home, seeds the demo templates, drives headless
Chromium (no visible window), and writes PNGs under docs/renders/.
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
from seed_demo import seed  # noqa: E402

OUT = ROOT / "docs" / "renders"
SIZES = ((1920, 1080, "1920x1080"), (1366, 768, "1366x768"))


def main() -> int:
    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="crk-render-") as tmp:
        with demo_server(Path(tmp)) as base:
            seed(base)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                for width, height, tag in SIZES:
                    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
                    page = context.new_page()
                    page.goto(base + "/", wait_until="domcontentloaded")
                    page.wait_for_function(f"() => document.querySelector('#verChip').textContent.trim() === 'v{__version__}'")
                    page.wait_for_function("() => document.querySelector('#stream').naturalWidth > 0", timeout=15000)
                    page.click("#btnProbe")
                    page.wait_for_function("() => document.querySelectorAll('#probeRows .probe-row').length === 4", timeout=8000)
                    page.click("#btnStart")
                    page.wait_for_function("() => document.querySelector('#enginePill').textContent.trim() === 'running'")
                    page.wait_for_function("() => document.querySelector('#stFires').textContent.includes('×')", timeout=8000)
                    page.wait_for_timeout(700)
                    page.evaluate("() => window.scrollTo(0, 0)")
                    page.wait_for_timeout(120)
                    overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
                    if overflow:
                        raise SystemExit(f"horizontal overflow at {tag}")
                    page.screenshot(path=str(OUT / f"control-{tag}.png"))
                    page.click("#btnStop")
                    page.wait_for_function("() => document.querySelector('#enginePill').textContent.trim() === 'idle'")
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
                    print(f"rendered {tag}: control, actions" + (" , rgb" if tag == "1920x1080" else ""))
                    context.close()
                browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
