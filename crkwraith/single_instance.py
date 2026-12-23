"""One CRK Wraith window per PC: a Windows mutex, or a pid lock file elsewhere.

Two windows would drive the same emulator and race the same update swap, so a
second launch wakes the first window and exits. The Windows mutex is released
by the OS when the process ends; the pid file is taken over when its owner is
gone, so a crash never locks the app out.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

MUTEX_PREFIX = r"Local\CRK-Wraith-"
ERROR_ALREADY_EXISTS = 183
STILL_ACTIVE = 259
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def mutex_name(home) -> str:
    """A stable mutex name per data folder, so two homes never block each other."""
    try:
        text = str(Path(home).resolve()).lower()
    except OSError:
        text = str(home).lower()
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
    return f"{MUTEX_PREFIX}{digest}"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not handle:
                return False
            try:
                code = ctypes.c_ulong()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return True
                return code.value == STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class SingleInstance:
    """Take the one-window lock; release it when the window closes."""

    def __init__(self, home, name: str | None = None, use_mutex: bool | None = None) -> None:
        self.home = Path(home)
        self.name = name or mutex_name(home)
        self.use_mutex = (os.name == "nt") if use_mutex is None else bool(use_mutex)
        self._handle = None
        self._lock_path = self.home / "reports" / "app.lock"

    def acquire(self) -> bool:
        if self.use_mutex:
            return self._acquire_mutex()
        return self._acquire_file()

    def release(self) -> None:
        if self._handle is not None:
            try:
                import ctypes
                ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(self._handle)
            except Exception:
                pass
            self._handle = None
        if not self.use_mutex:
            try:
                owner = self._lock_path.read_text(encoding="ascii").strip() if self._lock_path.is_file() else ""
                if owner == str(os.getpid()):
                    self._lock_path.unlink()
            except OSError:
                pass

    def _acquire_mutex(self) -> bool:
        try:
            import ctypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = kernel32.CreateMutexW(None, False, self.name)
            if not handle:
                return True   # cannot tell: never block the app on a lock failure
            if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
                kernel32.CloseHandle(handle)
                return False
            self._handle = handle
            return True
        except Exception:
            return True

    def _acquire_file(self) -> bool:
        path = self._lock_path
        for _ in range(2):
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                try:
                    owner = int(path.read_text(encoding="ascii").strip() or 0)
                except (OSError, ValueError):
                    owner = 0
                if owner and _pid_alive(owner):
                    return False
                try:
                    path.unlink()
                except OSError:
                    return True
                continue
            except OSError:
                return True
            try:
                os.write(fd, str(os.getpid()).encode("ascii"))
            finally:
                os.close(fd)
            return True
        return True
