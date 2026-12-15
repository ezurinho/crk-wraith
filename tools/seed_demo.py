#!/usr/bin/env python3
"""Seed a running --demo dashboard with the demo templates and a ready config.

Usage: start `python -m crkwraith --demo --no-browser --home <tmp>` then run
`python tools/seed_demo.py --base http://127.0.0.1:8791`.
Used for README screenshots and manual UI checks; touches nothing on disk.
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from crkwraith.demo import BUTTONS, DemoDevice

# button -> scene it is visible on in the demo state machine
BUTTON_SCENE = {
    "play": "home",
    "replay": "result",
    "claim": "result",
    "confirm": "reward",
}

ACTIONS = [
    {"name": "claim", "template": "claim", "threshold": 0.85, "cooldown_ms": 1500},
    {"name": "confirm", "template": "confirm", "threshold": 0.85, "cooldown_ms": 1200},
    {"name": "replay", "template": "replay", "threshold": 0.86, "cooldown_ms": 1500},
    {"name": "play", "template": "play", "threshold": 0.85, "cooldown_ms": 900},
]


def request(base: str, method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        base + path, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            return json.loads(res.read() or b"{}")
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"{method} {path} -> {exc.code}: {exc.read().decode(errors='replace')}") from exc


def seed(base: str) -> dict:
    """Upload the four demo templates and a ready config to a running --demo server."""
    for name, scene in BUTTON_SCENE.items():
        device = DemoDevice()
        device.scene = scene
        frame = device.capture()
        x, y, w, h, _label = BUTTONS[name]
        ok, buf = cv2.imencode(".png", frame[y:y + h, x:x + w])
        if not ok:
            raise SystemExit(f"could not encode {name}")
        data_url = "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode()
        request(base, "POST", "/api/templates", {"name": name, "png": data_url})

    config = {
        "confidence": 0.85,
        "tick_ms": 400,
        "template_width": 1280,
        "tap_jitter_px": 4,
        "tick_jitter_pct": 10,
        "fast_capture": True,
        "require_package": "com.devsisters.ck",
        "max_runtime_s": 0,
        "idle_limit_ticks": 0,
        "post_tap_ms": 0,
        "stop_template": "",
        "actions": [
            {**action, "tap": None, "offset": [0, 0], "roi": None, "enabled": True, "confirm_ticks": 1,
             "require_gone": False, "tap_all": False}
            for action in ACTIONS
        ],
    }
    request(base, "PUT", "/api/config", config)
    return request(base, "GET", "/api/state")


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the demo dashboard")
    parser.add_argument("--base", default="http://127.0.0.1:8791")
    args = parser.parse_args()
    state = seed(args.base)
    print(f"seeded {len(state['templates'])} templates, {len(state['config']['actions'])} actions")
    print(f"device {state['device']['width']}x{state['device']['height']} demo={state['device']['demo']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
