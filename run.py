#!/usr/bin/env python3
"""Convenience shim: same as `python -m crkwraith` from the repo root."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from crkwraith.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
