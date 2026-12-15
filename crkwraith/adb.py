"""ADB bridge for MuMu Player 12 (and anything else that speaks adb)."""
from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

import cv2
import numpy as np

ADB_CANDIDATES: tuple[str, ...] = (
    r"C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
    r"C:\Program Files\Netease\MuMu Player 12\shell\adb.exe",
    r"C:\Program Files (x86)\Netease\MuMuPlayer-12.0\shell\adb.exe",
    r"C:\Program Files\Netease\MuMuPlayer-12.0\nx_device\12.0\shell\adb.exe",
    r"C:\Program Files\Netease\MuMuPlayer-9.0\shell\adb.exe",
)
DEFAULT_PORT = 16384                      # instance N listens on 16384 + 32 * N
WM_SIZE_RE = re.compile(r"(\d+)x(\d+)")
MAX_DIM = 8192
# `dumpsys window` prints the focused window as Window{hash u0 pkg/activity}
FOCUS_PATTERNS = (
    re.compile(r"mCurrentFocus=Window\{[^}]*? ([A-Za-z][A-Za-z0-9_.]*)/"),
    re.compile(r"mFocusedApp=\S+ \{[^}]*? ([A-Za-z][A-Za-z0-9_.]*)/"),
)


class AdbError(RuntimeError):
    """ADB or the emulator refused the command."""


def detect_adb() -> str | None:
    """First adb that exists: env override, MuMu install paths, then PATH."""
    env = os.environ.get("CRK_WRAITH_ADB")
    if env and Path(env).is_file():
        return env
    for candidate in ADB_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    return shutil.which("adb")


class Device:
    """One emulator instance reached over localhost adb."""

    def __init__(self, adb_path: str, port: int = DEFAULT_PORT) -> None:
        self.adb_path = adb_path
        self.port = int(port)
        self.size: tuple[int, int] | None = None
        self.connected = False

    @property
    def serial(self) -> str:
        return f"127.0.0.1:{self.port}"

    def _exec(self, *args: str, timeout: float = 15.0) -> bytes:
        try:
            proc = subprocess.run(
                [self.adb_path, *args],
                capture_output=True,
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
        """Attach to the emulator and read its screen size. Raises AdbError if it is not listening."""
        self._exec("connect", self.serial, timeout=10.0)
        state = self._adb("get-state", timeout=10.0).decode(errors="replace").strip()
        if state != "device":
            raise AdbError(f"emulator at {self.serial} is not answering (get-state: {state or 'empty'})")
        self.size = self.screen_size()
        self.connected = True
        return self.size

    def screen_size(self) -> tuple[int, int]:
        text = self.shell("wm", "size")
        match = WM_SIZE_RE.search(text)
        if not match:
            raise AdbError(f"cannot parse wm size: {text.strip()}")
        return int(match.group(1)), int(match.group(2))

    def capture(self, fast: bool = False) -> np.ndarray:
        """Grab the screen. `fast` reads raw RGBA (no PNG encode on the device) and falls back to PNG."""
        try:
            if fast:
                raw = self._adb("exec-out", "screencap", timeout=20.0)
                image = decode_raw_screencap(raw)
                if image is not None:
                    return image
            raw = self._adb("exec-out", "screencap", "-p", timeout=20.0)
        except AdbError:
            self.connected = False
            raise
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise AdbError("screencap returned an undecodable image")
        return image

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

    def tap(self, x: int, y: int) -> None:
        try:
            self.shell("input", "tap", str(int(x)), str(int(y)), timeout=10.0)
        except AdbError:
            self.connected = False
            raise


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
