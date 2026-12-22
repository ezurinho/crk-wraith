"""Template health: referenced vs stored PNGs, missing names and duplicate images. Pure."""
from __future__ import annotations


def _referenced(cfg: dict) -> set[str]:
    names: set[str] = set()
    stop = str(cfg.get("stop_template") or "").strip()
    if stop:
        names.add(stop)
    quiet = str(cfg.get("quiet_template") or "").strip()
    if quiet:
        names.add(quiet)
    for action in cfg.get("actions") or []:
        if not isinstance(action, dict):
            continue
        for key in ("template", "gate_template"):
            value = str(action.get(key) or "").strip()
            if value:
                names.add(value)
    return names


def template_health(cfg: dict, stored: list[str], digests: dict[str, str]) -> dict:
    """Summarise template wiring without a device frame.

    `stored` is every template name on disk; `digests` maps name -> content hash.
    A referenced name that is not stored is missing (an action that can never fire);
    stored templates nobody references are unused; equal hashes are duplicates.
    """
    names = sorted({str(name) for name in stored if name})
    referenced = _referenced(cfg or {})
    missing = sorted(referenced - set(names))
    unused = sorted(set(names) - referenced)
    groups: dict[str, list[str]] = {}
    for name in names:
        digest = str((digests or {}).get(name) or "")
        if digest:
            groups.setdefault(digest, []).append(name)
    duplicates = sorted([group for group in groups.values() if len(group) > 1])
    return {
        "total": len(names),
        "referenced": len(referenced & set(names)),
        "missing": missing,
        "unused": unused,
        "duplicates": duplicates,
        "ok": not missing and not duplicates,
    }
