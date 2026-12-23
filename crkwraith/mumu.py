"""MuMu Player 12 instances through MuMuManager.exe.

MuMuManager ships with MuMu Player 12 (V4.0.0.3179 and up) and knows every
instance: its index, name, state and ADB port. ``info -v all`` prints JSON,
``control -v N launch`` starts an instance (optionally with an app package),
``control -v N restart`` and ``control -v N shutdown`` restart or close it,
and ``adb -v N`` prints the ADB port. Every call runs hidden (no console
window) and never raises: a missing tool or a bad answer comes back as an
error string the dashboard can show.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

MUMU_ENV = "CRK_WRAITH_MUMU_MANAGER"
REL_PATHS = (
    ("MuMuPlayer-12.0", "shell", "MuMuManager.exe"),
    ("MuMu", "nx_main", "MuMuManager.exe"),
)
DRIVES = ("C:", "D:", "E:")
CONTROL_ACTIONS = ("restart", "shutdown")


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "gbk", "latin-1"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def find_manager() -> str:
    """Path to MuMuManager.exe: env override first, then the usual install folders."""
    override = os.environ.get(MUMU_ENV, "").strip()
    if override:
        return override if Path(override).is_file() else ""
    roots: list[Path] = []
    for env in ("ProgramFiles", "ProgramFiles(x86)"):
        value = os.environ.get(env, "").strip()
        if value:
            roots.append(Path(value) / "Netease")
    for drive in DRIVES:
        roots.append(Path(f"{drive}\\Program Files\\Netease"))
        roots.append(Path(f"{drive}\\Program Files (x86)\\Netease"))
    seen: set[str] = set()
    for root in roots:
        for rel in REL_PATHS:
            path = root.joinpath(*rel)
            key = str(path).lower()
            if key in seen:
                continue
            seen.add(key)
            if path.is_file():
                return str(path)
    return ""


def _run(args: list[str], timeout: float = 8.0) -> tuple[int, str]:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=flags)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
    out = proc.stdout or b""
    err = proc.stderr or b""
    text = _decode(out).strip() or _decode(err).strip()
    return int(proc.returncode), text


def parse_info(text: str) -> list[dict]:
    """Read the JSON from ``MuMuManager info -v all`` into clean instance rows."""
    raw = (text or "").strip()
    if not raw:
        return []
    data = None
    try:
        data = json.loads(raw)
    except ValueError:
        starts = [pos for pos in (raw.find("["), raw.find("{")) if pos >= 0]
        if starts:
            try:
                data = json.loads(raw[min(starts):])
            except ValueError:
                data = None
    if isinstance(data, dict):
        rows = [data] if "index" in data else [v for v in data.values() if isinstance(v, dict)]
    elif isinstance(data, list):
        rows = [v for v in data if isinstance(v, dict)]
    else:
        return []
    out: list[dict] = []
    for row in rows:
        index = str(row.get("index", "")).strip()
        if not index:
            continue
        try:
            port = int(row.get("adb_port") or 0)
        except (TypeError, ValueError):
            port = 0
        started = bool(row.get("is_process_started"))
        android = bool(row.get("is_android_started"))
        clean_port = port if 0 < port < 65536 else 0
        state = "running" if (android and clean_port) else ("starting" if started else "stopped")
        out.append({
            "index": index,
            "name": str(row.get("name") or f"MuMu {index}"),
            "port": clean_port,
            "running": started,
            "android": android,
            "main": bool(row.get("is_main")),
            "state": state,
            "player_state": str(row.get("player_state") or ""),
        })
    out.sort(key=lambda r: (int(r["index"]) if r["index"].isdigit() else 9999, r["index"]))
    return out


def list_instances(manager: str | None = None, timeout: float = 8.0) -> dict:
    """Ask MuMuManager for every instance. Returns {manager, instances, error}."""
    path = manager if manager is not None else find_manager()
    if not path:
        return {"manager": "", "instances": [], "error": "MuMuManager not found"}
    code, text = _run([path, "info", "-v", "all"], timeout=timeout)
    rows = parse_info(text)
    if not rows and code != 0:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return {"manager": path, "instances": [], "error": f"MuMuManager failed: {detail}"}
    return {"manager": path, "instances": rows, "error": ""}


def launch_instance(index: int | str, package: str = "", manager: str | None = None,
                    timeout: float = 15.0) -> tuple[bool, str]:
    """Start one MuMu instance, optionally opening an app package with it."""
    path = manager if manager is not None else find_manager()
    if not path:
        return False, "MuMuManager not found"
    args = [path, "control", "-v", str(index), "launch"]
    if package:
        args += ["-pkg", str(package)]
    code, text = _run(args, timeout=timeout)
    if code != 0:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return False, detail
    return True, text


def control_instance(index: int | str, action: str, manager: str | None = None,
                     timeout: float = 15.0) -> tuple[bool, str]:
    """Restart or close one MuMu instance through MuMuManager."""
    if action not in CONTROL_ACTIONS:
        return False, f"unknown action: {action}"
    path = manager if manager is not None else find_manager()
    if not path:
        return False, "MuMuManager not found"
    code, text = _run([path, "control", "-v", str(index), action], timeout=timeout)
    if code != 0:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return False, detail
    return True, text


def demo_instances(started: set[str] | None = None, closed: set[str] | None = None) -> list[dict]:
    """Fake instances for --demo so the dashboard and the checks work with no MuMu."""
    live = {str(item) for item in (started or set())}
    shut = {str(item) for item in (closed or set())}
    rows = [
        {"index": "0", "name": "MuMu 12", "port": 16384, "running": True, "android": True,
         "main": True, "state": "running", "player_state": "start_finished"},
        {"index": "1", "name": "farm alt", "port": 16416, "running": True, "android": True,
         "main": False, "state": "running", "player_state": "start_finished"},
        {"index": "2", "name": "guild alt", "port": 0, "running": False, "android": False,
         "main": False, "state": "stopped", "player_state": ""},
    ]
    for row in rows:
        if row["index"] in shut:
            row.update({"port": 0, "running": False, "android": False,
                        "state": "stopped", "player_state": ""})
        elif row["index"] in live and row["state"] != "running":
            row.update({"port": 16384 + 32 * int(row["index"]), "running": True, "android": True,
                        "state": "running", "player_state": "start_finished"})
    return rows
