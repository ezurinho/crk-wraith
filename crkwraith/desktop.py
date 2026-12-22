"""Native desktop window for CRK Wraith.

The dashboard is the same HTML the browser mode serves, but it runs inside a
native WebView2 window owned by this process. No browser opens, no tab is
created and no fixed port is published: the API listens on an ephemeral
127.0.0.1 port for the lifetime of the window only.

``python -m crkwraith --desktop`` starts it. The packaged ``CRK Wraith.exe``
uses it by default. User data (config, templates, reports) lives in
``%LOCALAPPDATA%\\crk-wraith`` on a frozen install, outside the program folder,
so an update never touches it.
"""
from __future__ import annotations

import os
import shutil
import socket
import sys
import threading
import time
from pathlib import Path

APP_TITLE = "CRK Wraith"
WINDOW_SIZE = (1360, 860)
MIN_SIZE = (960, 640)
BG = "#0b0e13"


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path:
    """Folder holding the read-only files shipped with the app."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    if frozen():
        return Path(sys.executable).resolve().parent / "_internal"
    return Path(__file__).resolve().parent.parent


def data_home() -> Path:
    """Writable home: %LOCALAPPDATA%\\crk-wraith when packaged, repo root from source."""
    if not frozen():
        return Path(__file__).resolve().parent.parent
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "crk-wraith"


def seed_home(home: Path) -> list[str]:
    """Copy bundled default config and presets into a fresh user home.

    Only missing folders are filled: an existing user file is never overwritten,
    so an update keeps settings, templates and reports.
    """
    copied: list[str] = []
    src = bundle_root()
    for name in ("config", "presets"):
        source = src / name
        target = home / name
        if not source.is_dir():
            continue
        target.mkdir(parents=True, exist_ok=True)
        for item in source.rglob("*"):
            if not item.is_file() or item.name == "crk_config.json":
                continue
            rel = item.relative_to(source)
            dest = target / rel
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dest)
            copied.append(str(dest))
    return copied


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_port(port: int, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return True
        except OSError:
            time.sleep(0.05)
    return False


class LocalServer:
    """uvicorn on an ephemeral 127.0.0.1 port, stopped when the window closes."""

    def __init__(self, app) -> None:
        import uvicorn

        self.port = free_port()
        config = uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error", access_log=False)
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, name="crkwraith-desktop", daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def start(self) -> bool:
        self.thread.start()
        return wait_for_port(self.port)

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5.0)


def run_desktop(state, title: str = APP_TITLE) -> int:
    """Open the native window; return when it closes."""
    try:
        import webview
    except ImportError as exc:  # pragma: no cover - depends on the machine
        raise RuntimeError(
            "desktop mode needs pywebview (pip install pywebview); use --no-browser to serve the dashboard "
            "or install the CRK Wraith Setup for the packaged window"
        ) from exc
    from .server import create_app

    app = create_app(state)
    server = LocalServer(app)
    if not server.start():
        raise RuntimeError("the local API did not start")
    try:
        window = webview.create_window(title, server.url, width=WINDOW_SIZE[0], height=WINDOW_SIZE[1],
                                       min_size=MIN_SIZE, background_color=BG)
        updater = getattr(state, "updater", None)
        if updater is not None:
            updater.set_exit_hook(window.destroy, hard_exit=True)
        try:
            webview.start()
        except Exception as exc:
            # A second WebView2 process can run while this one is alive; report the real failure.
            try:
                window.destroy()
            except Exception:
                pass
            log = getattr(state, "log", None)
            if log is not None:
                try:
                    log.error(f"desktop window failed: {type(exc).__name__}: {exc}")
                except Exception:
                    pass
            print(f"desktop window failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        return 0
    finally:
        server.stop()
        state.shutdown()


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - window entry point
    from .cli import main as cli_main

    args = list(sys.argv[1:] if argv is None else argv)
    if "--desktop" not in args:
        args.append("--desktop")
    return cli_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
