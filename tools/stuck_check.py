#!/usr/bin/env python3
"""Headless proof of stuck recovery on a synthetic device (no MuMu, no browser).

Builds templates from the DemoDevice scenes, runs the real engine against a
scripted demo that swaps the result screen for a popup, a maintenance notice, a
connection-lost screen and a session-expired login, and checks the engine clears
known scenes through configured actions while blind recovery clears unknown
traps with backoff and diagnostics. Also proves exhaustion stops clearly.
"""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from crkwraith.config import ActionSpec, Config  # noqa: E402
from crkwraith.demo import BUTTONS, DemoDevice  # noqa: E402
from crkwraith.engine import Engine, FrameHub  # noqa: E402
from crkwraith.events import EventLog  # noqa: E402
from crkwraith.templates import TemplateStore  # noqa: E402

POPUP_CLOSE = (1100, 146)
RETRY = (640, 472)


class ScriptedDemo(DemoDevice):
    def __init__(self, traps: list[str]) -> None:
        super().__init__()
        self.traps = list(traps)

    def tap(self, x: int, y: int) -> None:
        with self._lock:
            before = self.scene
            super().tap(x, y)
            if before == "home" and self.scene == "result" and self.traps:
                self.scene = self.traps.pop(0)


def crop(device: DemoDevice, scene: str, rect: tuple[int, int, int, int]) -> bytes:
    device.scene = scene
    frame = device.capture()
    x, y, w, h = rect
    ok, buf = cv2.imencode(".png", frame[y:y + h, x:x + w])
    assert ok
    return buf.tobytes()


def build_store(tmp: Path) -> TemplateStore:
    device = DemoDevice()
    store = TemplateStore(tmp / "templates")
    store.save_png("play", crop(device, "home", BUTTONS["play"][:4]))
    store.save_png("claim", crop(device, "result", BUTTONS["claim"][:4]))
    store.save_png("confirm", crop(device, "reward", BUTTONS["confirm"][:4]))
    store.save_png("close", crop(device, "popup", BUTTONS["close"][:4]))
    store.save_png("retry", crop(device, "disconnect", BUTTONS["retry"][:4]))
    store.save_png("battle", crop(device, "battle", (450, 478, 420, 62)))
    store.save_png("ok", crop(device, "maintenance", BUTTONS["ok"][:4]))
    store.save_png("login", crop(device, "login", BUTTONS["login"][:4]))
    return store


def wait_until(pred, timeout: float = 8.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.03)
    return False


def main() -> int:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True, prefix="crk-stuck-") as tmp:
        store = build_store(Path(tmp))
        log = EventLog()
        cfg = Config(
            tick_ms=150, confidence=0.9, stuck_after_ticks=2, recover_max=4,
            recover_taps=[[*POPUP_CLOSE], [*RETRY]], recover_wait_ms=80, recover_wait_max_ms=500,
            actions=[
                ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0),
                ActionSpec(name="ok", template="ok", threshold=0.9, cooldown_ms=0, require_gone=True),
                ActionSpec(name="login", template="login", threshold=0.9, cooldown_ms=0, require_gone=True),
                ActionSpec(name="claim", template="claim", threshold=0.9, cooldown_ms=0),
                ActionSpec(name="confirm", template="confirm", threshold=0.9, cooldown_ms=0),
            ],
        ).normalised()
        device = ScriptedDemo(["popup", "maintenance", "disconnect", "login"])
        engine = Engine(FrameHub(device), store, log, lambda: cfg)
        engine.start()
        try:
            reached = wait_until(
                lambda: any(ev["text"].startswith("confirm · score") for ev in log.since(0)[1])
            )
            engine.stop()
        finally:
            engine.stop()
        texts = [ev["text"] for ev in log.since(0)[1]]
        if not reached:
            print("FAIL: routine did not reach confirm")
            for line in texts[-12:]:
                print("  ", line)
            return 1
        taps = [t for t in texts if t.startswith(("play ·", "ok ·", "login ·", "claim ·", "confirm ·", "stuck-recovery · tap"))]
        for line in taps:
            print("  ", line)
        waits = [t for t in texts if t.startswith("stuck recovery · backoff ")]
        if engine.stats.recoveries != 2 or device.traps:
            print(f"FAIL: recoveries={engine.stats.recoveries} traps={device.traps}")
            return 1
        if not any(t.startswith("ok · score") for t in taps) or not any(t.startswith("login · score") for t in taps):
            print("FAIL: state-detected scenes (maintenance ok, login) did not fire their actions")
            return 1
        rec_log = engine.stats.to_json()["recovery_log"]
        if len(rec_log) != 2 or not all(item["resolved"] for item in rec_log):
            print(f"FAIL: recovery_log not resolved: {rec_log}")
            return 1
        if "stuck recovery worked after 1 tap(s)" not in texts:
            print("FAIL: recovery worked line missing")
            return 1
        if waits != ["stuck recovery · backoff 80ms (attempt 1)"] * 2:
            print(f"FAIL: unexpected backoff lines {waits}")
            return 1
        if not any(t.startswith("confirm · score") for t in taps):
            print("FAIL: confirm never fired")
            return 1
        # exhaustion path: dead screen with a single blind point and budget 2
        log2 = EventLog()
        cfg2 = Config(
            tick_ms=150, confidence=0.9, stuck_after_ticks=1, recover_max=2, recover_tap=[10, 10],
            recover_wait_ms=50, recover_wait_max_ms=100,
            actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
        ).normalised()
        dead = DemoDevice()
        dead.scene = "disconnect"
        engine2 = Engine(FrameHub(dead), store, log2, lambda: cfg2)
        engine2.start()
        try:
            stopped = wait_until(lambda: not engine2.running, timeout=5.0)
        finally:
            engine2.stop()
        if not stopped or engine2.stats.recoveries != 2:
            print(f"FAIL: exhaustion path stopped={stopped} recoveries={engine2.stats.recoveries}")
            return 1
        if "stuck recovery exhausted (2 taps)" not in engine2.stats.stop_reason:
            print(f"FAIL: stop reason {engine2.stats.stop_reason!r}")
            return 1
        print("ok  popup + disconnect blind-recovered; maintenance (ok) + login state-detected; round finished")
        print(f"ok  backoff waited 80ms twice (real match resets the step): {waits[0]}")
        print(f"ok  recovery diagnostics resolved: {rec_log[-1]}")
        print(f"ok  exhaustion stops cleanly: {engine2.stats.stop_reason}")
        print("pending for real MuMu: adb connect, captured MuMu templates (incl ok/update/login/skip), live game check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
