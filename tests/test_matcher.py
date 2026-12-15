import numpy as np

from crkwraith.matcher import best_match, resize_template


def make_screen() -> tuple[np.ndarray, np.ndarray]:
    screen = np.full((720, 1280, 3), 20, dtype=np.uint8)
    rng = np.random.default_rng(7)
    template = rng.integers(0, 255, (48, 120, 3), dtype=np.uint8)
    screen[400:448, 500:620] = template
    return screen, template


def test_finds_patch_and_centre():
    screen, template = make_screen()
    match = best_match(screen, template, 0.9, "play")
    assert match is not None
    assert match.score > 0.999
    assert (match.cx, match.cy) == (560, 424)
    assert (match.x, match.y) == (500, 400)
    assert match.name == "play"


def test_respects_threshold():
    screen, template = make_screen()
    assert best_match(screen, template, 0.999, "play") is not None
    absent = np.full((48, 120, 3), 255, dtype=np.uint8)
    assert best_match(screen, absent, 0.95, "nope") is None


def test_template_larger_than_screen_returns_none():
    screen = np.full((100, 100, 3), 10, dtype=np.uint8)
    big = np.full((200, 200, 3), 10, dtype=np.uint8)
    assert best_match(screen, big, 0.5) is None


def test_resize_template_scales_and_preserves_identity():
    template = np.zeros((40, 80, 3), dtype=np.uint8)
    assert resize_template(template, 1.0) is template
    scaled = resize_template(template, 0.5)
    assert scaled.shape[:2] == (20, 40)
