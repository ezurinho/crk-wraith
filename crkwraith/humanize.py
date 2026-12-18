"""Human-paced timing helpers for taps and settle waits.

The engine used to wait exactly the configured settle time after every tap.
Real fingers are not that regular: the gap drifts a little every time and now
and then a tap takes clearly longer. `human_delay` keeps the configured value
as a floor (it never fires faster than the setting) and adds a bounded spread
on top, so a run looks less like a metronome without breaking the timing
budget the user configured.
"""
from __future__ import annotations

import random

SPREAD = 0.22          # up to +22% on every delay
PAUSE_CHANCE = 0.08    # one in twelve taps gets a longer pause
PAUSE_MIN = 0.25       # longer pause adds +25% ..
PAUSE_MAX = 0.60       # .. up to +60%


def human_delay(base_ms: float, rng: random.Random | None = None) -> float:
    """Return a human-paced delay in milliseconds, never below `base_ms`.

    `rng` lets tests seed the spread; without it a module-level generator is
    used. A base of 0 or less stays 0 (nothing to wait for).
    """
    base = float(base_ms)
    if base <= 0:
        return 0.0
    source = rng if rng is not None else _RNG
    value = base * (1.0 + source.uniform(0.0, SPREAD))
    if source.random() < PAUSE_CHANCE:
        value *= 1.0 + source.uniform(PAUSE_MIN, PAUSE_MAX)
    return round(value, 1)


_RNG = random.Random()
