"""A complete Cookie Run Kingdom farm routine, proven against a synthetic device.

One round of the routine:

  home     three identical reward tiles, cleared in one tick by tap_all, then play
  battle   no buttons for two captures while the fight runs
  ready    a button behind confirm_ticks=2 (two matching ticks before it fires)
  result   claim
  reward   confirm -> next scene; one lagged capture still shows the reward screen,
           so only require_gone stops a second tap (its cooldown is 0)
  popup    an unknown event dialog with no template at all: two idle ticks trip the
           engine's stuck recovery, one blind tap at RECOVER_POINT closes it
  mail     a two-step popup: claim all (button disappears once claimed), then close
  home     next round; after max_loops rounds the out-of-tickets dialog replaces
           home and the stop template ends the run on that frame without tapping

``RoutineDevice`` renders the scenes and records every capture, tap and scene
transition with a monotonic timestamp. ``run_routine`` drives the real engine
through ``AppState`` in demo mode and ``validate_routine`` checks the proof.
"""
from __future__ import annotations

import base64
import itertools
import tempfile
import time
from collections.abc import Iterable
from pathlib import Path

import cv2
import numpy as np

from .demo import DemoDevice, FONT, draw_button, round_rect

# button name -> (x, y, w, h, label), 1280x720 canvas
ROUTINE_BUTTONS: dict[str, tuple[int, int, int, int, str]] = {
    "play":       (540, 470, 200, 76, "PLAY"),
    "reward":     (150, 600, 150, 64, "REWARD"),
    "ready":      (540, 540, 200, 76, "READY"),
    "claim":      (810, 560, 220, 76, "CLAIM"),
    "replay":     (250, 560, 220, 76, "REPLAY"),
    "confirm":    (460, 430, 360, 84, "CONFIRM"),
    "mail-claim": (330, 520, 260, 76, "CLAIM ALL"),
    "mail-close": (900, 520, 160, 76, "CLOSE"),
}
ROUTINE_REWARD_TILES: tuple[tuple[int, int], ...] = ((150, 600), (420, 600), (690, 600))
ROUTINE_STOP_PANEL: tuple[int, int, int, int] = (340, 240, 600, 220)
# corner close box of the unknown event popup, and the blind tap point inside it
RECOVER_BOX: tuple[int, int, int, int] = (1060, 596, 120, 88)
RECOVER_POINT: tuple[int, int] = (1120, 640)
ROUTINE_SCENES: dict[str, tuple[str, ...]] = {
    "home":   ("play", "reward"),
    "battle": (),
    "ready":  ("ready",),
    "result": ("replay", "claim"),
    "reward": ("confirm",),
    "popup":  (),
    "mail":   ("mail-claim", "mail-close"),
    "empty":  (),
}
# template name -> (scene it is cropped from, crop rectangle x, y, w, h)
ROUTINE_CROPS: dict[str, tuple[str, tuple[int, int, int, int]]] = {
    "rewards":       ("home", ROUTINE_BUTTONS["reward"][:4]),
    "play":          ("home", ROUTINE_BUTTONS["play"][:4]),
    "ready":         ("ready", ROUTINE_BUTTONS["ready"][:4]),
    "claim":         ("result", ROUTINE_BUTTONS["claim"][:4]),
    "confirm":       ("reward", ROUTINE_BUTTONS["confirm"][:4]),
    "battle":        ("battle", (450, 478, 420, 62)),
    "mail-claim":    ("mail", ROUTINE_BUTTONS["mail-claim"][:4]),
    "mail-close":    ("mail", ROUTINE_BUTTONS["mail-close"][:4]),
    "tickets-empty": ("empty", ROUTINE_STOP_PANEL),
}
BASE_ACTIONS = ("rewards", "play", "ready", "claim", "confirm")
MAIL_ACTIONS = ("mail-claim", "mail-close")
EXPECTED_ACTIONS = BASE_ACTIONS + MAIL_ACTIONS


class RoutineDevice(DemoDevice):
    """DemoDevice with the full farm routine (popup recovery, mail popup) and a per-step history."""

    def __init__(self, max_loops: int = 2, battle_captures: int = 2,
                 lag: dict[str, int] | None = None, mail: bool = True,
                 popup_rounds: Iterable[int] | None = None) -> None:
        super().__init__()
        self.max_loops = max(1, int(max_loops))
        self.battle_captures = max(1, int(battle_captures))
        self.lag = {"confirm": 1} if lag is None else dict(lag)
        self.mail = bool(mail)
        if popup_rounds is None:
            popup_rounds = {1} if self.max_loops > 1 else set()
        self.popup_rounds: set[int] = {int(r) for r in popup_rounds if int(r) >= 0}
        self.scene = "home"
        self.loops = 0
        self.rewards_gone: set[int] = set()
        self.mail_claimed = False
        self._pending: dict | None = None
        self._battle_left = 0
        self.capture_log: list[dict] = []
        self.tap_log: list[dict] = []
        self.transitions: list[dict] = []

    # -- state machine -------------------------------------------------
    def _enter(self, nxt: str, finish_round: bool = False) -> None:
        prev = self.scene
        if finish_round:
            self.loops += 1
        if nxt == "home":
            self.rewards_gone = set()
        if nxt == "battle":
            self._battle_left = self.battle_captures
        if nxt == "mail":
            self.mail_claimed = False
        if nxt == "home" and self.loops >= self.max_loops:
            nxt = "empty"
        self.scene = nxt
        self.transitions.append({"t": time.monotonic(), "from": prev, "to": nxt, "loop": self.loops})

    def _queue(self, nxt: str, lag: int, finish_round: bool, now: float) -> None:
        if lag <= 0:
            self._enter(nxt, finish_round)
        else:
            self._pending = {"to": nxt, "wait": int(lag), "finish_round": finish_round,
                             "from": self.scene, "t": now}

    def _after_confirm_target(self) -> tuple[str, bool]:
        """Scene after the reward confirm (once its lag ends): popup, mail or home."""
        finished_round = self.loops              # 0-based index of the round being finished
        if finished_round in self.popup_rounds:
            return "popup", False
        if self.mail:
            return "mail", False
        return "home", True

    def _hit(self, scene: str, x: int, y: int) -> str | None:
        if scene == "home":
            for i, (tx, ty) in enumerate(ROUTINE_REWARD_TILES):
                if i not in self.rewards_gone and tx <= x <= tx + 150 and ty <= y <= ty + 64:
                    return "rewards"
        if scene == "popup":
            bx, by, bw, bh = RECOVER_BOX
            return "recovery" if bx <= x <= bx + bw and by <= y <= by + bh else None
        if scene == "mail":
            if not self.mail_claimed:
                bx, by, bw, bh, _ = ROUTINE_BUTTONS["mail-claim"]
                if bx <= x <= bx + bw and by <= y <= by + bh:
                    return "mail-claim"
            bx, by, bw, bh, _ = ROUTINE_BUTTONS["mail-close"]
            if bx <= x <= bx + bw and by <= y <= by + bh:
                return "mail-close"
            return None
        for name in ROUTINE_SCENES.get(scene, ()):
            if name in ("reward", "mail-claim", "mail-close"):
                continue
            bx, by, bw, bh, _label = ROUTINE_BUTTONS[name]
            if bx <= x <= bx + bw and by <= y <= by + bh:
                return name
        return None

    def _tile_index(self, x: int, y: int) -> int | None:
        for i, (tx, ty) in enumerate(ROUTINE_REWARD_TILES):
            if tx <= x <= tx + 150 and ty <= y <= ty + 64:
                return i
        return None

    # -- Device surface ------------------------------------------------
    def capture(self, fast: bool = False) -> np.ndarray:
        with self._lock:
            if self._pending is not None:
                if self._pending["wait"] <= 0:
                    pending = self._pending
                    self._pending = None
                    self._enter(pending["to"], pending["finish_round"])
                else:
                    self._pending["wait"] -= 1
            elif self.scene == "battle":
                if self._battle_left <= 0:
                    self._enter("ready")
                else:
                    self._battle_left -= 1
            scene = self.scene
            self.capture_log.append({"t": time.monotonic(), "scene": scene, "loop": self.loops})
            claimed = self.mail_claimed
        return self.render_scene(scene, claimed=claimed)

    def tap(self, x: int, y: int) -> None:
        with self._lock:
            now = time.monotonic()
            self.taps.append((int(x), int(y)))
            entry = {"t": now, "x": int(x), "y": int(y), "scene": self.scene,
                     "button": None, "loop": self.loops}
            self.tap_log.append(entry)
            if self._pending is not None:
                return          # the screen is still lagging; the tap landed on the old UI
            scene = self.scene
            button = self._hit(scene, x, y)
            entry["button"] = button
            if button is None:
                return
            if scene == "home" and button == "rewards":
                index = self._tile_index(x, y)
                if index is not None:
                    self.rewards_gone.add(index)
                return
            if scene == "mail" and button == "mail-claim":
                self.mail_claimed = True
                return
            if scene == "popup" and button == "recovery":
                nxt, finish = ("mail", False) if self.mail else ("home", True)
                self._queue(nxt, self.lag.get("recovery", 0), finish, now)
                return
            if scene == "mail" and button == "mail-close":
                self._queue("home", self.lag.get("mail-close", 0), True, now)
                return
            if scene == "reward" and button == "confirm":
                nxt, finish = self._after_confirm_target()
                self._queue(nxt, self.lag.get(button, 0), finish, now)
                return
            nxt = {"play": "battle", "ready": "result", "claim": "reward",
                   "replay": "home"}.get(button)
            if nxt is None:
                return
            self._queue(nxt, self.lag.get(button, 0), False, now)

    def reset_scene(self, scene: str = "home") -> None:
        with self._lock:
            self.scene = scene
            self.loops = 0
            self.rewards_gone = set()
            self.mail_claimed = False
            self._pending = None
            self._battle_left = 0
            self.taps.clear()
            self.capture_log.clear()
            self.tap_log.clear()
            self.transitions.clear()

    # -- rendering -----------------------------------------------------
    def render_scene(self, scene: str, claimed: bool = False) -> np.ndarray:
        """Draw a routine scene without touching the state machine (used to crop templates).

        `claimed` only affects the mail scene: the default False draws both buttons so the
        template crops are deterministic no matter what the device is doing.
        """
        w, h = self.size
        img = np.zeros((h, w, 3), np.uint8)
        ramp = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
        img[:, :, 0] = (18 + ramp * 24).astype(np.uint8)
        img[:, :, 1] = (22 + ramp * 26).astype(np.uint8)
        img[:, :, 2] = (26 + ramp * 34).astype(np.uint8)
        cv2.rectangle(img, (0, 0), (w, 86), (30, 24, 18), -1)
        cv2.putText(img, "COOKIE RUN KINGDOM", (36, 56), FONT, 1.1, (120, 200, 255), 2, cv2.LINE_AA)
        cv2.putText(img, "ROUTINE DEMO", (w - 250, 56), FONT, 1.0, (150, 150, 150), 2, cv2.LINE_AA)
        for i, colour in enumerate([(90, 160, 240), (120, 190, 250), (70, 130, 215), (150, 160, 235)]):
            cx = 150 + i * 150
            cv2.circle(img, (cx, 220), 46, colour, -1)
            cv2.circle(img, (cx - 14, 210), 8, (20, 20, 20), -1)
            cv2.circle(img, (cx + 14, 210), 8, (20, 20, 20), -1)
            cv2.ellipse(img, (cx, 236), (20, 12), 0, 0, 180, (30, 30, 40), 3)
        cv2.rectangle(img, (100, 330), (w - 100, 352), (40, 40, 48), -1)
        cv2.rectangle(img, (100, 330), (100 + int((w - 200) * 0.6), 352), (62, 230, 180), -1)
        cv2.putText(img, f"scene: {scene} · loop {self.loops}", (40, 706), FONT, 0.65,
                    (120, 130, 140), 1, cv2.LINE_AA)

        def button(name: str) -> None:
            bx, by, bw, bh, label = ROUTINE_BUTTONS[name]
            draw_button(img, bx, by, bw, bh, label, hot=True)

        if scene == "home":
            for i, (tx, ty) in enumerate(ROUTINE_REWARD_TILES):
                if i not in self.rewards_gone:
                    draw_button(img, tx, ty, 150, 64, "REWARD", hot=True)
            button("play")
        elif scene == "ready":
            button("ready")
        elif scene == "result":
            button("replay")
            button("claim")
        elif scene == "reward":
            button("confirm")
        elif scene == "battle":
            cv2.putText(img, "battle in progress", (470, 520), FONT, 0.9,
                        (110, 150, 200), 2, cv2.LINE_AA)
        elif scene == "popup":
            round_rect(img, 200, 170, 880, 360, (34, 32, 50), 20)
            cv2.rectangle(img, (224, 194), (1056, 506), (70, 66, 96), 2)
            cv2.putText(img, "EVENT NOTICE", (300, 280), FONT, 1.2, (235, 235, 245), 3, cv2.LINE_AA)
            cv2.putText(img, "unknown screen — no template matches here", (300, 350), FONT, 0.75,
                        (150, 150, 170), 2, cv2.LINE_AA)
            bx, by, bw, bh = RECOVER_BOX
            draw_button(img, bx, by, bw, bh, "X", hot=True)
        elif scene == "mail":
            round_rect(img, 220, 420, 840, 230, (32, 36, 50), 16)
            cv2.putText(img, "MAIL", (250, 420), FONT, 0.9, (150, 170, 200), 2, cv2.LINE_AA)
            if not claimed:
                button("mail-claim")
            else:
                cv2.putText(img, "claimed", (360, 566), FONT, 0.9, (120, 160, 140), 2, cv2.LINE_AA)
            button("mail-close")
        elif scene == "empty":
            x, y, pw, ph = ROUTINE_STOP_PANEL
            round_rect(img, x, y, pw, ph, (36, 34, 52), 22)
            cv2.rectangle(img, (x + 24, y + 24), (x + pw - 24, y + ph - 24), (70, 66, 96), 2)
            title = "OUT OF TICKETS"
            (tw, _th), _ = cv2.getTextSize(title, FONT, 1.3, 3)
            cv2.putText(img, title, (x + (pw - tw) // 2, y + ph // 2), FONT, 1.3,
                        (235, 235, 245), 3, cv2.LINE_AA)
            sub = "come back later"
            (sw, _sh), _ = cv2.getTextSize(sub, FONT, 0.8, 2)
            cv2.putText(img, sub, (x + (pw - sw) // 2, y + ph // 2 + 54), FONT, 0.8,
                        (150, 150, 170), 2, cv2.LINE_AA)
        return img


# -- routine config ----------------------------------------------------

def routine_config(max_loops: int = 2, mail: bool = True) -> dict:
    """Config for one routine run. `confirm`, `claim` and the mail buttons have cooldown 0 on
    purpose: `require_gone` is what stops a double tap during lag or after a popup changes."""
    del max_loops

    def action(name: str, **extra) -> dict:
        base = {"name": name, "template": name, "threshold": 0.85, "cooldown_ms": 0,
                "tap": None, "offset": [0, 0], "roi": None, "require_gone": False,
                "tap_all": False, "confirm_ticks": 1, "enabled": True}
        base.update(extra)
        return base

    actions = [
        action("rewards", tap_all=True),
        action("play"),
        action("ready", confirm_ticks=2),
        action("claim", require_gone=True),
        action("confirm", require_gone=True),
    ]
    if mail:
        actions += [
            action("mail-claim", require_gone=True),
            action("mail-close", require_gone=True),
        ]
    actions.append(action("tickets-empty", enabled=False))
    return {
        "confidence": 0.85,
        "tick_ms": 150,
        "template_width": 1280,
        "tap_jitter_px": 0,
        "tick_jitter_pct": 0,
        "fast_capture": True,
        "require_package": "com.devsisters.ck",
        "max_runtime_s": 20,
        "idle_limit_ticks": 0,
        "post_tap_ms": 260,
        "retry_base_ms": 200,
        "retry_max_ms": 1000,
        "reconnect_after": 3,
        "stop_template": "tickets-empty",
        "quiet_template": "battle",
        "stuck_after_ticks": 2,
        "recover_max": 2,
        "recover_tap": list(RECOVER_POINT),
        "actions": actions,
    }


def template_data_urls(device: RoutineDevice | None = None) -> dict[str, str]:
    """Crop each routine template from its scene and return PNG data URLs."""
    device = device or RoutineDevice()
    urls: dict[str, str] = {}
    for name, (scene, (x, y, w, h)) in ROUTINE_CROPS.items():
        frame = device.render_scene(scene)
        crop = frame[y:y + h, x:x + w]
        ok, buf = cv2.imencode(".png", crop)
        if not ok:
            raise RuntimeError(f"could not encode routine template {name}")
        urls[name] = "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode()
    return urls


def seed_routine(state, max_loops: int | None = None, mail: bool | None = None,
                 popup_rounds: Iterable[int] | None = None) -> None:
    """Save the routine templates and config into an AppState (demo routine device)."""
    device = state.device
    if not isinstance(device, RoutineDevice):
        raise TypeError("seed_routine needs an AppState built with routine=True")
    if max_loops is not None:
        device.max_loops = max(1, int(max_loops))
    if mail is not None:
        device.mail = bool(mail)
    if popup_rounds is not None:
        device.popup_rounds = {int(r) for r in popup_rounds if int(r) >= 0}
    for name, url in template_data_urls(device).items():
        state.save_template(name, url)
    state.set_config(routine_config(device.max_loops, mail=device.mail))


def run_routine(home: str | Path | None = None, max_loops: int = 2,
                timeout: float = 30.0, config_overrides: dict | None = None,
                mail: bool = True, popup_rounds: Iterable[int] | None = None) -> dict:
    """Run the routine through the real engine against RoutineDevice; return the proof report."""
    from .state import AppState

    if popup_rounds is None:
        popup_rounds = {1} if max_loops > 1 else set()
    popup_rounds = {int(r) for r in popup_rounds if int(r) >= 0}
    if home is None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True, prefix="crk-routine-") as tmp:
            return run_routine(Path(tmp), max_loops=max_loops, timeout=timeout,
                               config_overrides=config_overrides, mail=mail,
                               popup_rounds=popup_rounds)
    state = AppState(Path(home), demo=True, routine=True)
    device = state.device
    assert isinstance(device, RoutineDevice)
    seed_routine(state, max_loops, mail=mail, popup_rounds=popup_rounds)
    if config_overrides:
        cfg = routine_config(max_loops, mail=mail)
        cfg.update(config_overrides)
        state.set_config(cfg)
    started = time.monotonic()
    state.engine_start(dry=False)
    engine = state.engine
    assert engine is not None
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and engine.running:
        time.sleep(0.02)
    timed_out = engine.running
    if timed_out:
        state.engine_stop()
    elapsed = time.monotonic() - started
    _cursor, events = state.log.since(0)
    report = {
        "ok": False,
        "timed_out": timed_out,
        "elapsed_s": round(elapsed, 2),
        "stats": engine.stats.to_json(),
        "taps": list(device.tap_log),
        "captures": list(device.capture_log),
        "transitions": list(device.transitions),
        "events": events,
        "scene": device.scene,
        "loops": device.loops,
        "max_loops": max_loops,
        "mail": device.mail,
        "popup_rounds": sorted(device.popup_rounds),
        "config": state.config.to_json(),
        "battle_captures": device.battle_captures,
    }
    state.shutdown()
    report["failures"] = validate_routine(report)
    report["ok"] = not report["failures"] and not timed_out
    return report


# -- proof checks ------------------------------------------------------

def _expected_buttons(max_loops: int, mail: bool = True,
                      popup_rounds: Iterable[int] = ()) -> list[str]:
    popups = set(popup_rounds)
    out: list[str] = []
    for loop in range(max_loops):
        out += ["rewards", "rewards", "rewards", "play", "ready", "claim", "confirm"]
        if loop in popups:
            out.append("recovery")
        if mail:
            out += ["mail-claim", "mail-close"]
    return out


def _expected_transitions(max_loops: int, mail: bool = True,
                          popup_rounds: Iterable[int] = ()) -> list[str]:
    popups = set(popup_rounds)
    out: list[str] = []
    for loop in range(max_loops):
        out += ["battle", "ready", "result", "reward"]
        if loop in popups:
            out.append("popup")
        if mail:
            out.append("mail")
        out.append("empty" if loop == max_loops - 1 else "home")
    return out


def validate_routine(report: dict) -> list[str]:
    """Return a list of proof failures (empty = the routine ran end to end as designed)."""
    fails: list[str] = []
    stats = report["stats"]
    taps = report["taps"]
    captures = report["captures"]
    transitions = report["transitions"]
    events = report["events"]
    cfg = report["config"]
    loops = report["max_loops"]
    mail = bool(report.get("mail", True))
    popup_rounds = {int(r) for r in report.get("popup_rounds", [])}
    settle_s = cfg["post_tap_ms"] / 1000.0

    def expect(cond: bool, text: str) -> None:
        if not cond:
            fails.append(text)

    if report.get("timed_out"):
        fails.append(f"engine did not stop within the timeout (scene {report['scene']}, loops {report['loops']})")
    expect(report["scene"] == "empty", f"final scene is {report['scene']!r}, expected 'empty'")
    expect(report["loops"] == loops, f"loops run {report['loops']}, expected {loops}")

    # 1. tap order and tile coverage
    buttons = [tap["button"] for tap in taps]
    expected = _expected_buttons(loops, mail=mail, popup_rounds=popup_rounds)
    expect(buttons == expected, f"tap order {buttons} != {expected}")
    for loop in range(loops):
        tiles = {(t["x"], t["y"]) for t in taps if t["button"] == "rewards" and t["loop"] == loop}
        expect(len(tiles) == 3, f"loop {loop + 1}: reward tiles tapped {len(tiles)}, expected 3 distinct")

    # 2. fire counters and stop reason
    counts = stats.get("action_counts", {})
    want_actions = EXPECTED_ACTIONS if mail else BASE_ACTIONS
    expect(counts == {name: loops for name in want_actions},
           f"action_counts {counts} != {dict.fromkeys(want_actions, loops)}")
    expect(stats["taps"] == len(taps) == len(expected),
           f"stats taps {stats['taps']}, tap log {len(taps)}, expected {len(expected)}")
    expect(stats.get("failures") == 0, f"failed ticks: {stats.get('failures')}")
    expect(stats.get("last_error") == "", f"last_error left set: {stats.get('last_error')!r}")
    expect(stats.get("missing", []) == [], f"missing templates during the run: {stats.get('missing')}")
    reason = stats.get("stop_reason", "")
    expect(reason.startswith("stop template matched (tickets-empty, score "),
           f"stop_reason {reason!r} is not the stop-template stop")

    # 2b. stuck recovery on the unknown popup: one blind tap per popup round, bounded
    recovery_rounds = sorted(r for r in popup_rounds if r < loops)
    expect(stats.get("recoveries", 0) == len(recovery_rounds),
           f"recoveries {stats.get('recoveries')} != {len(recovery_rounds)} popup round(s)")
    for loop in recovery_rounds:
        mine = [t for t in taps if t["button"] == "recovery" and t["loop"] == loop]
        expect(len(mine) == 1, f"loop {loop + 1}: recovery tapped {len(mine)} times, expected 1")
        for tap in mine:
            expect(tap["scene"] == "popup", f"loop {loop + 1}: recovery tap landed on {tap['scene']!r}, not 'popup'")
        popup_caps = [c for c in captures if c["scene"] == "popup" and c["loop"] == loop]
        expect(len(popup_caps) >= 2,
               f"loop {loop + 1}: popup shown for {len(popup_caps)} capture(s), expected >= 2 idle ticks first")
        if mine:
            first_cap = popup_caps[0]["t"] if popup_caps else 0.0
            expect(mine[0]["t"] - first_cap >= 0.25,
                   f"loop {loop + 1}: recovery fired too early "
                   f"({(mine[0]['t'] - first_cap) * 1000:.0f} ms after the popup appeared)")

    # 3. scene transitions in order
    tos = [tr["to"] for tr in transitions]
    want_tr = _expected_transitions(loops, mail=mail, popup_rounds=popup_rounds)
    expect(tos == want_tr, f"scene transitions {tos} != {want_tr}")
    scenes = [cap["scene"] for cap in captures]
    wanted_scenes = ["home", "battle", "ready", "result", "reward"] + (["popup"] if recovery_rounds else []) \
        + (["mail"] if mail else [])
    for name in wanted_scenes:
        expect(name in scenes, f"scene {name!r} never rendered")
    if mail:
        for loop in range(loops):
            mail_caps = [c for c in captures if c["scene"] == "mail" and c["loop"] == loop]
            expect(len(mail_caps) >= 1, f"loop {loop + 1}: mail popup never captured")
            claim_taps = [t for t in taps if t["button"] == "mail-claim" and t["loop"] == loop]
            close_taps = [t for t in taps if t["button"] == "mail-close" and t["loop"] == loop]
            expect(len(claim_taps) == 1 and len(close_taps) == 1,
                   f"loop {loop + 1}: mail-claim {len(claim_taps)} / mail-close {len(close_taps)}, expected 1 each")
            if claim_taps and close_taps:
                expect(claim_taps[0]["t"] < close_taps[0]["t"],
                       f"loop {loop + 1}: mail-close fired before mail-claim")

    # 4. confirmation gate on ready: at least 2 captures of ready before the tap
    for loop in range(loops):
        ready_taps = [t for t in taps if t["button"] == "ready" and t["loop"] == loop]
        if not ready_taps:
            continue
        tap_t = ready_taps[0]["t"]
        seen = [c for c in captures if c["scene"] == "ready" and c["t"] <= tap_t]
        expect(len(seen) >= 2, f"loop {loop + 1}: ready fired after {len(seen)} matching capture(s), expected >= 2")

    # 5. lag + require_gone on confirm: one lagged capture still shows reward, one tap per loop
    confirm_taps = [t for t in taps if t["button"] == "confirm"]
    expect(len(confirm_taps) == loops, f"confirm tapped {len(confirm_taps)} times, expected {loops}")
    for loop in range(loops):
        my_taps = [t for t in confirm_taps if t["loop"] == loop]
        if not my_taps:
            continue
        tap_t = my_taps[0]["t"]
        after = [c for c in captures if c["t"] > tap_t and c["scene"] == "reward" and c["loop"] == loop]
        expect(len(after) >= 1,
               f"loop {loop + 1}: no lagged reward capture after the confirm tap (lag not exercised)")

    # 6. post-tap settle: every capture taken after a tick with a real tap waits post_tap_ms
    if settle_s > 0:
        for prev, cap in itertools.pairwise(captures):
            between = [t for t in taps if prev["t"] < t["t"] <= cap["t"]]
            if not between:
                continue
            last_tap = max(t["t"] for t in between)
            gap = cap["t"] - last_tap
            expect(gap >= settle_s - 0.03,
                   f"capture took {gap * 1000:.0f} ms after a tap, floor is {cfg['post_tap_ms']} ms")

    # 7. stop frame was never tapped and nothing fired after it appeared
    empty_caps = [c for c in captures if c["scene"] == "empty"]
    expect(len(empty_caps) >= 1, "no capture of the empty dialog")
    if empty_caps:
        first_empty = empty_caps[0]["t"]
        expect(all(t["t"] < first_empty for t in taps), "a tap landed after the out-of-tickets dialog appeared")

    # 8. event log proof
    texts = [(ev["level"], ev["text"]) for ev in events]
    info_lines = [text for level, text in texts if level == "info"]
    tap_lines = [text for level, text in texts if level == "tap"]
    expect(any("engine started" in line for line in info_lines), "event log has no 'engine started'")
    expect(any("stopping — stop template matched (tickets-empty" in line for line in info_lines),
           "event log has no stop-template stop line")
    expect(any(line.startswith("engine stopped — stop template matched (tickets-empty")
               for line in info_lines), "event log has no 'engine stopped — …' line")
    expect(len(tap_lines) == len(expected), f"{len(tap_lines)} tap events, expected {len(expected)}")
    expect(any(line.startswith("rewards · score ") and line.endswith(" · x3") for line in tap_lines),
           "no tap line shows the tap_all batch (' · x3')")
    expect(sum(1 for line in tap_lines if line.startswith("stuck-recovery · tap (")) == len(recovery_rounds),
           "event log recovery tap lines != popup rounds")
    return fails
