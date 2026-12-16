"""Launchers: the shell entry points stay in sync, the silent one really hides the window."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_launchers_exist_and_forward_arguments():
    ps1 = (ROOT / "start.ps1").read_text(encoding="utf-8")
    bat = (ROOT / "start.bat").read_text(encoding="utf-8")
    vbs = (ROOT / "start-hidden.vbs").read_text(encoding="utf-8")
    assert "@args" in ps1 and "start.ps1" in bat and "%*" in bat
    assert r".venv\Scripts\pythonw.exe" in vbs
    assert "-m crkwraith" in vbs
    assert "WindowStyle Hidden" in vbs and "start.ps1" in vbs
    assert "shell.Run cmd, 0, False" in vbs, "window style 0 keeps the console hidden"
    assert 'WScript.Arguments.Count' in vbs, "arguments are forwarded to crkwraith"
    assert "pause" not in vbs.lower(), "the silent launcher never waits for a key"
