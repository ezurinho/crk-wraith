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


def best_match(
    screen: np.ndarray,
    template: np.ndarray,
    threshold: float = 0.8,
    name: str = "",
) -> Match | None:
    """Best template hit above threshold, or None. Bounded: template larger than screen never raises."""
    if screen is None or template is None:
        return None
    sh, sw = screen.shape[:2]
    th, tw = template.shape[:2]
    if tw == 0 or th == 0 or tw > sw or th > sh:
        return None

    # A constant template has zero variance, so CCOEFF_NORMED returns 1.0 everywhere.
    # Fall back to SQDIFF_NORMED for those, otherwise a blank crop matches the whole screen.
    if float(template.std()) < 1e-3:
        result = cv2.matchTemplate(screen, template, cv2.TM_SQDIFF_NORMED)
        result = np.nan_to_num(result, nan=1.0, posinf=1.0, neginf=1.0)
        min_val, _, loc, _ = cv2.minMaxLoc(result)
        score = 1.0 - float(min_val)
    else:
        result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
        result = np.nan_to_num(result, nan=-1.0, posinf=-1.0, neginf=-1.0)
        _, score, _, loc = cv2.minMaxLoc(result)
    if score < threshold:
        return None

    x, y = loc
    return Match(
        name=name,
        score=float(score),
        cx=x + tw // 2,
        cy=y + th // 2,
        x=x,
        y=y,
        w=tw,
        h=th,
    )


def resize_template(template: np.ndarray, scale: float) -> np.ndarray:
    """Scale a template; scale 1.0 returns the original array untouched."""
    if abs(scale - 1.0) < 1e-4:
        return template
    return cv2.resize(template, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
