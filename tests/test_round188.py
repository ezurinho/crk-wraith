"""crk-wraith 1.88.0: parallel port scan and dead update code removed.

- `scan_ports` probes the MuMu ports in parallel (8 at a time) instead of one by one,
  so `/api/devices` no longer waits up to 35 x 4 s when a port hangs. Rows stay in
  port order and a timed-out port is skipped.
- The old `swap_program` helper and `POST /api/update/download` route are gone: the
  auto-update in `crkwraith/updater.py` replaced them and nothing called them.
- The scan hint in the Device card shows how long the scan took.
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from crkwraith import __version__
from crkwraith.changelog import BUNDLED

ROOT = Path(__file__).resolve().parent.parent


class _Proc:
    def __init__(self, out: bytes, err: bytes = b"") -> None:
        self.stdout = out
        self.stderr = err
        self.returncode = 0


def test_scan_ports_probes_in_parallel(monkeypatch):
    from crkwraith.adb import scan_ports

    calls: list[list[str]] = []

    def slow_run(cmd, **kwargs):
        calls.append(cmd)
        time.sleep(0.25)
        if cmd[1] == "connect":
            if cmd[2] == "127.0.0.1:16384":
                return _Proc(b"connected to 127.0.0.1:16384\n")
            return _Proc(b"", b"cannot connect\n")
        return _Proc(b"device\n")

    monkeypatch.setattr("crkwraith.adb.subprocess.run", slow_run)
    started = time.perf_counter()
    found = scan_ports("adb.exe", ports=tuple(range(16384, 16392)))
    elapsed = time.perf_counter() - started
    assert found == [{"port": 16384, "serial": "127.0.0.1:16384", "state": "device"}]
    assert len(calls) == 9                      # 8 connect + 1 get-state
    assert elapsed < 1.2, f"scan took {elapsed:.2f}s; one by one would take 2.25s"


def test_scan_ports_returns_rows_in_port_order(monkeypatch):
    from crkwraith.adb import scan_ports

    def run(cmd, **kwargs):
        port = int(cmd[2].split(":")[1])
        if cmd[1] == "connect":
            time.sleep(0.15 if port == 16384 else 0.01)     # the first port answers last
            return _Proc(f"connected to {cmd[2]}\n".encode())
        return _Proc(b"device\n")

    monkeypatch.setattr("crkwraith.adb.subprocess.run", run)
    found = scan_ports("adb.exe", ports=(16384, 16385, 16386))
    assert [row["port"] for row in found] == [16384, 16385, 16386]


def test_scan_ports_skips_a_timed_out_port_and_keeps_the_rest(monkeypatch):
    from crkwraith.adb import scan_ports

    def run(cmd, **kwargs):
        if cmd[1] == "connect":
            if cmd[2] == "127.0.0.1:16384":
                raise subprocess.TimeoutExpired(cmd, 4.0)
            if cmd[2] == "127.0.0.1:16385":
                return _Proc(b"connected to 127.0.0.1:16385\n")
            return _Proc(b"", b"cannot connect\n")
        return _Proc(b"device\n")

    monkeypatch.setattr("crkwraith.adb.subprocess.run", run)
    found = scan_ports("adb.exe", ports=(16384, 16385, 16386))
    assert found == [{"port": 16385, "serial": "127.0.0.1:16385", "state": "device"}]


def test_scan_ports_with_no_ports_does_not_call_adb(monkeypatch):
    from crkwraith.adb import scan_ports

    def boom(*args, **kwargs):
        raise AssertionError("adb must not run")

    monkeypatch.setattr("crkwraith.adb.subprocess.run", boom)
    assert scan_ports("adb.exe", ports=()) == []


def test_scan_ports_worker_cap_is_bounded():
    from crkwraith.adb import MUMU_PORTS, SCAN_WORKERS

    assert 1 <= SCAN_WORKERS <= 16
    assert len(MUMU_PORTS) == 35


def test_dead_update_helpers_are_gone():
    from crkwraith import changelog as cl

    assert not hasattr(cl, "swap_program")
    server = (ROOT / "crkwraith" / "server.py").read_text(encoding="utf-8")
    assert "/api/update/download" not in server
    assert "download_update" not in server
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "| POST | `/api/update/download` |" not in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "/api/update/download" not in agents


def test_update_download_route_is_gone_and_apply_stays(tmp_path):
    from fastapi.testclient import TestClient

    from crkwraith.server import create_app
    from crkwraith.state import AppState

    state = AppState(tmp_path, demo=True)
    app = create_app(state)
    with TestClient(app) as client:
        assert client.post("/api/update/download").status_code == 404
        assert "/api/update/apply" in {route.path for route in app.routes}


def test_scan_hint_shows_elapsed_time():
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "const started = performance.now();" in js
    assert "const secs = ((performance.now() - started) / 1000).toFixed(1);" in js
    assert "found ${rows.length} emulator(s) in ${secs}s: " in js
    assert "no emulator answered in ${secs}s" in js
    check = (ROOT / "tools" / "ui_check.py").read_text(encoding="utf-8")
    assert "scan hint shows how long the scan took" in check


def test_version_and_docs_for_1_88_0():
    assert __version__ == "1.103.0"
    assert 'version = "1.103.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.88.0" in changelog and "Parallel port scan" in changelog
    assert BUNDLED[0]["version"] == "1.103.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.103.0", "1.102.0", "1.101.0", "1.100.0"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CRK-Wraith-Setup-1.103.0.exe" in readme
    assert "What 1.88.0 changes" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "SCAN_WORKERS" in agents
