"""Synthetic device used by --demo, the test suite and UI screenshots.

Renders a fake CRK-ish screen and answers taps by moving to the next scene,
so the whole pipeline (capture -> match -> tap) can be exercised with no emulator.
"""
from __future__ import annotations

import threading
import time

import cv2
import numpy as np

W, H = 1280, 720
FONT = cv2.FONT_HERSHEY_DUPLEX

# name -> (x, y, w, h, label)
BUTTONS: dict[str, tuple[int, int, int, int, str]] = {
    "play":    (540, 470, 200, 76, "PLAY"),
    "replay":  (250, 560, 220, 76, "REPLAY"),
    "claim":   (810, 560, 220, 76, "CLAIM"),
    "confirm": (460, 430, 360, 84, "CONFIRM"),
    "retry":   (460, 430, 360, 84, "RETRY"),
    "close":   (1040, 110, 120, 72, "CLOSE"),
    "mail-claim": (330, 520, 260, 76, "CLAIM ALL"),
    "mail-close": (900, 520, 160, 76, "CLOSE"),
    "ok":      (460, 430, 360, 84, "OK"),
    "update":  (430, 500, 420, 84, "UPDATE"),
    "login":   (460, 520, 360, 84, "LOG IN"),
    "skip":    (900, 560, 220, 76, "SKIP"),
}

# Extra scenes for stuck-recovery and state-detection proof: a connection-lost screen, an
# unknown event popup, the mailbox, an expected-idle battle, maintenance, an update
# prompt, a session-expired login and a tutorial skip. Any button returns to resume_scene.
TRAP_SCENES: dict[str, tuple[str, ...]] = {
    "disconnect": ("retry",),
    "popup": ("close",),
    "mail": ("mail-claim", "mail-close"),
    "battle": (),
    "maintenance": ("ok",),
    "update": ("update",),
    "login": ("login",),
    "tutorial": ("skip",),
}

# scene -> buttons visible on it
SCENES: dict[str, tuple[str, ...]] = {
    "home":   ("play",),
    "result": ("replay", "claim"),
    "reward": ("confirm",),
    **TRAP_SCENES,
}

# tap on (scene, button) moves to the next scene
TRANSITIONS: dict[tuple[str, str], str] = {
    ("home", "play"): "result",
    ("result", "replay"): "home",
    ("result", "claim"): "reward",
    ("reward", "confirm"): "home",
}


def round_rect(img: np.ndarray, x: int, y: int, w: int, h: int, colour, radius: int = 16) -> None:
    radius = min(radius, w // 2, h // 2)
    cv2.rectangle(img, (x + radius, y), (x + w - radius, y + h), colour, -1)
    cv2.rectangle(img, (x, y + radius), (x + w, y + h - radius), colour, -1)
    for cx, cy in (
        (x + radius, y + radius),
        (x + w - radius, y + radius),
        (x + radius, y + h - radius),
        (x + w - radius, y + h - radius),
    ):
        cv2.circle(img, (cx, cy), radius, colour, -1)


def draw_button(img: np.ndarray, x: int, y: int, w: int, h: int, label: str, hot: bool) -> None:
    body = (40, 170, 255) if hot else (70, 120, 200)   # BGR
    edge = (80, 215, 255) if hot else (110, 160, 230)
    round_rect(img, x, y, w, h, body, 18)
    cv2.rectangle(img, (x + 18, y + 4), (x + w - 18, y + 10), edge, -1)
    (tw, th), _ = cv2.getTextSize(label, FONT, 0.9, 2)
    cv2.putText(img, label, (x + (w - tw) // 2, y + (h + th) // 2), FONT, 0.9, (255, 255, 255), 2, cv2.LINE_AA)


class DemoDevice:
    """Drop-in replacement for crkwraith.adb.Device: same surface, no subprocesses."""

    def __init__(self, width: int = W, height: int = H, package: str = "com.devsisters.ck") -> None:
        self.size = (width, height)
        self.connected = True
        self.adb_path = "demo"
        self.port = 0
        self.serial = "demo"
        self.last_error = ""
        self.package = package
        self.focused = True
        self.scene = "home"
        self.resume_scene = "home"
        self.taps: list[tuple[int, int]] = []
        self.swipes: list[tuple[int, int, int, int, int]] = []
        self.keys: list[str] = []
        self.launched = 0
        self.restarts = 0
        self.game_version = "7.12.0"
        self.game_updated = False
        self.screen_awake = True
        self.stay_awake = False
        self.wakes = 0
        self.keyguards = 0
        self._lock = threading.RLock()
        self._t0 = time.monotonic()

    def connect(self) -> tuple[int, int]:
        self.connected = True
        return self.size

    def screen_size(self) -> tuple[int, int]:
        return self.size

    def foreground_package(self) -> str | None:
        return self.package if self.focused else "com.android.launcher3"

    def launch_game(self, package: str = "com.devsisters.ck") -> str:
        self.package = package
        self.focused = True
        self.launched += 1
        return "demo launch"

    def restart_game(self, package: str = "com.devsisters.ck") -> str:
        self.package = package
        self.focused = True
        self.launched += 1
        self.restarts += 1
        self.scene = "home"
        return "demo restart"

    def package_version(self, package: str = "com.devsisters.ck") -> str:
        return self.game_version if package == "com.devsisters.ck" else ""

    def wake(self) -> None:
        with self._lock:
            self.screen_awake = True
            self.wakes += 1
            self.keyguards += 1

    def wakefulness(self) -> str:
        return "Awake" if self.screen_awake else "Asleep"

    def screen_on(self) -> bool | None:
        return self.screen_awake

    def stay_on(self) -> bool | None:
        return self.stay_awake

    def set_stay_on(self, on: bool) -> None:
        with self._lock:
            self.stay_awake = bool(on)

    def capture(self, fast: bool = False) -> np.ndarray:
        with self._lock:
            scene = self.scene
        return self._render(scene)

    def tap(self, x: int, y: int) -> None:
        with self._lock:
            self.taps.append((int(x), int(y)))
            for button in SCENES[self.scene]:
                bx, by, bw, bh, _ = BUTTONS[button]
                if bx <= x <= bx + bw and by <= y <= by + bh:
                    if self.scene in TRAP_SCENES:
                        self.scene = self.resume_scene
                    else:
                        nxt = TRANSITIONS.get((self.scene, button))
                        if nxt:
                            self.scene = nxt
                    return

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 300) -> None:
        with self._lock:
            self.swipes.append((int(x1), int(y1), int(x2), int(y2), int(ms)))

    def keyevent(self, key: str) -> None:
        with self._lock:
            self.keys.append(str(key))

    def _render(self, scene: str) -> np.ndarray:
        w, h = self.size
        img = np.zeros((h, w, 3), np.uint8)
        # vertical gradient, warm at the bottom
        ramp = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
        img[:, :, 0] = (18 + ramp * 24).astype(np.uint8)          # B
        img[:, :, 1] = (22 + ramp * 26).astype(np.uint8)          # G
        img[:, :, 2] = (26 + ramp * 34).astype(np.uint8)          # R

        # header bar
        cv2.rectangle(img, (0, 0), (w, 86), (30, 24, 18), -1)
        cv2.putText(img, "COOKIE RUN KINGDOM", (36, 56), FONT, 1.1, (120, 200, 255), 2, cv2.LINE_AA)
        cv2.putText(img, "DEMO FEED", (w - 250, 56), FONT, 1.0, (150, 150, 150), 2, cv2.LINE_AA)

        # "cookies" row: static-ish circles so the feed is recognisable in screenshots
        for i, colour in enumerate([(90, 160, 240), (120, 190, 250), (70, 130, 215), (150, 160, 235)]):
            cx = 150 + i * 150
            cv2.circle(img, (cx, 220), 46, colour, -1)
            cv2.circle(img, (cx - 14, 210), 8, (20, 20, 20), -1)
            cv2.circle(img, (cx + 14, 210), 8, (20, 20, 20), -1)
            cv2.ellipse(img, (cx, 236), (20, 12), 0, 0, 180, (30, 30, 40), 3)

        # a bar that moves with time so the MJPEG feed visibly updates
        t = (time.monotonic() - self._t0) % 3.0 / 3.0
        cv2.rectangle(img, (100, 330), (w - 100, 352), (40, 40, 48), -1)
        cv2.rectangle(img, (100, 330), (100 + int((w - 200) * t), 352), (62, 230, 180), -1)

        cv2.putText(img, f"scene: {scene}", (40, 690), FONT, 0.7, (120, 130, 140), 1, cv2.LINE_AA)
        banner = {
            "disconnect": "CONNECTION LOST", "popup": "EVENT", "mail": "MAILBOX",
            "battle": "BATTLE", "maintenance": "MAINTENANCE", "update": "UPDATE READY",
            "login": "SESSION EXPIRED", "tutorial": "TUTORIAL",
        }.get(scene)
        if banner:
            cv2.putText(img, banner, (40, 410), FONT, 0.9, (150, 200, 255), 2, cv2.LINE_AA)

        for button in SCENES[scene]:
            bx, by, bw, bh, label = BUTTONS[button]
            draw_button(img, bx, by, bw, bh, label, hot=True)
        return img
