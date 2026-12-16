"""Template quality: frame-free checks on stored PNG crops (size, contrast, sharpness).

Pure over an in-memory mapping name -> BGR numpy array (the same dict the matcher uses).
A crop can be wired correctly and still be a bad sample; these checks flag the common
cases without reading a device frame or touching the disk.
"""
from __future__ import annotations

import cv2
import numpy as np

MIN_SIDE = 12          # a crop thinner than this is too small to match reliably
MAX_SIDE = 320         # a crop larger than this likely captured a whole panel, not a button
MIN_CONTRAST = 8.0     # grayscale standard deviation below this is nearly one flat color
MIN_SHARPNESS = 18.0   # variance of the Laplacian below this is blurry / low detail


def _gray(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return image
    if image.shape[2] == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def template_quality(images: dict[str, np.ndarray]) -> dict:
    """Summarise every stored template crop; a tiny crop only reports `tiny`."""
    rows = []
    for name in sorted(images):
        image = images[name]
        if image is None or getattr(image, "size", 0) == 0:
            rows.append({"name": name, "width": 0, "height": 0, "contrast": 0.0,
                         "sharpness": 0.0, "issues": ["empty"], "ok": False})
            continue
        height, width = int(image.shape[0]), int(image.shape[1])
        gray = _gray(image)
        contrast = round(float(gray.std()), 2) if gray.size else 0.0
        sharpness = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 2) if gray.size else 0.0
        issues: list[str] = []
        if min(width, height) < MIN_SIDE:
            issues.append("tiny")
        elif max(width, height) > MAX_SIDE:
            issues.append("large")
        else:
            if contrast < MIN_CONTRAST:
                issues.append("flat")
            if sharpness < MIN_SHARPNESS:
                issues.append("blurry")
        rows.append({
            "name": name,
            "width": width,
            "height": height,
            "contrast": contrast,
            "sharpness": sharpness,
            "issues": issues,
            "ok": not issues,
        })
    flagged = [row for row in rows if not row["ok"]]
    return {
        "templates": rows,
        "total": len(rows),
        "ok_count": len(rows) - len(flagged),
        "flagged": flagged,
        "ok": not flagged,
    }
