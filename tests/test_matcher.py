import numpy as np

from crkwraith.matcher import best_match, best_score, resize_template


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


def test_best_score_inside_roi_returns_full_screen_centre():
    screen, template = make_screen()
    # patch lives at x 500..620, y 400..448 — centre (560, 424)
    hit = best_score(screen, template, [480, 380, 200, 120])
    assert hit is not None
    score, cx, cy = hit
    assert score > 0.999
    assert (cx, cy) == (560, 424)          # ROI offset added back
    loose = best_score(screen, template)
    assert loose is not None and loose[0] > 0.999


def test_template_only_outside_roi_is_not_found():
    screen, template = make_screen()
    roi = [0, 0, 300, 300]                 # far away from the patch
    hit = best_score(screen, template, roi)
    assert hit is not None                 # a score exists, it is just poor
    assert hit[0] < 0.5
    assert best_match(screen, template, 0.9, "play", roi) is None
    # and the unrestricted search still finds it
    assert best_match(screen, template, 0.9, "play") is not None


def test_roi_smaller_than_template_returns_none():
    screen, template = make_screen()
    assert best_score(screen, template, [500, 400, 119, 48]) is None
    assert best_score(screen, template, [500, 400, 120, 47]) is None
    assert best_match(screen, template, 0.5, "play", [500, 400, 119, 48]) is None


def test_roi_outside_or_degenerate_returns_none():
    screen, template = make_screen()
    assert best_score(screen, template, [1280, 400, 100, 100]) is None
    assert best_score(screen, template, [500, 720, 100, 100]) is None
    assert best_score(screen, template, [5000, 5000, 100, 100]) is None
    assert best_score(screen, template, [0, 0, 0, 0]) is None
    assert best_score(screen, template, [0, 0, -10, 100]) is None


def test_roi_clipped_at_screen_edge_still_matches():
    screen, template = make_screen()
    # ROI tails past the right/bottom edge; cv2 must only see the real slice
    hit = best_score(screen, template, [500, 400, 900, 900])
    assert hit is not None
    assert hit[0] > 0.999
    assert (hit[1], hit[2]) == (560, 424)


def test_best_match_with_roi_reports_geometry():
    screen, template = make_screen()
    match = best_match(screen, template, 0.9, "play", [480, 380, 200, 120])
    assert match is not None
    assert match.score > 0.999
    assert (match.cx, match.cy) == (560, 424)
    assert (match.x, match.y) == (500, 400)
    assert (match.w, match.h) == (120, 48)
    assert match.name == "play"


def test_best_score_handles_none_inputs():
    screen, template = make_screen()
    assert best_score(None, template) is None
    assert best_score(screen, None) is None
    assert best_score(None, template, [0, 0, 100, 100]) is None


def test_resize_template_scales_and_preserves_identity():
    template = np.zeros((40, 80, 3), dtype=np.uint8)
    assert resize_template(template, 1.0) is template
    scaled = resize_template(template, 0.5)
    assert scaled.shape[:2] == (20, 40)
