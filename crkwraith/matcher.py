"""Normalised cross-correlation template matching."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Match:
    name: str
    score: float
    cx: int
    cy: int
    x: int
    y: int
    w: int
    h: int


def _is_flat(template: np.ndarray) -> bool:
    """True when every pixel is identical, per channel on colour templates.

    A solid crop like (0, 0, 255) has a large std across BGR channels, so a plain
    `template.std()` check misses it; per-channel peak-to-peak catches it.
    """
    if template.size == 0:
        return True
    if template.ndim == 2:
        return float(np.ptp(template)) < 1.0
    channels = template.reshape(-1, template.shape[2])
    return float(np.ptp(channels, axis=0).max()) < 1.0


def _score_map(screen: np.ndarray, template: np.ndarray) -> np.ndarray | None:
    """Similarity map (higher = better) of a template against a region. None if it cannot fit."""
    sh, sw = screen.shape[:2]
    th, tw = template.shape[:2]
    if tw == 0 or th == 0 or tw > sw or th > sh:
        return None

    # A constant template has zero variance, so CCOEFF_NORMED scores 1.0 everywhere.
    # SQDIFF_NORMED instead, or a blank crop matches the whole screen.
    if _is_flat(template):
        result = cv2.matchTemplate(screen, template, cv2.TM_SQDIFF_NORMED)
        result = np.nan_to_num(result, nan=1.0, posinf=1.0, neginf=1.0)
        return 1.0 - result
    result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    return np.nan_to_num(result, nan=-1.0, posinf=-1.0, neginf=-1.0)


def _correlate(screen: np.ndarray, template: np.ndarray) -> tuple[float, int, int] | None:
    """Best score and centre of a single template against a region. None if it cannot fit."""
    sim = _score_map(screen, template)
    if sim is None:
        return None
    _, best, _, loc = cv2.minMaxLoc(sim)
    th, tw = template.shape[:2]
    return float(best), loc[0] + tw // 2, loc[1] + th // 2


def best_score(
    screen: np.ndarray,
    template: np.ndarray,
    roi: list[int] | tuple[int, int, int, int] | None = None,
) -> tuple[float, int, int] | None:
    """Best correlation score and its centre, ignoring any threshold.

    `roi` is `[x, y, w, h]` in screen pixels and restricts the search to that rectangle;
    the returned centre is still in full-screen coordinates.
    """
    if screen is None or template is None:
        return None
    if roi is None:
        return _correlate(screen, template)

    height, width = screen.shape[:2]
    rx = max(0, int(roi[0]))
    ry = max(0, int(roi[1]))
    rw = int(roi[2])
    rh = int(roi[3])
    if rw <= 0 or rh <= 0 or rx >= width or ry >= height:
        return None
    region = screen[ry:min(height, ry + rh), rx:min(width, rx + rw)]
    hit = _correlate(region, template)
    if hit is None:
        return None
    score, cx, cy = hit
    return score, cx + rx, cy + ry


def best_match(
    screen: np.ndarray,
    template: np.ndarray,
    threshold: float = 0.8,
    name: str = "",
    roi: list[int] | tuple[int, int, int, int] | None = None,
) -> Match | None:
    """Best template hit above threshold, or None."""
    hit = best_score(screen, template, roi)
    if hit is None:
        return None
    score, cx, cy = hit
    if score < threshold:
        return None
    th, tw = template.shape[:2]
    return Match(
        name=name,
        score=score,
        cx=cx,
        cy=cy,
        x=cx - tw // 2,
        y=cy - th // 2,
        w=tw,
        h=th,
    )


def all_matches(
    screen: np.ndarray,
    template: np.ndarray,
    threshold: float = 0.8,
    name: str = "",
    roi: list[int] | tuple[int, int, int, int] | None = None,
    limit: int = 12,
) -> list[Match]:
    """Every distinct hit above threshold, best score first.

    Greedy non-max suppression: after taking the best location, a box of half the
    template width and half its height around it is blanked so a neighbour inside
    the same button does not come back as a second hit. `limit` caps the list; `roi` is
    `[x, y, w, h]` in screen pixels, centres are returned in screen coordinates.
    """
    if screen is None or template is None or limit <= 0:
        return []
    rx, ry = 0, 0
    region = screen
    if roi is not None:
        height, width = screen.shape[:2]
        rx = max(0, int(roi[0]))
        ry = max(0, int(roi[1]))
        rw = int(roi[2])
        rh = int(roi[3])
        if rw <= 0 or rh <= 0 or rx >= width or ry >= height:
            return []
        region = screen[ry:min(height, ry + rh), rx:min(width, rx + rw)]

    sim = _score_map(region, template)
    if sim is None:
        return []

    th, tw = template.shape[:2]
    # per-axis blank: a wide button must suppress along its own width, not a square of min(w,h)
    rx_radius = max(4, tw // 2)
    ry_radius = max(4, th // 2)
    work = sim.copy()
    matches: list[Match] = []
    while len(matches) < limit:
        _, best, _, loc = cv2.minMaxLoc(work)
        if not np.isfinite(best) or best < threshold:
            break
        x, y = loc
        matches.append(Match(
            name=name,
            score=float(best),
            cx=x + tw // 2 + rx,
            cy=y + th // 2 + ry,
            x=x + rx,
            y=y + ry,
            w=tw,
            h=th,
        ))
        x0 = max(0, x - rx_radius)
        x1 = min(work.shape[1], x + rx_radius + 1)
        y0 = max(0, y - ry_radius)
        y1 = min(work.shape[0], y + ry_radius + 1)
        work[y0:y1, x0:x1] = -np.inf
    return matches


def resize_template(template: np.ndarray, scale: float) -> np.ndarray:
    """Scale a template; scale 1.0 returns the original array untouched."""
    if abs(scale - 1.0) < 1e-4:
        return template
    return cv2.resize(template, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def scale_roi(
    roi: list[int] | tuple[int, int, int, int] | None, scale: float
) -> list[int] | None:
    """ROI lives in template (capture) pixels; scale it to the running device resolution."""
    if roi is None or abs(scale - 1.0) < 1e-4:
        return list(roi) if roi is not None else None
    return [round(value * scale) for value in roi]
