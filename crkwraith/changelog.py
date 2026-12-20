"""Update check: bundled short changelog plus an optional GitHub latest-release lookup."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__

RELEASES_PAGE = "https://github.com/ezurinho/crk-wraith/releases"
LATEST_URL = "https://api.github.com/repos/ezurinho/crk-wraith/releases/latest"
LATEST_PAGE = "https://github.com/ezurinho/crk-wraith/releases/latest"
CHANGELOG_PATH = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
MAX_VERSIONS = 12
MAX_BULLETS = 3
_VERSION_RE = re.compile(r"^##\s+([0-9]+\.[0-9]+\.[0-9]+)\b\s*(?:[—-]\s*(.*))?$")
_MARKUP_RE = re.compile(r"[`*_]")

# Fallback for installed copies without CHANGELOG.md: the same short list the dashboard shows.
BUNDLED: list[dict] = [
    {
        "version": "1.76.0",
        "date": "2026-12-20",
        "bullets": [
            "full auto: kingdom, missions, gifts, arena, stages, collect, level up, repeat with no input",
            "resumes by itself at boot when it was on; one routine pass at a time",
            "live line in the Routine card shows the current chore, round and reason",
            "desktop app with an English per-user installer: native window, no browser tab",
        ],
    },
    {
        "version": "1.75.0",
        "date": "2026-12-19",
        "bullets": [
            "run clock strip: finished runs by hour of day, busiest hour marked, current hour outlined",
            "run clock stays local: built from your own history, no request, hidden until a run exists",
            "160 ms hover lift on the hour bars, all off under reduced motion",
        ],
    },
    {
        "version": "1.74.0",
        "date": "2026-12-19",
        "bullets": [
            "automatic update check on open, every 10 minutes and when the window regains focus",
            "update pill, toast and tab title appear by themselves when a newer release exists",
            "daily checklist card: eight Cookie Run: Kingdom dailies, reset every day, saved on this PC",
        ],
    },
    {
        "version": "1.73.0",
        "date": "2026-12-20",
        "bullets": [
            "latest vs average card: newest finished run against the average of every older run",
            "time, taps, failures and recoveries in one strip, green when lower, red when higher",
        ],
    },
    {
        "version": "1.72.0",
        "date": "2026-12-16",
        "bullets": [
            "reports carry the fixed schedule times and the daily tap goal progress",
        ],
    },
    {
        "version": "1.71.0",
        "date": "2026-12-18",
        "bullets": [
            "current event card: name, time progress bar and time left from the event window in config",
            "your last clean run against the average pace; 180 ms rise, off under reduced motion",
        ],
    },
][:MAX_VERSIONS]


def version_tuple(version: str) -> tuple[int, int, int]:
    """'v1.5.0' -> (1, 5, 0); anything unreadable counts as 0.0.0."""
    parts = re.findall(r"\d+", str(version or ""))
    nums = [int(part) for part in parts[:3]]
    while len(nums) < 3:
        nums.append(0)
    return nums[0], nums[1], nums[2]


def parse_changelog(text: str, max_versions: int = MAX_VERSIONS, max_bullets: int = MAX_BULLETS) -> list[dict]:
    """Pull the newest versions from CHANGELOG.md with their first few bullets."""
    versions: list[dict] = []
    current: dict | None = None
    for line in text.splitlines():
        heading = _VERSION_RE.match(line.strip())
        if heading:
            if current is not None:
                versions.append(current)
            if len(versions) >= max_versions:
                current = None
                break
            current = {"version": heading.group(1), "date": (heading.group(2) or "").strip(), "bullets": []}
            continue
        if current is None:
            continue
        stripped = line.strip()
        if stripped.startswith("###") or not stripped.startswith("- "):
            continue
        if len(current["bullets"]) >= max_bullets:
            continue
        bullet = _MARKUP_RE.sub("", stripped[2:]).strip()
        if bullet:
            current["bullets"].append(bullet)
    if current is not None and len(versions) < max_versions:
        versions.append(current)
    return versions


def changelog_entries() -> list[dict]:
    try:
        parsed = parse_changelog(CHANGELOG_PATH.read_text(encoding="utf-8"))
    except OSError:
        parsed = []
    return parsed or [dict(item) for item in BUNDLED]


def _release_assets(data: dict, latest: str) -> dict:
    """Pick the zip and checksum assets out of a GitHub release payload."""
    assets = data.get("assets") if isinstance(data, dict) else None
    zip_url = ""
    checksum_url = ""
    asset_name = ""
    if isinstance(assets, list):
        for item in assets:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "")
            url = str(item.get("browser_download_url") or "")
            if not url:
                continue
            low = name.lower()
            if low.endswith(".zip") and not zip_url:
                if name == f"crk-wraith-{latest}.zip" or not asset_name:
                    zip_url, asset_name = url, name
            elif "sha256" in low and not checksum_url:
                checksum_url = url
    if not zip_url and latest:
        zip_url = f"https://github.com/ezurinho/crk-wraith/releases/download/v{latest}/crk-wraith-{latest}.zip"
        asset_name = f"crk-wraith-{latest}.zip"
    return {"download_url": zip_url, "checksum_url": checksum_url, "asset": asset_name}


def _latest_from_page(timeout: float) -> dict:
    """Fallback: follow github.com/releases/latest and read the tag from the final URL."""
    request = urllib.request.Request(LATEST_PAGE, headers={"User-Agent": f"crk-wraith/{__version__}"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        final = str(getattr(response, "geturl", lambda: "")() or "")
        response.read(64)
    match = re.search(r"/releases/tag/v?([0-9]+\.[0-9]+\.[0-9]+)", final)
    if not match:
        raise ValueError("github page has no release tag")
    return {"latest": match.group(1), "url": final.split("?")[0]}


def check_latest(timeout: float = 4.0) -> dict:
    """Ask GitHub for the latest release. Always returns a dict, never raises.

    The API is the primary source (it answers JSON with CORS headers and the
    asset list). When the API is unreachable or rate limited, the releases
    page redirect is used as a fallback so a newer version still shows up.
    """
    request = urllib.request.Request(LATEST_URL, headers={"User-Agent": f"crk-wraith/{__version__}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        try:
            page = _latest_from_page(timeout)
        except Exception:
            return {"ok": False, "error": f"could not reach github: {exc}"}
        latest = page["latest"]
        info = {"ok": True, "latest": latest, "url": page["url"] or f"{RELEASES_PAGE}/tag/v{latest}",
                "published_at": "", "via": "page"}
        info.update(_release_assets({}, latest))
        return info
    if not isinstance(data, dict) or not data.get("tag_name"):
        return {"ok": False, "error": "github returned no release tag"}
    tag = str(data["tag_name"]).strip()
    latest = tag.lstrip("vV")
    info = {
        "ok": True,
        "latest": latest,
        "url": str(data.get("html_url") or RELEASES_PAGE),
        "published_at": str(data.get("published_at") or ""),
        "via": "api",
    }
    info.update(_release_assets(data, latest))
    return info


# The dashboard checks on open, every 10 minutes and on focus; keep the last good
# answer for a minute so a focus burst or a second tab never burns the GitHub
# rate limit (60 calls/hour without a token).
CACHE_TTL_S = 60.0
_LATEST_CACHE: dict = {"at": 0.0, "result": None}


def clear_update_cache() -> None:
    _LATEST_CACHE["at"] = 0.0
    _LATEST_CACHE["result"] = None


def update_info(check: bool = False, use_cache: bool = False) -> dict:
    info = {
        "version": __version__,
        "changelog": changelog_entries(),
        "latest": "",
        "update_available": False,
        "url": RELEASES_PAGE,
        "checked": False,
        "error": "",
        "download_url": "",
        "checksum_url": "",
        "asset": "",
        "via": "",
    }
    if not check:
        return info
    cached = _LATEST_CACHE.get("result") if use_cache else None
    fresh = cached is not None and (time.monotonic() - float(_LATEST_CACHE.get("at") or 0.0)) < CACHE_TTL_S
    if fresh:
        result = dict(cached)
        info["cached"] = True
    else:
        result = check_latest()
        if use_cache and result.get("ok"):
            _LATEST_CACHE["at"] = time.monotonic()
            _LATEST_CACHE["result"] = dict(result)
    info["checked"] = True
    if not result.get("ok"):
        info["error"] = str(result.get("error") or "update check failed")
        return info
    latest = str(result.get("latest") or "")
    info["latest"] = latest
    info["url"] = str(result.get("url") or RELEASES_PAGE)
    info["update_available"] = version_tuple(latest) > version_tuple(__version__)
    info["download_url"] = str(result.get("download_url") or "")
    info["checksum_url"] = str(result.get("checksum_url") or "")
    info["asset"] = str(result.get("asset") or "")
    info["via"] = str(result.get("via") or "")
    return info
