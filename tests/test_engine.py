import json
import random
import time

import cv2
import pytest
import numpy as np

from crkwraith.adb import AdbError
from crkwraith.config import ActionSpec, Config
from crkwraith.demo import BUTTONS, DemoDevice
from crkwraith.engine import Engine, EngineStats, FrameHub, stop_kind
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


# -- v1.2: post_tap_ms, stop_template, require_gone -----------------------

SMALL_W, SMALL_H = 320, 180
STOP_BOX = (60, 40, 40, 30)     # x, y, w, h of the "tickets out" dialog
PLAY_BOX = (200, 110, 40, 30)   # x, y, w, h of the PLAY button on the small screen


def noise_crop(seed: int, w: int = 40, h: int = 30) -> np.ndarray:
    """Distinct non-constant crop — a blank region never correlates with it."""
    return np.random.default_rng(seed).integers(0, 255, size=(h, w, 3), dtype=np.uint8)


def small_frame(*boxes: tuple[int, int, np.ndarray]) -> np.ndarray:
    frame = np.full((SMALL_H, SMALL_W, 3), 24, dtype=np.uint8)
    for x, y, crop in boxes:
        h, w = crop.shape[:2]
        frame[y:y + h, x:x + w] = crop
    return frame


def write_template(store: TemplateStore, name: str, frame: np.ndarray, box: tuple[int, int, int, int]) -> None:
    x, y, w, h = box
    ok, buf = cv2.imencode(".png", frame[y:y + h, x:x + w])
    assert ok
    store.save_png(name, buf.tobytes())


class SmallDevice:
    """320x180 fake screen holding one prepared frame."""

    def __init__(self, frame: np.ndarray) -> None:
        self.frame = frame
        self.size = (frame.shape[1], frame.shape[0])
        self.connected = True
        self.adb_path = "fake"
        self.port = 0
        self.serial = "fake"
        self.taps: list[tuple[int, int]] = []
        self.tap_times: list[float] = []
        self.tap_captures: list[int] = []
        self.captures = 0

    def capture(self, fast: bool = False) -> np.ndarray:
        self.captures += 1
        return self.frame

    def tap(self, x: int, y: int) -> None:
        self.taps.append((x, y))
        self.tap_times.append(time.monotonic())
        self.tap_captures.append(self.captures)


class BlankAfterTapDevice(SmallDevice):
    """The screen goes blank for one capture after every tap, then the button returns."""

    def __init__(self, frame: np.ndarray, blank: np.ndarray) -> None:
        super().__init__(frame)
        self._blank = blank
        self._blank_next = False

    def capture(self, fast: bool = False) -> np.ndarray:
        self.captures += 1
        if self._blank_next:
            self._blank_next = False
            return self._blank
        return self.frame

    def tap(self, x: int, y: int) -> None:
        super().tap(x, y)
        self._blank_next = True


def test_stop_template_match_stops_the_engine_without_tapping(tmp_path):
    play, stop = noise_crop(1), noise_crop(2)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play), (STOP_BOX[0], STOP_BOX[1], stop))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    write_template(store, "tickets-out", frame, STOP_BOX)
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        stop_template="tickets-out",
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: not engine.running, timeout=3.0), "engine ignored stop_template"
    finally:
        engine.stop()
    assert "stop template matched" in engine.stats.stop_reason
    assert "tickets-out" in engine.stats.stop_reason
    assert device.taps == []
    assert engine.stats.taps == 0
    assert engine.stats.ticks == 0


def test_missing_stop_template_warns_once_and_keeps_running(tmp_path):
    play = noise_crop(3)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        stop_template="ghost-stop",
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    device = SmallDevice(frame)
    log = EventLog()
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        found = wait_until(
            lambda: any("stop template missing" in ev["text"] for ev in log.since(0)[1]),
            timeout=2.0,
        )
        time.sleep(0.6)             # several more ticks: the warning must not repeat
        still_running = engine.running
    finally:
        engine.stop()
    assert found, "missing stop template was never logged"
    assert still_running is True, f"missing stop template killed the run: {engine.stats.stop_reason}"
    assert engine.stats.stop_reason == ""
    warnings = [ev for ev in log.since(0)[1] if "stop template missing" in ev["text"]]
    assert len(warnings) == 1, [ev["text"] for ev in warnings]
    assert warnings[0]["level"] == "warn"
    assert len(device.taps) >= 1


def test_require_gone_fires_once_on_a_static_screen(tmp_path):
    play = noise_crop(4)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        idle_limit_ticks=2,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, require_gone=True)],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(0.6)
        still_running = engine.running
    finally:
        engine.stop()
    assert len(device.taps) == 1
    assert engine.stats.taps == 1
    assert still_running is True, f"matched-but-waiting counted as idle: {engine.stats.stop_reason}"
    assert engine.stats.idle == 0
    assert engine.stats.ticks >= 2


def test_require_gone_rearms_after_the_template_leaves(tmp_path):
    play = noise_crop(5)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    blank = np.full((SMALL_H, SMALL_W, 3), 24, dtype=np.uint8)
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, require_gone=True)],
    ).normalised()
    device = BlankAfterTapDevice(frame, blank)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(1.2)
    finally:
        engine.stop()
    assert len(device.taps) >= 2, f"require_gone never re-armed: {device.taps}"
    assert engine.stats.taps == len(device.taps)


def test_post_tap_ms_slows_the_fire_rate(tmp_path):
    play = noise_crop(6)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    cfg = Config(
        tick_ms=50,                 # Config floors tick_ms at 150
        post_tap_ms=400,
        confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    assert cfg.tick_ms == 150
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(1.0)
    finally:
        engine.stop()
    assert 1 <= len(device.taps) <= 4, device.tap_times
    gaps = [b - a for a, b in zip(device.tap_times, device.tap_times[1:], strict=False)]
    assert all(gap >= 0.3 for gap in gaps), gaps


def test_require_gone_rearms_after_action_is_toggled_off_and_on(tmp_path):
    # disabling the action voids its wait; re-enabling must let it fire again on the same screen
    play = noise_crop(6)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    action = ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, require_gone=True)
    cfg = Config(tick_ms=150, confidence=0.9, actions=[action]).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(0.45)
        assert len(device.taps) == 1
        cfg.actions[0].enabled = False
        time.sleep(0.4)
        cfg.actions[0].enabled = True
        time.sleep(0.5)
    finally:
        engine.stop()
    assert len(device.taps) == 2, f"require_gone stayed wedged after re-enable: {device.taps}"


# -- v1.3: tap_all --------------------------------------------------------

TAP_BOXES = [(20, 20), (140, 20), (20, 110)]     # x, y of three copies of the same 40x30 crop
TAP_CENTRES = [(x + 20, y + 15) for x, y in TAP_BOXES]


def three_button_setup(tmp_path) -> tuple[SmallDevice, TemplateStore]:
    crop = noise_crop(31)
    frame = small_frame(*[(x, y, crop) for x, y in TAP_BOXES])
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, (TAP_BOXES[0][0], TAP_BOXES[0][1], 40, 30))
    return SmallDevice(frame), store


def tap_all_config(**overrides) -> Config:
    action = ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=10_000, tap_all=True)
    for key, value in overrides.items():
        setattr(action, key, value)
    return Config(tick_ms=150, confidence=0.9, actions=[action]).normalised()


def assert_points_match(taps: list[tuple[int, int]], expected: list[tuple[int, int]]) -> None:
    """Same points as a set, tolerating a pixel of integer centre rounding."""
    assert len(taps) == len(expected), taps
    remaining = list(expected)
    for tx, ty in taps:
        hit = next((p for p in remaining if abs(p[0] - tx) <= 1 and abs(p[1] - ty) <= 1), None)
        assert hit is not None, f"tap {(tx, ty)} is not one of {expected}"
        remaining.remove(hit)
    assert remaining == []


def test_tap_all_taps_every_matching_button_in_one_tick(tmp_path):
    device, store = three_button_setup(tmp_path)
    cfg = tap_all_config(cooldown_ms=10_000)
    log = EventLog()
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        time.sleep(0.5)
        ticks = engine.stats.ticks
    finally:
        engine.stop()
    assert len(device.taps) == 3, device.taps
    assert_points_match(device.taps, TAP_CENTRES)
    assert engine.stats.taps == 3
    assert engine.stats.last_action == "play"
    assert ticks <= 7, f"three taps should land in a single tick, saw {ticks} ticks"
    events = [ev["text"] for ev in log.since(0)[1] if ev["level"] == "tap"]
    assert len(events) == 3
    assert "x3" in events[0], events
    assert all("x3" not in text for text in events[1:]), events


def test_tap_all_repeats_without_cooldown(tmp_path):
    device, store = three_button_setup(tmp_path)
    cfg = tap_all_config(cooldown_ms=0)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(0.6)
    finally:
        engine.stop()
    assert len(device.taps) > 3, device.taps
    assert len(device.taps) % 3 == 0, device.taps
    assert engine.stats.taps == len(device.taps)


def test_tap_all_with_require_gone_holds_to_one_batch(tmp_path):
    device, store = three_button_setup(tmp_path)
    cfg = tap_all_config(cooldown_ms=0, require_gone=True)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(0.6)
        still_running = engine.running
    finally:
        engine.stop()
    assert len(device.taps) == 3, device.taps
    assert_points_match(device.taps, TAP_CENTRES)
    assert engine.stats.taps == 3
    assert still_running is True, f"waiting out require_gone counted as idle: {engine.stats.stop_reason}"


def test_tap_all_applies_offset_to_every_hit(tmp_path):
    device, store = three_button_setup(tmp_path)
    cfg = tap_all_config(cooldown_ms=10_000, offset=[7, -3])
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(0.45)
    finally:
        engine.stop()
    assert len(device.taps) == 3, device.taps
    assert_points_match(device.taps, [(x + 7, y - 3) for x, y in TAP_CENTRES])
    assert all((x, y) not in TAP_CENTRES for x, y in device.taps)


def test_without_tap_all_only_the_best_match_is_tapped(tmp_path):
    device, store = three_button_setup(tmp_path)
    cfg = tap_all_config(cooldown_ms=10_000, tap_all=False)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(0.45)
    finally:
        engine.stop()
    assert len(device.taps) == 1, device.taps
    assert engine.stats.taps == 1
    tx, ty = device.taps[0]
    assert any(abs(cx - tx) <= 1 and abs(cy - ty) <= 1 for cx, cy in TAP_CENTRES), device.taps


# -- v1.4: confirm_ticks --------------------------------------------------


class StepDevice(SmallDevice):
    """Plays a fixed list of frames, one per capture; loops or holds the last frame."""

    def __init__(self, frames: list[np.ndarray], cycle: bool = True) -> None:
        super().__init__(frames[0])
        self._frames = frames
        self._cycle = cycle
        self._index = 0

    def capture(self, fast: bool = False) -> np.ndarray:
        self.captures += 1
        index = self._index
        self._index += 1
        if self._cycle:
            return self._frames[index % len(self._frames)]
        return self._frames[min(index, len(self._frames) - 1)]


def test_confirm_ticks_delays_the_first_tap(tmp_path):
    play = noise_crop(41)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    delays: dict[int, float] = {}
    captured: dict[int, int] = {}
    for confirm, run_s in ((3, 0.8), (1, 0.4)):
        cfg = Config(
            tick_ms=150,
            confidence=0.9,
            actions=[ActionSpec(name="play", template="play", threshold=0.9,
                                cooldown_ms=10_000, confirm_ticks=confirm)],
        ).normalised()
        device = SmallDevice(frame)
        engine = Engine(FrameHub(device), store, EventLog(), lambda c=cfg: c)
        started = time.monotonic()
        try:
            engine.start()
            time.sleep(run_s)
        finally:
            engine.stop()
        assert device.tap_times, f"confirm_ticks={confirm} never tapped"
        delays[confirm] = device.tap_times[0] - started
        captured[confirm] = device.tap_captures[0]
    # capture counts are deterministic; only the lower time bound stays wall-clock (cannot fail early)
    assert captured[1] == 1, f"confirm_ticks=1 should fire on its first capture, got {captured[1]}"
    assert captured[3] == 3, f"confirm_ticks=3 should fire on its third capture, got {captured[3]}"
    assert delays[3] >= 0.2, f"confirm_ticks=3 tapped too early: {delays[3]:.3f}s"


def test_miss_resets_the_confirmation_streak(tmp_path):
    play = noise_crop(42)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    blank = np.full((SMALL_H, SMALL_W, 3), 24, dtype=np.uint8)
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9,
                            cooldown_ms=0, confirm_ticks=2)],
    ).normalised()

    alternating = StepDevice([frame, blank], cycle=True)
    engine = Engine(FrameHub(alternating), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(1.2)
    finally:
        engine.stop()
    assert alternating.taps == [], f"alternating frames reached a streak of 2: {alternating.taps}"

    two_then_blank = StepDevice([frame, frame, blank], cycle=False)
    engine = Engine(FrameHub(two_then_blank), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(1.2)
    finally:
        engine.stop()
    assert len(two_then_blank.taps) == 1, f"two matches then blank should fire once: {two_then_blank.taps}"


def test_confirm_ticks_with_require_gone_holds_after_firing(tmp_path):
    play = noise_crop(43)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9,
                            cooldown_ms=0, confirm_ticks=3, require_gone=True)],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(0.9)
        still_running = engine.running
    finally:
        engine.stop()
    assert len(device.taps) == 1, device.taps
    assert still_running is True, f"matched-but-waiting counted as idle: {engine.stats.stop_reason}"
    assert engine.stats.idle == 0


def test_matched_but_confirming_is_not_idle(tmp_path):
    play = noise_crop(44)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        idle_limit_ticks=2,
        actions=[ActionSpec(name="play", template="play", threshold=0.9,
                            cooldown_ms=10_000, confirm_ticks=3)],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(0.8)
        still_running = engine.running
    finally:
        engine.stop()
    assert still_running is True, f"confirmation counted as idle: {engine.stats.stop_reason}"
    assert engine.stats.idle == 0
    assert len(device.taps) == 1, device.taps


def test_every_repeat_re_earns_its_confirmation(tmp_path):
    # firing resets the streak, so a repeat tap needs another confirm_ticks matches
    play = noise_crop(43)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9,
                            cooldown_ms=0, confirm_ticks=3)],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(1.0)
        ticks = engine.stats.ticks
    finally:
        engine.stop()
    # one tap per 3 ticks: never more than ceil(ticks / 3), and at least one
    assert device.taps, "confirm_ticks=3 never fired"
    assert len(device.taps) <= (ticks + 2) // 3, (len(device.taps), ticks)
    gaps = [b - a for a, b in zip(device.tap_times, device.tap_times[1:], strict=False)]
    assert all(gap >= 0.3 for gap in gaps), gaps


def test_action_counts_track_fires_per_action(tmp_path):
    device, engine, log = make_engine(tmp_path, config_with())
    assert engine.start() is True
    time.sleep(0.8)
    engine.stop()
    counts = engine.stats.action_counts
    assert counts.get("play", 0) >= 2
    assert counts["play"] == engine.stats.taps
    assert engine.stats.to_json()["action_counts"] == {"play": counts["play"]}
def test_reset_state_forgets_holds_and_cooldowns(tmp_path):
    # swapping the live config mid-run calls reset_state(): a held require_gone action fires again
    play = noise_crop(44)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9,
                            cooldown_ms=10_000, require_gone=True)],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(0.45)
        assert len(device.taps) == 1
        engine.reset_state()
        time.sleep(0.5)
    finally:
        engine.stop()
    assert len(device.taps) == 2, device.taps


# -- v1.6: match_grayscale -------------------------------------------------


def gray_copy(bgr: np.ndarray) -> np.ndarray:
    """Same luminance, colour gone: every pixel broadcast to its BGR2GRAY value."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    return np.dstack([gray, gray, gray])


def test_grayscale_mode_matches_a_normal_colour_template(tmp_path):
    # seeded noise BGR crop, non-flat: colour and grayscale modes both tap the centre
    crop = noise_crop(51)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], crop))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    for grayscale in (False, True):
        cfg = Config(
            tick_ms=150,
            confidence=0.9,
            match_grayscale=grayscale,
            actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=10_000)],
        ).normalised()
        device = SmallDevice(frame)
        engine = Engine(FrameHub(device), store, EventLog(), lambda c=cfg: c)
        try:
            engine.start()
            assert wait_until(lambda d=device: bool(d.taps), timeout=2.0), (
                f"match_grayscale={grayscale} never tapped"
            )
        finally:
            engine.stop()
        assert device.taps == [(PLAY_BOX[0] + 20, PLAY_BOX[1] + 15)], (grayscale, device.taps)
        assert engine.stats.last_action == "play"


def test_grayscale_is_colour_blind_to_a_hue_swapped_screen(tmp_path):
    # the screen holds the luminance copy of the template: identical grayscale, wrong colour
    crop = noise_crop(52)
    screen_crop = gray_copy(crop)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], screen_crop))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)          # template is the colour crop
    ok, buf = cv2.imencode(".png", crop)
    assert ok
    store.save_png("play", buf.tobytes())

    scores = {}
    for grayscale in (False, True):
        cfg = Config(
            tick_ms=150,
            confidence=0.9,
            match_grayscale=grayscale,
            actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=10_000)],
        ).normalised()
        device = SmallDevice(frame)
        engine = Engine(FrameHub(device), store, EventLog(), lambda c=cfg: c)
        try:
            engine.start()
            assert wait_until(lambda d=device, e=engine: bool(d.taps) or e.stats.ticks >= 3, timeout=2.0)
            time.sleep(0.1)
        finally:
            engine.stop()
        scores[grayscale] = len(device.taps)

    assert scores[True] == 1, f"grayscale mode missed its luminance twin: taps={scores}"
    assert scores[False] == 0, f"colour mode matched the wrong hue: taps={scores}"


def test_grayscale_matches_exactly_once_at_the_expected_centre(tmp_path):
    crop = noise_crop(53)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], gray_copy(crop)))
    store = TemplateStore(tmp_path / "templates")
    ok, buf = cv2.imencode(".png", crop)
    assert ok
    store.save_png("play", buf.tobytes())
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        match_grayscale=True,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=10_000)],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: bool(device.taps) and engine.stats.ticks >= 2, timeout=2.0)
        ticks = engine.stats.ticks
    finally:
        engine.stop()
    assert ticks >= 2, f"expected several ticks, saw {ticks}"
    assert device.taps == [(PLAY_BOX[0] + 20, PLAY_BOX[1] + 15)], device.taps
    assert engine.stats.taps == 1
    assert engine.stats.last_action == "play"


def test_grayscale_stop_template_stops_on_a_luminance_twin(tmp_path):
    crop = noise_crop(54)
    stop_box = (10, 10, 40, 30)
    frame = np.full((SMALL_H, SMALL_W, 3), 24, dtype=np.uint8)
    frame[stop_box[1]:stop_box[1] + stop_box[3], stop_box[0]:stop_box[0] + stop_box[2]] = gray_copy(crop)
    store = TemplateStore(tmp_path / "templates")
    ok, buf = cv2.imencode(".png", crop)
    assert ok
    store.save_png("done", buf.tobytes())
    cfg = Config(tick_ms=150, confidence=0.9, match_grayscale=True, stop_template="done").normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: not engine.running, timeout=2.0), "grayscale stop template never fired"
    finally:
        engine.stop()
    assert "stop template matched" in engine.stats.stop_reason
    assert device.taps == []


# -- v1.7: failure backoff, reconnect, stats ------------------------------


class FlakyDevice(SmallDevice):
    """Raises AdbError for the first `fail_first` captures, then behaves."""

    def __init__(self, frame: np.ndarray, fail_first: int = 2) -> None:
        super().__init__(frame)
        self.fail_first = fail_first
        self.attempts = 0

    def capture(self, fast: bool = False) -> np.ndarray:
        self.attempts += 1
        if self.attempts <= self.fail_first:
            raise AdbError("device offline")
        return super().capture(fast=fast)


class ReconnectDevice(SmallDevice):
    """Offline until connect() is called; counts the reconnect attempts."""

    def __init__(self, frame: np.ndarray) -> None:
        super().__init__(frame)
        self.connects = 0
        self._broken = True

    def connect(self):
        self.connects += 1
        self._broken = False
        return self.size

    def capture(self, fast: bool = False) -> np.ndarray:
        if self._broken:
            raise AdbError("device offline")
        return super().capture(fast=fast)


class AlwaysOfflineDevice(SmallDevice):
    """Never answers and has no connect() at all."""

    def capture(self, fast: bool = False) -> np.ndarray:
        self.captures += 1
        raise AdbError("device offline")


def play_frame() -> np.ndarray:
    crop = noise_crop(61)
    return small_frame((PLAY_BOX[0], PLAY_BOX[1], crop))


def play_store(tmp_path) -> tuple[TemplateStore, np.ndarray]:
    frame = play_frame()
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    return store, frame


def play_config(**overrides) -> Config:
    cfg_kwargs = {"tick_ms": 150, "confidence": 0.9}
    cfg_kwargs.update(overrides)
    return Config(
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=10_000)],
        **cfg_kwargs,
    ).normalised()


def test_flaky_device_recovers_after_two_failures(tmp_path):
    store, frame = play_store(tmp_path)
    device = FlakyDevice(frame, fail_first=2)
    log = EventLog()
    cfg = play_config(retry_base_ms=200, retry_max_ms=600, reconnect_after=0)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: bool(device.taps) and engine.stats.last_error == "", timeout=4.0), (
            f"engine never recovered: failures={engine.stats.failures}, taps={device.taps}"
        )
        stats = engine.stats
        failures, taps, last_error = stats.failures, stats.taps, stats.last_error
    finally:
        engine.stop()
    assert failures >= 2, failures
    assert taps == 1, taps
    assert last_error == ""
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert any("recovered after" in text for text in texts), texts
    errors = [ev for ev in log.since(0)[1] if ev["level"] == "error" and "adb:" in ev["text"]]
    assert errors, texts
    assert any("device offline" in ev["text"] for ev in errors)


def test_reconnect_after_two_failures_calls_device_connect(tmp_path):
    store, frame = play_store(tmp_path)
    device = ReconnectDevice(frame)
    log = EventLog()
    cfg = play_config(retry_base_ms=200, retry_max_ms=1000, reconnect_after=2)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.reconnects >= 1 and device.connects >= 1, timeout=4.0), (
            f"never reconnected: reconnects={engine.stats.reconnects}, connects={device.connects}"
        )
        reconnects, connects = engine.stats.reconnects, device.connects
        assert wait_until(lambda: bool(device.taps), timeout=2.0), "no tap after reconnect"
    finally:
        engine.stop()
    assert reconnects >= 1
    assert connects >= 1
    assert any("adb reconnected" in ev["text"] for ev in log.since(0)[1])


def test_reconnect_after_zero_never_reconnects_and_missing_connect_is_safe(tmp_path):
    store, frame = play_store(tmp_path)
    device = AlwaysOfflineDevice(frame)
    log = EventLog()
    cfg = play_config(retry_base_ms=200, retry_max_ms=1000, reconnect_after=0)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.failures >= 3, timeout=3.0), (
            f"only {engine.stats.failures} failures booked"
        )
        reconnects = engine.stats.reconnects
    finally:
        engine.stop()
    assert not hasattr(device, "connect")
    assert reconnects == 0
    assert engine.stats.last_error.startswith("adb: ")


def test_backoff_waits_grow_between_failed_ticks(tmp_path):
    # base 200 ms, max 400 ms (clamped up to the 1000 ms floor): waits are 200, 400 then cap
    store, frame = play_store(tmp_path)
    device = AlwaysOfflineDevice(frame)
    cfg = play_config(retry_base_ms=200, retry_max_ms=400, reconnect_after=0)
    assert cfg.retry_base_ms == 200 and cfg.retry_max_ms == 1000
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    started = time.monotonic()
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.failures >= 3, timeout=3.0), (
            f"only {engine.stats.failures} failures booked"
        )
        elapsed = time.monotonic() - started
    finally:
        engine.stop()
    assert elapsed >= 0.55, f"backoff did not wait: {elapsed:.3f}s"
    assert elapsed < 2.5, f"engine took too long to fail three ticks: {elapsed:.3f}s"


def test_stats_json_exposes_failures_reconnects_and_last_error():
    payload = EngineStats().to_json()
    assert payload["failures"] == 0
    assert payload["reconnects"] == 0
    assert payload["last_error"] == ""
    payload = EngineStats(failures=4, reconnects=2, last_error="adb: device offline").to_json()
    assert payload["failures"] == 4
    assert payload["reconnects"] == 2
    assert payload["last_error"] == "adb: device offline"


# -- v1.10: reset_stats ---------------------------------------------------


def test_reset_stats_when_idle_zeroes_counters_and_keeps_dry(tmp_path):
    device, engine, log = make_engine(tmp_path, config_with())
    engine.stats.ticks = 12
    engine.stats.taps = 4
    engine.stats.failures = 3
    engine.stats.last_error = "adb: device offline"
    engine.stats.dry = True

    engine.reset_stats()

    assert engine.running is False
    assert engine.stats.running is False
    assert engine.stats.dry is True
    assert engine.stats.ticks == 0
    assert engine.stats.taps == 0
    assert engine.stats.failures == 0
    assert engine.stats.last_error == ""
    payload = engine.stats.to_json()
    assert payload["ticks"] == 0
    assert payload["taps"] == 0
    assert payload["failures"] == 0
    assert payload["last_error"] == ""
    assert payload["running"] is False
    assert payload["dry"] is True
    assert any(ev["text"] == "engine counters reset" for ev in log.since(0)[1])


def test_reset_stats_while_running_clears_cooldowns_and_keeps_the_loop(tmp_path):
    store, frame = play_store(tmp_path)
    device = SmallDevice(frame)
    log = EventLog()
    cfg = play_config(tick_ms=150)          # play_config already ships a 10 s cooldown
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: len(device.taps) >= 1, timeout=2.0), "engine never tapped"
        engine.reset_stats()
        fresh = engine.stats
        assert fresh.running is True
        assert engine.running is True
        assert fresh.dry is False
        assert fresh.ticks <= 1          # a tick can land between the reset and this read
        assert fresh.taps == 0
        assert any(ev["text"] == "engine counters reset" for ev in log.since(0)[1])
        # the 10 s cooldown was forgotten: the same screen fires again right away
        assert wait_until(lambda: len(device.taps) >= 2, timeout=2.0), (
            f"cooldown survived reset_stats: taps={device.taps}"
        )
    finally:
        engine.stop()
    assert engine.stats.taps >= 1


def test_reset_stats_after_a_failed_tick_clears_last_error(tmp_path):
    store, frame = play_store(tmp_path)
    device = FlakyDevice(frame, fail_first=1)
    log = EventLog()
    cfg = play_config(tick_ms=150, retry_base_ms=400, retry_max_ms=400, reconnect_after=0)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.failures >= 1, timeout=2.0), "no failed tick booked"
        assert engine.stats.last_error.startswith("adb: ")
        engine.reset_stats()
        fresh = engine.stats
        assert fresh.failures == 0
        assert fresh.last_error == ""
        assert fresh.running is True
        assert wait_until(lambda: bool(device.taps), timeout=2.0), "no tap after recovery"
    finally:
        engine.stop()
    assert engine.stats.last_error == ""


# -- v1.11: manual pause / resume -----------------------------------------


def pause_config(cooldown_ms: int = 300) -> Config:
    return Config(
        tick_ms=150,
        confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=cooldown_ms)],
    ).normalised()


def test_pause_on_an_idle_engine_is_a_noop(tmp_path):
    device, engine, log = make_engine(tmp_path, config_with())
    assert engine.pause() is False
    assert engine.paused is False
    assert engine.stats.paused is False
    assert not any("paused" in ev["text"] for ev in log.since(0)[1])


def test_manual_pause_skips_capture_and_resume_restores_the_loop(tmp_path):
    store, frame = play_store(tmp_path)
    device = SmallDevice(frame)
    log = EventLog()
    cfg = pause_config()
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: len(device.taps) >= 1, timeout=2.0), "engine never tapped"
        assert engine.pause() is True
        assert engine.paused is True
        assert engine.stats.paused is True
        assert any(ev["text"] == "engine paused (manual)" for ev in log.since(0)[1])
        time.sleep(0.25)                 # let an in-flight tick finish before taking the baseline
        taps_at_pause = len(device.taps)
        ticks_at_pause = engine.stats.ticks
        captures_at_pause = device.captures
        time.sleep(0.5)
        assert len(device.taps) == taps_at_pause, "a tap slipped through the pause"
        assert engine.stats.taps == taps_at_pause
        assert engine.stats.ticks >= ticks_at_pause + 2, "paused ticks stopped counting"
        assert device.captures == captures_at_pause, "paused ticks still captured"
        assert engine.stats.paused is True
        assert engine.running is True

        assert engine.resume() is True
        assert engine.paused is False
        assert engine.stats.paused is False          # honest before the next tick
        assert any(ev["text"] == "engine resumed" for ev in log.since(0)[1])
        assert wait_until(lambda: len(device.taps) > taps_at_pause, timeout=2.0), (
            f"engine never tapped again after resume: taps={device.taps}"
        )
    finally:
        engine.stop()


def test_resume_when_not_paused_returns_false_and_logs_nothing(tmp_path):
    device, engine, log = make_engine(tmp_path, config_with(cooldown_ms=10_000))
    assert engine.resume() is False
    assert not any("resumed" in ev["text"] for ev in log.since(0)[1])
    try:
        engine.start()
        assert wait_until(lambda: bool(device.taps), timeout=2.0), "engine never tapped"
        assert engine.resume() is False
        assert engine.stats.paused is False
        assert not any("resumed" in ev["text"] for ev in log.since(0)[1])
    finally:
        engine.stop()


def test_stopping_while_paused_clears_the_paused_flag(tmp_path):
    store, frame = play_store(tmp_path)
    device = SmallDevice(frame)
    log = EventLog()
    cfg = pause_config(cooldown_ms=10_000)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: bool(device.taps), timeout=2.0), "engine never tapped"
        assert engine.pause() is True
        engine.stop()
        assert engine.running is False
        assert engine.stats.paused is False
        assert engine.stats.to_json()["paused"] is False
    finally:
        engine.stop()

    # a fresh start clears the pause event and taps again
    try:
        engine.start()
        assert engine.paused is False
        assert wait_until(lambda: len(device.taps) >= 2, timeout=2.0), "restart after a paused stop never tapped"
    finally:
        engine.stop()


def test_pause_twice_logs_once_and_reset_keeps_the_pause_flag(tmp_path):
    device = SmallDevice(small_frame())
    store = TemplateStore(tmp_path / "templates")
    log = EventLog()
    engine = Engine(FrameHub(device), store, log, lambda: play_config(tick_ms=150))
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.ticks >= 1, timeout=2.0)
        assert engine.pause() is True
        assert engine.pause() is True                     # second call is a no-op
        paused_lines = [ev for ev in log.since(0)[1] if ev["text"] == "engine paused (manual)"]
        assert len(paused_lines) == 1, [ev["text"] for ev in log.since(0)[1]]
        engine.reset_stats()
        assert engine.stats.paused is True                # reset keeps the manual hold
        assert engine.paused is True
    finally:
        engine.stop()
    assert engine.paused is False                         # stop clears the flag


def test_pause_after_stop_started_returns_false_and_stop_clears_pause(tmp_path):
    device = SmallDevice(small_frame())
    store = TemplateStore(tmp_path / "templates")
    log = EventLog()
    engine = Engine(FrameHub(device), store, log, lambda: play_config(tick_ms=150))
    engine.start()
    assert wait_until(lambda: engine.stats.ticks >= 1, timeout=2.0)
    engine.pause()
    engine.stop()
    assert not engine.running
    assert engine.paused is False
    assert engine.stats.paused is False
    assert engine.pause() is False                        # idle: nothing to pause


def test_max_runtime_still_stops_a_paused_engine(tmp_path):
    device = SmallDevice(small_frame())
    store = TemplateStore(tmp_path / "templates")
    log = EventLog()
    cfg = play_config(tick_ms=150, max_runtime_s=1)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.ticks >= 1, timeout=2.0)
        engine.pause()
        assert wait_until(lambda: not engine.running, timeout=3.0), "paused engine never hit max_runtime_s"
        assert "max runtime reached" in engine.stats.stop_reason
    finally:
        engine.stop()


# -- max_fires -------------------------------------------------------------


def test_max_fires_caps_the_run_and_parks_once(tmp_path):
    play, extra = noise_crop(71), noise_crop(72)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play), (STOP_BOX[0], STOP_BOX[1], extra))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    write_template(store, "auto", frame, STOP_BOX)
    log = EventLog()
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        actions=[
            ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, max_fires=2),
            ActionSpec(name="auto", template="auto", threshold=0.9, cooldown_ms=0, max_fires=0),
        ],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.action_counts.get("auto", 0) >= 2, timeout=3.0), engine.stats.action_counts
    finally:
        engine.stop()
    counts = engine.stats.action_counts
    assert counts.get("play", 0) == 2, counts
    assert counts.get("auto", 0) >= 2, counts          # max_fires=0 keeps firing
    assert engine.stats.taps == len(device.taps), (engine.stats.taps, len(device.taps))
    parked = [ev["text"] for ev in log.since(0)[1] if "parked" in ev["text"]]
    assert parked == ["play reached max_fires (2) — parked"], parked


def test_a_parked_action_counts_as_idle(tmp_path):
    store, frame = play_store(tmp_path)
    device = SmallDevice(frame)
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        idle_limit_ticks=3,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, max_fires=1)],
    ).normalised()
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: not engine.running, timeout=3.0), "idle limit ignored a parked action"
    finally:
        engine.stop()
    assert len(device.taps) == 1, device.taps
    assert "idle limit" in engine.stats.stop_reason, engine.stats.stop_reason
    assert engine.stats.idle >= 3


def test_reset_stats_rearms_the_max_fires_cap(tmp_path):
    store, frame = play_store(tmp_path)
    device = SmallDevice(frame)
    log = EventLog()
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, max_fires=1)],
    ).normalised()
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: len(device.taps) >= 1, timeout=2.0), "engine never tapped"
        time.sleep(0.45)                      # the cap parks it at one fire
        assert len(device.taps) == 1, device.taps
        engine.reset_stats()
        assert wait_until(lambda: len(device.taps) >= 2, timeout=2.0), (
            f"counter reset did not re-arm max_fires: taps={device.taps}"
        )
        time.sleep(0.45)
    finally:
        engine.stop()
    assert len(device.taps) == 2, device.taps
    assert engine.stats.action_counts.get("play", 0) == 1, engine.stats.action_counts


# -- v1.14: gate_template ------------------------------------------------

GATE_BOX = (10, 10, 40, 30)
GATE2_BOX = (10, 60, 40, 30)
PLAY2_BOX = (120, 120, 40, 30)


def gate_store(tmp_path, gated_frame: np.ndarray) -> TemplateStore:
    """Store holding the play button and the gate template saved off a gated frame."""
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", gated_frame, PLAY_BOX)
    write_template(store, "gate", gated_frame, GATE_BOX)
    return store


def gate_config(**action_overrides) -> Config:
    action = ActionSpec(name="play", template="play", threshold=0.9,
                        cooldown_ms=10_000, gate_template="gate")
    for key, value in action_overrides.items():
        setattr(action, key, value)
    return Config(tick_ms=150, confidence=0.9, actions=[action]).normalised()


def gated_frames() -> tuple[np.ndarray, np.ndarray]:
    """(closed, opened): the play button alone, and the play button beside the gate."""
    play, gate_crop = noise_crop(81), noise_crop(82)
    closed = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    opened = small_frame((PLAY_BOX[0], PLAY_BOX[1], play), (GATE_BOX[0], GATE_BOX[1], gate_crop))
    return closed, opened


def test_gate_template_visible_lets_the_action_fire(tmp_path):
    _, opened = gated_frames()
    store = gate_store(tmp_path, opened)
    device = SmallDevice(opened)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: gate_config())
    try:
        engine.start()
        assert wait_until(lambda: bool(device.taps), timeout=2.0), "gate was visible but the action never fired"
    finally:
        engine.stop()
    assert engine.stats.action_counts.get("play", 0) >= 1, engine.stats.action_counts
    assert engine.stats.taps >= 1
    assert engine.stats.missing == [], engine.stats.missing


def test_closed_gate_blocks_the_action_until_the_gate_appears_mid_run(tmp_path):
    closed, opened = gated_frames()
    store = gate_store(tmp_path, opened)
    device = SmallDevice(closed)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: gate_config())
    try:
        engine.start()
        time.sleep(0.6)
        assert device.taps == [], f"fired without its gate: {device.taps}"
        assert engine.stats.action_counts == {}, engine.stats.action_counts
        assert engine.stats.taps == 0
        assert engine.stats.ticks >= 2
        device.frame = opened                      # the gate slides on screen mid-run
        assert wait_until(lambda: bool(device.taps), timeout=2.0), (
            "action never fired once the gate appeared"
        )
    finally:
        engine.stop()
    assert engine.stats.action_counts.get("play", 0) >= 1, engine.stats.action_counts
    assert engine.stats.taps >= 1


def test_missing_gate_template_skips_the_action_and_warns_once(tmp_path):
    play = noise_crop(83)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)      # no "gate" PNG saved at all
    log = EventLog()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, log, lambda: gate_config(cooldown_ms=0))
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.missing == ["gate"], timeout=2.0), engine.stats.missing
        time.sleep(0.5)                            # several more ticks: the warning must not repeat
        still_running = engine.running
    finally:
        engine.stop()
    assert device.taps == [], device.taps
    assert engine.stats.taps == 0
    assert engine.stats.action_counts == {}
    assert still_running is True, f"missing gate PNG killed the run: {engine.stats.stop_reason}"
    warns = [ev for ev in log.since(0)[1] if ev["text"] == "template missing: gate.png"]
    assert len(warns) == 1, [ev["text"] for ev in log.since(0)[1]]
    assert warns[0]["level"] == "warn"


def test_closed_gate_resets_the_confirmation_streak(tmp_path):
    closed, opened = gated_frames()
    store = gate_store(tmp_path, opened)
    cfg = gate_config(confirm_ticks=2)

    # tick 1 closed, ticks 2 and 3 open: two consecutive open ticks are needed, so it fires on tick 3
    device = StepDevice([closed, opened, opened], cycle=False)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: bool(device.taps), timeout=2.0), "streak never completed after the gate opened"
        time.sleep(0.3)
    finally:
        engine.stop()
    assert len(device.taps) == 1, device.taps
    assert device.tap_captures[0] == 3, f"closed gate tick did not reset the streak: {device.tap_captures}"

    # a gate flickering open/closed never reaches two consecutive open ticks
    flicker = StepDevice([opened, closed], cycle=True)
    engine = Engine(FrameHub(flicker), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(1.2)
    finally:
        engine.stop()
    assert flicker.taps == [], f"flickering gate reached a streak of 2: {flicker.taps}"


def test_closed_gate_counts_as_idle(tmp_path):
    closed, opened = gated_frames()
    store = gate_store(tmp_path, opened)
    cfg = Config(
        tick_ms=150,
        confidence=0.9,
        idle_limit_ticks=3,
        actions=[ActionSpec(name="play", template="play", threshold=0.9,
                            cooldown_ms=0, gate_template="gate")],
    ).normalised()
    device = SmallDevice(closed)                   # button on screen, gate absent
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: not engine.running, timeout=3.0), "closed gate never counted as idle"
    finally:
        engine.stop()
    assert "idle limit" in engine.stats.stop_reason, engine.stats.stop_reason
    assert engine.stats.idle >= 3
    assert device.taps == []


def test_two_actions_sharing_one_gate_both_fire(tmp_path):
    play, play2, gate_crop = noise_crop(89), noise_crop(90), noise_crop(91)
    frame = small_frame(
        (PLAY_BOX[0], PLAY_BOX[1], play),
        (PLAY2_BOX[0], PLAY2_BOX[1], play2),
        (GATE_BOX[0], GATE_BOX[1], gate_crop),
    )
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    write_template(store, "play2", frame, PLAY2_BOX)
    write_template(store, "gate", frame, GATE_BOX)
    cfg = Config(tick_ms=150, confidence=0.9, actions=[
        ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=10_000, gate_template="gate"),
        ActionSpec(name="play2", template="play2", threshold=0.9, cooldown_ms=10_000, gate_template="gate"),
    ]).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        assert wait_until(
            lambda: engine.stats.action_counts.get("play", 0) >= 1
            and engine.stats.action_counts.get("play2", 0) >= 1,
            timeout=3.0,
        ), engine.stats.action_counts
    finally:
        engine.stop()
    assert engine.stats.taps == 2, device.taps
    assert engine.stats.missing == [], engine.stats.missing


def test_only_the_action_whose_gate_is_visible_fires(tmp_path):
    play, play2 = noise_crop(92), noise_crop(93)
    gate1, gate2 = noise_crop(94), noise_crop(95)
    gate1_frame = small_frame(
        (PLAY_BOX[0], PLAY_BOX[1], play),
        (PLAY2_BOX[0], PLAY2_BOX[1], play2),
        (GATE_BOX[0], GATE_BOX[1], gate1),
    )
    gate2_frame = small_frame(
        (PLAY2_BOX[0], PLAY2_BOX[1], play2),
        (GATE2_BOX[0], GATE2_BOX[1], gate2),
    )
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", gate1_frame, PLAY_BOX)
    write_template(store, "play2", gate1_frame, PLAY2_BOX)
    write_template(store, "gate", gate1_frame, GATE_BOX)
    write_template(store, "gate2", gate2_frame, GATE2_BOX)
    cfg = Config(tick_ms=150, confidence=0.9, actions=[
        ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=10_000, gate_template="gate"),
        ActionSpec(name="play2", template="play2", threshold=0.9, cooldown_ms=10_000, gate_template="gate2"),
    ]).normalised()
    device = SmallDevice(gate1_frame)              # both buttons visible, only gate1 on screen
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.action_counts.get("play", 0) >= 1, timeout=2.0), (
            engine.stats.action_counts
        )
        time.sleep(0.5)
    finally:
        engine.stop()
    assert device.taps == [(PLAY_BOX[0] + 20, PLAY_BOX[1] + 15)], device.taps
    assert engine.stats.action_counts == {"play": 1}, engine.stats.action_counts
    assert engine.stats.missing == [], engine.stats.missing


# -- v1.15: auto_restart --------------------------------------------------


def blank_small_frame() -> np.ndarray:
    return np.full((SMALL_H, SMALL_W, 3), 24, dtype=np.uint8)


def auto_restart_config(**overrides) -> Config:
    cfg_kwargs = {
        "tick_ms": 150,
        "confidence": 0.9,
        "auto_restart": True,
        "auto_restart_wait_s": 0,
    }
    cfg_kwargs.update(overrides)
    cfg_kwargs.setdefault("actions", [ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=10_000)])
    return Config(**cfg_kwargs).normalised()


def test_idle_limit_auto_restart_keeps_running_and_taps_after_recovery(tmp_path):
    store, frame = play_store(tmp_path)
    log = EventLog()
    cfg = auto_restart_config(idle_limit_ticks=3)
    device = SmallDevice(blank_small_frame())          # nothing matches yet: the idle limit fires
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(
            lambda: any("auto-restart in 0s — idle limit reached" in ev["text"] for ev in log.since(0)[1]),
            timeout=3.0,
        ), "idle limit never entered the auto-restart delay"
        assert wait_until(
            lambda: any("auto-restarted after idle limit reached (3 ticks with nothing to fire)" in ev["text"]
                        for ev in log.since(0)[1]),
            timeout=3.0,
        ), "idle limit never auto-restarted"
        assert engine.running is True, f"auto-restart ended the run: {engine.stats.stop_reason}"
        ticks_at_restart = engine.stats.ticks
        assert wait_until(lambda: engine.stats.ticks >= ticks_at_restart + 3, timeout=2.0), (
            f"ticks stopped growing after the restart: {ticks_at_restart} -> {engine.stats.ticks}"
        )
        assert engine.stats.ticks >= 6, engine.stats.ticks
        assert engine.running is True, f"engine stopped past the auto-restart: {engine.stats.stop_reason}"
        device.frame = frame                           # the button appears: the restarted run must tap it
        assert wait_until(lambda: bool(device.taps), timeout=3.0), "no tap after the auto-restart"
    finally:
        engine.stop()
    assert engine.stats.stop_reason == ""
    assert engine.stats.taps >= 1
    assert engine.stats.last_action == "play"


def test_max_runtime_auto_restart_resets_started_at_and_uptime(tmp_path):
    store, frame = play_store(tmp_path)
    log = EventLog()
    cfg = auto_restart_config(max_runtime_s=1)
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        started_at0 = engine.stats.started_at
        assert wait_until(
            lambda: any("auto-restarted after max runtime reached (1s)" in ev["text"] for ev in log.since(0)[1]),
            timeout=3.5,
        ), "max runtime never auto-restarted"
        restarted_at = engine.stats.started_at
        uptime = engine.stats.uptime
        running = engine.running
        assert wait_until(lambda: engine.stats.ticks >= 10, timeout=1.5), engine.stats.ticks
        still_running = engine.running
    finally:
        engine.stop()
    assert running is True, f"auto-restart ended the run: {engine.stats.stop_reason}"
    assert still_running is True, f"auto-restart did not keep the loop alive: {engine.stats.stop_reason}"
    assert restarted_at > started_at0, (started_at0, restarted_at)
    assert uptime < 1.0, f"uptime survived the restart: {uptime:.2f}s"


def stop_template_frames() -> tuple[np.ndarray, np.ndarray]:
    """(play + stop dialog, play alone)."""
    play, stop = noise_crop(101), noise_crop(102)
    with_stop = small_frame((PLAY_BOX[0], PLAY_BOX[1], play), (STOP_BOX[0], STOP_BOX[1], stop))
    return with_stop, small_frame((PLAY_BOX[0], PLAY_BOX[1], play))


def stop_template_store(tmp_path, with_stop: np.ndarray) -> TemplateStore:
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", with_stop, PLAY_BOX)
    write_template(store, "tickets-out", with_stop, STOP_BOX)
    return store


def test_stop_template_auto_restart_keeps_running_and_taps_once_it_clears(tmp_path):
    with_stop, play_only = stop_template_frames()
    store = stop_template_store(tmp_path, with_stop)
    log = EventLog()
    cfg = auto_restart_config(stop_template="tickets-out")
    device = SmallDevice(with_stop)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(
            lambda: any("auto-restarted after stop template matched (" in ev["text"] for ev in log.since(0)[1]),
            timeout=3.0,
        ), "stop template did not auto-restart"
        assert engine.running is True, f"auto-restart ended the run: {engine.stats.stop_reason}"
        device.frame = play_only                   # the dialog closes: the fresh run taps
        assert wait_until(lambda: bool(device.taps), timeout=2.0), "no tap after the stop template cleared"
    finally:
        engine.stop()
    assert engine.stats.stop_reason == ""
    assert engine.stats.taps >= 1
    assert engine.stats.last_action == "play"


def test_stop_template_without_auto_restart_still_stops_the_run(tmp_path):
    with_stop, _ = stop_template_frames()
    store = stop_template_store(tmp_path, with_stop)
    log = EventLog()
    cfg = auto_restart_config(auto_restart=False, stop_template="tickets-out")
    device = SmallDevice(with_stop)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: not engine.running, timeout=3.0), "engine ignored stop_template"
        stop_set = engine._stop.is_set()
    finally:
        engine.stop()
    assert stop_set is True
    assert "stop template matched" in engine.stats.stop_reason
    assert "tickets-out" in engine.stats.stop_reason
    assert device.taps == []
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert not any("auto-restart" in text for text in texts), texts


def test_stop_pressed_during_the_auto_restart_wait_ends_the_run(tmp_path):
    store, _ = play_store(tmp_path)
    log = EventLog()
    cfg = auto_restart_config(idle_limit_ticks=3, auto_restart_wait_s=5)
    device = SmallDevice(blank_small_frame())
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    engine.start()
    try:
        assert wait_until(
            lambda: any("auto-restart in 5s — idle limit reached" in ev["text"] for ev in log.since(0)[1]),
            timeout=3.0,
        ), "engine never entered the auto-restart delay"
        pressed = time.monotonic()
        engine.stop()
        elapsed = time.monotonic() - pressed
    finally:
        engine.stop()
    assert elapsed < 1.0, f"stop() sat out the auto-restart delay: {elapsed:.2f}s"
    assert engine.running is False
    assert "idle limit reached" in engine.stats.stop_reason, engine.stats.stop_reason
    assert engine.stats.to_json()["stop_reason"] == engine.stats.stop_reason


def test_idle_limit_without_auto_restart_stops_the_run(tmp_path):
    store, _ = play_store(tmp_path)
    log = EventLog()
    cfg = auto_restart_config(idle_limit_ticks=3, auto_restart=False)
    device = SmallDevice(blank_small_frame())
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: not engine.running, timeout=3.0), "engine ignored idle_limit_ticks"
        stop_set = engine._stop.is_set()
    finally:
        engine.stop()
    assert stop_set is True
    assert "idle limit reached" in engine.stats.stop_reason, engine.stats.stop_reason
    assert engine.stats.idle >= 3
    assert device.taps == []
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert not any("auto-restart" in text for text in texts), texts


def test_auto_restart_pays_a_tick_period_and_does_not_spin(tmp_path):
    with_stop, _ = stop_template_frames()
    store = stop_template_store(tmp_path, with_stop)
    log = EventLog()
    cfg = auto_restart_config(stop_template="tickets-out")      # 150 ms tick, wait 0
    device = SmallDevice(with_stop)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.restarts >= 1, timeout=3.0)
        captures_at = device.captures
        time.sleep(1.0)
        captures = device.captures - captures_at
    finally:
        engine.stop()
    # one capture per tick period: 1 s / 0.15 s = 6.7 -> allow generous slack for slow CI, never ~390/s
    assert captures <= 14, f"auto-restart spins: {captures} captures in 1 s"
    assert engine.stats.restarts >= 3, engine.stats.restarts


def test_auto_restart_starts_a_fresh_run_with_caps_rearmed(tmp_path):
    store, frame = play_store(tmp_path)
    log = EventLog()
    cfg = auto_restart_config(
        idle_limit_ticks=3,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, max_fires=1)],
    )
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.restarts >= 2, timeout=6.0), (
            f"expected two restarts after the cap parked the action, got {engine.stats.restarts}")
    finally:
        engine.stop()
    # one fire per run: the restarted run fired again instead of inheriting the parked cap
    assert engine.stats.restarts >= 2
    assert engine.stats.taps >= 2, f"cap was inherited across the restart: {engine.stats.taps} tap(s)"


def test_cooldown_jitter_varies_the_wait_within_its_percent(tmp_path):
    import random as _random
    store, frame = play_store(tmp_path)
    log = EventLog()
    action = ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=1000, cooldown_jitter_pct=40)
    cfg = Config(tick_ms=150, confidence=0.9, actions=[action]).normalised()
    engine = Engine(FrameHub(SmallDevice(frame)), store, log, lambda: cfg, rng=_random.Random(7))
    picks = [engine._next_cooldown(action) for _ in range(60)]
    assert all(0.6 <= value <= 1.4 for value in picks), (min(picks), max(picks))
    assert len({round(value, 4) for value in picks}) > 10, "jitter must actually vary the wait"
    exact = ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=1000, cooldown_jitter_pct=0)
    assert {engine._next_cooldown(exact) for _ in range(5)} == {1.0}


def test_cooldown_jitter_drives_real_fire_gaps(tmp_path):
    store, frame = play_store(tmp_path)
    log = EventLog()
    action = ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=400, cooldown_jitter_pct=50)
    cfg = Config(tick_ms=100, confidence=0.9, actions=[action], idle_limit_ticks=0).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, log, lambda: cfg, rng=__import__("random").Random(11))
    try:
        engine.start()
        assert wait_until(lambda: len(device.tap_times) >= 3, timeout=6.0), device.tap_times
        gaps = [b - a for a, b in zip(device.tap_times, device.tap_times[1:], strict=False)]
    finally:
        engine.stop()
    assert all(gap >= 0.19 for gap in gaps), gaps      # 400 ms * 0.5 floor minus tick slack
    assert all(gap <= 0.90 for gap in gaps), gaps      # 400 ms * 1.5 plus one 100 ms tick
def test_stuck_recovery_taps_blind_point_then_stops_when_exhausted(tmp_path):
    store, _frame = play_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=150, confidence=0.9, stuck_after_ticks=2, recover_max=2, recover_tap=[100, 200],
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    device = SmallDevice(blank_small_frame())
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: not engine.running, timeout=6.0)
        assert wait_until(lambda: len(engine.history()) == 1, timeout=2.0)
    finally:
        engine.stop()
    assert device.taps == [(100, 200), (100, 200)]
    assert engine.stats.recoveries == 2
    assert engine.stats.stop_reason == "stuck recovery exhausted (2 taps)"
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert sum(1 for t in texts if t.startswith("stuck-recovery · tap (100, 200)")) == 2
    assert any("stopping — stuck recovery exhausted (2 taps)" in t for t in texts)
    assert [s["action"] for s in engine.stats.recent] == ["stuck-recovery", "stuck-recovery"]
    assert engine.history()[0]["recoveries"] == 2
    assert engine.history()[0]["stop_reason"] == "stuck recovery exhausted (2 taps)"


def test_quiet_template_holds_off_stuck_recovery(tmp_path):
    store, frame = play_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=150, confidence=0.9, stuck_after_ticks=2, recover_max=1, recover_tap=[100, 200],
        quiet_template="play",
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, enabled=False)],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.ticks >= 6, timeout=4.0)
        assert engine.running is True
    finally:
        engine.stop()
    assert device.taps == []
    assert engine.stats.recoveries == 0
    assert engine.stats.missing == []


def test_finished_runs_are_archived_and_recent_records_gaps(tmp_path):
    store, frame = play_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=150, confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.taps >= 2, timeout=4.0)
        engine.stop()
        assert wait_until(lambda: len(engine.history()) == 1, timeout=2.0)
        first = engine.history()[0]
        assert first["taps"] == engine.stats.taps and first["stop_reason"] == ""
        assert first["duration_s"] >= 0 and first["ended_at"] > 0
        recent = engine.stats.recent
        assert len(recent) >= 2 and recent[0]["gap_ms"] == 0 and recent[-1]["taps"] == 1
        assert all({"action", "at", "score", "taps", "dry", "gap_ms"} <= set(r) for r in recent)
        engine.start()
        assert wait_until(lambda: engine.stats.taps >= 1, timeout=4.0)
        engine.stop()
        assert wait_until(lambda: len(engine.history()) == 2, timeout=2.0)
        assert engine.history()[0]["started_at"] >= first["started_at"]
        assert engine.stats.ended_at > 0
    finally:
        engine.stop()


def test_stop_kind_buckets_every_stop_reason():
    assert stop_kind("stop template matched (tickets-empty, score 0.97)") == "stop_template"
    assert stop_kind("idle limit reached (12 ticks with nothing to fire)") == "idle_limit"
    assert stop_kind("max runtime reached (30s)") == "max_runtime"
    assert stop_kind("stuck recovery exhausted (2 taps)") == "stuck_exhausted"
    assert stop_kind("failure limit reached (3 failed ticks)") == "failure_limit"
    assert stop_kind("something new") == "other"
    assert stop_kind("") == ""
    running = EngineStats(running=True, started_at=time.time())
    assert running.to_json()["stop_kind"] == ""
    idle = EngineStats(running=False, ended_at=time.time())
    assert idle.to_json()["stop_kind"] == "manual"
    stopped = EngineStats(running=False, ended_at=time.time(), stop_reason="failure limit reached (3 failed ticks)")
    assert stopped.to_json()["stop_kind"] == "failure_limit"


def test_failure_limit_stops_the_run_with_a_clear_reason(tmp_path):
    store, _frame = play_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=150, confidence=0.9, retry_base_ms=200, retry_max_ms=1000, reconnect_after=0,
        max_failures=3, actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    assert cfg.max_failures == 3
    device = AlwaysOfflineDevice(np.zeros((180, 320, 3), np.uint8))
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: not engine.running, timeout=5.0), "failure limit never stopped the loop"
        assert wait_until(lambda: len(engine.history()) == 1, timeout=2.0)
    finally:
        engine.stop()
    assert engine.stats.failures == 3
    assert engine.stats.stop_reason == "failure limit reached (3 failed ticks)"
    assert engine.stats.to_json()["stop_kind"] == "failure_limit"
    assert engine.history()[0]["stop_reason"] == "failure limit reached (3 failed ticks)"
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert any("stopping — failure limit reached (3 failed ticks)" in t for t in texts), texts
    assert any("engine stopped — failure limit reached (3 failed ticks)" in t for t in texts), texts
    assert sum(1 for t in texts if "adb: device offline" in t) == 1       # error text is logged once per streak


def test_failure_limit_with_auto_restart_starts_a_fresh_run(tmp_path):
    store, _frame = play_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=150, confidence=0.9, retry_base_ms=200, retry_max_ms=1000, reconnect_after=0,
        max_failures=2, auto_restart=True, auto_restart_wait_s=0,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    device = AlwaysOfflineDevice(np.zeros((180, 320, 3), np.uint8))
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.restarts >= 2, timeout=6.0), engine.stats
        assert engine.running is True
        engine.stop()
    finally:
        engine.stop()
    assert engine.stats.stop_reason == ""
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert any("auto-restart" in t and "failure limit reached (2 failed ticks)" in t for t in texts), texts


def test_stuck_recovery_rotates_through_the_sequence(tmp_path):
    store, _frame = play_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=150, confidence=0.9, stuck_after_ticks=2, recover_max=4,
        recover_tap=[100, 200], recover_taps=[[100, 200], [300, 400]],
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    assert cfg.recovery_points() == [[100, 200], [300, 400]]
    device = SmallDevice(blank_small_frame())
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: not engine.running, timeout=8.0)
        assert wait_until(lambda: len(engine.history()) == 1, timeout=2.0)
    finally:
        engine.stop()
    assert device.taps == [(100, 200), (300, 400), (100, 200), (300, 400)]
    assert engine.stats.recoveries == 4
    assert engine.stats.stop_reason == "stuck recovery exhausted (4 taps)"
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert sum(1 for t in texts if t.startswith("stuck-recovery · tap (100, 200)")) == 2
    assert sum(1 for t in texts if t.startswith("stuck-recovery · tap (300, 400)")) == 2


def test_per_action_settle_overrides_the_global_post_tap(tmp_path):
    play = noise_crop(6)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    cfg = Config(
        tick_ms=150, post_tap_ms=0, confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, settle_ms=350)],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(1.0)
    finally:
        engine.stop()
    assert len(device.taps) >= 2, device.tap_times
    gaps = [b - a for a, b in zip(device.tap_times, device.tap_times[1:], strict=False)]
    assert all(gap >= 0.3 for gap in gaps), gaps


def test_zero_action_settle_falls_back_to_the_global_post_tap(tmp_path):
    play = noise_crop(6)
    frame = small_frame((PLAY_BOX[0], PLAY_BOX[1], play))
    store = TemplateStore(tmp_path / "templates")
    write_template(store, "play", frame, PLAY_BOX)
    cfg = Config(
        tick_ms=150, post_tap_ms=350, confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, settle_ms=0)],
    ).normalised()
    device = SmallDevice(frame)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(1.0)
    finally:
        engine.stop()
    assert len(device.taps) >= 2, device.tap_times
    gaps = [b - a for a, b in zip(device.tap_times, device.tap_times[1:], strict=False)]
    assert all(gap >= 0.3 for gap in gaps), gaps

def test_history_persists_across_engine_restart(tmp_path):
    """reports/runs.jsonl keeps finished runs: a fresh Engine on the same home loads them back."""
    cfg = Config(actions=[])
    path = tmp_path / "reports" / "runs.jsonl"
    device = FakeDevice()
    store = make_store(tmp_path)
    log = EventLog()
    engine = Engine(FrameHub(device), store, log, lambda: cfg, history_path=path)
    engine.stats = EngineStats(running=True, started_at=1000.0, ticks=4, taps=2, failures=1)
    engine.stats.stop_reason = "idle limit"
    engine._archive_run(ended_at=1060.0)
    assert path.is_file() and len(path.read_text(encoding="utf-8").splitlines()) == 1
    again = Engine(FrameHub(device), store, EventLog(), lambda: cfg, history_path=path)
    runs = again.history()
    assert len(runs) == 1
    assert runs[0]["stop_reason"] == "idle limit" and runs[0]["taps"] == 2 and runs[0]["ticks"] == 4
    assert runs[0]["duration_s"] == 60.0


def test_history_file_skips_bad_lines_and_caps_its_length(tmp_path):
    cfg = Config(actions=[])
    path = tmp_path / "reports" / "runs.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = ['{"started_at": 1, "ended_at": 2, "taps": 1}', "not json", '{"no": "start"}']
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    engine = Engine(FrameHub(FakeDevice()), make_store(tmp_path), EventLog(), lambda: cfg, history_path=path)
    runs = engine._history
    assert len(runs) == 1 and runs[0]["taps"] == 1
    for index in range(210):
        engine.stats = EngineStats(running=True, started_at=float(index), ticks=1)
        engine._archive_run(ended_at=float(index) + 1)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 205, len(lines)


def test_today_counts_survive_a_state_restart(tmp_path):
    from crkwraith.state import AppState

    state = AppState(tmp_path, demo=True)
    state.scheduler_stop()
    engine = state.engine
    assert engine is not None
    engine.stats = EngineStats(running=True, started_at=time.time() - 5, ticks=3, taps=2)
    engine._archive_run()
    again = AppState(tmp_path, demo=True)
    again.scheduler_stop()
    assert again.snapshot()["today"]["runs"] == 1
    assert again.snapshot()["today"]["taps"] == 2


def test_clear_history_forgets_runs_and_deletes_the_file(tmp_path):
    cfg = Config(actions=[])
    path = tmp_path / "reports" / "runs.jsonl"
    engine = Engine(FrameHub(FakeDevice()), make_store(tmp_path), EventLog(), lambda: cfg, history_path=path)
    engine.stats = EngineStats(running=True, started_at=1.0, ticks=2, taps=1)
    engine._archive_run(ended_at=60.0)
    assert path.is_file() and engine.clear_history() == 1
    assert not path.exists() and engine.history() == []
    again = Engine(FrameHub(FakeDevice()), make_store(tmp_path), EventLog(), lambda: cfg, history_path=path)
    assert again.history() == []


def test_delete_history_endpoint_clears_memory_and_file(tmp_path):
    from fastapi.testclient import TestClient

    from crkwraith.server import create_app
    from crkwraith.state import AppState

    state = AppState(tmp_path, demo=True)
    with TestClient(create_app(state)) as client:
        assert client.delete("/api/history").json() == {"removed": 0, "count": 0}
        engine = state.engine
        assert engine is not None
        engine.stats = EngineStats(running=True, started_at=1.0, ticks=2, taps=1)
        engine._archive_run(ended_at=60.0)
        runs_file = tmp_path / "reports" / "runs.jsonl"
        assert runs_file.is_file()
        cleared = client.delete("/api/history")
        assert cleared.status_code == 200 and cleared.headers["cache-control"] == "no-store"
        assert cleared.json() == {"removed": 1, "count": 0}
        assert not runs_file.exists()
        assert client.get("/api/state").json()["engine"]["history"] == []


def test_hub_tap_uses_press_when_hold_is_set_and_device_can_press():
    class PressDevice(FakeDevice):
        def __init__(self) -> None:
            super().__init__()
            self.presses: list[tuple[int, int, int]] = []

        def press(self, x: int, y: int, ms: int = 0) -> None:
            self.presses.append((x, y, ms))

    device = PressDevice()
    device.tap_calls = []
    original_tap = device.tap
    device.tap = lambda x, y: (device.tap_calls.append((x, y)), original_tap(x, y))
    hub = FrameHub(device)
    hub.tap(10, 20, hold_ms=600)
    hub.tap(30, 40)
    assert device.presses == [(10, 20, 600)] and device.tap_calls == [(30, 40)]
    plain = FakeDevice()
    hub2 = FrameHub(plain)
    hub2.tap(5, 6, hold_ms=600)           # no press on this device: falls back to a tap
    assert plain.taps == [(5, 6)]


def test_engine_fires_a_long_press_when_tap_hold_ms_is_set(tmp_path):
    class HoldDevice(FakeDevice):
        def __init__(self) -> None:
            super().__init__()
            self.presses: list[tuple[int, int, int]] = []

        def press(self, x: int, y: int, ms: int = 0) -> None:
            self.presses.append((x, y, ms))

    device = HoldDevice()
    cfg = play_config(tap_hold_ms=250)
    store = make_store(tmp_path)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg, rng=random.Random(1))
    engine.start()
    wait_until(lambda: len(device.presses) >= 1, timeout=6.0)
    engine.stop()
    assert device.presses and all(ms == 250 for _, _, ms in device.presses)
    assert device.taps == [], "input tap is not sent when the hold path is active"


def test_action_hold_ms_overrides_the_global_tap_hold(tmp_path):
    class HoldDevice(FakeDevice):
        def __init__(self) -> None:
            super().__init__()
            self.presses: list[tuple[int, int, int]] = []

        def press(self, x: int, y: int, ms: int = 0) -> None:
            self.presses.append((x, y, ms))

    device = HoldDevice()
    cfg = play_config(tap_hold_ms=100)
    cfg.actions[0].hold_ms = 450
    store = make_store(tmp_path)
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg, rng=random.Random(1))
    engine.start()
    wait_until(lambda: len(device.presses) >= 1, timeout=6.0)
    engine.stop()
    assert device.presses and all(ms == 450 for _, _, ms in device.presses), device.presses


def test_merge_history_adds_only_new_runs_and_rewrites_the_file(tmp_path):
    cfg = Config(actions=[])
    path = tmp_path / "reports" / "runs.jsonl"
    engine = Engine(FrameHub(FakeDevice()), make_store(tmp_path), EventLog(), lambda: cfg, history_path=path)
    engine.stats = EngineStats(running=True, started_at=1.0, ticks=2, taps=1)
    engine._archive_run(ended_at=60.0)
    known = dict(engine.history()[0])

    assert engine.merge_history([known, {"started_at": 5.0, "ended_at": 9.0, "taps": 2}, "junk"]) == 1
    assert [row["started_at"] for row in engine.history()] == [5.0, 1.0]
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 2 and '"started_at":5.0' in lines[-1], "rows stay oldest first on disk"
    assert engine.merge_history([known]) == 0, "the same run is never added twice"

    many = [{"started_at": float(n), "ended_at": float(n) + 1} for n in range(2, 400)]
    assert engine.merge_history(many) == len(many)
    assert len(engine.history()) == 200 and engine.history()[0]["started_at"] == 399.0
    assert len(path.read_text(encoding="utf-8").splitlines()) == 200


def test_auto_restart_max_stops_the_loop_and_names_the_limit(tmp_path):
    with_stop, _ = stop_template_frames()
    store = stop_template_store(tmp_path, with_stop)
    log = EventLog()
    cfg = auto_restart_config(stop_template="tickets-out", auto_restart_max=2)
    engine = Engine(FrameHub(SmallDevice(with_stop)), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: not engine.running, timeout=8.0), "the loop never stopped at the cap"
    finally:
        engine.stop()
    assert engine.stats.restarts == 2, engine.stats.restarts
    assert engine.stats.stop_reason == "auto-restart limit reached (2)"
    assert any("auto-restart limit reached (2)" in event["text"] for event in log.since(0)[1])


def test_annotate_run_saves_tag_and_note_to_disk_and_clears(tmp_path):
    cfg = Config(actions=[])
    path = tmp_path / "reports" / "runs.jsonl"
    engine = Engine(FrameHub(FakeDevice()), make_store(tmp_path), EventLog(), lambda: cfg, history_path=path)
    engine.stats = EngineStats(running=True, started_at=1.0, ended_at=60.0, ticks=2, taps=1)
    engine._archive_run(ended_at=60.0)
    row = engine.history()[0]

    saved = engine.annotate_run(row["started_at"], row["ended_at"], "Farm", "  first   clear \n run ")
    assert saved["tag"] == "farm" and saved["note"] == "first clear run"
    assert engine.history()[0]["tag"] == "farm"
    assert json.loads(path.read_text(encoding="utf-8").splitlines()[-1])["tag"] == "farm"
    again = Engine(FrameHub(FakeDevice()), make_store(tmp_path), EventLog(), lambda: cfg, history_path=path)
    assert again.history()[0]["tag"] == "farm" and again.history()[0]["note"] == "first clear run"

    assert engine.annotate_run(999.0, 1000.0, "farm", "") is None
    with pytest.raises(ValueError, match="unknown run tag"):
        engine.annotate_run(1.0, 60.0, "retired", "")
    with pytest.raises(ValueError, match="too long"):
        engine.annotate_run(1.0, 60.0, "farm", "x" * 241)
    cleared = engine.annotate_run(1.0, 60.0, "", "")
    assert cleared is not None and "tag" not in cleared and "note" not in cleared
    assert json.loads(path.read_text(encoding="utf-8").splitlines()[-1]).get("tag") is None


def test_solid_colour_template_never_fires_on_a_blank_screen(tmp_path):
    solid = np.zeros((30, 40, 3), dtype=np.uint8)
    solid[:, :] = (0, 0, 255)
    store = TemplateStore(tmp_path / "templates")
    ok, buf = cv2.imencode(".png", solid)
    assert ok
    store.save_png("solid", buf.tobytes())
    cfg = Config(tick_ms=120, confidence=0.9,
                 actions=[ActionSpec(name="solid", template="solid", threshold=0.9, cooldown_ms=0)]).normalised()
    device = SmallDevice(blank_small_frame())
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(0.5)
        ticks = engine.stats.ticks
    finally:
        engine.stop()
    assert ticks >= 1
    assert device.taps == [], f"solid template matched a blank screen: {device.taps}"
    assert engine.stats.last_action is None


class FailSecondTapDevice(SmallDevice):
    def __init__(self, frame):
        super().__init__(frame)
        self.calls = 0

    def tap(self, x, y):
        self.calls += 1
        if self.calls == 2:
            raise AdbError("tap failed")
        super().tap(x, y)


def test_tap_all_partial_failure_keeps_the_cooldown_and_counts_one_fire(tmp_path):
    device, store = three_button_setup(tmp_path)
    failing = FailSecondTapDevice(device.frame)
    cfg = Config(
        tick_ms=120, confidence=0.9, retry_base_ms=200, retry_max_ms=200, reconnect_after=0,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=10_000, tap_all=True)],
    ).normalised()
    engine = Engine(FrameHub(failing), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        time.sleep(0.8)
    finally:
        engine.stop()
    assert len(failing.taps) == 1, f"partial batch replayed inside its cooldown: {failing.taps}"
    assert engine.stats.taps == 1
    assert engine.stats.action_counts.get("play") == 1
    assert engine.stats.failures >= 1
    assert engine.stats.last_action == "play"


def test_auto_restart_resets_the_recovery_budget(tmp_path):
    store, _frame = play_store(tmp_path)
    cfg = auto_restart_config(
        tick_ms=100, stuck_after_ticks=1, recover_max=1, recover_tap=[10, 10],
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    )
    device = SmallDevice(blank_small_frame())
    log = EventLog()
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: len(device.taps) >= 2, timeout=5.0), (
            f"recovery budget was not reset on auto-restart: taps={device.taps} restarts={engine.stats.restarts}")
        assert engine.stats.restarts >= 1
    finally:
        engine.stop()
    assert all(tap == (10, 10) for tap in device.taps)
    texts = [ev["text"] for ev in log.since(0)[1]]
    assert sum(1 for t in texts if "auto-restarted after stuck recovery exhausted" in t) >= 1


def test_failure_limit_auto_restarts_announce_once_and_throttle(tmp_path):
    store, _frame = play_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=100, confidence=0.9, retry_base_ms=200, retry_max_ms=200, reconnect_after=0,
        max_failures=1, auto_restart=True, auto_restart_wait_s=0,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    device = AlwaysOfflineDevice(blank_small_frame())
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.restarts >= 3, timeout=6.0), engine.stats
    finally:
        engine.stop()
    texts = [ev["text"] for ev in log.since(0)[1]]
    announces = [t for t in texts if t.startswith("auto-restart in ")]
    assert len(announces) == 1, announces
    assert any("failure limit reached (1 failed ticks)" in t for t in announces)


class FailFirstTapDevice(SmallDevice):
    def __init__(self, frame):
        super().__init__(frame)
        self.calls = 0

    def tap(self, x, y):
        self.calls += 1
        if self.calls == 1:
            raise AdbError("tap failed")
        super().tap(x, y)


def test_failed_first_tap_does_not_arm_require_gone(tmp_path):
    store, frame = play_store(tmp_path)
    device = FailFirstTapDevice(frame)
    cfg = Config(
        tick_ms=100, confidence=0.9, retry_base_ms=200, retry_max_ms=200, reconnect_after=0,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, require_gone=True)],
    ).normalised()
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: len(device.taps) >= 1, timeout=4.0), "require_gone stayed armed after a failed tap"
        time.sleep(0.4)
    finally:
        engine.stop()
    assert len(device.taps) == 1, device.taps
    assert engine.stats.taps == 1
    assert engine.stats.failures >= 1


class SlowPressDevice(SmallDevice):
    def __init__(self, frame):
        super().__init__(frame)
        self.press_times: list[float] = []

    def press(self, x, y, ms=0):
        self.press_times.append(time.monotonic())
        time.sleep(ms / 1000.0)
        super().tap(x, y)


def test_cooldown_starts_after_a_long_press_completes(tmp_path):
    store, frame = play_store(tmp_path)
    device = SlowPressDevice(frame)
    cfg = Config(
        tick_ms=100, confidence=0.9,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=200, hold_ms=300)],
    ).normalised()
    engine = Engine(FrameHub(device), store, EventLog(), lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: len(device.press_times) >= 2, timeout=4.0), device.press_times
    finally:
        engine.stop()
    gaps = [b - a for a, b in zip(device.press_times, device.press_times[1:], strict=False)]
    assert min(gaps) >= 0.42, f"cooldown elapsed during the hold: gaps={gaps}"
