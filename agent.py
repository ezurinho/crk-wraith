#!/usr/bin/env python3
"""Convenience shim: same as `python -m crkwraith.agent` from the repo root."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from crkwraith.agent import (
    act,
    decide,
    learn,
    main,
    observe,
    reset_memory,
    run_cycle,
    status,
)

__all__ = ["act", "decide", "learn", "main", "observe", "reset_memory", "run_cycle", "status"]

if __name__ == "__main__":
    raise SystemExit(main())
