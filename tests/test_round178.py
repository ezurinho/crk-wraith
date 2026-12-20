"""crk-wraith 1.78.0: updater picks the installer and the right checksum file by name."""
from __future__ import annotations

import hashlib
import http.server
import socketserver
import threading
from pathlib import Path

from crkwraith import changelog as cl

ROOT = Path(__file__).resolve().parent.parent


def _assets():
    base = "https://github.com/ezurinho/crk-wraith/releases/download/v9.8.7/"
    return {
        "assets": [
            {"name": "SHA256SUMS.txt", "browser_download_url": base + "SHA256SUMS.txt"},
            {"name": "SHA256SUMS-crk.txt", "browser_download_url": base + "SHA256SUMS-crk.txt"},
            {"name": "CRK-Wraith-Setup-9.8.7.exe", "browser_download_url": base + "CRK-Wraith-Setup-9.8.7.exe"},
            {"name": "crk-wraith-9.8.7.zip", "browser_download_url": base + "crk-wraith-9.8.7.zip"},
        ]
    }


def test_release_assets_pick_installer_and_checksum_by_name_with_reversed_order():
    picked = cl._release_assets(_assets(), "9.8.7")
    assert picked["installer_url"].endswith("/CRK-Wraith-Setup-9.8.7.exe")
    assert picked["installer_asset"] == "CRK-Wraith-Setup-9.8.7.exe"
    assert picked["installer_checksum_url"].endswith("/SHA256SUMS.txt")
    assert picked["download_url"].endswith("/crk-wraith-9.8.7.zip")
    assert picked["asset"] == "crk-wraith-9.8.7.zip"
    assert picked["checksum_url"].endswith("/SHA256SUMS-crk.txt")


def test_release_assets_fall_back_to_known_names_without_assets():
    picked = cl._release_assets({}, "9.8.7")
    assert picked["installer_url"].endswith("/download/v9.8.7/CRK-Wraith-Setup-9.8.7.exe")
    assert picked["installer_asset"] == "CRK-Wraith-Setup-9.8.7.exe"
    assert picked["installer_checksum_url"] == ""
    assert picked["download_url"].endswith("/download/v9.8.7/crk-wraith-9.8.7.zip")


def test_installer_download_verifies_against_sha256sums_txt(tmp_path):
    name = "CRK-Wraith-Setup-9.8.7.exe"
    payload = b"installer bytes " * 64
    digest = hashlib.sha256(payload).hexdigest()
    sums = f"{digest}  {name}\n".encode()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            return

        def do_GET(self):
            body = payload if self.path.endswith(".exe") else sums
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}/"
    try:
        result = cl.download_and_verify(base + name, base + "SHA256SUMS.txt", tmp_path / "dl")
        assert result["ok"] is True and result["asset"] == name and result["sha256"] == digest
        assert result["bytes"] == len(payload)
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_update_info_exposes_the_installer_fields(monkeypatch):
    stale = cl._LATEST_CACHE["at"]
    cl.clear_update_cache()
    try:
        def fake_latest(timeout=4.0):
            item = {"ok": True, "latest": "9.8.7", "url": "https://example.invalid/rel", "via": "api"}
            item.update(cl._release_assets(_assets(), "9.8.7"))
            return item

        monkeypatch.setattr(cl, "check_latest", fake_latest)
        info = cl.update_info(check=True)
        assert info["update_available"] is True
        assert info["installer_asset"] == "CRK-Wraith-Setup-9.8.7.exe"
        assert info["installer_url"].endswith("/CRK-Wraith-Setup-9.8.7.exe")
        assert info["installer_checksum_url"].endswith("/SHA256SUMS.txt")
        assert info["asset"] == "crk-wraith-9.8.7.zip"
    finally:
        cl.clear_update_cache()
        cl._LATEST_CACHE["at"] = stale


def test_update_panel_prefers_the_installer_link():
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "(fresh && (info.installer_url || info.download_url))" in js
    assert "info.installer_checksum_url || info.checksum_url" in js
    assert "info.installer_asset || info.asset" in js
    assert "CRK-Wraith-Setup-${info.latest}.exe" in js
