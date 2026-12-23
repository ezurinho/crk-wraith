"""crk-wraith 1.76.0 desktop shell, Inno Setup installer and release workflow."""

from __future__ import annotations

from pathlib import Path

from crkwraith import __version__
from crkwraith import desktop
from crkwraith.cli import build_parser

ROOT = Path(__file__).resolve().parent.parent


def _ver(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def test_version_is_1_76_0():
    assert _ver(__version__) >= _ver("1.76.0")


def test_desktop_flag_exists():
    args = build_parser().parse_args(["--desktop"])
    assert args.desktop is True
    assert build_parser().parse_args([]).desktop is False


def test_desktop_window_defaults():
    assert desktop.APP_TITLE == "CRK Wraith"
    assert desktop.WINDOW_SIZE[0] >= 1200 and desktop.MIN_SIZE[0] >= 900
    assert desktop.BG.startswith("#")


def test_local_server_uses_an_ephemeral_port():
    first, second = desktop.free_port(), desktop.free_port()
    assert 1024 <= first < 65536 and 1024 <= second < 65536
    assert desktop.wait_for_port(first, timeout=0.2) is False   # nothing listening yet


def test_desktop_mode_does_not_open_a_browser(monkeypatch):
    src = (ROOT / "crkwraith" / "desktop.py").read_text(encoding="utf-8")
    assert "webbrowser" not in src
    assert "webview.create_window" in src
    assert "webview.start" in src
    cli = (ROOT / "crkwraith" / "cli.py").read_text(encoding="utf-8")
    assert "run_desktop(state)" in cli
    assert "if not args.no_browser:" in cli   # the browser path only runs outside desktop mode


def test_desktop_module_reports_missing_webview(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "webview":
            raise ImportError("no webview")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    try:
        desktop.run_desktop(object())
    except RuntimeError as exc:
        assert "pywebview" in str(exc)
    else:
        raise AssertionError("missing pywebview must raise a clear error")


def test_seed_home_fills_missing_files_only(tmp_path, monkeypatch):
    bundle = tmp_path / "bundle"
    (bundle / "config").mkdir(parents=True)
    (bundle / "config" / "crk_config.json").write_text('{"secret": 1}', encoding="utf-8")
    (bundle / "config" / "profiles.json").write_text('{"a": 1}', encoding="utf-8")
    (bundle / "presets").mkdir()
    (bundle / "presets" / "daily.json").write_text('{"b": 2}', encoding="utf-8")
    home = tmp_path / "home"
    (home / "presets").mkdir(parents=True)
    (home / "presets" / "daily.json").write_text('{"mine": true}', encoding="utf-8")
    monkeypatch.setattr(desktop, "bundle_root", lambda: bundle)
    copied = desktop.seed_home(home)
    assert any(name.endswith("profiles.json") for name in copied)
    assert not any(name.endswith("crk_config.json") for name in copied)   # user config is never seeded over
    assert (home / "presets" / "daily.json").read_text(encoding="utf-8") == '{"mine": true}'   # existing file kept
    assert not any(name.endswith("daily.json") for name in copied)


def test_data_home_is_outside_the_program_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(desktop, "frozen", lambda: True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    home = desktop.data_home()
    assert home == tmp_path / "Local" / "crk-wraith"
    assert "Programs" not in str(home)


def test_installer_script_is_english_per_user_and_keeps_data():
    iss = (ROOT / "installer" / "CRK-Wraith.iss").read_text(encoding="utf-8")
    assert 'Name: "english"; MessagesFile: "compiler:Default.isl"' in iss
    assert "PrivilegesRequired=lowest" in iss
    assert "DefaultDirName={localappdata}\\Programs\\CRK Wraith" in iss
    assert "OutputBaseFilename=CRK-Wraith-Setup-{#MyAppVersion}" in iss
    assert "UninstallDisplayIcon={app}\\CRK Wraith.exe" in iss
    assert "{autoprograms}\\CRK Wraith" in iss and "{autodesktop}\\CRK Wraith" in iss
    assert "CRK Wraith.exe" in iss
    assert "[UninstallDelete]" not in iss          # user data in %LOCALAPPDATA%\crk-wraith is never deleted
    for spanish in ("Inicio", "Archivos", "Desinstalar", "Programas"):
        assert spanish not in iss


def test_build_scripts_exist_and_use_hidden_compiler():
    exe = (ROOT / "scripts" / "build_exe.py").read_text(encoding="utf-8")
    inst = (ROOT / "scripts" / "build_installer.py").read_text(encoding="utf-8")
    assert "--onedir" in exe and "--windowed" in exe and "webview" in exe
    assert "--add-data" in exe and "'web'" in exe and "'config'" in exe
    assert "ISCC.exe" in inst and "CREATE_NO_WINDOW" in inst
    assert 'CRK-Wraith-Setup-{__version__}.exe' in inst


def test_windows_release_workflow_builds_and_verifies_the_setup():
    wf = (ROOT / ".github" / "workflows" / "windows-release.yml").read_text(encoding="utf-8")
    assert "Inno Setup 6/ISCC.exe" in wf
    assert "python scripts/build_exe.py" in wf
    assert "python scripts/build_installer.py" in wf
    assert "gh release upload $tag $setup dist/SHA256SUMS.txt" in wf
    assert "does not match" in wf


def test_installed_binary_is_the_windowed_entry():
    exe = (ROOT / "scripts" / "build_exe.py").read_text(encoding="utf-8")
    assert "from crkwraith.desktop import main" in exe
    assert "--windowed" in exe


def test_desktop_reports_a_webview_start_failure(monkeypatch, tmp_path, capsys):
    import sys
    import types

    from crkwraith.state import AppState

    class FakeWindow:
        def __init__(self):
            self.destroyed = False

        def destroy(self):
            self.destroyed = True

    window = FakeWindow()

    class FakeServer:
        url = "http://127.0.0.1:1/"

        def __init__(self, app):
            self.stopped = False

        def start(self):
            return True

        def stop(self):
            self.stopped = True

    def fake_start():
        raise RuntimeError("WebView2 runtime missing")

    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace(
        create_window=lambda *a, **k: window, start=fake_start))
    monkeypatch.setattr(desktop, "LocalServer", FakeServer)
    state = AppState(tmp_path, demo=True)
    try:
        code = desktop.run_desktop(state)
    finally:
        state.shutdown()
    assert code == 1
    assert window.destroyed is True
    assert "WebView2 runtime missing" in capsys.readouterr().err
    assert any("desktop window failed" in ev["text"] for ev in state.log.since(0)[1])
