import time

import cv2
import numpy as np

from crkwraith.config import ActionSpec, Config
from crkwraith.engine import Engine, FrameHub
from crkwraith.events import EventLog
from crkwraith.templates import TemplateStore

SCREEN_W, SCREEN_H = 1280, 720
BTN = (540, 470, 200, 76)   # x, y, w, h of the fake PLAY button


class FakeDevice:
    def __init__(self) -> None:
        self.size = (SCREEN_W, SCREEN_H)
        self.connected = True
        self.adb_path = "fake"
        self.port = 0
        self.serial = "fake"
        self.taps: list[tuple[int, int]] = []
        self.captures = 0

    def connect(self):
        return self.size

    def capture(self) -> np.ndarray:
        self.captures += 1
        frame = np.full((SCREEN_H, SCREEN_W, 3), 24, dtype=np.uint8)
        x, y, w, h = BTN
        frame[y:y + h, x:x + w] = 200
        frame[y + 10:y + 30, x + 20:x + 120] = 255
        return frame

    def tap(self, x: int, y: int) -> None:
        self.taps.append((x, y))


def make_store(tmp_path) -> TemplateStore:
    store = TemplateStore(tmp_path / "templates")
    x, y, w, h = BTN
    crop = FakeDevice().capture()[y:y + h, x:x + w]
    ok, buf = cv2.imencode(".png", crop)
    assert ok
    store.save_png("play", buf.tobytes())
    return store


def make_engine(tmp_path, cfg: Config):
    device = FakeDevice()
    store = make_store(tmp_path)
    hub = FrameHub(device)
    log = EventLog()
    engine = Engine(hub, store, log, lambda: cfg)
    return device, engine, log


def config_with(**action_overrides) -> Config:
    action = ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)
    for key, value in action_overrides.items():
        setattr(action, key, value)
    return Config(tick_ms=150, actions=[action]).normalised()


def test_engine_taps_match_centre_and_stops(tmp_path):
    device, engine, log = make_engine(tmp_path, config_with())
    assert engine.start() is True
    time.sleep(0.8)
    engine.stop()
    assert engine.running is False
    assert len(device.taps) >= 2
    cx, cy = device.taps[0]
    assert cx == BTN[0] + BTN[2] // 2
    assert cy == BTN[1] + BTN[3] // 2
    assert engine.stats.last_action == "play"
    assert engine.stats.taps == len(device.taps)
    assert any(ev["level"] == "tap" for ev in log.since(0)[1])


def test_dry_run_counts_ticks_but_never_taps(tmp_path):
    device, engine, _ = make_engine(tmp_path, config_with())
    engine.start(dry=True)
    time.sleep(0.5)
    engine.stop()
    assert device.taps == []
    assert engine.stats.ticks >= 1
    assert engine.stats.last_action == "play"


def test_cooldown_limits_fire_rate(tmp_path):
    device, engine, _ = make_engine(tmp_path, config_with(cooldown_ms=10_000))
    engine.start()
    time.sleep(0.6)
    engine.stop()
    assert len(device.taps) == 1


def test_fixed_tap_override_wins(tmp_path):
    device, engine, _ = make_engine(tmp_path, config_with(tap=[10, 20], cooldown_ms=10_000))
    engine.start()
    time.sleep(0.4)
    engine.stop()
    assert device.taps == [(10, 20)]


def test_missing_template_is_reported_not_fatal(tmp_path):
    cfg = Config(tick_ms=150, actions=[
        ActionSpec(name="ghost", template="ghost", threshold=0.9, cooldown_ms=0),
        ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0),
    ]).normalised()
    device, engine, _ = make_engine(tmp_path, cfg)
    engine.start()
    time.sleep(0.5)
    engine.stop()
    assert engine.stats.missing == ["ghost"]
    assert len(device.taps) >= 1


def test_disabled_action_does_not_fire(tmp_path):
    device, engine, _ = make_engine(tmp_path, config_with(enabled=False))
    engine.start()
    time.sleep(0.4)
    engine.stop()
    assert device.taps == []
    assert engine.stats.ticks >= 1
