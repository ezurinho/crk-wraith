"""Hidden helper for source runs: wait for the app to exit, swap the files, start the app, roll back on failure."""
from __future__ import annotations

import argparse
import json
import traceback
from pathlib import Path

from .updater import finish_source_update, wait_for_pid


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="crkwraith.updater_helper")
    parser.add_argument("--pid", type=int, default=0)
    parser.add_argument("--program", required=True)
    parser.add_argument("--staging", required=True)
    parser.add_argument("--restart", required=True, help="JSON list with the command that starts the app")
    parser.add_argument("--cwd", default="")
    parser.add_argument("--wait", type=float, default=10.0)
    parser.add_argument("--log", default="")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    log_path = Path(args.log) if args.log else None

    def note(text: str) -> None:
        if log_path is None:
            return
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError:
            pass

    try:
        wait_for_pid(args.pid, timeout=60.0)
        try:
            restart = json.loads(args.restart)
            if not isinstance(restart, list) or not restart:
                raise ValueError("restart command is empty")
        except ValueError as exc:
            note(f"bad restart command: {exc}")
            return 2
        cwd = args.cwd or args.program
        result = finish_source_update(args.program, args.staging, restart, cwd, wait_s=args.wait,
                                      log=note, log_path=log_path)
        return 0 if result.get("ok") else 1
    except Exception:
        note("helper crashed:\n" + traceback.format_exc())
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

