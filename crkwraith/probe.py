"""Score every action against one frame without tapping — the dashboard's Probe button."""
from __future__ import annotations

import cv2
import numpy as np

from .config import Config
from .matcher import all_matches, best_score, scale_roi
from .templates import TemplateStore

TAP_ALL_LIMIT = 12           # mirrors engine.TAP_ALL_LIMIT so the probe predicts the same batch
SUGGEST_MARGIN = 0.05        # threshold suggestion sits this far under the observed score
SUGGEST_MIN_SCORE = 0.5      # below this the match is too weak to suggest a threshold from


def suggest_threshold(score: object, margin: float = SUGGEST_MARGIN) -> float | None:
    """A threshold just under an observed probe score, or None when the score is too weak."""
    try:
        value = float(score)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if value < SUGGEST_MIN_SCORE:
        return None
    return round(min(0.999, max(0.05, value - margin)), 2)


def probe_actions(frame: np.ndarray, cfg: Config, store: TemplateStore) -> list[dict]:
    """Per-action best score on `frame`, in config order. Never raises on odd templates."""
    _height, width = frame.shape[:2]
    scale = width / cfg.template_width if cfg.template_width else 1.0
    templates = store.scaled(scale)
    if cfg.match_grayscale:
        if frame.ndim == 3:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        templates = {name: (tpl if tpl.ndim == 2 else cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY))
                     for name, tpl in templates.items()}

    results: list[dict] = []
    for action in cfg.actions:
        template = templates.get(action.template)
        entry = {
            "name": action.name,
            "template": action.template,
            "threshold": action.threshold,
            "enabled": action.enabled,
            "missing": template is None,
            "score": 0.0,
            "hit": False,
            "hits": 0,
            "point": None,
            "swipe": list(action.swipe) if action.swipe else None,
            "suggested": None,
        }
        if template is not None:
            roi = scale_roi(action.roi, scale)
            hit = best_score(frame, template, roi)
            if hit is not None:
                score, cx, cy = hit
                entry["score"] = round(score, 4)
                entry["hit"] = score >= action.threshold
                if action.swipe:
                    # a swipe fires once, whatever tap_all says
                    entry["hits"] = 1 if entry["hit"] else 0
                    entry["point"] = [int(action.swipe[0]), int(action.swipe[1])]
                else:
                    if action.tap_all:
                        # how many taps this action would land in one fire
                        entry["hits"] = len(all_matches(frame, template, action.threshold,
                                                        action.name, roi, limit=TAP_ALL_LIMIT))
                    elif entry["hit"]:
                        entry["hits"] = 1
                    # predicted tap target: the fixed override wins over the match centre + offset
                    if action.tap and not action.tap_all:
                        entry["point"] = [int(action.tap[0]), int(action.tap[1])]
                    else:
                        entry["point"] = [int(cx + action.offset[0]), int(cy + action.offset[1])]
                entry["suggested"] = suggest_threshold(entry["score"])
        results.append(entry)
    return results


def check_templates(frame: np.ndarray, cfg: Config, store: TemplateStore) -> list[dict]:
    """Score every stored template on one frame: best score anywhere, sorted best first.

    Same scaling and grayscale path as the engine and probe_actions, so a row marked ok here
    is what the loop would see on that frame.
    """
    _height, width = frame.shape[:2]
    scale = width / cfg.template_width if cfg.template_width else 1.0
    templates = store.scaled(scale)
    if cfg.match_grayscale:
        if frame.ndim == 3:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        templates = {name: (tpl if tpl.ndim == 2 else cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY))
                     for name, tpl in templates.items()}
    rows: list[dict] = []
    for name in sorted(templates):
        hit = best_score(frame, templates[name], None)
        score = round(hit[0], 4) if hit is not None else 0.0
        rows.append({
            "name": name,
            "score": score,
            "ok": score >= cfg.confidence,
            "point": [int(hit[1]), int(hit[2])] if hit is not None else None,
        })
    rows.sort(key=lambda row: (-row["score"], row["name"]))
    return rows
