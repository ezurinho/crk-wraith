"""MuMu Player 12 instances through mumu-cli.exe (or the older MuMuManager.exe).

The MuMu CLI ships with MuMu Player 12 (V4.0.0.3179 and up) and knows every
instance: its index, name, state and ADB port. Newer installs call it
``mumu-cli.exe`` in ``nx_main``; older ones call it ``MuMuManager.exe`` in
``nx_main`` or ``shell``. ``info -v all`` prints JSON, ``control -v N launch``
starts an instance (optionally with an app package), ``control -v all launch``
starts every instance, ``control -v N restart`` and ``control -v N shutdown``
restart or close it, ``control -v N show_window`` and ``hide_window`` show or
hide its window (``-v all`` does every instance), ``control -v N layout_window
-px X -py Y -sw W -sh H`` moves and resizes its window, ``control -v N tool func
-n NAME`` triggers a window tool (top_most, fullscreen, volume_mute), ``control
-v N tool downcpu -c N`` limits its CPU, ``control -v N app info -pkg PKG`` says
whether an app is running, stopped or not installed, ``control -v N app
launch|close -pkg PKG`` starts or closes an app, ``rename -v N -n NAME`` renames
an instance, ``setting -v N -a`` prints the instance settings (performance,
display, disk, sound), ``setting -v N -k KEY -val VALUE`` writes one setting
(only while the instance is stopped: MuMu answers ``key not writable`` when it
runs) and ``adb -v N`` prints the ADB port.
Every call runs hidden (no console window) and never raises: a missing tool or
a bad answer comes back as an error string the dashboard can show.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
from pathlib import Path

MUMU_ENV = "CRK_WRAITH_MUMU_MANAGER"
CLI_NAMES = ("mumu-cli.exe", "MuMuManager.exe")
INSTALL_DIRS = ("MuMu Player 12", "MuMuPlayer-12.0", "MuMu")
SUB_DIRS = ("nx_main", "shell")
REG_UNINSTALL_KEYS = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\MuMuPlayer",
    r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\MuMuPlayer",
)
DRIVES = ("C:", "D:", "E:")
SETTING_LOCKED = "MuMu only saves settings while the instance is stopped \u2014 close it first"
CONTROL_ACTIONS = ("restart", "shutdown")
WINDOW_ACTIONS = ("show", "hide")
APP_ACTIONS = ("launch", "close")
TOOL_FUNCS = ("top_most", "fullscreen", "volume_mute", "go_home", "go_back", "rotate")
TILE_STRETCH_WARN = ("window size is not fixed — tiling can change the game resolution and break templates")
TILE_TITLE_BAR = 32
TILE_MAX_W = 1280
TILE_MIN_CELL_H = 180
LOW_CPU_TIPS = (
    ("system_disk_readonly", "read-only system disk", "disk sharing → read-only system disk"),
    ("dynamic_adjust_frame_rate", "dynamic frame rate", "display → dynamic frame rate"),
    ("system_volume_close", "system sound off", "sound → turn off system sound"),
)
LOW_CPU_KEYS = tuple(key for key, _, _ in LOW_CPU_TIPS)
SAFE_SETTINGS = ("app_keptlive", "prevent_sleep")
APP_STATES = ("running", "stopped", "not_installed")
NAME_MAX = 32
CPU_CAP_MIN = 1
CPU_CAP_MAX = 100
_SETTING_LINE_RE = re.compile(r'^"([^"]+)"\s*:\s*"(.*)",?$')
_APP_STATE_RE = re.compile(r'"state"\s*:\s*"([a-z_]+)"')


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "gbk", "latin-1"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def uninstall_dir(raw: str) -> str:
    """Install folder from a registry UninstallString like '"C:\\...\\uninstall.exe" /S'."""
    text = str(raw or "").strip()
    if text.startswith('"'):
        end = text.find('"', 1)
        text = text[1:end] if end > 0 else text[1:]
    else:
        text = text.split(" /")[0].strip()
    low = text.lower()
    marker = "\\uninstall.exe"
    pos = low.find(marker)
    if pos >= 0:
        return text[:pos]
    if low.endswith(".exe"):
        cut = max(text.rfind("\\"), text.rfind("/"))
        return text[:cut] if cut > 0 else text
    return text


def registry_dirs() -> list[str]:
    """Install folders listed by the MuMu Player 12 uninstall keys (Windows only, never raises)."""
    try:
        import winreg
    except ImportError:
        return []
    out: list[str] = []
    for key_path in REG_UNINSTALL_KEYS:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
                raw, _kind = winreg.QueryValueEx(key, "UninstallString")
        except OSError:
            continue
        folder = uninstall_dir(str(raw or ""))
        if folder and folder not in out:
            out.append(folder)
    return out


def manager_in(folder) -> str:
    """First MuMu CLI file inside one install folder: mumu-cli.exe first, then MuMuManager.exe."""
    base = Path(folder)
    for sub in SUB_DIRS:
        for name in CLI_NAMES:
            path = base / sub / name
            if path.is_file():
                return str(path)
    return ""


def find_manager() -> str:
    """Path to mumu-cli.exe or MuMuManager.exe: env override, registry, then the usual install folders."""
    override = os.environ.get(MUMU_ENV, "").strip()
    if override:
        return override if Path(override).is_file() else ""
    for folder in registry_dirs():
        found = manager_in(folder)
        if found:
            return found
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
        for folder in INSTALL_DIRS:
            base = root / folder
            key = str(base).lower()
            if key in seen:
                continue
            seen.add(key)
            found = manager_in(base)
            if found:
                return found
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


def launch_all(manager: str | None = None, timeout: float = 30.0) -> tuple[bool, str]:
    """Start every MuMu instance through MuMuManager."""
    path = manager if manager is not None else find_manager()
    if not path:
        return False, "MuMuManager not found"
    code, text = _run([path, "control", "-v", "all", "launch"], timeout=timeout)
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


def window_action(index: int | str, action: str, manager: str | None = None,
                  timeout: float = 8.0) -> tuple[bool, str]:
    """Show or hide one MuMu instance window through MuMuManager."""
    if action not in WINDOW_ACTIONS:
        return False, f"unknown action: {action}"
    path = manager if manager is not None else find_manager()
    if not path:
        return False, "MuMuManager not found"
    code, text = _run([path, "control", "-v", str(index), f"{action}_window"], timeout=timeout)
    if code != 0:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return False, detail
    return True, text


def window_all(action: str, manager: str | None = None, timeout: float = 8.0) -> tuple[bool, str]:
    """Show or hide every MuMu instance window through MuMuManager."""
    if action not in WINDOW_ACTIONS:
        return False, f"unknown action: {action}"
    path = manager if manager is not None else find_manager()
    if not path:
        return False, "MuMuManager not found"
    code, text = _run([path, "control", "-v", "all", f"{action}_window"], timeout=timeout)
    if code != 0:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return False, detail
    return True, text


def tile_rects(count: int, screen_w: int = 1920, screen_h: int = 1080) -> list[dict]:
    """Grid of 16:9 window rects for `count` MuMu windows on a screen, centred, with room for title bars."""
    try:
        n = int(count)
    except (TypeError, ValueError):
        return []
    if n <= 0:
        return []
    try:
        sw = max(640, int(screen_w or 1920))
        sh = max(360, int(screen_h or 1080))
    except (TypeError, ValueError):
        sw, sh = 1920, 1080
    cols = math.ceil(math.sqrt(n))
    rows = math.ceil(n / cols)
    cell_w = sw // cols
    cell_h = max(TILE_MIN_CELL_H, (sh - rows * TILE_TITLE_BAR) // rows)
    w = min(cell_w, cell_h * 16 // 9, TILE_MAX_W)
    h = w * 9 // 16
    grid_h = rows * (h + TILE_TITLE_BAR)
    top = max(0, (sh - grid_h) // 2)
    rects: list[dict] = []
    for i in range(n):
        row = i // cols
        col = i % cols
        in_row = min(cols, n - row * cols)
        row_w = in_row * w
        x = max(0, (sw - row_w) // 2) + col * w
        y = top + row * (h + TILE_TITLE_BAR)
        rects.append({"col": col, "row": row, "x": x, "y": y, "w": w, "h": h})
    return rects


def layout_window(index: int | str, x: int, y: int, w: int, h: int, manager: str | None = None,
                  timeout: float = 8.0) -> tuple[bool, str]:
    """Move and resize one MuMu instance window through MuMuManager."""
    path = manager if manager is not None else find_manager()
    if not path:
        return False, "MuMuManager not found"
    args = [path, "control", "-v", str(index), "layout_window",
            "-px", str(int(x)), "-py", str(int(y)), "-sw", str(int(w)), "-sh", str(int(h))]
    code, text = _run(args, timeout=timeout)
    if code != 0:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return False, detail
    return True, text


def app_control(index: int | str, action: str, package: str, manager: str | None = None,
                timeout: float = 15.0) -> tuple[bool, str]:
    """Launch or close one app package on a MuMu instance through MuMuManager."""
    if action not in APP_ACTIONS:
        return False, f"unknown action: {action}"
    pkg = str(package or "").strip()
    if not pkg:
        return False, "package is empty"
    path = manager if manager is not None else find_manager()
    if not path:
        return False, "MuMuManager not found"
    code, text = _run([path, "control", "-v", str(index), "app", action, "-pkg", pkg], timeout=timeout)
    if code != 0:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return False, detail
    return True, text


def tool_func(index: int | str, name: str, manager: str | None = None,
              timeout: float = 8.0) -> tuple[bool, str]:
    """Trigger one MuMu window tool (top_most, fullscreen, volume_mute, go_home, go_back, rotate)."""
    tool = str(name or "").strip().lower()
    if tool not in TOOL_FUNCS:
        return False, f"unknown tool: {name}"
    path = manager if manager is not None else find_manager()
    if not path:
        return False, "MuMuManager not found"
    code, text = _run([path, "control", "-v", str(index), "tool", "func", "-n", tool], timeout=timeout)
    if code != 0:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return False, detail
    return True, text


def clean_name(name: str) -> str:
    """Trim an instance name and reject empty, long or control-character names."""
    raw = str(name or "").strip()
    if any(ord(ch) < 32 for ch in raw):
        raise ValueError("name has control characters")
    clean = " ".join(raw.split())
    if not clean:
        raise ValueError("name is empty")
    if len(clean) > NAME_MAX:
        raise ValueError(f"name is too long (max {NAME_MAX} chars)")
    return clean


def rename_instance(index: int | str, name: str, manager: str | None = None,
                    timeout: float = 8.0) -> tuple[bool, str]:
    """Rename one MuMu instance through MuMuManager."""
    try:
        clean = clean_name(name)
    except ValueError as exc:
        return False, str(exc)
    path = manager if manager is not None else find_manager()
    if not path:
        return False, "MuMuManager not found"
    code, text = _run([path, "rename", "-v", str(index), "-n", clean], timeout=timeout)
    if code != 0:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return False, detail
    return True, text


def parse_app_state(text: str) -> str:
    """Read the JSON from ``MuMuManager control -v N app info -pkg PKG`` into a state name."""
    raw = (text or "").strip()
    if not raw:
        return ""
    data = None
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(raw[start:end + 1])
        except ValueError:
            data = None
    if isinstance(data, dict):
        state = str(data.get("state", "")).strip().lower()
        if state in APP_STATES:
            return state
    match = _APP_STATE_RE.search(raw)
    if match and match.group(1) in APP_STATES:
        return match.group(1)
    return ""


def app_state(index: int | str, package: str, manager: str | None = None,
              timeout: float = 8.0) -> dict:
    """Ask MuMuManager whether one app is running, stopped or not installed on an instance."""
    pkg = str(package or "").strip()
    if not pkg:
        return {"state": "", "error": "package is empty"}
    path = manager if manager is not None else find_manager()
    if not path:
        return {"state": "", "error": "MuMuManager not found"}
    code, text = _run([path, "control", "-v", str(index), "app", "info", "-pkg", pkg], timeout=timeout)
    state = parse_app_state(text)
    if not state:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return {"state": "", "error": detail}
    return {"state": state, "error": ""}


def setting_error(detail: str) -> str:
    """Turn MuMu's 'key not writable' answer into a clear hint: settings only save while stopped."""
    text = str(detail or "").strip()
    low = text.lower()
    if "key not writable" in low or re.search(r'"errcode"\s*:\s*-101\b', low):
        return SETTING_LOCKED
    return text


def set_setting(index: int | str, key: str, value: str, manager: str | None = None,
                timeout: float = 8.0) -> tuple[bool, str]:
    """Write one MuMu instance setting through MuMuManager (only works while the instance is stopped)."""
    path = manager if manager is not None else find_manager()
    if not path:
        return False, "MuMuManager not found"
    code, text = _run([path, "setting", "-v", str(index), "-k", str(key), "-val", str(value)], timeout=timeout)
    if code != 0 or setting_error(text) != text.strip():
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return False, setting_error(detail)
    return True, text


def cap_cpu(index: int | str, percent: int, manager: str | None = None,
            timeout: float = 8.0) -> tuple[bool, str]:
    """Limit one MuMu instance's CPU with the MuMuManager downcpu tool (1-100%)."""
    path = manager if manager is not None else find_manager()
    if not path:
        return False, "MuMuManager not found"
    try:
        cap = int(percent)
    except (TypeError, ValueError):
        return False, "cpu cap must be a number from 1 to 100"
    cap = max(CPU_CAP_MIN, min(CPU_CAP_MAX, cap))
    code, text = _run([path, "control", "-v", str(index), "tool", "downcpu", "-c", str(cap)], timeout=timeout)
    if code != 0:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return False, detail
    return True, text


def demo_instances(started: set[str] | None = None, closed: set[str] | None = None,
                   names: dict[str, str] | None = None) -> list[dict]:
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
    for row in rows:
        if names and row["index"] in names:
            row["name"] = names[row["index"]]
    return rows


def parse_settings(text: str) -> dict:
    """Read the JSON from ``MuMuManager setting -v N -a`` into a flat key/value dict."""
    raw = (text or "").strip()
    if not raw:
        return {}
    data = None
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(raw[start:end + 1])
        except ValueError:
            data = None
    if isinstance(data, dict):
        out: dict[str, str] = {}
        for key, value in data.items():
            if isinstance(value, (dict, list)):
                continue
            if isinstance(value, bool):
                out[str(key)] = "true" if value else "false"
            else:
                out[str(key)] = str(value).strip()
        return out
    out = {}
    for line in raw.splitlines():
        match = _SETTING_LINE_RE.match(line.strip())
        if match:
            out[match.group(1)] = match.group(2).strip()
    return out


def read_settings(index: int | str, manager: str | None = None, timeout: float = 8.0) -> dict:
    """Read one MuMu instance's settings. Returns {manager, index, settings, error}."""
    path = manager if manager is not None else find_manager()
    if not path:
        return {"manager": "", "index": str(index), "settings": {}, "error": "MuMuManager not found"}
    code, text = _run([path, "setting", "-v", str(index), "-a"], timeout=timeout)
    settings = parse_settings(text)
    if not settings and code != 0:
        detail = text.splitlines()[-1] if text else f"exit code {code}"
        return {"manager": path, "index": str(index), "settings": {}, "error": f"MuMuManager failed: {detail}"}
    return {"manager": path, "index": str(index), "settings": settings, "error": ""}


def _num_text(value) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        number = float(text)
    except ValueError:
        return text
    if number.is_integer():
        return str(int(number))
    return f"{number:g}"


def keptlive_on(settings: dict | None) -> bool:
    """True when MuMu background keep-alive is on (it can break screenshot scripts)."""
    data = settings if isinstance(settings, dict) else {}
    return str(data.get("app_keptlive", "")).strip().lower() == "true"


def prevent_sleep_on(settings: dict | None) -> bool:
    """True when MuMu keeps the PC awake while the instance runs."""
    data = settings if isinstance(settings, dict) else {}
    return str(data.get("prevent_sleep", "")).strip().lower() == "true"


def window_fixed(settings: dict | None) -> bool | None:
    """True when MuMu keeps the window size fixed (no stretch); None when the key is missing."""
    data = settings if isinstance(settings, dict) else {}
    value = str(data.get("window_size_fixed", "")).strip().lower()
    if value == "true":
        return True
    if value == "false":
        return False
    return None


def low_cpu_report(settings: dict | None) -> dict:
    """Check the low CPU tips against one instance's settings and summarize the rest."""
    data = settings if isinstance(settings, dict) else {}
    checks = []
    for key, label, where in LOW_CPU_TIPS:
        value = str(data.get(key, "")).strip().lower()
        checks.append({"key": key, "label": label, "where": where, "on": value == "true"})
    score = sum(1 for check in checks if check["on"])
    width = _num_text(data.get("resolution_width.custom", ""))
    height = _num_text(data.get("resolution_height.custom", ""))
    resolution = f"{width}x{height}" if width and height else str(data.get("resolution_mode", "") or "").strip()
    info = {
        "performance": str(data.get("performance_mode", "") or "").strip(),
        "cpu": _num_text(data.get("performance_cpu.custom", "")),
        "memory": _num_text(data.get("performance_mem.custom", "")),
        "fps": _num_text(data.get("max_frame_rate", "")),
        "resolution": resolution,
    }
    return {"checks": checks, "score": score, "total": len(checks), "info": info,
            "keptlive": keptlive_on(data), "prevent_sleep": prevent_sleep_on(data)}


def demo_settings(index: int | str) -> dict:
    """Fake settings for --demo: the main instance misses two tips and keeps apps alive in the
    background; the alt has all three tips on and keeps the PC awake."""
    key = str(index)
    base = {
        "performance_mode": "middle",
        "performance_cpu.custom": "4",
        "performance_mem.custom": "6.000000",
        "max_frame_rate": "60",
        "dynamic_adjust_frame_rate": "false",
        "system_disk_readonly": "true",
        "system_volume_close": "false",
        "app_keptlive": "false",
        "prevent_sleep": "false",
        "resolution_mode": "tablet.1",
        "resolution_width.custom": "1600.000000",
        "resolution_height.custom": "900.000000",
        "window_size_fixed": "false",
    }
    if key == "1":
        base.update({
            "player_name": "farm alt",
            "performance_mode": "low",
            "performance_cpu.custom": "2",
            "performance_mem.custom": "4.000000",
            "max_frame_rate": "30",
            "dynamic_adjust_frame_rate": "true",
            "system_volume_close": "true",
            "prevent_sleep": "true",
            "window_size_fixed": "true",
        })
    elif key == "2":
        base.update({"player_name": "guild alt"})
    else:
        base.update({"player_name": "MuMu 12", "app_keptlive": "true"})
    return base
