"""Auto-update: pick the release file, check its SHA-256, install it, restart and roll back on failure."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

from . import __version__
from .app_settings import load_app_settings
from .changelog import download_and_verify, is_allowed_url, parse_digest, update_info, version_tuple
from .desktop import frozen

UPDATES_DIR = "updates"
PENDING_FILE = "pending.json"
LOG_FILE = "update.log"
AUTO_FIRST_DELAY_S = 20.0
AUTO_EVERY_S = 10 * 60.0
AUTO_BUSY_RETRY_S = 60.0
HELPER_WAIT_S = 10.0
EXIT_DELAY_S = 0.4
EXIT_FALLBACK_S = 4.0
SOURCE_MAX_BYTES = 64 * 1024 * 1024
INSTALLER_MAX_BYTES = 256 * 1024 * 1024
INSTALLER_MIN_BYTES = 1024 * 1024
INSTALLER_ARGS = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS",
                  "/RESTARTAPPLICATIONS=no", "/SP-"]
_SAFE_NAME_RE = re.compile(r"[^0-9A-Za-z._-]")
_VERSION_RE = re.compile(r'^__version__\s*=\s*["\']([^"\']+)["\']', re.M)
_FROZEN_TEMPLATE = """$ErrorActionPreference = "Continue"
$log = @LOG@
function Write-Log([string]$line) {
    try { Add-Content -LiteralPath $log -Value ((Get-Date -Format "yyyy-MM-dd HH:mm:ss") + " " + $line) } catch {}
}
$pidToWait = @PID@
$setup = @SETUP@
$appDir = @APPDIR@
$appExe = @APPEXE@
$backup = @BACKUP@
try { Wait-Process -Id $pidToWait -Timeout 60 -ErrorAction SilentlyContinue } catch {}
Start-Sleep -Milliseconds 400
Write-Log "update helper start"
$backedUp = $false
try {
    if (Test-Path -LiteralPath $backup) {
        Remove-Item -LiteralPath $backup -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path -LiteralPath $appDir) {
        Copy-Item -LiteralPath $appDir -Destination $backup -Recurse -Force -ErrorAction Stop
        $backedUp = $true
        Write-Log "backup made"
    }
} catch {
    Write-Log ("backup failed: " + $_.Exception.Message)
}
$ok = $false
try {
    $setupArgs = @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/CLOSEAPPLICATIONS','/RESTARTAPPLICATIONS=no','/SP-')
    $proc = Start-Process -FilePath $setup -ArgumentList $setupArgs -PassThru -WindowStyle Hidden
    $proc.WaitForExit()
    Write-Log ("installer exit " + $proc.ExitCode)
    if ($proc.ExitCode -eq 0 -and (Test-Path -LiteralPath $appExe)) { $ok = $true }
} catch {
    Write-Log ("installer failed: " + $_.Exception.Message)
}
if ($ok) {
    if ($backedUp) { Remove-Item -LiteralPath $backup -Recurse -Force -ErrorAction SilentlyContinue }
    Remove-Item -LiteralPath $setup -Force -ErrorAction SilentlyContinue
    Write-Log "update installed"
} else {
    Write-Log "update failed - rollback"
    if ($backedUp -and (Test-Path -LiteralPath $backup)) {
        try {
            if (Test-Path -LiteralPath $appDir) {
                Remove-Item -LiteralPath $appDir -Recurse -Force -ErrorAction SilentlyContinue
            }
            Move-Item -LiteralPath $backup -Destination $appDir -ErrorAction Stop
            Write-Log "rollback done"
        } catch {
            Write-Log ("rollback failed: " + $_.Exception.Message)
        }
    }
}
if (Test-Path -LiteralPath $appExe) { Start-Process -FilePath $appExe -WorkingDirectory $appDir }
"""


def safe_name(text: str) -> str:
    """Turn a version string into a safe folder name."""
    return _SAFE_NAME_RE.sub("_", str(text or "")).strip(".") or "latest"


def mode_of() -> str:
    """'frozen' for the installed desktop app, 'source' for a python run."""
    return "frozen" if frozen() else "source"


def updates_dir(home: Path) -> Path:
    return Path(home) / UPDATES_DIR


def frozen_app_exe() -> Path:
    return Path(sys.executable).resolve()


def program_dir(home: Path, mode: str | None = None) -> Path:
    """Folder that holds the app files: the exe folder when frozen, the home folder from source."""
    mode = mode or mode_of()
    if mode == "frozen":
        return frozen_app_exe().parent
    return Path(home)


def pick_asset(info: dict, mode: str) -> dict:
    """Pick the installer for the installed app or the source zip for a source run. Fail closed."""
    latest = str(info.get("latest") or "")
    if not info.get("update_available") or not latest:
        return {"ok": False, "error": "no newer release is available"}
    if version_tuple(latest) <= version_tuple(__version__):
        return {"ok": False, "error": "no newer release is available"}
    if mode == "frozen":
        url = str(info.get("installer_url") or "")
        checksum_url = str(info.get("installer_checksum_url") or "")
        asset = str(info.get("installer_asset") or "")
        size = int(info.get("installer_size") or 0)
        digest = str(info.get("installer_digest") or "")
        kind = "installer"
    else:
        url = str(info.get("download_url") or "")
        checksum_url = str(info.get("checksum_url") or "")
        asset = str(info.get("asset") or "")
        size = int(info.get("size") or 0)
        digest = str(info.get("digest") or "")
        kind = "source"
    if not url or not checksum_url or not asset:
        return {"ok": False, "error": "the release has no update file or checksum file"}
    if not is_allowed_url(url) or not is_allowed_url(checksum_url):
        return {"ok": False, "error": "the update link is not a trusted https github link"}
    if digest and not parse_digest(digest):
        return {"ok": False, "error": "the release digest is not valid"}
    return {"ok": True, "kind": kind, "url": url, "checksum_url": checksum_url, "asset": asset,
            "size": max(0, size), "digest": parse_digest(digest), "latest": latest, "error": ""}


def safe_zip_member(name: str) -> bool:
    """True when a zip entry stays inside the target folder."""
    text = str(name or "")
    if not text or text.startswith(("/", "\\")) or "\\" in text or ":" in text:
        return False
    parts = [part for part in text.split("/") if part not in {"", "."}]
    return bool(parts) and all(part != ".." for part in parts)


def verify_source_zip(archive: Path, expected_version: str) -> dict:
    """Check the source zip: not broken, safe paths, app files present and the right version inside."""
    archive = Path(archive)
    try:
        with zipfile.ZipFile(archive) as zf:
            bad = zf.testzip()
            if bad is not None:
                return {"ok": False, "version": "", "error": f"the update zip is broken at {bad}"}
            names = zf.namelist()
            for name in names:
                if not safe_zip_member(name):
                    return {"ok": False, "version": "", "error": f"unsafe path in the update zip: {name}"}
            if "crkwraith/__init__.py" not in names or "run.py" not in names or "web/index.html" not in names:
                return {"ok": False, "version": "", "error": "the update zip is missing app files"}
            text = zf.read("crkwraith/__init__.py").decode("utf-8", errors="replace")
    except (OSError, zipfile.BadZipFile, ValueError) as exc:
        return {"ok": False, "version": "", "error": f"could not read the update zip: {exc}"}
    match = _VERSION_RE.search(text)
    version = match.group(1) if match else ""
    if not version or version != str(expected_version):
        return {"ok": False, "version": version,
                "error": f"the update zip has version {version or '?'}, expected {expected_version}"}
    return {"ok": True, "version": version, "error": ""}


def verify_installer(path: Path) -> dict:
    """Check the Setup exe: big enough and starts with the Windows program header."""
    path = Path(path)
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            head = fh.read(2)
    except OSError as exc:
        return {"ok": False, "bytes": 0, "error": f"could not read the installer: {exc}"}
    if size < INSTALLER_MIN_BYTES:
        return {"ok": False, "bytes": size, "error": "the installer file is too small"}
    if head != b"MZ":
        return {"ok": False, "bytes": size, "error": "the installer is not a Windows program"}
    return {"ok": True, "bytes": size, "error": ""}


def download_update(info: dict, dest_dir: Path, mode: str | None = None, timeout: float = 30.0) -> dict:
    """Download the right release file, check the SHA-256 and the file contents. Never raises."""
    mode = mode or mode_of()
    latest = str(info.get("latest") or "")
    picked = pick_asset(info, mode)
    if not picked.get("ok"):
        return {"ok": False, "path": "", "asset": "", "sha256": "", "bytes": 0, "latest": latest,
                "kind": "", "error": str(picked.get("error") or "no update file")}
    limit = INSTALLER_MAX_BYTES if picked["kind"] == "installer" else SOURCE_MAX_BYTES
    result = download_and_verify(picked["url"], picked["checksum_url"], Path(dest_dir), timeout=timeout,
                                 expected_sha256=picked["digest"], expected_size=picked["size"], max_bytes=limit)
    out = {"ok": False, "path": "", "asset": picked["asset"], "sha256": "", "bytes": 0, "latest": latest,
           "kind": picked["kind"], "error": ""}
    if not result.get("ok"):
        out["error"] = str(result.get("error") or "download failed")
        return out
    out.update(path=str(result["path"]), sha256=str(result["sha256"]), bytes=int(result["bytes"]))
    if picked["kind"] == "installer":
        check = verify_installer(Path(result["path"]))
    else:
        check = verify_source_zip(Path(result["path"]), latest)
    if not check.get("ok"):
        Path(result["path"]).unlink(missing_ok=True)
        out["error"] = str(check.get("error") or "the update file is not valid")
        return out
    out["ok"] = True
    return out


def prepare_source_swap(archive: Path, program_dir: Path, latest: str) -> dict:
    """Unpack the checked source zip into a staging folder beside the program folder."""
    program = Path(program_dir)
    staging = program.with_name(program.name + ".new")
    check = verify_source_zip(Path(archive), latest)
    if not check.get("ok"):
        return {"ok": False, "staging": "", "version": "", "error": str(check.get("error") or "bad update zip")}
    try:
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(staging)
    except (OSError, zipfile.BadZipFile, ValueError) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        return {"ok": False, "staging": "", "version": "", "error": f"could not unpack the update zip: {exc}"}
    return {"ok": True, "staging": str(staging), "version": check["version"], "error": ""}


def apply_source_swap(program_dir: Path, staging: Path) -> dict:
    """Move the old app files to a backup folder and move the new files in. Roll back on any error."""
    program = Path(program_dir)
    staging = Path(staging)
    old = program.with_name(program.name + ".old")
    if not program.is_dir():
        return {"ok": False, "moved": 0, "error": "the program folder is missing"}
    if not staging.is_dir():
        return {"ok": False, "moved": 0, "error": "the new files are missing"}
    entries = sorted(item.name for item in staging.iterdir())
    if not entries:
        return {"ok": False, "moved": 0, "error": "the new files are empty"}
    try:
        if old.exists():
            shutil.rmtree(old)
        old.mkdir(parents=True)
        (old / "swap.json").write_text(json.dumps({"installed": entries}), encoding="utf-8")
    except OSError as exc:
        return {"ok": False, "moved": 0, "error": f"could not prepare the backup: {exc}"}
    touched: list[str] = []
    try:
        for name in entries:
            touched.append(name)
            target = program / name
            if target.exists() or target.is_symlink():
                shutil.move(str(target), str(old / name))
            shutil.move(str(staging / name), str(target))
    except OSError as exc:
        for name in reversed(touched):
            target = program / name
            backup = old / name
            try:
                if backup.exists() or backup.is_symlink():
                    if target.exists() or target.is_symlink():
                        if target.is_dir() and not target.is_symlink():
                            shutil.rmtree(target)
                        else:
                            target.unlink()
                    shutil.move(str(backup), str(target))
                elif not (staging / name).exists():
                    if target.exists() or target.is_symlink():
                        if target.is_dir() and not target.is_symlink():
                            shutil.rmtree(target)
                        else:
                            target.unlink()
            except OSError:
                pass
        shutil.rmtree(old, ignore_errors=True)
        return {"ok": False, "moved": len(touched), "error": f"swap failed: {exc}"}
    shutil.rmtree(staging, ignore_errors=True)
    return {"ok": True, "moved": len(touched), "error": ""}


def restore_source_swap(program_dir: Path) -> dict:
    """Put the old app files back from the backup folder."""
    program = Path(program_dir)
    old = program.with_name(program.name + ".old")
    if not old.is_dir():
        return {"ok": False, "restored": 0, "error": "no backup folder to restore"}
    installed: list[str] = []
    try:
        meta = json.loads((old / "swap.json").read_text(encoding="utf-8"))
        if isinstance(meta, dict) and isinstance(meta.get("installed"), list):
            installed = [str(item) for item in meta["installed"]]
    except (OSError, ValueError):
        installed = []
    restored = 0
    try:
        for name in installed:
            backup = old / name
            if backup.exists() or backup.is_symlink():
                continue
            target = program / name
            if target.exists() or target.is_symlink():
                if target.is_dir() and not target.is_symlink():
                    shutil.rmtree(target)
                else:
                    target.unlink()
        for item in sorted(old.iterdir()):
            if item.name == "swap.json":
                continue
            target = program / item.name
            if target.exists() or target.is_symlink():
                if target.is_dir() and not target.is_symlink():
                    shutil.rmtree(target)
                else:
                    target.unlink()
            shutil.move(str(item), str(target))
            restored += 1
    except OSError as exc:
        return {"ok": False, "restored": restored, "error": f"restore failed: {exc}"}
    shutil.rmtree(old, ignore_errors=True)
    return {"ok": True, "restored": restored, "error": ""}


def cleanup_source_swap(program_dir: Path) -> None:
    """Remove the backup and staging folders after a good update."""
    program = Path(program_dir)
    shutil.rmtree(program.with_name(program.name + ".old"), ignore_errors=True)
    shutil.rmtree(program.with_name(program.name + ".new"), ignore_errors=True)


def pending_path(home: Path) -> Path:
    return updates_dir(home) / PENDING_FILE


def write_pending(home: Path, data: dict) -> bool:
    path = pending_path(home)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return True
    except OSError:
        return False


def read_pending(home: Path) -> dict:
    path = pending_path(home)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def clear_pending(home: Path) -> None:
    try:
        pending_path(home).unlink(missing_ok=True)
    except OSError:
        pass


def cleanup_downloads(home: Path) -> None:
    """Remove old update folders after a good update. Keep the log and helper files."""
    folder = updates_dir(home)
    try:
        children = list(folder.iterdir())
    except OSError:
        return
    for item in children:
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)


def reconcile_boot(home: Path, mode: str | None = None, program: Path | None = None) -> dict:
    """Read the pending marker at boot: clean up after a good update or report a rollback."""
    home = Path(home)
    pending = read_pending(home)
    if not pending:
        return {"updated": False, "rolled_back": False, "from": "", "to": ""}
    clear_pending(home)
    frm = str(pending.get("from") or "")
    to = str(pending.get("to") or "")
    mode = mode or str(pending.get("mode") or mode_of())
    if to and __version__ == to:
        if mode == "frozen":
            app = Path(program) if program is not None else frozen_app_exe().parent
            shutil.rmtree(app.with_name(app.name + ".update-old"), ignore_errors=True)
        else:
            cleanup_source_swap(Path(program) if program is not None else home)
        cleanup_downloads(home)
        return {"updated": True, "rolled_back": False, "from": frm, "to": to}
    return {"updated": False, "rolled_back": True, "from": frm, "to": to}


def pid_alive(pid: int) -> bool:
    """True when the process with this id is still running."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x00100000, False, int(pid))
        if not handle:
            return False
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == 0x102
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def wait_for_pid(pid: int, timeout: float = 60.0, poll_s: float = 0.2) -> bool:
    """Wait until the process is gone. True when it exited before the timeout."""
    if pid <= 0:
        return True
    deadline = time.monotonic() + max(0.0, float(timeout))
    while time.monotonic() < deadline:
        if not pid_alive(pid):
            return True
        time.sleep(poll_s)
    return not pid_alive(pid)


def spawn_hidden(argv: list[str], cwd: str | Path | None = None, env: dict | None = None,
                 log_path: Path | None = None) -> subprocess.Popen:
    """Start a helper process with no window and no console."""
    kwargs: dict = {"cwd": str(cwd) if cwd else None, "env": env, "stdin": subprocess.DEVNULL}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if log_path is not None:
        log_path = Path(log_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handle = log_path.open("ab")
        kwargs["stdout"] = handle
        kwargs["stderr"] = subprocess.STDOUT
    else:
        kwargs["stdout"] = subprocess.DEVNULL
        kwargs["stderr"] = subprocess.DEVNULL
    return subprocess.Popen([str(item) for item in argv], **kwargs)


def relaunch_argv() -> list[str]:
    """Command that starts this app again with the same arguments."""
    orig = list(getattr(sys, "orig_argv", []) or [])
    if len(orig) >= 2:
        return [sys.executable, *orig[1:]]
    return [sys.executable, "-m", "crkwraith", *sys.argv[1:]]


def launch_source_helper(home: Path, pid: int, program: Path, staging: Path, python: str,
                         restart_argv: list[str], wait_s: float = HELPER_WAIT_S) -> subprocess.Popen:
    """Start the hidden helper that swaps the source files after this app exits."""
    updates = updates_dir(home)
    updates.mkdir(parents=True, exist_ok=True)
    log_path = updates / LOG_FILE
    env = dict(os.environ)
    old_path = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(program) + (os.pathsep + old_path if old_path else "")
    argv = [str(python), "-m", "crkwraith.updater_helper",
            "--pid", str(int(pid)), "--program", str(program), "--staging", str(staging),
            "--restart", json.dumps([str(item) for item in restart_argv]),
            "--cwd", str(program), "--wait", str(float(wait_s)), "--log", str(log_path)]
    return spawn_hidden(argv, cwd=updates, env=env)


def finish_source_update(program_dir: Path, staging: Path, restart_argv: list[str], cwd: str | Path,
                         wait_s: float = HELPER_WAIT_S, spawn=None, sleep=time.sleep, log=None,
                         log_path: Path | None = None) -> dict:
    """Swap the source files, start the new app, and roll back when the new app dies."""
    def note(text: str) -> None:
        if log is not None:
            try:
                log(text)
            except Exception:
                pass

    spawn = spawn or (lambda argv, work: spawn_hidden(argv, cwd=work, log_path=log_path))
    swapped_ok = False
    try:
        swapped = apply_source_swap(Path(program_dir), Path(staging))
        if not swapped.get("ok"):
            raise RuntimeError(str(swapped.get("error") or "swap failed"))
        swapped_ok = True
        proc = spawn(list(restart_argv), cwd)
        if wait_s > 0:
            sleep(float(wait_s))
        code = proc.poll() if proc is not None else None
        if code is not None and code != 0:
            raise RuntimeError(f"the new app exited with code {code}")
        cleanup_source_swap(Path(program_dir))
        note("update installed")
        return {"ok": True, "error": ""}
    except Exception as exc:
        note(f"update failed: {exc}")
        if swapped_ok:
            restored = restore_source_swap(Path(program_dir))
            note("rollback done" if restored.get("ok") else f"rollback failed: {restored.get('error')}")
        else:
            note("old files kept")
        try:
            spawn(list(restart_argv), cwd)
        except Exception as exc2:
            note(f"restart failed: {exc2}")
        return {"ok": False, "error": str(exc)}


def ps_quote(text: str) -> str:
    """Quote a string for PowerShell with single quotes."""
    return "'" + str(text).replace("'", "''") + "'"


def build_frozen_script(pid: int, setup: Path, app_exe: Path, backup_dir: Path, log_path: Path) -> str:
    """PowerShell helper for the installed app: wait, back up, run Setup silently, roll back on failure."""
    app_dir = Path(app_exe).resolve().parent
    text = _FROZEN_TEMPLATE
    for key, value in (
        ("@LOG@", ps_quote(str(log_path))),
        ("@PID@", str(int(pid))),
        ("@SETUP@", ps_quote(str(setup))),
        ("@APPDIR@", ps_quote(str(app_dir))),
        ("@APPEXE@", ps_quote(str(app_exe))),
        ("@BACKUP@", ps_quote(str(backup_dir))),
    ):
        text = text.replace(key, value)
    return text


def write_frozen_helper(home: Path, pid: int, setup: Path, app_exe: Path) -> dict:
    """Write the PowerShell helper for the installed app."""
    updates = updates_dir(home)
    try:
        updates.mkdir(parents=True, exist_ok=True)
        script = updates / "apply-frozen.ps1"
        log_path = updates / LOG_FILE
        app_dir = Path(app_exe).resolve().parent
        backup = app_dir.with_name(app_dir.name + ".update-old")
        text = build_frozen_script(pid, setup, app_exe, backup, log_path)
        script.write_text(text, encoding="utf-8-sig", newline="\r\n")
        return {"ok": True, "script": str(script), "log": str(log_path), "error": ""}
    except OSError as exc:
        return {"ok": False, "script": "", "log": "", "error": f"could not write the update helper: {exc}"}


def launch_frozen_helper(home: Path, script: Path) -> subprocess.Popen:
    """Start the PowerShell helper with no window."""
    updates = updates_dir(home)
    argv = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
            "-File", str(script)]
    return spawn_hidden(argv, cwd=updates)


class Updater:
    """Check GitHub, download the release file, check it, install it and restart. One update at a time."""

    def __init__(self, state, mode: str | None = None, *, auto: bool = True,
                 first_delay: float = AUTO_FIRST_DELAY_S, every: float = AUTO_EVERY_S,
                 busy_retry: float = AUTO_BUSY_RETRY_S, program: Path | None = None) -> None:
        self.state = state
        self.home = Path(getattr(state, "home", "."))
        self.mode = mode or mode_of()
        self.auto = bool(auto)
        self.first_delay = float(first_delay)
        self.every = float(every)
        self.busy_retry = float(busy_retry)
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._apply_thread: threading.Thread | None = None
        self._exit_hook = None
        self._hard_exit = False
        self._last_log = ""
        self.status = {"state": "idle", "latest": "", "message": "", "error": "", "at": 0.0,
                       "version": __version__, "mode": self.mode}
        where = program if program is not None else program_dir(self.home, self.mode)
        self.boot = reconcile_boot(self.home, self.mode, where)
        if self.boot.get("updated"):
            self._log(f"update: now on v{__version__} (was v{self.boot.get('from') or '?'})")
        elif self.boot.get("rolled_back"):
            self._log(f"update: v{self.boot.get('to')} did not start - still on v{__version__}")

    def _log(self, text: str) -> None:
        log = getattr(self.state, "log", None)
        if log is None:
            return
        try:
            log.info(text)
        except Exception:
            pass

    def _log_once(self, text: str) -> None:
        if text == self._last_log:
            return
        self._last_log = text
        self._log(text)

    def _set(self, state: str, **fields) -> dict:
        with self._lock:
            self.status.update(fields)
            self.status["state"] = state
            self.status["at"] = time.time()
            self.status["version"] = __version__
            self.status["mode"] = self.mode
            return dict(self.status)

    def _fail(self, error: str, latest: str = "") -> dict:
        self._set("error", error=str(error), message="", latest=latest)
        self._log(f"update failed: {error}")
        return {"ok": False, "state": "error", "latest": latest, "error": str(error), "message": ""}

    def status_dict(self) -> dict:
        with self._lock:
            out = dict(self.status)
        out["auto"] = bool(self.auto and self._thread is not None and self._thread.is_alive())
        return out


    def set_exit_hook(self, hook, hard_exit: bool = False) -> None:
        """Function that closes the app so the helper can install the update."""
        self._exit_hook = hook
        self._hard_exit = bool(hard_exit)

    def _busy(self) -> bool:
        engine = getattr(self.state, "engine", None)
        if engine is not None and getattr(engine, "running", False):
            return True
        fullauto = getattr(self.state, "fullauto", None)
        if fullauto is not None:
            try:
                if fullauto.status().get("active"):
                    return True
            except Exception:
                pass
        return False

    def start(self) -> None:
        """Start the background loop: check at boot and every 10 minutes."""
        if not self.auto or (self._thread is not None and self._thread.is_alive()):
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="crkwraith-updater", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2.0)

    def _loop(self) -> None:
        if self._stop.wait(self.first_delay):
            return
        while not self._stop.is_set():
            delay = self.every
            try:
                info = update_info(check=True, use_cache=False)
                if info.get("update_available") and info.get("latest"):
                    latest = str(info["latest"])
                    if load_app_settings(self.home).get("skipped_version") == latest:
                        self._log_once(f"update: v{latest} skipped")
                    else:
                        self._log_once(f"update: v{latest} is out")
                        result = self.install(info)
                        if result.get("busy"):
                            delay = self.busy_retry
                elif info.get("error"):
                    self._log_once(f"update check failed: {info['error']}")
            except Exception as exc:
                self._log_once(f"update check failed: {exc}")
            if self._stop.wait(delay):
                return

    def apply(self) -> dict:
        """Start a manual update in the background and return the first status."""
        with self._lock:
            if self._apply_thread is not None and self._apply_thread.is_alive():
                return dict(self.status, ok=True)
            self._set("checking", message="checking github for a newer version...", error="")
            self._apply_thread = threading.Thread(target=self._apply_worker, name="crkwraith-update-apply", daemon=True)
            self._apply_thread.start()
            return dict(self.status, ok=True)

    def _apply_worker(self) -> None:
        try:
            info = update_info(check=True, use_cache=False)
            if info.get("error"):
                self._fail(str(info["error"]))
                return
            if not info.get("update_available"):
                self._set("idle", message="up to date", error="", latest=str(info.get("latest") or ""))
                return
            self.install(info)
        except Exception as exc:
            self._fail(f"update failed: {exc}")


    def install(self, info: dict) -> dict:
        """Download, check and install the newer release from this info dict. Never raises."""
        with self._lock:
            if self.status.get("state") in {"downloading", "verifying", "installing"}:
                return dict(self.status, ok=True)
            latest = str(info.get("latest") or "")
            if not info.get("update_available") or not latest:
                return self._fail("no newer release is available")
            if version_tuple(latest) <= version_tuple(__version__):
                return self._fail("no newer release is available")
            if self._busy():
                self._set("waiting", latest=latest, message=f"v{latest} is out - waiting for the bot to stop", error="")
                return {"ok": False, "busy": True, "state": "waiting", "latest": latest,
                        "error": "the bot is running - stop it first", "message": self.status["message"]}
            picked = pick_asset(info, self.mode)
            if not picked.get("ok"):
                return self._fail(str(picked.get("error") or "the release has no update file"), latest=latest)
            self._set("downloading", latest=latest, message=f"downloading v{latest}...", error="")
        target = updates_dir(self.home) / safe_name(latest)
        result = download_update(info, target, mode=self.mode)
        if not result.get("ok"):
            return self._fail(str(result.get("error") or "download failed"), latest=latest)
        with self._lock:
            self._set("verifying", latest=latest, message=f"checking v{latest}...", error="")
        staging: Path | None = None
        if self.mode == "frozen":
            check = verify_installer(Path(result["path"]))
            if not check.get("ok"):
                Path(result["path"]).unlink(missing_ok=True)
                return self._fail(str(check.get("error") or "bad installer"), latest=latest)
        else:
            program = program_dir(self.home, self.mode)
            prepared = prepare_source_swap(Path(result["path"]), program, latest)
            if not prepared.get("ok"):
                Path(result["path"]).unlink(missing_ok=True)
                return self._fail(str(prepared.get("error") or "bad update zip"), latest=latest)
            staging = Path(prepared["staging"])
        if self._busy():
            self._set("ready", latest=latest, message=f"v{latest} is ready - waiting for the bot to stop", error="")
            return {"ok": False, "busy": True, "state": "ready", "latest": latest,
                    "error": "the bot is running - stop it first", "message": self.status["message"]}
        write_pending(self.home, {"from": __version__, "to": latest, "mode": self.mode,
                                  "asset": result.get("asset", ""), "at": time.time()})
        with self._lock:
            self._set("installing", latest=latest, message=f"installing v{latest} - the app will restart", error="")
        try:
            if self.mode == "frozen":
                helper = write_frozen_helper(self.home, os.getpid(), Path(result["path"]), frozen_app_exe())
                if not helper.get("ok"):
                    raise OSError(helper.get("error") or "could not write the update helper")
                launch_frozen_helper(self.home, Path(helper["script"]))
            else:
                launch_source_helper(self.home, os.getpid(), program_dir(self.home, self.mode), staging,
                                     sys.executable, relaunch_argv())
        except Exception as exc:
            clear_pending(self.home)
            return self._fail(f"could not start the update helper: {exc}", latest=latest)
        self._request_exit()
        return {"ok": True, "state": "installing", "latest": latest,
                "message": self.status["message"], "error": ""}

    def _request_exit(self) -> None:
        hook = self._exit_hook
        if hook is None:
            self._log("update: helper started - close the app to finish the update")
            return

        def run() -> None:
            time.sleep(EXIT_DELAY_S)
            try:
                hook()
            except Exception as exc:
                self._log(f"update: exit hook failed: {exc}")
            if not self._hard_exit:
                return
            time.sleep(EXIT_FALLBACK_S)
            self._log("update: the app did not close by itself - exiting now")
            try:
                self.state.shutdown()
            except Exception:
                pass
            os._exit(0)

        threading.Thread(target=run, name="crkwraith-update-exit", daemon=True).start()
