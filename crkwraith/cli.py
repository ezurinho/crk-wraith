"""Command line entry point: `python -m crkwraith`."""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from . import __version__
from .adb import DEFAULT_PORT as DEFAULT_ADB_PORT
from .config import default_home
from .doctor import format_report, has_failures, run_checks
from .report import build_report, render_history_markdown, render_markdown
from .report_html import render_html
from .server import create_app, is_loopback_host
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
    parser.add_argument("--routine", action="store_true",
                        help="demo device with the full farm routine, templates and config ready")
    parser.add_argument("--autoconnect", action="store_true", help="connect the emulator on startup")
    parser.add_argument("--no-browser", action="store_true", help="do not open the dashboard in a browser")
    parser.add_argument("--doctor", action="store_true",
                        help="check python deps, config, templates, adb and the emulator, then exit")
    parser.add_argument("--adb", default=None,
                        help="path to adb.exe (sets CRK_WRAITH_ADB for doctor, server and autoconnect)")
    parser.add_argument("--adb-port", type=int, default=None,
                        help=f"MuMu adb port for --doctor (default {DEFAULT_ADB_PORT}, instance N is 16384+32*N)")
    parser.add_argument("--profile", default=None,
                        help="load a saved config profile on startup, server only (name from the profiles folder)")
    parser.add_argument("--report", action="store_true",
                        help="print the run report for this home as markdown and exit")
    parser.add_argument("--report-json", action="store_true",
                        help="print the run report for this home as JSON and exit")
    parser.add_argument("--report-html", action="store_true",
                        help="print the run report for this home as a standalone html page and exit")
    parser.add_argument("--history-md", action="store_true",
                        help="print the finished-run history as a markdown sheet and exit")
    parser.add_argument("--desktop", action="store_true",
                        help="open the native desktop window (default when pywebview is installed)")
    parser.add_argument("--web", action="store_true",
                        help="serve the dashboard in the browser instead of the desktop window")
    parser.add_argument("--background", action="store_true",
                        help="start the desktop window minimized (used by start with Windows)")
    parser.add_argument("--no-tray", action="store_true",
                        help="do not show the tray icon (desktop window only)")
    parser.add_argument("--version", action="version", version=f"crk-wraith {__version__}")
    return parser


def desktop_available() -> bool:
    """True when the native window can open (pywebview is installed)."""
    try:
        import webview  # noqa: F401
        return True
    except Exception:
        return False


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    home = Path(args.home) if args.home else default_home()
    if getattr(sys, "frozen", False) and not args.home:
        from .desktop import data_home, seed_home
        home = data_home()
        home.mkdir(parents=True, exist_ok=True)
        seed_home(home)
    if args.adb:
        os.environ["CRK_WRAITH_ADB"] = args.adb     # detect_adb() reads this first
    if args.doctor:
        adb_port = args.adb_port if args.adb_port else DEFAULT_ADB_PORT
        checks = run_checks(home, port=adb_port, adb_path=args.adb)
        print(format_report(checks, adb_port))
        return 1 if has_failures(checks) else 0
    if args.desktop:
        use_desktop = True
    elif args.web or args.no_browser:
        use_desktop = False
    elif getattr(sys, "frozen", False):
        use_desktop = True
    else:
        use_desktop = desktop_available()
    state = AppState(home, demo=args.demo or args.routine, routine=args.routine,
                     desktop=use_desktop, background=args.background, no_tray=args.no_tray)

    if args.profile:
        try:
            state.load_profile(args.profile)
            state.log.info(f"profile loaded at startup: {args.profile}")
        except Exception as exc:
            state.log.error(f"could not load profile {args.profile!r}: {exc}")
            print(f"profile {args.profile!r} not loaded: {exc}", file=sys.stderr)

    if args.report or args.report_json or args.report_html or args.history_md:
        state.scheduler_stop()
        if state.engine is None:
            state.engine = state._make_engine(state.hub)   # loads reports/runs.jsonl, never starts a run
        report = build_report(state.snapshot())
        if args.history_md:
            print(render_history_markdown(report.get("history") or []), end="")
            return 0
        if args.report_html:
            print(render_html(report))
        elif args.report_json:
            print(json.dumps(report, indent=2))
        else:
            print(render_markdown(report))
        return 0

    if args.autoconnect and not state.demo:
        try:
            state.connect()
        except Exception as exc:
            state.log.error(str(exc))
    elif not state.demo and state.app_settings.get("connect_on_start", True):
        # 1.98.0: try the last MuMu port in the background so the window opens already connected
        # 1.99.0: ask MuMuManager for a running instance and keep trying while it boots
        threading.Thread(target=state.auto_connect, kwargs={"tries": 6, "wait_s": 5.0},
                         name="crk-autoconnect", daemon=True).start()

    if not is_loopback_host(args.host):
        warning = f"warning: --host {args.host} exposes the dashboard beyond this PC (the API has no auth)"
        print(warning, file=sys.stderr)
        state.log.warn(warning)
    if not state.demo:
        state.updater.start()
    app = create_app(state, host=args.host)
    if use_desktop:
        from .desktop import run_desktop
        print(f"CRK Wraith {__version__} · desktop window · home {home}")
        return run_desktop(state)
    url = f"http://{args.host}:{args.port}/"
    print(f"CRK Wraith {__version__} · {url} · home {home}")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    config = uvicorn.Config(app, host=args.host, port=args.port, log_level="warning", timeout_graceful_shutdown=3)
    server = uvicorn.Server(config)
    state.updater.set_exit_hook(lambda: setattr(server, "should_exit", True), hard_exit=True)
    server.run()
    return 0
