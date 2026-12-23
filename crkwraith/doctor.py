"""Environment diagnostics: `python -m crkwraith --doctor` tells you what is wired and what is not."""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from pathlib import Path

from . import mumu
from .adb import DEFAULT_PORT, AdbError, Device, detect_adb
from .config import Config, default_config

MIN_PYTHON = (3, 11)
CAPTURE_WARN_MS = 900.0      # a screencap this slow will cap the tick rate below ~1 fps


@dataclass(frozen=True)
class Check:
    name: str
    status: str          # "ok" | "warn" | "fail"
    detail: str
    hint: str = ""


def check_python() -> list[Check]:
    rows: list[Check] = []
    version = sys.version_info[:3]
    if version >= MIN_PYTHON:
        rows.append(Check("python", "ok", ".".join(str(part) for part in version)))
    else:
        rows.append(Check("python", "fail", ".".join(str(part) for part in version),
                          f"need python {'.'.join(str(p) for p in MIN_PYTHON)} or newer"))
    for module in ("cv2", "numpy", "fastapi", "uvicorn"):
        try:
            __import__(module)
        except Exception as exc:
            rows.append(Check(f"import {module}", "fail", f"{type(exc).__name__}: {exc}",
                              "pip install -r requirements.txt"))
        else:
            rows.append(Check(f"import {module}", "ok", "importable"))
    return rows


def check_config(home: Path) -> tuple[list[Check], Config]:
    path = Path(home) / "config" / "crk_config.json"
    rows: list[Check] = []
    if path.is_dir():
        rows.append(Check("config", "fail", f"{path} is a directory", "delete or rename it"))
        return rows, default_config()
    if not path.is_file():
        rows.append(Check("config", "warn", "no config yet - defaults apply",
                          "the dashboard writes it on the first Save"))
        return rows, default_config()
    try:
        cfg = Config.load(path)
    except (ValueError, OSError, TypeError) as exc:
        rows.append(Check("config", "fail", f"unreadable: {exc}", "fix or delete config/crk_config.json"))
        return rows, default_config()
    enabled = sum(1 for action in cfg.actions if action.enabled)
    if cfg.actions:
        rows.append(Check("config", "ok",
                          f"{len(cfg.actions)} action(s), {enabled} enabled, confidence {cfg.confidence}"))
    else:
        rows.append(Check("config", "warn", "no actions configured",
                          "Actions → add one, or import presets/crk-farm.json"))
    if cfg.stop_template:
        rows.append(Check("config stop template", "ok", cfg.stop_template))
    return rows, cfg


def check_templates(home: Path, cfg: Config) -> list[Check]:
    folder = Path(home) / "templates"
    files = sorted(p.stem for p in folder.glob("*.png")) if folder.is_dir() else []
    rows = [Check("templates", "ok" if files else "warn", f"{len(files)} PNG(s) in {folder}",
                  "" if files else "capture crops in the dashboard Templates tab")]
    referenced = {a.template for a in cfg.actions if a.enabled and a.template}
    referenced |= {a.gate_template for a in cfg.actions if a.enabled and a.gate_template}
    if cfg.stop_template:
        referenced.add(cfg.stop_template)
    if cfg.quiet_template:
        referenced.add(cfg.quiet_template)
    missing = sorted(referenced - set(files))
    if not referenced:
        rows.append(Check("template refs", "warn", "no enabled action references a template"))
    elif not missing:
        rows.append(Check("template refs", "ok", f"{len(referenced)} referenced, all present"))
    else:
        rows.append(Check("template refs", "fail", f"missing: {', '.join(missing)}",
                          "capture those crops in the dashboard Templates tab"))
    return rows


def check_adb(adb_path: str | None = None) -> tuple[list[Check], str | None]:
    rows: list[Check] = []
    path = adb_path or detect_adb()
    if path is None:
        rows.append(Check("adb", "fail", "adb.exe not found",
                          "set CRK_WRAITH_ADB or install MuMu Player 12"))
        return rows, None
    if not Path(path).is_file():
        rows.append(Check("adb", "fail", f"not a file: {path}", "set CRK_WRAITH_ADB to the MuMu adb.exe"))
        return rows, None
    rows.append(Check("adb", "ok", path))
    return rows, path


def check_mumu() -> list[Check]:
    path = mumu.find_manager()
    if not path:
        return [Check("mumu", "warn", "MuMuManager not found",
                      "find MuMu needs MuMu Player 12 (4.0.0+) or set CRK_WRAITH_MUMU_MANAGER")]
    return [Check("mumu", "ok", f"MuMuManager at {path}")]


def check_device(adb_path: str, port: int, cfg: Config) -> tuple[list[Check], Device | None]:
    device = Device(adb_path, port)
    rows: list[Check] = []
    try:
        width, height = device.connect()
    except AdbError as exc:
        rows.append(Check("emulator", "fail", str(exc),
                          "start MuMu Player 12 and open Cookie Run Kingdom, then retry"))
        return rows, None
    rows.append(Check("emulator", "ok", f"{device.serial} answering, screen {width}x{height}"))
    try:
        started = time.monotonic()
        image = device.capture(fast=True)
        elapsed_ms = (time.monotonic() - started) * 1000.0
        rows.append(Check("capture", "ok" if elapsed_ms < CAPTURE_WARN_MS else "warn",
                          f"{image.shape[1]}x{image.shape[0]}, {elapsed_ms:.0f} ms (fast raw screencap)",
                          "" if elapsed_ms < CAPTURE_WARN_MS else "slow capture will cap the tick rate"))
    except AdbError as exc:
        rows.append(Check("capture", "fail", str(exc), "test `adb exec-out screencap` by hand"))
    screen_on = getattr(device, "screen_on", None)
    stay_on = getattr(device, "stay_on", None)
    if callable(screen_on):
        try:
            awake = screen_on()
            stay = stay_on() if callable(stay_on) else None
        except Exception as exc:
            rows.append(Check("screen", "warn", f"screen read failed: {type(exc).__name__}: {exc}",
                              "check `adb shell dumpsys power` by hand"))
        else:
            stay_text = "stay on" if stay else "stay off"
            if awake is True:
                rows.append(Check("screen", "ok", f"on \u00b7 {stay_text}"))
            elif awake is False:
                rows.append(Check("screen", "warn", f"off \u00b7 {stay_text}",
                                  "press wake screen in the Device card"))
            else:
                rows.append(Check("screen", "warn", "state unreadable",
                                  "check `adb shell dumpsys power` by hand"))
    version_of = getattr(device, "package_version", None)
    if callable(version_of):
        package = cfg.require_package or "com.devsisters.ck"
        version = version_of(package)
        if version:
            rows.append(Check("game", "ok", f"{package} {version}"))
        else:
            rows.append(Check("game", "warn", f"{package} not installed",
                              "install Cookie Run: Kingdom on the emulator"))
    if cfg.require_package:
        try:
            package = device.foreground_package()
        except Exception as exc:
            rows.append(Check("focus", "warn", f"foreground read failed: {type(exc).__name__}: {exc}",
                              "check `adb shell dumpsys window` by hand"))
            return rows, device
        if package is None:
            rows.append(Check("focus", "warn", "foreground package unreadable",
                              "the focus gate will not pause; check `adb shell dumpsys window`"))
        elif package == cfg.require_package:
            rows.append(Check("focus", "ok", package))
        else:
            rows.append(Check("focus", "warn", f"foreground is {package}, gate waits for {cfg.require_package}",
                              "bring Cookie Run Kingdom to the front"))
    return rows, device


def _guard(name: str, call) -> list[Check]:
    """Run one check group; an unexpected failure becomes a row instead of a traceback."""
    try:
        return call()
    except Exception as exc:
        return [Check(name, "fail", f"{type(exc).__name__}: {exc}", "run with an adb shell to see the full error")]


def run_checks(home: Path, port: int = DEFAULT_PORT, adb_path: str | None = None,
               probe_device: bool = True) -> list[Check]:
    """Full diagnostic sweep. Never raises: every problem becomes a row."""
    rows = _guard("python", check_python)
    cfg_box: list[Config] = [default_config()]

    def _config() -> list[Check]:
        cfg_rows, cfg = check_config(home)
        cfg_box[0] = cfg
        return cfg_rows

    rows.extend(_guard("config", _config))
    cfg = cfg_box[0]
    rows.extend(_guard("templates", lambda: check_templates(home, cfg)))
    adb_box: list[str] = []

    def _adb() -> list[Check]:
        adb_rows, resolved = check_adb(adb_path)
        if resolved:
            adb_box.append(resolved)
        return adb_rows

    rows.extend(_guard("adb", _adb))
    rows.extend(_guard("mumu", check_mumu))
    if adb_box and probe_device:
        rows.extend(_guard("emulator", lambda: check_device(adb_box[0], port, cfg)[0]))
    return rows


def has_failures(checks: list[Check]) -> bool:
    return any(check.status == "fail" for check in checks)


def format_report(checks: list[Check], port: int) -> str:
    width = max((len(check.name) for check in checks), default=8)
    marks = {"ok": "ok  ", "warn": "warn", "fail": "FAIL"}
    lines = [f"CRK Wraith doctor - MuMu adb port {port}"]
    for check in checks:
        line = f"[{marks.get(check.status, check.status)}] {check.name.ljust(width)}  {check.detail}"
        lines.append(line)
        if check.hint and check.status != "ok":
            lines.append(f"{' ' * (width + 9)}-> {check.hint}")
    return "\n".join(lines)
