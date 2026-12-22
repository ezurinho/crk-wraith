"""crk-wraith 1.86.0: real auto-update with SHA-256 checks, source swap, installer helper and rollback."""
from __future__ import annotations

import hashlib
import http.server
import io
import json
import os
import shutil
import socketserver
import threading
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from crkwraith import __version__
from crkwraith import changelog as cl
from crkwraith import updater as up
from crkwraith import updater_helper
from crkwraith.changelog import BUNDLED
from crkwraith.server import create_app
from crkwraith.state import AppState

ROOT = Path(__file__).resolve().parent.parent


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _zip_bytes(version: str = "9.9.9", extra: dict | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("crkwraith/__init__.py", f'"""x"""\n\n__version__ = "{version}"\n')
        zf.writestr("crkwraith/newmod.py", "VALUE = 1\n")
        zf.writestr("run.py", "print('run')\n")
        zf.writestr("web/index.html", "<!doctype html><title>new</title>\n")
        for name, data in (extra or {}).items():
            zf.writestr(name, data)
    return buf.getvalue()


class _Server:
    """Tiny local HTTP file server for offline download checks."""

    def __init__(self, files: dict[str, bytes] | None = None):
        self.files = dict(files or {})

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def do_GET(self):
                body = self.server.files.get(self.path.lstrip("/"))
                if body is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
        self.httpd.files = self.files
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/"

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def _source_info(server: _Server, payload: bytes, version: str = "9.9.9", *, digest: str | None = None,
                 size: int | None = None, sum_digest: str | None = None) -> dict:
    name = f"crk-wraith-{version}.zip"
    sha = _sha(payload)
    server.files[name] = payload
    server.files["SHA256SUMS-crk.txt"] = f"{sum_digest or sha}  {name}\n".encode()
    return {
        "update_available": True, "latest": version,
        "download_url": server.base + name, "checksum_url": server.base + "SHA256SUMS-crk.txt",
        "asset": name, "size": len(payload) if size is None else size,
        "digest": ("sha256:" + sha) if digest is None else digest,
    }


def _installer_info(server: _Server, version: str = "9.9.9", payload: bytes | None = None) -> dict:
    payload = payload if payload is not None else (b"MZ" + b"\0" * (1024 * 1024))
    name = f"CRK-Wraith-Setup-{version}.exe"
    sha = _sha(payload)
    server.files[name] = payload
    server.files["SHA256SUMS.txt"] = f"{sha}  {name}\n".encode()
    return {
        "update_available": True, "latest": version,
        "installer_url": server.base + name, "installer_checksum_url": server.base + "SHA256SUMS.txt",
        "installer_asset": name, "installer_size": len(payload), "installer_digest": "sha256:" + sha,
    }


class _FakeLog:
    def __init__(self):
        self.lines: list[str] = []

    def info(self, text):
        self.lines.append(str(text))

    def warn(self, text):
        self.lines.append(str(text))


class _FakeEngine:
    def __init__(self, running: bool = False):
        self.running = running


class _FakeFullAuto:
    def __init__(self, active: bool = False):
        self.active = active

    def status(self):
        return {"active": self.active}


class _FakeState:
    def __init__(self, home: Path, *, running: bool = False, active: bool = False):
        self.home = Path(home)
        self.log = _FakeLog()
        self.engine = _FakeEngine(running)
        self.fullauto = _FakeFullAuto(active)


class _FakeProc:
    def __init__(self, code=None):
        self.code = code

    def poll(self):
        return self.code


def _old_program(tmp: Path) -> Path:
    program = tmp / "crk-wraith"
    (program / "crkwraith").mkdir(parents=True)
    (program / "crkwraith" / "__init__.py").write_text('__version__ = "1.0.0"\n', encoding="utf-8")
    (program / "crkwraith" / "oldmod.py").write_text("OLD = 1\n", encoding="utf-8")
    (program / "web").mkdir()
    (program / "web" / "index.html").write_text("old page\n", encoding="utf-8")
    (program / "config").mkdir()
    (program / "config" / "crk_config.json").write_text('{"full_auto_daily_rounds": 3}', encoding="utf-8")
    (program / "templates").mkdir()
    (program / "templates" / "play.png").write_bytes(b"png bytes")
    (program / "reports").mkdir()
    (program / "reports" / "runs.jsonl").write_text('{"taps": 5}\n', encoding="utf-8")
    (program / "profiles").mkdir()
    (program / "profiles" / "farm.json").write_text('{"name": "farm"}', encoding="utf-8")
    (program / ".venv" / "Scripts").mkdir(parents=True)
    (program / ".venv" / "Scripts" / "python.exe").write_bytes(b"fake python")
    (program / ".git").mkdir()
    (program / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (program / "tests").mkdir()
    (program / "tests" / "test_old.py").write_text("def test_old(): pass\n", encoding="utf-8")
    return program



def test_release_assets_carry_size_and_digest(monkeypatch):
    base_url = "https://github.com/ezurinho/crk-wraith/releases/download/v9.8.7/"
    zip_sha = "a" * 64
    exe_sha = "b" * 64
    payload = {
        "tag_name": "v9.8.7",
        "html_url": "https://github.com/ezurinho/crk-wraith/releases/tag/v9.8.7",
        "assets": [
            {"name": "SHA256SUMS.txt", "browser_download_url": base_url + "SHA256SUMS.txt"},
            {"name": "CRK-Wraith-Setup-9.8.7.exe", "browser_download_url": base_url + "CRK-Wraith-Setup-9.8.7.exe",
             "size": 56040998, "digest": "sha256:" + exe_sha},
            {"name": "crk-wraith-9.8.7.zip", "browser_download_url": base_url + "crk-wraith-9.8.7.zip",
             "size": 2949254, "digest": "sha256:" + zip_sha},
            {"name": "SHA256SUMS-crk.txt", "browser_download_url": base_url + "SHA256SUMS-crk.txt"},
        ],
    }
    picked = cl._release_assets(payload, "9.8.7")
    assert picked["size"] == 2949254 and picked["digest"] == zip_sha
    assert picked["installer_size"] == 56040998 and picked["installer_digest"] == exe_sha

    class Fake(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(cl.urllib.request, "urlopen", lambda *_a, **_k: Fake(json.dumps(payload).encode()))
    cl.clear_update_cache()
    info = cl.update_info(check=True)
    assert info["size"] == 2949254 and info["digest"] == zip_sha
    assert info["installer_size"] == 56040998 and info["installer_digest"] == exe_sha
    assert info["checksum_url"].endswith("SHA256SUMS-crk.txt")
    assert info["installer_checksum_url"].endswith("SHA256SUMS.txt")
    cl.clear_update_cache()


def test_parse_digest_and_allowed_urls():
    good = "0123456789abcdef" * 4
    assert cl.parse_digest("sha256:" + good) == good
    assert cl.parse_digest(good.upper()) == good
    assert cl.parse_digest("md5:abc") == ""
    assert cl.parse_digest("") == ""
    assert cl.is_allowed_url("https://github.com/ezurinho/crk-wraith/releases/download/v1/x.zip")
    assert cl.is_allowed_url("https://objects.githubusercontent.com/x")
    assert cl.is_allowed_url("http://127.0.0.1:8791/x")
    assert not cl.is_allowed_url("http://github.com/ezurinho/crk-wraith/x.zip")
    assert not cl.is_allowed_url("https://evil.example/x.zip")
    assert not cl.is_allowed_url("ftp://github.com/x.zip")
    assert not cl.is_allowed_url("")



def test_pick_asset_uses_installer_for_frozen_and_zip_for_source():
    sha = "c" * 64
    info = {
        "update_available": True, "latest": "9.9.9",
        "download_url": "https://github.com/ezurinho/crk-wraith/releases/download/v9.9.9/crk-wraith-9.9.9.zip",
        "checksum_url": "https://github.com/ezurinho/crk-wraith/releases/download/v9.9.9/SHA256SUMS-crk.txt",
        "asset": "crk-wraith-9.9.9.zip", "size": 123, "digest": "sha256:" + sha,
        "installer_url": "https://github.com/ezurinho/crk-wraith/releases/download/v9.9.9/CRK-Wraith-Setup-9.9.9.exe",
        "installer_checksum_url": "https://github.com/ezurinho/crk-wraith/releases/download/v9.9.9/SHA256SUMS.txt",
        "installer_asset": "CRK-Wraith-Setup-9.9.9.exe", "installer_size": 456, "installer_digest": "sha256:" + sha,
    }
    src = up.pick_asset(info, "source")
    assert src["ok"] and src["kind"] == "source" and src["asset"].endswith(".zip")
    assert src["digest"] == sha and src["size"] == 123
    frz = up.pick_asset(info, "frozen")
    assert frz["ok"] and frz["kind"] == "installer" and frz["asset"].endswith(".exe")
    assert frz["size"] == 456
    missing = dict(info, installer_checksum_url="")
    assert up.pick_asset(missing, "frozen")["ok"] is False
    assert "checksum" in up.pick_asset(missing, "frozen")["error"]
    assert up.pick_asset(dict(info, update_available=False), "source")["ok"] is False
    assert up.pick_asset(dict(info, latest=__version__), "source")["ok"] is False
    assert up.pick_asset(dict(info, digest="not-a-digest"), "source")["ok"] is False
    assert up.pick_asset(dict(info, download_url="http://evil.example/x.zip"), "source")["ok"] is False


def test_verify_source_zip_checks_version_files_and_paths(tmp_path):
    good = tmp_path / "good.zip"
    good.write_bytes(_zip_bytes("9.9.9"))
    assert up.verify_source_zip(good, "9.9.9")["ok"] is True
    bad_version = up.verify_source_zip(good, "9.9.8")
    assert bad_version["ok"] is False and "9.9.9" in bad_version["error"]
    wrong = tmp_path / "wrong.zip"
    wrong.write_bytes(_zip_bytes("1.0.0"))
    assert up.verify_source_zip(wrong, "9.9.9")["ok"] is False

    no_app = tmp_path / "noapp.zip"
    with zipfile.ZipFile(no_app, "w") as zf:
        zf.writestr("readme.txt", "hi")
    assert up.verify_source_zip(no_app, "9.9.9")["ok"] is False

    slip = tmp_path / "slip.zip"
    slip.write_bytes(_zip_bytes("9.9.9", {"../evil.txt": "bad", "ok.txt": "fine"}))
    result = up.verify_source_zip(slip, "9.9.9")
    assert result["ok"] is False and "unsafe" in result["error"]

    broken = tmp_path / "broken.zip"
    broken.write_bytes(b"not a zip")
    assert up.verify_source_zip(broken, "9.9.9")["ok"] is False
    assert up.safe_zip_member("crkwraith/__init__.py") is True
    assert up.safe_zip_member("../x") is False
    assert up.safe_zip_member("C:/x") is False
    assert up.safe_zip_member("a\\b") is False
    assert up.safe_zip_member("/abs") is False



def test_verify_installer_checks_header_and_size(tmp_path):
    small = tmp_path / "small.exe"
    small.write_bytes(b"MZ" + b"\0" * 10)
    assert up.verify_installer(small)["ok"] is False
    assert "too small" in up.verify_installer(small)["error"]
    not_exe = tmp_path / "fake.exe"
    not_exe.write_bytes(b"XX" + b"\0" * (1024 * 1024))
    result = up.verify_installer(not_exe)
    assert result["ok"] is False and "Windows program" in result["error"]
    good = tmp_path / "good.exe"
    good.write_bytes(b"MZ" + b"\0" * (1024 * 1024))
    assert up.verify_installer(good)["ok"] is True
    assert up.verify_installer(tmp_path / "missing.exe")["ok"] is False


def test_download_and_verify_checks_url_digest_size_and_cap(tmp_path):
    payload = b"update bytes " * 100
    sha = _sha(payload)
    name = "crk-wraith-9.9.9.zip"
    server = _Server({name: payload, "SHA256SUMS-crk.txt": f"{sha}  {name}\n".encode()})
    try:
        bad_url = tmp_path / "u"
        assert cl.download_and_verify("http://example.com/x.zip", server.base + "SHA256SUMS-crk.txt", bad_url)["ok"] is False
        ok = cl.download_and_verify(server.base + name, server.base + "SHA256SUMS-crk.txt", tmp_path / "a",
                                    expected_sha256="sha256:" + sha, expected_size=len(payload))
        assert ok["ok"] is True and ok["sha256"] == sha and ok["bytes"] == len(payload)

        wrong_digest = cl.download_and_verify(server.base + name, server.base + "SHA256SUMS-crk.txt", tmp_path / "b",
                                              expected_sha256="sha256:" + ("0" * 64))
        assert wrong_digest["ok"] is False and "do not match" in wrong_digest["error"]
        assert not (tmp_path / "b" / name).exists()

        wrong_size = cl.download_and_verify(server.base + name, server.base + "SHA256SUMS-crk.txt", tmp_path / "c",
                                            expected_size=len(payload) + 1)
        assert wrong_size["ok"] is False and "size mismatch" in wrong_size["error"]
        assert not (tmp_path / "c" / name).exists()

        bad_digest = cl.download_and_verify(server.base + name, server.base + "SHA256SUMS-crk.txt", tmp_path / "d",
                                            expected_sha256="md5:abc")
        assert bad_digest["ok"] is False and "digest" in bad_digest["error"]

        too_big = cl.download_and_verify(server.base + name, server.base + "SHA256SUMS-crk.txt", tmp_path / "e",
                                         max_bytes=10)
        assert too_big["ok"] is False and "big" in too_big["error"]
        assert not (tmp_path / "e" / name).exists()

        server.files["SHA256SUMS-crk.txt"] = b"nothing here\n"
        no_line = cl.download_and_verify(server.base + name, server.base + "SHA256SUMS-crk.txt", tmp_path / "f")
        assert no_line["ok"] is False and "no line" in no_line["error"]
    finally:
        server.close()


def test_download_update_checks_the_zip_version_and_keeps_only_good_files(tmp_path):
    payload = _zip_bytes("9.9.9")
    server = _Server()
    try:
        info = _source_info(server, payload)
        good = up.download_update(info, tmp_path / "dl", mode="source")
        assert good["ok"] is True and good["latest"] == "9.9.9" and good["kind"] == "source"
        assert Path(good["path"]).is_file() and good["sha256"] == _sha(payload)

        wrong_zip = _zip_bytes("1.0.0")
        bad_info = _source_info(server, wrong_zip)
        bad = up.download_update(bad_info, tmp_path / "dl2", mode="source")
        assert bad["ok"] is False and "version 1.0.0" in bad["error"]
        assert not (tmp_path / "dl2" / bad["asset"]).exists(), "a wrong-version zip is deleted"

        tampered_info = _source_info(server, payload, sum_digest="0" * 64)
        tampered = up.download_update(tampered_info, tmp_path / "dl3", mode="source")
        assert tampered["ok"] is False and "do not match" in tampered["error"].lower()
    finally:
        server.close()


def test_download_update_frozen_uses_the_setup_exe(tmp_path):
    server = _Server()
    try:
        info = _installer_info(server)
        result = up.download_update(info, tmp_path / "dl", mode="frozen")
        assert result["ok"] is True and result["kind"] == "installer"
        assert result["asset"] == "CRK-Wraith-Setup-9.9.9.exe"
        assert Path(result["path"]).is_file()
    finally:
        server.close()



def test_prepare_and_swap_keep_user_data_venv_and_git(tmp_path):
    program = _old_program(tmp_path)
    archive = tmp_path / "crk-wraith-9.9.9.zip"
    archive.write_bytes(_zip_bytes("9.9.9"))
    prepared = up.prepare_source_swap(archive, program, "9.9.9")
    assert prepared["ok"] is True and prepared["version"] == "9.9.9"
    staging = Path(prepared["staging"])
    assert staging.is_dir() and staging.name.endswith(".new")

    swapped = up.apply_source_swap(program, staging)
    assert swapped["ok"] is True and swapped["moved"] == 3
    assert (program / "crkwraith" / "__init__.py").read_text(encoding="utf-8").strip().endswith('"9.9.9"')
    assert (program / "crkwraith" / "newmod.py").is_file()
    assert not (program / "crkwraith" / "oldmod.py").exists()
    assert (program / "web" / "index.html").read_text(encoding="utf-8").startswith("<!doctype")
    assert (program / "config" / "crk_config.json").read_text(encoding="utf-8") == '{"full_auto_daily_rounds": 3}'
    assert (program / "templates" / "play.png").read_bytes() == b"png bytes"
    assert (program / "reports" / "runs.jsonl").read_text(encoding="utf-8") == '{"taps": 5}\n'
    assert (program / "profiles" / "farm.json").read_text(encoding="utf-8") == '{"name": "farm"}'
    assert (program / ".venv" / "Scripts" / "python.exe").read_bytes() == b"fake python"
    assert (program / ".git" / "HEAD").read_text(encoding="utf-8").startswith("ref:")
    assert (program / "tests" / "test_old.py").is_file()
    backup = program.with_name(program.name + ".old")
    assert backup.is_dir() and (backup / "crkwraith" / "oldmod.py").is_file()
    assert not staging.exists(), "the staging files moved into the program folder"

    up.cleanup_source_swap(program)
    assert not backup.exists() and not staging.exists()
    assert (program / "config" / "crk_config.json").is_file()


def test_apply_source_swap_rolls_back_when_a_move_fails(tmp_path, monkeypatch):
    program = _old_program(tmp_path)
    archive = tmp_path / "crk-wraith-9.9.9.zip"
    archive.write_bytes(_zip_bytes("9.9.9"))
    staging = Path(up.prepare_source_swap(archive, program, "9.9.9")["staging"])
    real_move = shutil.move
    calls = {"n": 0}

    def flaky_move(src, dst, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 4:
            raise OSError("disk full")
        return real_move(src, dst, *args, **kwargs)

    monkeypatch.setattr(up.shutil, "move", flaky_move)
    result = up.apply_source_swap(program, staging)
    assert result["ok"] is False and "swap failed" in result["error"]
    assert (program / "crkwraith" / "__init__.py").read_text(encoding="utf-8").strip().endswith('"1.0.0"')
    assert (program / "crkwraith" / "oldmod.py").is_file()
    assert not (program / "crkwraith" / "newmod.py").exists()
    assert (program / "web" / "index.html").read_text(encoding="utf-8") == "old page\n"
    assert not program.with_name(program.name + ".old").exists(), "the rolled-back backup is removed"
    assert up.restore_source_swap(program)["ok"] is False, "no backup is left, so old files stay safe"
    assert (program / "crkwraith" / "oldmod.py").is_file()


def test_finish_source_update_keeps_old_files_when_a_swap_fails_midway(tmp_path, monkeypatch):
    program = _old_program(tmp_path)
    archive = tmp_path / "crk-wraith-9.9.9.zip"
    archive.write_bytes(_zip_bytes("9.9.9"))
    staging = Path(up.prepare_source_swap(archive, program, "9.9.9")["staging"])
    real_move = shutil.move
    calls = {"n": 0}

    def flaky_move(src, dst, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 4:
            raise OSError("disk full")
        return real_move(src, dst, *args, **kwargs)

    monkeypatch.setattr(up.shutil, "move", flaky_move)
    spawned = []
    notes = []
    result = up.finish_source_update(program, staging, ["python", "run.py"], program, wait_s=0,
                                     spawn=lambda argv, cwd: spawned.append(list(argv)) or _FakeProc(None),
                                     sleep=lambda _s: None, log=notes.append)
    assert result["ok"] is False
    assert len(spawned) == 1
    assert (program / "crkwraith" / "oldmod.py").is_file()
    assert (program / "web" / "index.html").read_text(encoding="utf-8") == "old page\n"
    assert (program / "config" / "crk_config.json").is_file()
    assert any("old files kept" in line for line in notes)


def test_restore_source_swap_removes_new_only_files_and_puts_old_ones_back(tmp_path):
    program = _old_program(tmp_path)
    archive = tmp_path / "crk-wraith-9.9.9.zip"
    archive.write_bytes(_zip_bytes("9.9.9", {"extra_only_new.txt": "new"}))
    staging = Path(up.prepare_source_swap(archive, program, "9.9.9")["staging"])
    assert up.apply_source_swap(program, staging)["ok"] is True
    assert (program / "extra_only_new.txt").is_file()
    restored = up.restore_source_swap(program)
    assert restored["ok"] is True
    assert not (program / "extra_only_new.txt").exists()
    assert (program / "crkwraith" / "oldmod.py").is_file()
    assert (program / "crkwraith" / "__init__.py").read_text(encoding="utf-8").strip().endswith('"1.0.0"')
    assert (program / "web" / "index.html").read_text(encoding="utf-8") == "old page\n"
    assert (program / "config" / "crk_config.json").is_file()
    assert not program.with_name(program.name + ".old").exists()
    assert up.restore_source_swap(program)["ok"] is False



def test_finish_source_update_starts_new_app_and_cleans_backup(tmp_path):
    program = _old_program(tmp_path)
    archive = tmp_path / "crk-wraith-9.9.9.zip"
    archive.write_bytes(_zip_bytes("9.9.9"))
    staging = Path(up.prepare_source_swap(archive, program, "9.9.9")["staging"])
    spawned = []
    notes = []

    def spawn(argv, cwd):
        spawned.append((list(argv), str(cwd)))
        return _FakeProc(None)

    result = up.finish_source_update(program, staging, ["python", "run.py"], program, wait_s=0,
                                     spawn=spawn, sleep=lambda _s: None, log=notes.append)
    assert result["ok"] is True
    assert spawned == [(["python", "run.py"], str(program))]
    assert (program / "crkwraith" / "newmod.py").is_file()
    assert not program.with_name(program.name + ".old").exists()
    assert "update installed" in notes


def test_finish_source_update_rolls_back_when_the_new_app_dies(tmp_path):
    program = _old_program(tmp_path)
    archive = tmp_path / "crk-wraith-9.9.9.zip"
    archive.write_bytes(_zip_bytes("9.9.9"))
    staging = Path(up.prepare_source_swap(archive, program, "9.9.9")["staging"])
    spawned = []
    notes = []
    codes = iter([1, None])

    def spawn(argv, cwd):
        spawned.append(list(argv))
        return _FakeProc(next(codes))

    result = up.finish_source_update(program, staging, ["python", "run.py"], program, wait_s=0,
                                     spawn=spawn, sleep=lambda _s: None, log=notes.append)
    assert result["ok"] is False and "exited with code 1" in result["error"]
    assert len(spawned) == 2, "the old app is started again after the rollback"
    assert (program / "crkwraith" / "oldmod.py").is_file()
    assert not (program / "crkwraith" / "newmod.py").exists()
    assert (program / "web" / "index.html").read_text(encoding="utf-8") == "old page\n"
    assert (program / "config" / "crk_config.json").is_file()
    assert any("rollback done" in line for line in notes)


def test_finish_source_update_rolls_back_when_the_swap_fails(tmp_path):
    program = _old_program(tmp_path)
    spawned = []
    notes = []

    def spawn(argv, cwd):
        spawned.append(list(argv))
        return _FakeProc(None)

    result = up.finish_source_update(program, tmp_path / "missing-staging", ["python", "run.py"], program,
                                     wait_s=0, spawn=spawn, sleep=lambda _s: None, log=notes.append)
    assert result["ok"] is False
    assert len(spawned) == 1, "the old app starts again when the swap fails"
    assert (program / "crkwraith" / "oldmod.py").is_file()
    assert any("update failed" in line for line in notes)


def test_reconcile_boot_cleans_after_a_good_update_and_reports_a_rollback(tmp_path):
    home = tmp_path / "home"
    program = _old_program(tmp_path)
    old_dir = program.with_name(program.name + ".old")
    old_dir.mkdir()
    (old_dir / "x.txt").write_text("old", encoding="utf-8")
    (home / "updates" / "9.9.9").mkdir(parents=True)
    (home / "updates" / "9.9.9" / "crk-wraith-9.9.9.zip").write_bytes(b"zip")
    up.write_pending(home, {"from": "1.0.0", "to": __version__, "mode": "source"})
    result = up.reconcile_boot(home, "source", program)
    assert result["updated"] is True and result["from"] == "1.0.0"
    assert not up.pending_path(home).exists()
    assert not old_dir.exists()
    assert not (home / "updates" / "9.9.9").exists()

    up.write_pending(home, {"from": "1.0.0", "to": "9.9.9", "mode": "source"})
    rolled = up.reconcile_boot(home, "source", program)
    assert rolled["updated"] is False and rolled["rolled_back"] is True and rolled["to"] == "9.9.9"
    assert not up.pending_path(home).exists()
    assert up.reconcile_boot(home, "source", program)["updated"] is False


def test_pid_helpers_and_helper_main(tmp_path, monkeypatch):
    assert up.pid_alive(os.getpid()) is True
    assert up.pid_alive(0) is False
    assert up.wait_for_pid(0, timeout=0.1) is True
    assert up.relaunch_argv()[0]
    assert up.safe_name("v1.2.3/../x") == "v1.2.3_.._x"
    assert up.ps_quote("it's") == "'it''s'"

    calls = []
    monkeypatch.setattr(updater_helper, "wait_for_pid", lambda pid, timeout=60.0: calls.append(("wait", pid)) or True)
    monkeypatch.setattr(updater_helper, "finish_source_update",
                        lambda *a, **k: calls.append(("finish", a[0], a[2])) or {"ok": True, "error": ""})
    log = tmp_path / "helper.log"
    code = updater_helper.main(["--pid", "42", "--program", str(tmp_path), "--staging", str(tmp_path / "s"),
                                "--restart", json.dumps(["python", "run.py"]), "--log", str(log)])
    assert code == 0 and calls[0] == ("wait", 42) and calls[1][0] == "finish"
    bad = updater_helper.main(["--pid", "0", "--program", str(tmp_path), "--staging", str(tmp_path / "s"),
                               "--restart", "not json", "--log", str(log)])
    assert bad == 2 and "bad restart command" in log.read_text(encoding="utf-8")



def test_updater_install_source_flow_downloads_verifies_and_starts_helper(tmp_path, monkeypatch):
    program = _old_program(tmp_path)
    state = _FakeState(program)
    updater = up.Updater(state, mode="source", auto=False, program=program)
    server = _Server()
    try:
        info = _source_info(server, _zip_bytes("9.9.9"))
        launched = []
        monkeypatch.setattr(up, "launch_source_helper",
                            lambda *args, **kwargs: launched.append((args, kwargs)) or _FakeProc(None))
        monkeypatch.setattr(up, "EXIT_DELAY_S", 0.01)
        done = threading.Event()
        updater.set_exit_hook(done.set)
        result = updater.install(info)
        assert result["ok"] is True and result["state"] == "installing" and result["latest"] == "9.9.9"
        assert done.wait(2.0), "the exit hook closes the app so the helper can swap files"
        assert launched, "the hidden helper is started"
        args, _ = launched[0]
        assert Path(args[2]) == program
        assert Path(args[3]).name.endswith(".new") and Path(args[3]).is_dir()
        assert (Path(args[3]) / "crkwraith" / "newmod.py").is_file()
        pending = up.read_pending(program)
        assert pending["to"] == "9.9.9" and pending["mode"] == "source" and pending["from"] == __version__
        status = updater.status_dict()
        assert status["state"] == "installing" and status["latest"] == "9.9.9" and status["auto"] is False
    finally:
        server.close()


def test_updater_waits_when_the_bot_is_running(tmp_path):
    program = _old_program(tmp_path)
    state = _FakeState(program, running=True)
    updater = up.Updater(state, mode="source", auto=False, program=program)
    info = {"update_available": True, "latest": "9.9.9", "download_url": "https://github.com/x.zip",
            "checksum_url": "https://github.com/sums.txt", "asset": "x.zip"}
    result = updater.install(info)
    assert result["ok"] is False and result["busy"] is True
    assert "stop it first" in result["error"]
    assert updater.status["state"] == "waiting"
    assert not up.pending_path(program).exists()
    state.engine.running = False
    state.fullauto.active = True
    assert updater.install(info)["busy"] is True
    assert updater.status["state"] == "waiting"


def test_updater_install_frozen_flow_writes_and_launches_the_powershell_helper(tmp_path, monkeypatch):
    home = tmp_path / "data"
    app_dir = tmp_path / "Programs" / "CRK Wraith"
    app_dir.mkdir(parents=True)
    exe = app_dir / "CRK Wraith.exe"
    exe.write_bytes(b"MZ" + b"\0" * 2048)
    monkeypatch.setattr(up, "frozen_app_exe", lambda: exe)
    state = _FakeState(home)
    updater = up.Updater(state, mode="frozen", auto=False, program=app_dir)
    server = _Server()
    try:
        info = _installer_info(server)
        launched = []
        monkeypatch.setattr(up, "launch_frozen_helper",
                            lambda home_arg, script: launched.append((home_arg, Path(script))) or _FakeProc(None))
        monkeypatch.setattr(up, "EXIT_DELAY_S", 0.01)
        done = threading.Event()
        updater.set_exit_hook(done.set)
        result = updater.install(info)
        assert result["ok"] is True and result["state"] == "installing"
        assert done.wait(2.0)
        assert launched and launched[0][1].name == "apply-frozen.ps1"
        script = launched[0][1].read_text(encoding="utf-8-sig")
        for hook in ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS",
                     "/RESTARTAPPLICATIONS=no", "Wait-Process -Id", "-WindowStyle Hidden",
                     "Copy-Item", "Move-Item", "CRK Wraith.update-old", "CRK-Wraith-Setup-9.9.9.exe"):
            assert hook in script, hook
        assert up.read_pending(home)["mode"] == "frozen"
    finally:
        server.close()


def test_updater_install_reports_download_error_and_keeps_state_clean(tmp_path):
    program = _old_program(tmp_path)
    state = _FakeState(program)
    updater = up.Updater(state, mode="source", auto=False, program=program)
    server = _Server()
    try:
        info = _source_info(server, _zip_bytes("9.9.9"), sum_digest="0" * 64)
        result = updater.install(info)
        assert result["ok"] is False and result["state"] == "error"
        assert "do not match" in updater.status["error"].lower()
        assert not up.pending_path(program).exists()
    finally:
        server.close()



def test_updater_apply_checks_github_in_the_background_and_reports_errors(tmp_path, monkeypatch):
    program = _old_program(tmp_path)
    state = _FakeState(program)
    updater = up.Updater(state, mode="source", auto=False, program=program)
    monkeypatch.setattr(up, "update_info",
                        lambda check=False, use_cache=False: {"ok": True, "update_available": False,
                                                              "latest": __version__, "error": ""})
    first = updater.apply()
    assert first["ok"] is True and first["state"] == "checking"
    updater._apply_thread.join(2.0)
    assert updater.status["state"] == "idle" and updater.status["message"] == "up to date"

    monkeypatch.setattr(up, "update_info",
                        lambda check=False, use_cache=False: {"ok": False, "error": "could not reach github: offline"})
    updater.apply()
    updater._apply_thread.join(2.0)
    assert updater.status["state"] == "error" and "offline" in updater.status["error"]


def test_updater_auto_loop_checks_and_installs_then_stops(tmp_path, monkeypatch):
    program = _old_program(tmp_path)
    state = _FakeState(program)
    updater = up.Updater(state, mode="source", auto=True, first_delay=0.01, every=0.05, program=program)
    seen = []
    calls = []
    event = threading.Event()

    def fake_update_info(check=False, use_cache=False):
        seen.append(check)
        return {"ok": True, "update_available": True, "latest": "9.9.9", "error": ""}

    def fake_install(info):
        calls.append(info["latest"])
        event.set()
        return {"ok": True}

    monkeypatch.setattr(up, "update_info", fake_update_info)
    monkeypatch.setattr(updater, "install", fake_install)
    updater.start()
    assert event.wait(2.0)
    updater.stop()
    assert updater._thread is None or not updater._thread.is_alive()
    assert seen and seen[0] is True and calls[0] == "9.9.9"
    assert updater.status_dict()["auto"] is False


def test_updater_logs_the_boot_reconcile(tmp_path):
    program = _old_program(tmp_path)
    up.write_pending(program, {"from": "1.0.0", "to": "9.9.9", "mode": "source"})
    state = _FakeState(program)
    updater = up.Updater(state, mode="source", auto=False, program=program)
    assert updater.boot["rolled_back"] is True
    assert any("did not start" in line for line in state.log.lines)


def test_server_update_endpoints_carry_updater_and_start_apply(tmp_path, monkeypatch):
    state = AppState(tmp_path, demo=True)
    app = create_app(state)
    with TestClient(app) as client:
        data = client.get("/api/update").json()
        assert "updater" in data
        assert data["updater"]["state"] == "idle" and data["updater"]["mode"] == "source"
        snap = client.get("/api/state").json()
        assert snap["updater"]["state"] == "idle"

        called = []
        monkeypatch.setattr(state.updater, "apply",
                            lambda: called.append(True) or {"ok": True, "state": "checking", "latest": "",
                                                            "message": "checking github...", "error": ""})
        res = client.post("/api/update/apply")
        assert res.status_code == 200 and res.json()["ok"] is True and called == [True]

        payload = _zip_bytes("9.9.9")
        server = _Server()
        try:
            info = _source_info(server, payload)
            fake = {"ok": True, "latest": "9.9.9", "url": "https://github.com/ezurinho/crk-wraith/releases/tag/v9.9.9"}
            fake.update({k: info[k] for k in ("download_url", "checksum_url", "asset", "size", "digest")})
            monkeypatch.setattr(cl, "check_latest", lambda timeout=4.0: fake)
            cl.clear_update_cache()
            res = client.post("/api/update/download")
            body = res.json()
            assert res.status_code == 200 and body["ok"] is True and body["latest"] == "9.9.9"
            assert Path(body["path"]).is_file()
        finally:
            server.close()
            cl.clear_update_cache()


def test_ui_update_panel_has_update_now_and_live_status():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    for hook in ('id="updApply"', 'id="updApplyText"', 'id="btnUpdateApply"', "update now"):
        assert hook in html, hook
    for hook in ("api('/api/update/apply', { method: 'POST' })", "function syncUpdater()",
                 "state.snapshot.updater", "updates install by themselves when the bot is idle",
                 "checking the SHA-256 of v", "the app restarts by itself", "applyBtn.textContent",
                 "'try again' : 'update now'"):
        assert hook in js, hook
    for hook in (".update-apply {", ".update-apply[hidden] { display: none; }", ".update-apply-text.err"):
        assert hook in css, hook
    assert "const fresh = !!(info.update_available && info.latest);" in js
    assert "const info = await api('/api/update?check=1');" in js
    assert js.count("if (my !== updateSeq) return") == 2



def test_release_workflows_build_both_files_on_every_tag_and_wait_for_the_release():
    release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    windows = (ROOT / ".github" / "workflows" / "windows-release.yml").read_text(encoding="utf-8")
    assert 'tags: ["v*.*.*"]' in release
    assert "for attempt in $(seq 1 30); do" in release
    assert "gh release upload" in release and "--clobber" in release
    assert "only ezurinho may create it" in release
    assert 'tags: ["v*.*.*"]' in windows and "workflow_dispatch:" in windows
    assert "$ready = $false" in windows and "Start-Sleep -Seconds 4" in windows
    assert "gh release upload $tag $setup dist/SHA256SUMS.txt --clobber" in windows


def test_cli_and_desktop_hooks_connect_the_updater():
    cli = (ROOT / "crkwraith" / "cli.py").read_text(encoding="utf-8")
    desktop = (ROOT / "crkwraith" / "desktop.py").read_text(encoding="utf-8")
    assert "if not state.demo:" in cli and "state.updater.start()" in cli
    assert 'state.updater.set_exit_hook(lambda: setattr(server, "should_exit", True), hard_exit=True)' in cli
    assert "uvicorn.Server(config)" in cli and "timeout_graceful_shutdown=3" in cli
    assert "updater.set_exit_hook(window.destroy, hard_exit=True)" in desktop


def test_version_and_docs_for_1_86_0():
    assert __version__ == "1.87.0"
    assert 'version = "1.87.0"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.86.0" in changelog and "Auto-update installs by itself" in changelog
    assert BUNDLED[0]["version"] == "1.87.0"
    assert [e["version"] for e in BUNDLED][:4] == ["1.87.0", "1.86.0", "1.85.0", "1.84.2"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Auto-update" in readme
    assert "CRK-Wraith-Setup-1.87.0.exe" in readme
    assert "POST | `/api/update/apply`" in readme
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "crkwraith/updater.py" in agents

