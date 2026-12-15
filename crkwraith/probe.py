"""Score every action against one frame without tapping — the dashboard's Probe button."""
from __future__ import annotations

import numpy as np

from .config import Config
from .matcher import best_score, scale_roi
from .templates import TemplateStore


def probe_actions(frame: np.ndarray, cfg: Config, store: TemplateStore) -> list[dict]:
    """Per-action best score on `frame`, in config order. Never raises on odd templates."""
    _height, width = frame.shape[:2]
    scale = width / cfg.template_width if cfg.template_width else 1.0
    templates = store.scaled(scale)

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
            "point": None,
        }
        if template is not None:
            hit = best_score(frame, template, scale_roi(action.roi, scale))
            if hit is not None:
                score, cx, cy = hit
                entry["score"] = round(score, 4)
                entry["hit"] = score >= action.threshold
                # predicted tap target: the fixed override wins over the match centre + offset
                if action.tap:
                    entry["point"] = [int(action.tap[0]), int(action.tap[1])]
                else:
                    entry["point"] = [int(cx + action.offset[0]), int(cy + action.offset[1])]
        results.append(entry)
    return results
