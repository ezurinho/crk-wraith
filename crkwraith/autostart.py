"""Start CRK Wraith with Windows: one HKCU Run value, no admin rights.

The App card toggle writes a single string value under
HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run and reads it back.
No admin prompt, no scheduled task, no Start-menu shortcut is touched. The
command quotes the installed exe (or pythonw + run.py from source) and passes
`--background`, so the app opens minimized instead of popping over the game.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "CRK Wraith"


def launch_command(exe: str | None = None) -> str:
    """The Run value: the target exe (or pythonw + run.py), started minimized."""
    if exe:
        return f'"{exe}" --background'
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --background'
    python = Path(sys.executable)
    pythonw = python.with_name("pythonw.exe")
    target = pythonw if pythonw.is_file() else python
    script = Path(__file__).resolve().parent.parent / "run.py"
    if script.is_file():
        return f'"{target}" "{script}" --background'
    return f'"{target}" -m crkwraith --background'


class MemoryBackend:
    """In-memory Run value for demo mode and tests; never touches the registry."""

    def __init__(self, value: str | None = None) -> None:
        self.value = value

    def read(self):
        return self.value

    def write(self, value: str):
        self.value = value

    def delete(self):
        self.value = None


def _winreg_backend():
    """A small read/write/delete view of the one Run value, or None."""
    try:
        import winreg
    except ImportError:
        return None

    class _Backend:
        def read(self):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
                    value, _kind = winreg.QueryValueEx(key, VALUE_NAME)
            except OSError:
                return None
            return value if isinstance(value, str) else None

        def write(self, value: str):
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, value)

        def delete(self):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, VALUE_NAME)
            except OSError:
                return

    return _Backend()


def supported(backend=None) -> bool:
    """True when the Run value can be written here (Windows, or an injected backend)."""
    if backend is not None:
        return True
    return os.name == "nt"


def _current(backend) -> str:
    try:
        return (backend.read() or "").strip()
    except OSError:
        return ""


def is_enabled(backend=None) -> bool:
    """True when CRK Wraith has a Run value right now."""
    if backend is None:
        backend = _winreg_backend()
    if not backend:
        return False
    return bool(_current(backend))


def set_enabled(on: bool, backend=None, exe: str | None = None) -> bool:
    """Write or remove the Run value; True only when the read-back matches."""
    if backend is None:
        backend = _winreg_backend()
    if not backend:
        return False
    try:
        if on:
            backend.write(launch_command(exe))
        else:
            backend.delete()
    except OSError:
        return False
    current = _current(backend)
    return bool(current) if on else not current
