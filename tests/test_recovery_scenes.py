import time

import cv2

from crkwraith.config import ActionSpec, Config
from crkwraith.demo import BUTTONS, DemoDevice
from crkwraith.engine import Engine, FrameHub
from crkwraith.events import EventLog
from crkwraith.templates import TemplateStore

TRAPS = ("disconnect", "popup", "mail", "battle", "maintenance", "update", "login", "tutorial")
CENTER_POPUP_CLOSE = (1100, 146)
CENTER_RETRY = (640, 472)
CENTER_PLAY = (640, 508)
CENTER_CLAIM = (920, 598)
CENTER_CONFIRM = (640, 472)


class ScriptedDemo(DemoDevice):
    """DemoDevice that swaps the result screen for a trap scene after play."""

    def __init__(self, traps):
        super().__init__()
        self.traps = list(traps)

    def tap(self, x: int, y: int) -> None:
        with self._lock:
            before = self.scene
            super().tap(x, y)
            if before == "home" and self.scene == "result" and self.traps:
                self.scene = self.traps.pop(0)


def crop_png(device: DemoDevice, scene: str, rect: tuple[int, int, int, int]) -> bytes:
    device.scene = scene
    frame = device.capture()
    x, y, w, h = rect
    ok, buf = cv2.imencode(".png", frame[y:y + h, x:x + w])
    assert ok
    return buf.tobytes()


def demo_store(tmp_path) -> TemplateStore:
    device = DemoDevice()
    store = TemplateStore(tmp_path / "templates")
    store.save_png("play", crop_png(device, "home", BUTTONS["play"][:4]))
    store.save_png("claim", crop_png(device, "result", BUTTONS["claim"][:4]))
    store.save_png("confirm", crop_png(device, "reward", BUTTONS["confirm"][:4]))
    store.save_png("retry", crop_png(device, "disconnect", BUTTONS["retry"][:4]))
    store.save_png("close", crop_png(device, "popup", BUTTONS["close"][:4]))
    store.save_png("mail-claim", crop_png(device, "mail", BUTTONS["mail-claim"][:4]))
    store.save_png("battle", crop_png(device, "battle", (450, 478, 420, 62)))
    store.save_png("ok", crop_png(device, "maintenance", BUTTONS["ok"][:4]))
    store.save_png("update", crop_png(device, "update", BUTTONS["update"][:4]))
    store.save_png("login", crop_png(device, "login", BUTTONS["login"][:4]))
    store.save_png("skip", crop_png(device, "tutorial", BUTTONS["skip"][:4]))
    return store


def wait_until(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.03)
    return False


def test_new_demo_scenes_render_and_buttons_return_home():
    device = DemoDevice()
    for scene in TRAPS:
        device.scene = scene
        frame = device.capture()
        assert frame.shape == (720, 1280, 3)
    for scene, button in (("disconnect", "retry"), ("popup", "close"),
                          ("mail", "mail-claim"), ("mail", "mail-close"),
                          ("maintenance", "ok"), ("update", "update"),
                          ("login", "login"), ("tutorial", "skip")):
        device.scene = scene
        x, y, w, h, _ = BUTTONS[button]
        device.tap(x + w // 2, y + h // 2)
        assert device.scene == "home", (scene, button, device.scene)


def test_demo_pressed_retry_uses_resume_scene():
    device = DemoDevice()
    device.resume_scene = "result"
    device.scene = "disconnect"
    x, y, w, h, _ = BUTTONS["retry"]
    device.tap(x + 4, y + 4)
    assert device.scene == "result"


def test_backoff_config_defaults_roundtrip_and_clamps(tmp_path):
    cfg = Config(actions=[]).normalised()
    assert cfg.recover_wait_ms == 0 and cfg.recover_wait_max_ms == 8000
    raw = cfg.to_json()
    assert raw["recover_wait_ms"] == 0 and raw["recover_wait_max_ms"] == 8000
    loaded = Config.from_json({"recover_wait_ms": 250, "recover_wait_max_ms": 4000, "actions": []})
    assert loaded.recover_wait_ms == 250 and loaded.recover_wait_max_ms == 4000
    path = tmp_path / "config.json"
    loaded.save(path)
    assert Config.load(path).recover_wait_max_ms == 4000
    clamped = Config(recover_wait_ms=-5, recover_wait_max_ms=999999, actions=[]).normalised()
    assert clamped.recover_wait_ms == 0 and clamped.recover_wait_max_ms == 120000
    raised_cap = Config(recover_wait_ms=900, recover_wait_max_ms=100, actions=[]).normalised()
    assert raised_cap.recover_wait_max_ms == 900


def test_backoff_doubles_caps_and_exhausts_on_stuck_screen(tmp_path):
    store = demo_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=150, confidence=0.9, stuck_after_ticks=1, recover_max=3, recover_tap=[10, 10],
        recover_wait_ms=60, recover_wait_max_ms=100,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    device = DemoDevice()
    device.scene = "disconnect"
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: not engine.running, timeout=5.0)
    finally:
        engine.stop()
    assert device.taps == [(10, 10), (10, 10), (10, 10)]
    assert engine.stats.recoveries == 3
    assert engine.stats.stop_reason == "stuck recovery exhausted (3 taps)"
    rec_log = engine.stats.to_json()["recovery_log"]
    assert len(rec_log) == 3
    assert all(item["resolved"] is False for item in rec_log)
    assert [item["backoff_ms"] for item in rec_log] == [60, 100, 100]
    assert [item["stuck_ticks"] for item in rec_log] == [1, 1, 1]
    texts = [ev["text"] for ev in log.since(0)[1]]
    waits = [t for t in texts if t.startswith("stuck recovery · backoff ")]
    assert waits == [
        "stuck recovery · backoff 60ms (attempt 1)",
        "stuck recovery · backoff 100ms (attempt 2)",
        "stuck recovery · backoff 100ms (attempt 3)",
    ], waits


def test_synthetic_traps_popup_and_disconnect_recover_and_finish(tmp_path):
    store = demo_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=150, confidence=0.9, stuck_after_ticks=2, recover_max=4,
        recover_taps=[[*CENTER_POPUP_CLOSE], [*CENTER_RETRY]],
        recover_wait_ms=80, recover_wait_max_ms=1000, post_tap_ms=0,
        actions=[
            ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0, settle_ms=0),
            ActionSpec(name="claim", template="claim", threshold=0.9, cooldown_ms=0, settle_ms=0),
            ActionSpec(name="confirm", template="confirm", threshold=0.9, cooldown_ms=0, settle_ms=0),
        ],
    ).normalised()
    device = ScriptedDemo(["popup", "disconnect"])
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(
            lambda: any(ev["text"].startswith("confirm · score") for ev in log.since(0)[1]), timeout=8.0
        ), [ev["text"] for ev in log.since(0)[1]]
        engine.stop()
    finally:
        engine.stop()
    texts = [ev["text"] for ev in log.since(0)[1]]
    taps = [t for t in texts if t.startswith(("play ·", "claim ·", "confirm ·", "stuck-recovery · tap"))]
    assert device.traps == []
    assert engine.stats.recoveries == 2
    assert any(f"stuck-recovery · tap ({CENTER_POPUP_CLOSE[0]}, {CENTER_POPUP_CLOSE[1]})" in t for t in taps), taps
    assert any(f"stuck-recovery · tap ({CENTER_RETRY[0]}, {CENTER_RETRY[1]})" in t for t in taps), taps
    assert any(t.startswith("confirm · score") for t in taps), taps
    # a real match resets the backoff step: both recoveries wait the base 80ms, not 160ms
    waits = [t for t in texts if t.startswith("stuck recovery · backoff ")]
    assert waits == [
        "stuck recovery · backoff 80ms (attempt 1)",
        "stuck recovery · backoff 80ms (attempt 1)",
    ], waits
    assert (CENTER_RETRY in device.taps) and (CENTER_POPUP_CLOSE in device.taps)
    assert any((x, y) == CENTER_CLAIM for x, y in device.taps)
    rec_log = engine.stats.to_json()["recovery_log"]
    assert len(rec_log) == 2
    assert all(item["resolved"] is True for item in rec_log)
    assert [(item["x"], item["y"]) for item in rec_log] == [CENTER_POPUP_CLOSE, CENTER_RETRY]
    assert [item["backoff_ms"] for item in rec_log] == [80, 80]
    assert texts.count("stuck recovery worked after 1 tap(s)") == 2


def test_battle_scene_is_quiet_and_never_recovers(tmp_path):
    store = demo_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=150, confidence=0.9, stuck_after_ticks=1, recover_max=2, recover_tap=[10, 10],
        recover_wait_ms=50, quiet_template="battle",
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    device = DemoDevice()
    device.scene = "battle"
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(lambda: engine.stats.ticks >= 6, timeout=4.0)
        assert engine.running is True
    finally:
        engine.stop()
    assert device.taps == []
    assert engine.stats.recoveries == 0


def test_stop_cuts_recovery_backoff_short(tmp_path):
    store = demo_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=150, confidence=0.9, stuck_after_ticks=1, recover_max=3, recover_tap=[10, 10],
        recover_wait_ms=5000, recover_wait_max_ms=10000,
        actions=[ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0)],
    ).normalised()
    device = DemoDevice()
    device.scene = "disconnect"
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    engine.start()
    try:
        assert wait_until(
            lambda: any("backoff 5000ms" in ev["text"] for ev in log.since(0)[1]), timeout=4.0
        )
        started = time.monotonic()
        engine.stop()
        assert time.monotonic() - started < 1.5
    finally:
        engine.stop()
    assert device.taps == []
    assert engine.stats.recoveries == 0


def test_mail_scene_templates_match_only_on_mail(tmp_path):
    store = demo_store(tmp_path)
    from crkwraith.matcher import best_match

    templates = store.reload()
    device = DemoDevice()
    home = device.capture()
    assert best_match(home, templates["mail-claim"], 0.9, "mail-claim") is None
    device.scene = "mail"
    mail = device.capture()
    assert best_match(mail, templates["mail-claim"], 0.9, "mail-claim") is not None
    assert best_match(mail, templates["close"], 0.9, "close") is None


def test_state_detected_scenes_fire_configured_actions_without_blind_recovery(tmp_path):
    store = demo_store(tmp_path)
    log = EventLog()
    cfg = Config(
        tick_ms=150, confidence=0.9, stuck_after_ticks=2, recover_max=2, recover_tap=[10, 10],
        recover_wait_ms=80, post_tap_ms=0,
        actions=[
            ActionSpec(name="play", template="play", threshold=0.9, cooldown_ms=0),
            ActionSpec(name="ok", template="ok", threshold=0.9, cooldown_ms=0, require_gone=True),
            ActionSpec(name="update", template="update", threshold=0.9, cooldown_ms=0, require_gone=True),
            ActionSpec(name="login", template="login", threshold=0.9, cooldown_ms=0, require_gone=True),
            ActionSpec(name="skip", template="skip", threshold=0.9, cooldown_ms=0, require_gone=True),
            ActionSpec(name="claim", template="claim", threshold=0.9, cooldown_ms=0),
            ActionSpec(name="confirm", template="confirm", threshold=0.9, cooldown_ms=0),
        ],
    ).normalised()
    device = ScriptedDemo(["maintenance", "update", "login", "tutorial"])
    engine = Engine(FrameHub(device), store, log, lambda: cfg)
    try:
        engine.start()
        assert wait_until(
            lambda: any(ev["text"].startswith("confirm · score") for ev in log.since(0)[1]), timeout=10.0
        ), [ev["text"] for ev in log.since(0)[1]]
        engine.stop()
    finally:
        engine.stop()
    texts = [ev["text"] for ev in log.since(0)[1]]
    taps = [t for t in texts if t.startswith(("ok ·", "update ·", "login ·", "skip ·"))]
    assert device.traps == []
    assert engine.stats.recoveries == 0
    assert engine.stats.recovery_log == []
    assert len(taps) == 4, taps
    assert any(t.startswith("ok · score") for t in taps)
    assert any(t.startswith("update · score") for t in taps)
    assert any(t.startswith("login · score") for t in taps)
    assert any(t.startswith("skip · score") for t in taps)
