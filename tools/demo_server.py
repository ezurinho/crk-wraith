"""Run a throwaway --demo dashboard for headless UI checks and renders."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def demo_server(home: Path, port: int | None = None, routine: bool = False):
    """Start `python -m crkwraith --demo` (or --routine) on a free port, no window, yield its base URL."""
    port = port or free_port()
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    log_path = home / "server.log"
    log_file = log_path.open("wb")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "crkwraith", "--routine" if routine else "--demo",
         "--no-browser", "--port", str(port), "--home", str(home)],
        cwd=str(ROOT),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        env=env,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + 20
        while time.time() < deadline:
            if proc.poll() is not None:
                log_file.flush()
                detail = log_path.read_text(encoding="utf-8", errors="replace")[:400]
                raise RuntimeError(f"dashboard exited early ({proc.returncode}): {detail}")
            try:
                with urllib.request.urlopen(base + "/api/state", timeout=2) as res:
                    if res.status == 200:
                        break
            except OSError:
                time.sleep(0.15)
        else:
            raise RuntimeError("dashboard did not start in 20s")
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=4)
        log_file.close()
