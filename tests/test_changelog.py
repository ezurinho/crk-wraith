"""Update check: changelog parsing, bundled fallback and the optional GitHub lookup."""
import io
import json
import urllib.error

from crkwraith import __version__, changelog
from crkwraith.changelog import check_latest, parse_changelog, update_info, version_tuple

SAMPLE = """# Changelog

## 2.1.0 — 2026-12-15

### Added

- **shiny thing** — does `great` work
- second bullet
- third bullet
- fourth bullet is cut by the short list

### Fixed

- `bug` gone

## 2.0.0 — 2026-12-01

- old feature

## 1.9.0 — 2026-11-20

- older feature

## 1.8.0 — 2026-11-01

- too old for the short list
"""


def test_version_tuple_reads_tags_and_junk():
    assert version_tuple("v1.5.0") == (1, 5, 0)
    assert version_tuple("1.5") == (1, 5, 0)
    assert version_tuple("") == (0, 0, 0)
    assert version_tuple("not-a-version") == (0, 0, 0)
    assert version_tuple("2.10.3") > version_tuple("2.9.9")


def test_parse_changelog_keeps_the_newest_versions_and_short_bullets():
    entries = parse_changelog(SAMPLE)
    assert [e["version"] for e in entries] == ["2.1.0", "2.0.0", "1.9.0", "1.8.0"]
    assert entries[0]["date"] == "2026-12-15"
    assert entries[0]["bullets"] == ["shiny thing — does great work", "second bullet", "third bullet"]
    assert entries[1]["bullets"] == ["old feature"]


def test_parse_changelog_respects_a_custom_version_limit():
    entries = parse_changelog(SAMPLE, max_versions=2, max_bullets=1)
    assert [e["version"] for e in entries] == ["2.1.0", "2.0.0"]
    assert entries[0]["bullets"] == ["shiny thing — does great work"]


def test_changelog_entries_falls_back_to_the_bundled_list(tmp_path, monkeypatch):
    monkeypatch.setattr(changelog, "CHANGELOG_PATH", tmp_path / "missing.md")
    entries = changelog.changelog_entries()
    assert entries == changelog.BUNDLED
    assert entries[0]["version"] == __version__


def test_update_info_without_check_never_touches_the_network(monkeypatch):
    def boom(*_args, **_kwargs):
        raise AssertionError("network must not be used without check")

    monkeypatch.setattr(changelog.urllib.request, "urlopen", boom)
    info = update_info()
    assert info["version"] == __version__
    assert info["checked"] is False
    assert info["latest"] == ""
    assert info["update_available"] is False
    assert info["url"] == changelog.RELEASES_PAGE
    assert info["changelog"]


def test_update_info_reports_a_newer_release(monkeypatch):
    monkeypatch.setattr(changelog, "check_latest", lambda: {
        "ok": True,
        "latest": "9.9.9",
        "url": "https://github.com/ezurinho/crk-wraith/releases/tag/v9.9.9",
    })
    info = update_info(check=True)
    assert info["checked"] is True
    assert info["latest"] == "9.9.9"
    assert info["update_available"] is True
    assert info["url"].endswith("v9.9.9")
    assert info["error"] == ""


def test_update_info_says_up_to_date_for_the_same_version(monkeypatch):
    monkeypatch.setattr(changelog, "check_latest", lambda: {"ok": True, "latest": __version__, "url": ""})
    info = update_info(check=True)
    assert info["update_available"] is False
    assert info["url"] == changelog.RELEASES_PAGE


def test_update_info_keeps_the_error_when_github_is_unreachable(monkeypatch):
    monkeypatch.setattr(changelog, "check_latest", lambda: {"ok": False, "error": "could not reach github: offline"})
    info = update_info(check=True)
    assert info["checked"] is True
    assert info["update_available"] is False
    assert info["error"] == "could not reach github: offline"
    assert info["changelog"]


def test_check_latest_reports_network_errors_instead_of_raising(monkeypatch):
    def offline(*_args, **_kwargs):
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(changelog.urllib.request, "urlopen", offline)
    result = check_latest()
    assert result["ok"] is False
    assert "could not reach github" in result["error"]


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_check_latest_reports_bad_json(monkeypatch):
    monkeypatch.setattr(changelog.urllib.request, "urlopen", lambda *_a, **_k: FakeResponse(b"not json"))
    result = check_latest()
    assert result["ok"] is False
    assert "could not reach github" in result["error"]


def test_check_latest_parses_a_release_payload(monkeypatch):
    payload = json.dumps({
        "tag_name": "v1.6.0",
        "html_url": "https://github.com/ezurinho/crk-wraith/releases/tag/v1.6.0",
        "published_at": "2026-12-20T10:00:00Z",
    }).encode()
    monkeypatch.setattr(changelog.urllib.request, "urlopen", lambda *_a, **_k: FakeResponse(payload))
    result = check_latest()
    assert result == {
        "ok": True,
        "latest": "1.6.0",
        "url": "https://github.com/ezurinho/crk-wraith/releases/tag/v1.6.0",
        "published_at": "2026-12-20T10:00:00Z",
        "via": "api",
        "download_url": "https://github.com/ezurinho/crk-wraith/releases/download/v1.6.0/crk-wraith-1.6.0.zip",
        "checksum_url": "",
        "asset": "crk-wraith-1.6.0.zip",
        "size": 0,
        "digest": "",
        "installer_url": "https://github.com/ezurinho/crk-wraith/releases/download/v1.6.0/CRK-Wraith-Setup-1.6.0.exe",
        "installer_asset": "CRK-Wraith-Setup-1.6.0.exe",
        "installer_size": 0,
        "installer_digest": "",
        "installer_checksum_url": "",
    }


def test_check_latest_reads_the_real_zip_and_checksum_assets(monkeypatch):
    payload = json.dumps({
        "tag_name": "v1.6.0",
        "html_url": "https://github.com/ezurinho/crk-wraith/releases/tag/v1.6.0",
        "assets": [
            {"name": "crk-wraith-1.6.0.zip",
             "browser_download_url": "https://github.com/ezurinho/crk-wraith/releases/download/v1.6.0/crk-wraith-1.6.0.zip"},
            {"name": "CRK-Wraith-Setup-1.6.0.exe",
             "browser_download_url": "https://github.com/ezurinho/crk-wraith/releases/download/v1.6.0/CRK-Wraith-Setup-1.6.0.exe"},
            {"name": "SHA256SUMS.txt",
             "browser_download_url": "https://github.com/ezurinho/crk-wraith/releases/download/v1.6.0/SHA256SUMS.txt"},
            {"name": "SHA256SUMS-crk.txt",
             "browser_download_url": "https://github.com/ezurinho/crk-wraith/releases/download/v1.6.0/SHA256SUMS-crk.txt"},
        ],
    }).encode()
    monkeypatch.setattr(changelog.urllib.request, "urlopen", lambda *_a, **_k: FakeResponse(payload))
    result = check_latest()
    assert result["download_url"].endswith("/crk-wraith-1.6.0.zip")
    assert result["checksum_url"].endswith("/SHA256SUMS-crk.txt"), "the source zip checksum wins even when SHA256SUMS.txt is listed first"
    assert result["asset"] == "crk-wraith-1.6.0.zip"
    assert result["installer_url"].endswith("/CRK-Wraith-Setup-1.6.0.exe")
    assert result["installer_asset"] == "CRK-Wraith-Setup-1.6.0.exe"
    assert result["installer_checksum_url"].endswith("/SHA256SUMS.txt")
    assert result["via"] == "api"


def test_check_latest_falls_back_to_the_releases_page_when_the_api_is_down(monkeypatch):
    calls = []

    class Page(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def geturl(self):
            return "https://github.com/ezurinho/crk-wraith/releases/tag/v9.8.7"

    def fake_urlopen(request, timeout=0):
        url = getattr(request, "full_url", str(request))
        calls.append(url)
        if "api.github.com" in url:
            raise urllib.error.HTTPError(url, 403, "rate limited", {}, None)
        return Page(b"<html></html>")

    monkeypatch.setattr(changelog.urllib.request, "urlopen", fake_urlopen)
    result = check_latest()
    assert result["ok"] is True
    assert result["latest"] == "9.8.7"
    assert result["via"] == "page"
    assert result["download_url"].endswith("/v9.8.7/crk-wraith-9.8.7.zip")
    assert any("api.github.com" in u for u in calls) and any("releases/latest" in u for u in calls)
