"""Command line entry point: `python -m crkwraith`."""
from __future__ import annotations

import argparse
import threading
import webbrowser
from pathlib import Path

import uvicorn

from . import __version__
from .config import default_home
from .server import create_app
from .state import AppState

DEFAULT_HOST = "127.0.0.1"
DEFAULT_UI_PORT = 8791


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="crk-wraith",
        description="Cookie Run Kingdom autoplay for MuMu Player — ADB capture, template match, tap.",
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help="dashboard bind address")
    parser.add_argument("--port", type=int, default=DEFAULT_UI_PORT, help="dashboard port")
    parser.add_argument("--home", default=None, help="folder holding config/ and templates/ (default: repo root)")
    parser.add_argument("--demo", action="store_true", help="drive a synthetic screen, no emulator required")
    parser.add_argument("--autoconnect", action="store_true", help="connect the emulator on startup")
    parser.add_argument("--no-browser", action="store_true", help="do not open the dashboard in a browser")
    parser.add_argument("--version", action="version", version=f"crk-wraith {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    home = Path(args.home) if args.home else default_home()
    state = AppState(home, demo=args.demo)

    if args.autoconnect and not args.demo:
        try:
            state.connect()
        except Exception as exc:  # noqa: BLE001 — the dashboard still opens and reports the failure
            state.log.error(str(exc))

    app = create_app(state)
    url = f"http://{args.host}:{args.port}/"
    print(f"CRK Wraith {__version__} · {url} · home {home}")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0
