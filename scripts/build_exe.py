"""Build the packaged CRK Wraith app folder with PyInstaller.

    python scripts/build_exe.py          # dist/CRK-Wraith/CRK Wraith.exe (onedir)
    python scripts/build_installer.py    # dist/CRK-Wraith-Setup-<ver>.exe

The app opens the native desktop window (no browser). The web dashboard, the
default config and the presets are bundled read-only; user data goes to
%LOCALAPPDATA%\\crk-wraith on a frozen install.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from crkwraith import __version__  # noqa: E402

NAME = "CRK Wraith"
DIST = ROOT / "dist"


def run(cmd: list[str], **kwargs) -> None:
    print("+", " ".join(str(c) for c in cmd))
    subprocess.run(cmd, check=True, cwd=ROOT, **kwargs)


def main() -> int:
    entry = ROOT / "build" / "crk_entry.py"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(
        "import sys\n"
        "from crkwraith.desktop import main\n"
        "if __name__ == '__main__':\n"
        "    sys.exit(main())\n",
        encoding="ascii",
        newline="\n",
    )
    shutil.rmtree(DIST / "CRK-Wraith", ignore_errors=True)
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
        "--name", NAME, "--onedir", "--distpath", str(DIST), "--workpath", str(ROOT / "build" / "pyinstaller"),
        "--specpath", str(ROOT / "build"),
        "--icon", str(ROOT / "assets" / "icon.ico"),
        "--collect-all", "webview", "--collect-all", "clr_loader", "--collect-all", "pythonnet",
        "--collect-submodules", "uvicorn", "--collect-submodules", "fastapi",
        "--collect-submodules", "pydantic", "--collect-submodules", "anyio",
        "--collect-binaries", "cv2", "--collect-submodules", "cv2",
        "--add-data", f"{ROOT / 'web'}{os.pathsep}web",
        "--add-data", f"{ROOT / 'assets'}{os.pathsep}assets",
        "--add-data", f"{ROOT / 'config'}{os.pathsep}config",
        "--add-data", f"{ROOT / 'presets'}{os.pathsep}presets",
        "--hidden-import", "uvicorn.logging", "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols.http.auto", "--hidden-import", "uvicorn.lifespan.on",
        str(entry),
    ]
    run(cmd)
    # PyInstaller names the output folder after --name ("CRK Wraith"); the
    # installer and the docs expect dist/CRK-Wraith.
    produced = DIST / NAME
    target = DIST / "CRK-Wraith"
    if produced.is_dir() and not target.exists():
        produced.rename(target)
    exe = DIST / "CRK-Wraith" / f"{NAME}.exe"
    if not exe.is_file():
        print(f"FAIL: {exe} was not produced")
        return 1
    print(f"OK: {exe} ({exe.stat().st_size / 1e6:.1f} MB) version {__version__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
