"""ADB bridge for MuMu Player 12 (and anything else that speaks adb)."""
from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

ADB_CANDIDATES: tuple[str, ...] = (
    r"C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
    r"C:\Program Files\Netease\MuMuPlayer-12.0\nx_main\adb.exe",
    r"C:\Program Files\Netease\MuMu Player 12\shell\adb.exe",
    r"C:\Program Files\Netease\MuMu Player 12\nx_main\adb.exe",
    r"C:\Program Files (x86)\Netease\MuMuPlayer-12.0\shell\adb.exe",
    r"C:\Program Files (x86)\Netease\MuMu Player 12\nx_main\adb.exe",
    r"C:\Program Files\Netease\MuMuPlayer-12.0\nx_device\12.0\shell\adb.exe",
    r"C:\Program Files\Netease\MuMuPlayer-9.0\shell\adb.exe",
    r"D:\Program Files\Netease\MuMu Player 12\nx_main\adb.exe",
    r"D:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
    r"E:\Program Files\Netease\MuMu Player 12\nx_main\adb.exe",
    r"E:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
)
DEFAULT_PORT = 16384                      # instance N listens on 16384 + 32 * N
KEY_CODES = {"back": 4, "home": 3}        # Android keyevent codes for the manual keys
WAKE_KEY = 224                            # KEYCODE_WAKEUP: wakes the screen, never turns it off
WM_SIZE_RE = re.compile(r"(\d+)x(\d+)")
VERSION_RE = re.compile(r"versionName=(\S+)")
WAKE_RE = re.compile(r"mWakefulness=(\w+)")
MAX_DIM = 8192
PORT_HINT = "start the emulator, turn on ADB debugging, and check the port (16384 + 32 x instance)"
# `dumpsys window` prints the focused window as Window{hash u0 pkg/activity}
FOCUS_PATTERNS = (
    re.compile(r"mCurrentFocus=Window\{[^}]*? ([A-Za-z][A-Za-z0-9_.]*)/"),
    re.compile(r"mFocusedApp=\S+ \{[^}]*? ([A-Za-z][A-Za-z0-9_.]*)/"),
)


class AdbError(RuntimeError):
    """ADB or the emulator refused the command."""


def detect_adb() -> str | None:
    """First adb that exists: env override, MuMu install paths, next to the MuMu CLI, then PATH."""
    env = os.environ.get("CRK_WRAITH_ADB")
    if env and Path(env).is_file():
        return env
    for candidate in ADB_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    from . import mumu

    manager = mumu.find_manager()
    if manager:
        beside = Path(manager).parent / "adb.exe"
        if beside.is_file():
            return str(beside)
    return shutil.which("adb")


class Device:
    """One emulator instance reached over localhost adb."""

    def __init__(self, adb_path: str, port: int = DEFAULT_PORT) -> None:
        self.adb_path = adb_path
        self.port = int(port)
        self.size: tuple[int, int] | None = None
        self.connected = False
        self.last_error = ""
        self.game_version = ""
        self.game_updated = False
        self.screen_awake: bool | None = None
        self.stay_awake: bool | None = None

    @property
    def serial(self) -> str:
        return f"127.0.0.1:{self.port}"

    def _exec(self, *args: str, timeout: float = 15.0) -> bytes:
        try:
            proc = subprocess.run(
                [self.adb_path, *args],
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except FileNotFoundError as exc:
            raise AdbError(f"adb not found at {self.adb_path}") from exc
        except subprocess.TimeoutExpired as exc:
            raise AdbError(f"adb {' '.join(args)} timed out after {timeout:.0f}s") from exc
        if proc.returncode != 0:
            err = proc.stderr.decode(errors="replace").strip()
            if not err:
                err = proc.stdout.decode(errors="replace").strip()
            raise AdbError(f"adb {' '.join(args)}: {err or f'exit {proc.returncode}'}")
        return proc.stdout

    def _adb(self, *args: str, timeout: float = 15.0) -> bytes:
        return self._exec("-s", self.serial, *args, timeout=timeout)

    def shell(self, *args: str, timeout: float = 15.0) -> str:
        return self._adb("shell", *args, timeout=timeout).decode(errors="replace")

    def connect(self) -> tuple[int, int]:
        """Attach to the emulator and read its screen size. Raises AdbError with a fix hint."""
        try:
            out = self._exec("connect", self.serial, timeout=10.0).decode(errors="replace").strip()
        except AdbError as exc:
            raise AdbError(f"cannot reach the emulator at {self.serial} ({exc}) — {PORT_HINT}") from exc
        low = out.lower()
        if any(word in low for word in ("failed", "cannot", "unable", "refused")):
            raise AdbError(f"emulator not listening on {self.serial} — {PORT_HINT} (adb: {out})")
        try:
            state = self._adb("get-state", timeout=10.0).decode(errors="replace").strip()
        except AdbError as exc:
            raise AdbError(
                f"adb connected to {self.serial} but get-state failed ({exc}) "
                "— unlock the emulator and enable ADB debugging"
            ) from exc
        if state != "device":
            raise AdbError(
                f"emulator at {self.serial} is not ready (get-state: {state or 'empty'}) — "
                f"unlock the emulator, then {PORT_HINT}"
            )
        self.size = self.screen_size()
        self.connected = True
        self.last_error = ""
        return self.size

    def screen_size(self) -> tuple[int, int]:
        text = self.shell("wm", "size")
        match = WM_SIZE_RE.search(text)
        if not match:
            raise AdbError(f"cannot parse wm size: {text.strip()}")
        return int(match.group(1)), int(match.group(2))

    def _screencap_once(self, fast: bool) -> np.ndarray:
        if fast:
            raw = self._adb("exec-out", "screencap", timeout=20.0)
            image = decode_raw_screencap(raw)
            if image is not None:
                return image
        raw = self._adb("exec-out", "screencap", "-p", timeout=20.0)
        if not raw:
            raise AdbError("screencap returned no data — the emulator is offline or still booting")
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise AdbError("screencap returned an undecodable image — the screen may be locked or protected")
        return image

    def capture(self, fast: bool = False) -> np.ndarray:
        """Grab the screen. `fast` reads raw RGBA (no PNG encode on the device) and falls back to PNG.

        A failed capture gets one bounded reconnect attempt, so a dropped adb transport
        heals without the user touching the dashboard.
        """
        try:
            return self._screencap_once(fast)
        except AdbError as exc:
            first = str(exc)
        try:
            self.connect()
        except AdbError as again:
            self.connected = False
            self.last_error = str(again)
            raise AdbError(f"screen capture failed ({first}); reconnect failed: {again}") from again
        try:
            return self._screencap_once(fast)
        except AdbError as exc:
            self.connected = False
            self.last_error = str(exc)
            raise AdbError(f"screen capture failed after reconnect: {exc}") from exc

    def foreground_package(self) -> str | None:
        """Android package of the focused window, or None when it cannot be read."""
        for command in (("dumpsys", "window", "displays"), ("dumpsys", "window")):
            try:
                text = self.shell(*command, timeout=10.0)
            except AdbError:
                continue
            for pattern in FOCUS_PATTERNS:
                match = pattern.search(text)
                if match:
                    return match.group(1)
        return None

    def launch_game(self, package: str = "com.devsisters.ck") -> str:
        """Bring the game to the front with the launcher intent (adb monkey)."""
        return self.shell("monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1", timeout=10.0)

    def restart_game(self, package: str = "com.devsisters.ck") -> str:
        """Force-stop the game and open it again with the launcher intent."""
        try:
            self.shell("am", "force-stop", package, timeout=10.0)
        except AdbError as exc:
            raise AdbError(f"restart game failed: {exc}") from exc
        return self.launch_game(package)

    def package_version(self, package: str = "com.devsisters.ck") -> str:
        """Installed version name of one package from `dumpsys package`, or '' when unknown."""
        try:
            text = self.shell("dumpsys", "package", package, timeout=10.0)
        except AdbError:
            return ""
        match = VERSION_RE.search(text)
        return match.group(1) if match else ""

    def wake(self) -> None:
        """Wake the screen with KEYCODE_WAKEUP and dismiss a lock screen that has no PIN."""
        try:
            self.shell("input", "keyevent", str(WAKE_KEY), timeout=10.0)
        except AdbError as exc:
            raise AdbError(f"wake screen failed: {exc}") from exc
        try:
            self.shell("wm", "dismiss-keyguard", timeout=10.0)
        except AdbError:
            pass

    def wakefulness(self) -> str:
        """Power state from `dumpsys power`: Awake, Asleep, Dozing, or '' when unknown."""
        try:
            text = self.shell("dumpsys", "power", timeout=10.0)
        except AdbError:
            return ""
        match = WAKE_RE.search(text)
        return match.group(1) if match else ""

    def screen_on(self) -> bool | None:
        """True when the screen is awake, False when asleep or dozing, None when unknown."""
        state = self.wakefulness()
        if state == "Awake":
            return True
        if state in ("Asleep", "Dozing"):
            return False
        return None

    def stay_on(self) -> bool | None:
        """True when the screen stays on while plugged in (`stay_on_while_plugged_in` > 0)."""
        try:
            text = self.shell("settings", "get", "global", "stay_on_while_plugged_in", timeout=10.0)
        except AdbError:
            return None
        raw = text.strip()
        if not raw.isdigit():
            return None
        return int(raw) > 0

    def set_stay_on(self, on: bool) -> None:
        """Keep the screen on while plugged in (`svc power stayon true|false`)."""
        value = "true" if on else "false"
        try:
            self.shell("svc", "power", "stayon", value, timeout=10.0)
        except AdbError as exc:
            raise AdbError(f"keep screen on failed: {exc}") from exc

    def tap(self, x: int, y: int) -> None:
        tx, ty = int(x), int(y)
        if self.size:
            width, height = self.size
            tx = max(0, min(width - 1, tx))
            ty = max(0, min(height - 1, ty))
        try:
            self.shell("input", "tap", str(tx), str(ty), timeout=10.0)
        except AdbError as exc:
            raise AdbError(f"tap ({tx}, {ty}) failed: {exc}") from exc

    def press(self, x: int, y: int, ms: int = 0) -> None:
        """Long press in place for `ms` milliseconds (a zero-distance swipe; `input tap` has no hold)."""
        tx, ty = int(x), int(y)
        if self.size:
            width, height = self.size
            tx = max(0, min(width - 1, tx))
            ty = max(0, min(height - 1, ty))
        hold = max(1, min(10_000, int(ms)))
        try:
            self.shell("input", "swipe", str(tx), str(ty), str(tx), str(ty), str(hold), timeout=10.0 + hold / 1000.0)
        except AdbError as exc:
            raise AdbError(f"hold ({tx}, {ty}, {hold} ms) failed: {exc}") from exc

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 300) -> None:
        """Drag from (x1, y1) to (x2, y2) over `ms` milliseconds (clamped to the screen)."""
        ax, ay, bx, by = int(x1), int(y1), int(x2), int(y2)
        if self.size:
            width, height = self.size
            ax = max(0, min(width - 1, ax))
            ay = max(0, min(height - 1, ay))
            bx = max(0, min(width - 1, bx))
            by = max(0, min(height - 1, by))
        duration = max(1, min(10_000, int(ms)))
        try:
            self.shell("input", "swipe", str(ax), str(ay), str(bx), str(by), str(duration),
                       timeout=10.0 + duration / 1000.0)
        except AdbError as exc:
            raise AdbError(f"swipe ({ax}, {ay}) -> ({bx}, {by}) failed: {exc}") from exc

    def keyevent(self, key: str) -> None:
        """Send one Android navigation key (back or home) through `input keyevent`."""
        name = str(key or "").strip().lower()
        code = KEY_CODES.get(name)
        if code is None:
            raise AdbError(f"unknown key: {key}")
        try:
            self.shell("input", "keyevent", str(code), timeout=10.0)
        except AdbError as exc:
            raise AdbError(f"key {name} failed: {exc}") from exc


MUMU_PORTS: tuple[int, ...] = (*range(16384, 16416), 7555, 5555, 21503)
SCAN_TIMEOUT_S = 4.0
SCAN_WORKERS = 8


def _probe_port(adb_path: str, port: int) -> dict | None:
    """Probe one port with `adb connect`, then `get-state` when it answers. Returns a row or None."""
    serial = f"127.0.0.1:{int(port)}"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        probe = subprocess.run([adb_path, "connect", serial], capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=SCAN_TIMEOUT_S, creationflags=flags)
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = (probe.stdout + probe.stderr).decode(errors="replace").lower()
    if "connected to" not in text or "cannot" in text or "failed" in text:
        return None
    try:
        state = subprocess.run([adb_path, "-s", serial, "get-state"], capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=SCAN_TIMEOUT_S, creationflags=flags)
        status = state.stdout.decode(errors="replace").strip() or "offline"
    except (OSError, subprocess.TimeoutExpired):
        status = "offline"
    return {"port": int(port), "serial": serial, "state": status}


def scan_ports(adb_path: str, ports: Iterable[int] | None = None) -> list[dict]:
    """Probe emulator ADB ports in parallel with `adb connect`; returns the ones that answer, in port order."""
    wanted = [int(port) for port in (tuple(ports) if ports is not None else MUMU_PORTS)]
    if not wanted:
        return []
    workers = min(SCAN_WORKERS, len(wanted))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="crk-scan") as pool:
        rows = list(pool.map(lambda port: _probe_port(adb_path, port), wanted))
    return [row for row in rows if row is not None]


def decode_raw_screencap(raw: bytes) -> np.ndarray | None:
    """Decode `screencap` without -p: 12- or 16-byte header then RGBA_8888 rows."""
    if len(raw) < 12:
        return None
    width, height, _fmt = struct.unpack_from("<III", raw, 0)
    if not (0 < width <= MAX_DIM and 0 < height <= MAX_DIM):
        return None
    pixels = width * height * 4
    header = len(raw) - pixels
    if header not in (12, 16):
        return None
    buf = np.frombuffer(raw, np.uint8, count=pixels, offset=header).reshape(height, width, 4)
    return cv2.cvtColor(buf, cv2.COLOR_RGBA2BGR)
