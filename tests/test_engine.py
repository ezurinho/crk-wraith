import random
import time

import cv2
import numpy as np

from crkwraith.config import ActionSpec, Config
from crkwraith.demo import BUTTONS, DemoDevice
from crkwraith.engine import Engine, EngineStats, FrameHub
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

    def capture(self, fast: bool = False) -> np.ndarray:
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


# -- v1.1: ROI, jitter, focus gate, stop conditions -----------------------


def wait_until(predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


class BlankDevice(FakeDevice):
    """Same surface as FakeDevice, but nothing on the screen matches."""

    def capture(self, fast: bool = False) -> np.ndarray:
        self.captures += 1
        return np.full((SCREEN_H, SCREEN_W, 3), 24, dtype=np.uint8)


def demo_store(tmp_path) -> TemplateStore:
    store = TemplateStore(tmp_path / "templates")
    frame = DemoDevice().capture()
    x, y, w, h = BUTTONS["play"][:4]
    ok, buf = cv2.imencode(".png", frame[y:y + h, x:x + w])
    assert ok
    store.save_png("play", buf.tobytes())
    return store


def test_engine_taps_only_inside_action_roi(tmp_path):
    device, engine, _ = make_engine(tmp_path, config_with(cooldown_ms=10_000, roi=[540, 470, 200, 76]))
    engine.start()
    time.sleep(0.4)
    engine.stop()
    assert len(device.taps) == 1
    assert engine.stats.last_action == "play"


def test_engine_ignores_match_outside_action_roi(tmp_path):
    # the button sits at 540..740 x 470..546; this window sees none of it
    device, engine, _ = make_engine(tmp_path, config_with(roi=[0, 0, 300, 300]))
    engine.start()
    time.sleep(0.45)
    engine.stop()
    assert device.taps == []
    assert engine.stats.ticks >= 1
    assert engine.stats.last_action is None


def test_tap_jitter_stays_within_bounds(tmp_path):
    centre = (BTN[0] + BTN[2] // 2, BTN[1] + BTN[3] // 2)
    cfg = Config(tap_jitter_px=8, tick_ms=150,
                 actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)]).normalised()
    device = FakeDevice()
    store = make_store(tmp_path)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg, rng=random.Random(1234))
    engine.start()
    time.sleep(0.7)
    engine.stop()
    assert len(device.taps) >= 2
    for x, y in device.taps:
        assert abs(x - centre[0]) <= 8
        assert abs(y - centre[1]) <= 8
    # a seeded rng still moved the point off the exact centre
    assert any(tap != centre for tap in device.taps)
    assert engine.stats.last_target == device.taps[-1]


def test_zero_jitter_taps_the_exact_centre(tmp_path):
    cfg = Config(tap_jitter_px=0, tick_ms=150,
                 actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)]).normalised()
    device = FakeDevice()
    engine = Engine(FrameHub(device), make_store(tmp_path), EventLog(), lambda: cfg, rng=random.Random(1))
    engine.start()
    time.sleep(0.5)
    engine.stop()
    assert len(device.taps) >= 2
    centre = (BTN[0] + BTN[2] // 2, BTN[1] + BTN[3] // 2)
    assert set(device.taps) == {centre}


def test_tick_jitter_scales_the_period_within_pct(tmp_path):
    device, engine, _ = make_engine(tmp_path, config_with())
    engine._rng = random.Random(99)
    steady = Config(tick_ms=1000, tick_jitter_pct=0)
    assert engine._period(steady) == 1.0
    jittered = Config(tick_ms=1000, tick_jitter_pct=50).normalised()
    periods = [engine._period(jittered) for _ in range(40)]
    assert all(0.5 <= p <= 1.5 for p in periods), periods
    assert len(set(periods)) > 1          # the rng is actually consulted


def test_engine_loop_survives_tick_jitter(tmp_path):
    cfg = Config(tick_ms=150, tick_jitter_pct=40,
                 actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)]).normalised()
    device = FakeDevice()
    engine = Engine(FrameHub(device), make_store(tmp_path), EventLog(), lambda: cfg, rng=random.Random(7))
    engine.start()
    time.sleep(0.6)
    engine.stop()
    assert len(device.taps) >= 1
    assert engine.stats.ticks >= 1


def test_focus_gate_pauses_when_another_app_is_in_front(tmp_path):
    device = DemoDevice()
    device.focused = False                      # foreground_package() now reports the launcher
    cfg = Config(tick_ms=150, require_package="com.devsisters.ck",
                 actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)]).normalised()
    hub = FrameHub(device)
    engine = Engine(hub, demo_store(tmp_path), EventLog(), lambda: cfg)
    engine.start()
    assert wait_until(lambda: engine.stats.paused, timeout=2.0)
    assert device.taps == []
    assert engine.stats.taps == 0
    assert engine.stats.ticks >= 1
    assert engine.stats.to_json()["paused"] is True

    device.focused = True                       # back in the game; focus is re-read within 1s
    assert wait_until(lambda: bool(device.taps), timeout=2.5)
    engine.stop()
    assert device.taps, "engine never resumed after the game came back to the front"
    assert engine.stats.last_action == "play"
    assert engine.stats.paused is False
    x, y, w, h = BUTTONS["play"][:4]
    assert x <= device.taps[0][0] <= x + w
    assert y <= device.taps[0][1] <= y + h


def test_focus_gate_without_package_constraint_never_pauses(tmp_path):
    device = DemoDevice()
    device.focused = False                      # launcher in front, but no require_package
    cfg = Config(tick_ms=150,
                 actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)]).normalised()
    engine = Engine(FrameHub(device), demo_store(tmp_path), EventLog(), lambda: cfg)
    engine.start()
    assert wait_until(lambda: bool(device.taps), timeout=2.0)
    engine.stop()
    assert engine.stats.paused is False


def test_max_runtime_stops_the_engine(tmp_path):
    cfg = Config(tick_ms=150, max_runtime_s=1,
                 actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=10_000)]).normalised()
    device, engine, log = make_engine(tmp_path, cfg)
    engine.start()
    assert wait_until(lambda: not engine.running, timeout=3.0), "engine ignored max_runtime_s"
    assert "max runtime" in engine.stats.stop_reason
    assert engine.stats.to_json()["stop_reason"] == engine.stats.stop_reason
    assert engine.stats.to_json()["running"] is False
    assert len(device.taps) >= 1          # it ticked before it stopped
    assert any("stopping" in ev["text"] for ev in log.since(0)[1])


def test_idle_limit_stops_after_consecutive_misses(tmp_path):
    cfg = Config(tick_ms=150, idle_limit_ticks=3,
                 actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)]).normalised()
    store = make_store(tmp_path)
    device = BlankDevice()
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    engine.start()
    assert wait_until(lambda: not engine.running, timeout=3.0), "engine ignored idle_limit_ticks"
    assert "idle limit" in engine.stats.stop_reason
    assert engine.stats.idle >= 3
    assert device.taps == []


def test_matching_resets_the_idle_streak(tmp_path):
    # limit 3, but every tick finds the button, so the idle stop never triggers
    cfg = Config(tick_ms=150, idle_limit_ticks=3,
                 actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)]).normalised()
    device, engine, _ = make_engine(tmp_path, cfg)
    engine.start()
    time.sleep(0.7)
    assert engine.running is True, f"stopped early: {engine.stats.stop_reason}"
    engine.stop()
    assert engine.stats.stop_reason == ""
    assert engine.stats.idle == 0
    assert engine.stats.taps >= 2


def test_cooldown_ticks_should_not_count_as_idle(tmp_path):
    # the button matches on every tick, but the 10s cooldown means only one tap fires;
    # the run is healthy and must not be ended by the idle limit
    cfg = Config(tick_ms=150, idle_limit_ticks=3,
                 actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=10_000)]).normalised()
    device, engine, _ = make_engine(tmp_path, cfg)
    engine.start()
    time.sleep(0.8)
    still_running = engine.running
    engine.stop()
    assert still_running is True, f"idle-limit stopped a matching engine: {engine.stats.stop_reason}"


def test_stats_json_exposes_paused_and_stop_reason():
    payload = EngineStats().to_json()
    assert payload["paused"] is False
    assert payload["stop_reason"] == ""
    payload = EngineStats(paused=True, stop_reason="max runtime reached (5s)").to_json()
    assert payload["paused"] is True
    assert payload["stop_reason"] == "max runtime reached (5s)"
