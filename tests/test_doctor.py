from dataclasses import FrozenInstanceError

import numpy as np
import pytest

from crkwraith import doctor
from crkwraith.adb import AdbError
from crkwraith.cli import build_parser
from crkwraith.config import ActionSpec, Config
from crkwraith.doctor import (
    Check,
    check_adb,
    check_config,
    check_device,
    check_python,
    check_templates,
    format_report,
    has_failures,
    run_checks,
)


def write_config(home, cfg: Config) -> None:
    cfg.save(home / "config" / "crk_config.json")


def touch_templates(home, *names: str) -> None:
    folder = home / "templates"
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / f"{name}.png").write_bytes(b"\x89PNG\r\n\x1a\n")


def cfg_with(*templates: str, **kwargs) -> Config:
    actions = [ActionSpec(name=name, template=name) for name in templates]
    return Config(actions=actions, **kwargs).normalised()


def by_name(rows: list[Check], prefix: str) -> list[Check]:
    return [row for row in rows if row.name.startswith(prefix)]


# -- python ---------------------------------------------------------------


def test_check_python_is_all_ok_on_this_box():
    rows = check_python()
    assert rows, "check_python returned nothing"
    assert all(row.status == "ok" for row in rows), [(r.name, r.status, r.detail) for r in rows]
    assert has_failures(rows) is False
    names = [row.name for row in rows]
    assert "python" in names
    for module in ("cv2", "numpy", "fastapi", "uvicorn"):
        assert f"import {module}" in names, names


# -- config ---------------------------------------------------------------


def test_check_config_missing_file_warns_and_returns_defaults(tmp_path):
    rows, cfg = check_config(tmp_path)
    assert len(rows) == 1
    assert rows[0].status == "warn"
    assert cfg.actions, "expected the default config outline"
    assert any(action.name == "play" for action in cfg.actions)


def test_check_config_valid_file_reports_counts(tmp_path):
    write_config(tmp_path, cfg_with("play", "ok"))
    rows, cfg = check_config(tmp_path)
    assert rows[0].name == "config"
    assert rows[0].status == "ok"
    assert "2 action(s)" in rows[0].detail
    assert "2 enabled" in rows[0].detail
    assert len(cfg.actions) == 2


def test_check_config_corrupt_json_fails(tmp_path):
    path = tmp_path / "config" / "crk_config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json at all", encoding="utf-8")
    rows, cfg = check_config(tmp_path)
    assert rows[0].status == "fail"
    assert "unreadable" in rows[0].detail
    assert rows[0].hint
    assert cfg.actions, "a corrupt config still hands back the default outline"


# -- templates ------------------------------------------------------------


def test_check_templates_missing_reference_fails_and_names_it(tmp_path):
    touch_templates(tmp_path, "play")
    rows = check_templates(tmp_path, cfg_with("play", "ghost"))
    assert rows[0].name == "templates"
    assert rows[0].status == "ok"
    refs = by_name(rows, "template refs")[0]
    assert refs.status == "fail"
    assert "ghost" in refs.detail
    assert "play" not in refs.detail
    assert refs.hint


def test_check_templates_all_present_is_ok(tmp_path):
    touch_templates(tmp_path, "play", "tickets-out")
    rows = check_templates(tmp_path, cfg_with("play", stop_template="tickets-out"))
    assert all(row.status == "ok" for row in rows), [(r.name, r.status, r.detail) for r in rows]
    refs = by_name(rows, "template refs")[0]
    assert "2 referenced" in refs.detail


def test_check_templates_empty_folder_warns(tmp_path):
    (tmp_path / "templates").mkdir()
    rows = check_templates(tmp_path, Config())
    assert rows[0].name == "templates"
    assert rows[0].status == "warn"
    assert "0 PNG(s)" in rows[0].detail
    refs = by_name(rows, "template refs")[0]
    assert refs.status == "warn"


# -- adb ------------------------------------------------------------------


def test_check_adb_when_detection_finds_nothing(monkeypatch):
    monkeypatch.setattr(doctor, "detect_adb", lambda: None)
    rows, resolved = check_adb()
    assert resolved is None
    assert len(rows) == 1
    assert rows[0].name == "adb"
    assert rows[0].status == "fail"
    assert rows[0].hint


def test_check_adb_when_detection_finds_a_real_file(tmp_path, monkeypatch):
    adb = tmp_path / "adb.exe"
    adb.write_bytes(b"MZ")
    monkeypatch.setattr(doctor, "detect_adb", lambda: str(adb))
    rows, resolved = check_adb()
    assert resolved == str(adb)
    assert rows[0].status == "ok"
    assert rows[0].detail == str(adb)


def test_check_adb_explicit_missing_path_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor, "detect_adb", lambda: str(tmp_path / "adb.exe"))
    rows, resolved = check_adb(str(tmp_path / "nope" / "adb.exe"))
    assert resolved is None
    assert rows[0].status == "fail"
    assert "not a file" in rows[0].detail


# -- device ---------------------------------------------------------------


class FakeDevice:
    """Stands in for crkwraith.adb.Device with the surface doctor touches."""

    def __init__(self, *, width=640, height=360, package=None, connect_error=None) -> None:
        self.size = (width, height)
        self.serial = "127.0.0.1:16384"
        self.package = package
        self.connect_error = connect_error
        self.captures = 0

    def connect(self):
        if self.connect_error is not None:
            raise self.connect_error
        return self.size

    def capture(self, fast: bool = False) -> np.ndarray:
        self.captures += 1
        return np.zeros((self.size[1], self.size[0], 3), dtype=np.uint8)

    def foreground_package(self):
        return self.package


def install_device(monkeypatch, fake: FakeDevice) -> None:
    monkeypatch.setattr(doctor, "Device", lambda adb_path, port: fake)


def test_check_device_connect_failure_is_a_fail_row_not_a_crash(monkeypatch):
    install_device(monkeypatch, FakeDevice(connect_error=AdbError("emulator at 127.0.0.1:16384 is not answering")))
    rows, device = check_device("adb.exe", 16384, Config())
    assert device is None
    assert len(rows) == 1
    assert rows[0].name == "emulator"
    assert rows[0].status == "fail"
    assert "not answering" in rows[0].detail
    assert rows[0].hint


def test_check_device_happy_path_without_focus_gate(monkeypatch):
    install_device(monkeypatch, FakeDevice())
    rows, device = check_device("adb.exe", 16384, Config())
    assert device is not None
    assert all(row.status == "ok" for row in rows), [(r.name, r.status, r.detail) for r in rows]
    emulator = by_name(rows, "emulator")[0]
    assert "640x360" in emulator.detail
    capture = by_name(rows, "capture")[0]
    assert "640x360" in capture.detail
    assert not by_name(rows, "focus"), "no focus row expected when require_package is empty"


def test_check_device_warns_when_the_wrong_package_is_in_front(monkeypatch):
    install_device(monkeypatch, FakeDevice(package="com.android.launcher3"))
    cfg = cfg_with("play", require_package="com.devsisters.ck")
    rows, _ = check_device("adb.exe", 16384, cfg)
    focus = by_name(rows, "focus")[0]
    assert focus.status == "warn"
    assert "com.android.launcher3" in focus.detail
    assert "com.devsisters.ck" in focus.detail
    assert focus.hint


def test_check_device_ok_focus_row_when_the_right_package_is_in_front(monkeypatch):
    install_device(monkeypatch, FakeDevice(package="com.devsisters.ck"))
    cfg = cfg_with("play", require_package="com.devsisters.ck")
    rows, _ = check_device("adb.exe", 16384, cfg)
    focus = by_name(rows, "focus")[0]
    assert focus.status == "ok"
    assert focus.detail == "com.devsisters.ck"
    assert focus.hint == ""


# -- run_checks / report --------------------------------------------------


def test_run_checks_without_adb_reports_a_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor, "detect_adb", lambda: None)
    rows = run_checks(tmp_path)
    assert has_failures(rows) is True
    adb_rows = by_name(rows, "adb")
    assert adb_rows and adb_rows[0].status == "fail"
    names = [row.name for row in rows]
    assert "python" in names
    assert "config" in names
    assert "templates" in names


def test_run_checks_clean_when_everything_is_wired(tmp_path, monkeypatch):
    write_config(tmp_path, cfg_with("play"))
    touch_templates(tmp_path, "play")
    adb = tmp_path / "adb.exe"
    adb.write_bytes(b"MZ")
    monkeypatch.setattr(doctor, "detect_adb", lambda: str(adb))
    install_device(monkeypatch, FakeDevice())
    rows = run_checks(tmp_path, port=16400)
    assert has_failures(rows) is False, [(r.name, r.status, r.detail) for r in rows]


def test_run_checks_probe_device_false_never_builds_a_device(tmp_path, monkeypatch):
    adb = tmp_path / "adb.exe"
    adb.write_bytes(b"MZ")
    monkeypatch.setattr(doctor, "detect_adb", lambda: str(adb))

    def boom(*args, **kwargs):
        raise AssertionError("Device must not be constructed when probe_device=False")

    monkeypatch.setattr(doctor, "Device", boom)
    rows = run_checks(tmp_path, port=16400, probe_device=False)
    names = [row.name for row in rows]
    assert "emulator" not in names
    assert by_name(rows, "adb")[0].status == "ok"
    assert "python" in names


def test_run_checks_probe_device_true_probes_the_emulator(tmp_path, monkeypatch):
    adb = tmp_path / "adb.exe"
    adb.write_bytes(b"MZ")
    monkeypatch.setattr(doctor, "detect_adb", lambda: str(adb))
    install_device(monkeypatch, FakeDevice(connect_error=AdbError("emulator at 127.0.0.1:16400 is not answering")))

    rows = run_checks(tmp_path, port=16400, probe_device=True)
    emulator = by_name(rows, "emulator")
    assert emulator, [row.name for row in rows]
    assert emulator[0].status == "fail"
    assert "not answering" in emulator[0].detail


def test_format_report_prints_every_check_and_failure_hints():
    checks = [
        Check("python", "ok", "3.14.0"),
        Check("adb", "fail", "adb.exe not found", "set CRK_WRAITH_ADB or install MuMu Player 12"),
        Check("templates", "warn", "0 PNG(s)", "capture crops in the dashboard Templates tab"),
    ]
    report = format_report(checks, 16384)
    assert report.isascii(), report
    assert "-" in report and "\u2014" not in report
    for check in checks:
        assert check.name in report, check.name
    assert "-> set CRK_WRAITH_ADB or install MuMu Player 12" in report
    assert "-> capture crops in the dashboard Templates tab" in report
    assert "[FAIL]" in report and "[warn]" in report and "[ok  ]" in report
    assert "16384" in report


def test_has_failures_detects_fail_rows_only():
    assert has_failures([Check("a", "ok", ""), Check("b", "warn", "")]) is False
    assert has_failures([Check("a", "ok", ""), Check("b", "fail", "boom")]) is True
    assert has_failures([]) is False


# -- cli flags ------------------------------------------------------------


def test_cli_parser_accepts_doctor_and_adb_flags():
    args = build_parser().parse_args(["--doctor", "--adb", "x"])
    assert args.doctor is True
    assert args.adb == "x"


def test_cli_parser_defaults_doctor_off_and_adb_none():
    args = build_parser().parse_args([])
    assert args.doctor is False
    assert args.adb is None


@pytest.mark.parametrize("status", ["ok", "warn", "fail"])
def test_check_is_a_frozen_value(status):
    check = Check("name", status, "detail", "hint")
    assert (check.name, check.status, check.detail, check.hint) == ("name", status, "detail", "hint")
    with pytest.raises(FrozenInstanceError):
        check.status = "ok"


def test_cli_doctor_uses_adb_port_and_returns_one_on_failure(tmp_path, capsys):
    from crkwraith.cli import build_parser, main

    args = build_parser().parse_args(["--doctor", "--adb-port", "16416"])
    assert args.doctor is True
    assert args.adb_port == 16416

    missing_adb = tmp_path / "nope-adb.exe"
    code = main(["--doctor", "--home", str(tmp_path), "--adb", str(missing_adb), "--adb-port", "16416"])
    out = capsys.readouterr().out
    assert code == 1
    assert "MuMu adb port 16416" in out
    assert "not a file" in out


def test_cli_parser_accepts_profile_flag():
    args = build_parser().parse_args(["--profile", "farm"])
    assert args.profile == "farm"


def test_cli_parser_defaults_profile_none():
    assert build_parser().parse_args([]).profile is None


def test_check_templates_counts_the_quiet_template_and_min_python_matches_pyproject(tmp_path):
    from crkwraith import doctor

    touch_templates(tmp_path, "play")
    rows = check_templates(tmp_path, cfg_with("play", quiet_template="battle"))
    refs = by_name(rows, "template refs")[0]
    assert refs.status == "fail" and "battle" in refs.detail
    assert doctor.MIN_PYTHON == (3, 11)
