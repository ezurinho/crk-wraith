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


def _correlate(screen: np.ndarray, template: np.ndarray) -> tuple[float, int, int] | None:
    """Best score and centre of a single template against a region. None if it cannot fit."""
    sh, sw = screen.shape[:2]
    th, tw = template.shape[:2]
    if tw == 0 or th == 0 or tw > sw or th > sh:
        return None

    # A constant template has zero variance, so CCOEFF_NORMED scores 1.0 everywhere.
    # SQDIFF_NORMED instead, or a blank crop matches the whole screen.
    if float(template.std()) < 1e-3:
        result = cv2.matchTemplate(screen, template, cv2.TM_SQDIFF_NORMED)
        result = np.nan_to_num(result, nan=1.0, posinf=1.0, neginf=1.0)
        min_val, _, loc, _ = cv2.minMaxLoc(result)
        score = 1.0 - float(min_val)
    else:
        result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
        result = np.nan_to_num(result, nan=-1.0, posinf=-1.0, neginf=-1.0)
        _, best, _, loc = cv2.minMaxLoc(result)
        score = float(best)

    return score, loc[0] + tw // 2, loc[1] + th // 2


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
