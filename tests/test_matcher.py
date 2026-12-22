import cv2
import numpy as np

from crkwraith.matcher import all_matches, best_match, best_score, resize_template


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


# -- v1.3: all_matches ----------------------------------------------------

ALL_W, ALL_H = 640, 360
ALL_TW, ALL_TH = 40, 30
ALL_SPOTS = [(40, 40), (280, 120), (520, 260)]
ALL_CENTRES = [(x + ALL_TW // 2, y + ALL_TH // 2) for x, y in ALL_SPOTS]


def three_button_screen(seed: int = 11) -> tuple[np.ndarray, np.ndarray]:
    """640x360 dark screen with three copies of a 40x30 noise template."""
    template = np.random.default_rng(seed).integers(0, 255, (ALL_TH, ALL_TW, 3), dtype=np.uint8)
    screen = np.full((ALL_H, ALL_W, 3), 24, dtype=np.uint8)
    for x, y in ALL_SPOTS:
        screen[y:y + ALL_TH, x:x + ALL_TW] = template
    return screen, template


def test_all_matches_finds_every_copy_best_first():
    screen, template = three_button_screen()
    matches = all_matches(screen, template, 0.9, "play")
    assert len(matches) == 3
    assert all(m.score >= 0.99 for m in matches)
    assert [m.score for m in matches] == sorted((m.score for m in matches), reverse=True)
    assert {(m.cx, m.cy) for m in matches} == set(ALL_CENTRES)
    top = matches[0]
    assert top.name == "play"
    assert (top.w, top.h) == (ALL_TW, ALL_TH)
    assert (top.x, top.y) == (top.cx - ALL_TW // 2, top.cy - ALL_TH // 2)
    assert top.score == best_score(screen, template)[0]


def test_all_matches_suppresses_copy_inside_nms_radius():
    # period-5 columns: the template matches itself shifted by 5 px, so the plant at
    # x=45 scores 1.0 next to the plant at x=40 — only NMS keeps them from doubling up
    base = np.random.default_rng(13).integers(0, 255, (ALL_TH, 5, 3), dtype=np.uint8)
    template = np.tile(base, (1, 8, 1))
    screen = np.full((ALL_H, ALL_W, 3), 24, dtype=np.uint8)
    for x, y in ALL_SPOTS:
        screen[y:y + ALL_TH, x:x + ALL_TW] = template
    screen[40:40 + ALL_TH, 45:45 + ALL_TW] = template   # 5 px overlap, radius is 15
    matches = all_matches(screen, template, 0.9)
    assert len(matches) == 3
    assert {(m.cx, m.cy) for m in matches} == set(ALL_CENTRES)


def test_all_matches_limit_caps_results():
    screen, template = three_button_screen()
    everything = all_matches(screen, template, 0.9)
    two = all_matches(screen, template, 0.9, limit=2)
    assert len(two) == 2
    assert [(m.cx, m.cy) for m in two] == [(m.cx, m.cy) for m in everything[:2]]
    assert all_matches(screen, template, 0.9, limit=0) == []
    assert all_matches(screen, template, 0.9, limit=-1) == []


def test_all_matches_threshold_excludes_weak_copy():
    template = np.random.default_rng(21).integers(0, 255, (ALL_TH, ALL_TW, 3), dtype=np.uint8)
    screen = np.full((ALL_H, ALL_W, 3), 24, dtype=np.uint8)
    screen[100:100 + ALL_TH, 100:100 + ALL_TW] = cv2.GaussianBlur(template, (5, 5), 0)
    assert all_matches(screen, template, 0.9) == []
    assert all_matches(screen, template, 0.999) == []
    loose = all_matches(screen, template, 0.4)
    assert len(loose) == 1
    assert (loose[0].cx, loose[0].cy) == (120, 115)
    assert 0.4 <= loose[0].score < 0.9


def test_all_matches_roi_limits_to_its_window_in_screen_coords():
    screen, template = three_button_screen()
    roi = [30, 30, 60, 50]          # covers only the first copy at 40..80 x 40..70
    matches = all_matches(screen, template, 0.9, "play", roi)
    assert len(matches) == 1
    assert matches[0].score >= 0.99
    assert (matches[0].cx, matches[0].cy) == ALL_CENTRES[0]
    assert (matches[0].x, matches[0].y) == ALL_SPOTS[0]
    assert all_matches(screen, template, 0.9, "play", [200, 200, 60, 40]) == []


def test_all_matches_roi_out_of_bounds_or_degenerate_returns_empty():
    screen, template = three_button_screen()
    assert all_matches(screen, template, 0.5, roi=[640, 100, 100, 100]) == []
    assert all_matches(screen, template, 0.5, roi=[100, 360, 100, 100]) == []
    assert all_matches(screen, template, 0.5, roi=[5000, 5000, 100, 100]) == []
    assert all_matches(screen, template, 0.5, roi=[0, 0, 0, 0]) == []
    assert all_matches(screen, template, 0.5, roi=[0, 0, -10, 100]) == []
    assert all_matches(screen, template, 0.5, roi=[40, 40, 20, 20]) == []   # roi smaller than template


def test_all_matches_handles_flat_template_via_sqdiff():
    flat = np.full((ALL_TH, ALL_TW, 3), 180, dtype=np.uint8)
    screen = np.full((ALL_H, ALL_W, 3), 24, dtype=np.uint8)
    screen[50:50 + ALL_TH, 60:60 + ALL_TW] = flat
    screen[200:200 + ALL_TH, 400:400 + ALL_TW] = flat
    matches = all_matches(screen, flat, 0.9, "flat")
    assert len(matches) == 2
    assert all(m.score >= 0.99 for m in matches)
    assert {(m.cx, m.cy) for m in matches} == {(80, 65), (420, 215)}
    assert len(all_matches(screen, flat, 0.999)) == 2


def test_all_matches_none_and_oversized_inputs_return_empty():
    screen, template = three_button_screen()
    big = np.full((ALL_H + 10, ALL_W + 10, 3), 24, dtype=np.uint8)
    assert all_matches(None, template, 0.9) == []
    assert all_matches(screen, None, 0.9) == []
    assert all_matches(screen, big, 0.9) == []
    assert all_matches(screen, big, 0.5, roi=[0, 0, 100, 100]) == []


def test_solid_colour_template_does_not_match_everywhere():
    # A solid crop like (0, 0, 255) has a large std across BGR channels; CCOEFF_NORMED
    # would score 1.0 at every position. It must go through SQDIFF_NORMED instead.
    solid = np.zeros((ALL_TH, ALL_TW, 3), dtype=np.uint8)
    solid[:, :] = (0, 0, 255)
    screen = np.full((ALL_H, ALL_W, 3), 24, dtype=np.uint8)
    hit = best_score(screen, solid)
    assert hit is not None and hit[0] < 0.5, hit
    assert best_match(screen, solid, 0.9, "solid") is None
    assert all_matches(screen, solid, 0.9, "solid") == []


def test_solid_colour_template_finds_only_its_own_patch():
    solid = np.zeros((ALL_TH, ALL_TW, 3), dtype=np.uint8)
    solid[:, :] = (0, 0, 255)
    screen = np.full((ALL_H, ALL_W, 3), 24, dtype=np.uint8)
    screen[50:50 + ALL_TH, 60:60 + ALL_TW] = solid
    hit = best_score(screen, solid)
    assert hit is not None and hit[0] > 0.999
    assert (hit[1], hit[2]) == (80, 65)
    match = best_match(screen, solid, 0.9, "solid")
    assert match is not None and (match.cx, match.cy) == (80, 65)
    matches = all_matches(screen, solid, 0.9, "solid")
    assert len(matches) == 1 and (matches[0].cx, matches[0].cy) == (80, 65)


def test_flat_grayscale_template_uses_sqdiff():
    solid = np.full((ALL_TH, ALL_TW), 200, dtype=np.uint8)
    screen = np.full((ALL_H, ALL_W), 20, dtype=np.uint8)
    assert best_match(screen, solid, 0.9, "flat") is None
    screen[10:10 + ALL_TH, 20:20 + ALL_TW] = solid
    hit = best_score(screen, solid)
    assert hit is not None and hit[0] > 0.999 and (hit[1], hit[2]) == (40, 25)
