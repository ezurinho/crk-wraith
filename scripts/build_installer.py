"""Compile the per-user CRK Wraith installer with Inno Setup 6.

Run after scripts/build_exe.py:

    python scripts/build_installer.py [--compiler PATH]

The installer is built from installer/CRK-Wraith.iss. It installs under
%LOCALAPPDATA%\\Programs\\CRK Wraith, needs no administrator, writes the Start
menu and desktop shortcuts and registers an uninstaller. User data lives in
%LOCALAPPDATA%\\crk-wraith and is never deleted by the installer.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from crkwraith import __version__  # noqa: E402

NAME = "CRK Wraith"
DIST = ROOT / "dist"
SETUP = f"CRK-Wraith-Setup-{__version__}.exe"


def hidden() -> dict:
    if os.name != "nt":
        return {}
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = subprocess.SW_HIDE
    return {"creationflags": subprocess.CREATE_NO_WINDOW, "startupinfo": info}


def find_compiler(argv: list[str]) -> str:
    for index, item in enumerate(argv):
        if item == "--compiler" and index + 1 < len(argv):
            return argv[index + 1]
        if item.startswith("--compiler="):
            return item.split("=", 1)[1]
    for path in (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 6" / "ISCC.exe",
    ):
        if path.is_file():
            return str(path)
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(folder) / "ISCC.exe"
        if candidate.is_file():
            return str(candidate)
    return ""


def write_version() -> Path:
    version = str(__version__)
    parts = [int(part) for part in version.split(".")]
    while len(parts) < 3:
        parts.append(0)
    parts = parts[:3]
    path = ROOT / "build" / "installer_version.iss"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f'#define MyAppVersion "{__version__}"\n#define MyAppVersion4 "{parts[0]}.{parts[1]}.{parts[2]}.0"\n',
        encoding="ascii",
        newline="\n",
    )
    return path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest().lower()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    exe_dir = DIST / "CRK-Wraith"
    if not (exe_dir / f"{NAME}.exe").is_file():
        print(f"FAIL: missing dist/CRK-Wraith/{NAME}.exe; run scripts/build_exe.py first")
        return 1
    compiler = find_compiler(argv)
    if not compiler:
        print("FAIL: ISCC.exe not found; install Inno Setup 6 or pass --compiler PATH")
        return 1
    write_version()
    subprocess.run([compiler, "/Qp", str(ROOT / "installer" / "CRK-Wraith.iss")], cwd=ROOT, check=True, **hidden())
    setup = DIST / SETUP
    if not setup.is_file():
        print(f"FAIL: {setup} was not produced")
        return 1
    digest = sha256(setup)
    (DIST / f"{SETUP}.sha256").write_text(f"{digest}  {SETUP}\n", encoding="ascii", newline="\n")
    print(f"OK: {SETUP} ({setup.stat().st_size / 1e6:.1f} MB)")
    print(f"SHA-256: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
