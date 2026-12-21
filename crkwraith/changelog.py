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
        "version": "1.84.1",
        "date": "2026-12-21",
        "bullets": [
            "this week cell in the Auto card: rounds, passes and auto time since Monday (resets every ISO week)",
            "fixed: the automatic update check settles on up to date (updateSeq keeps the newest reply)",
            "week_text() builds the text on the server and travels in the full auto status as week_report",
        ],
    },
    {
        "version": "1.84.0",
        "date": "2026-12-21",
        "bullets": [
            "this week cell in the Auto card: rounds, passes and auto time since Monday (resets every ISO week)",
            "week_text() builds the text on the server and travels in the full auto status as week_report",
            "the week counters survive restarts across days of the same week",
        ],
    },
    {
        "version": "1.83.0",
        "date": "2026-12-21",
        "bullets": [
            "copy settings: copies rounds per day, open the game if closed and today's budget as plain text",
            "settings_text() builds the text on the server and travels in the full auto status as settings_report",
            "the day line uses the same left today text as the Auto card",
        ],
    },
    {
        "version": "1.82.0",
        "date": "2026-12-21",
        "bullets": [
            "left today cell in the Auto card: rounds left in the daily budget plus an ETA (6 left · ~14m)",
            "budget_text() builds the text on the server and travels in the full auto status as budget_left",
            "unlimited, done today and no-pace-yet cases stay plain",
        ],
    },
    {
        "version": "1.81.0",
        "date": "2026-12-21",
        "bullets": [
            "export day: downloads crk-wraith-auto-<day>.csv with one row per auto decision (day, time, state, detail)",
            "day_csv() builds the CSV on the server; the status carries it with the file name in day_export",
            "an empty day shows a toast and downloads nothing",
        ],
    },
    {
        "version": "1.80.0",
        "date": "2026-12-21",
        "bullets": [
            "copy day: a plain-text summary of today's auto day goes to the clipboard",
            "the summary carries day, rounds against the budget, passes, time today, sessions and last stop",
            "day_report() builds the text on the server and travels in the full auto status",
        ],
    },
    {
        "version": "1.79.0",
        "date": "2026-12-21",
        "bullets": [
            "day stats in the Auto card: time in auto today, sessions, passes and the last stop reason",
            "the day file keeps rounds, passes, seconds, sessions and last stop across restarts and resets at midnight",
            "a finished session saves its totals right away; a gap longer than 30 s between ticks is not counted",
        ],
    },
    {
        "version": "1.78.0",
        "date": "2026-12-20",
        "bullets": [
            "update panel links the real Setup installer and its SHA256SUMS.txt for installed apps",
            "checksum asset is picked by name (SHA256SUMS-crk.txt for the source zip) regardless of API asset order",
            "the same per-user installer keeps user data in %LOCALAPPDATA%\\crk-wraith",
        ],
    },
    {
        "version": "1.77.0",
        "date": "2026-12-20",
        "bullets": [
            "full auto top bot: attaches to the game in front, opens it only when closed, plays, repeats",
            "stops by itself at the daily round budget, after the set rounds, or when the game window is lost",
            "Auto card in Simple and Advanced: state, rounds today, next action, last decision and decision history",
            "update e2e: download, SHA-256 check against SHA256SUMS.txt, swap and restart keeping user data",
        ],
    },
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
        "version": "1.74.0",
        "date": "2026-12-19",
        "bullets": [
            "automatic update check on open, every 10 minutes and when the window regains focus",
            "update pill, toast and tab title appear by themselves when a newer release exists",
            "daily checklist card: eight Cookie Run: Kingdom dailies, reset every day, saved on this PC",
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
    """Pick the installer, the source zip and their checksum assets out of a GitHub release payload.

    An installed desktop app needs the installer (``CRK-Wraith-Setup-<ver>.exe``); its
    SHA-256 lives in ``SHA256SUMS.txt``. The source zip hash lives in
    ``SHA256SUMS-crk.txt``. Each checksum file is picked by name, so the order in
    which the API returns the assets never matters.
    """
    assets = data.get("assets") if isinstance(data, dict) else None
    zip_url = ""
    asset_name = ""
    setup_url = ""
    setup_name = ""
    setup_sums_url = ""
    zip_sums_url = ""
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
            elif low.endswith(".exe") and "setup" in low and not setup_url:
                setup_url, setup_name = url, name
            elif "sha256" in low:
                if "crk" in low:
                    zip_sums_url = zip_sums_url or url
                else:
                    setup_sums_url = setup_sums_url or url
    checksum_url = zip_sums_url or setup_sums_url
    if not zip_url and latest:
        zip_url = f"https://github.com/ezurinho/crk-wraith/releases/download/v{latest}/crk-wraith-{latest}.zip"
        asset_name = f"crk-wraith-{latest}.zip"
    if not setup_url and latest:
        setup_url = f"https://github.com/ezurinho/crk-wraith/releases/download/v{latest}/CRK-Wraith-Setup-{latest}.exe"
        setup_name = f"CRK-Wraith-Setup-{latest}.exe"
    return {
        "download_url": zip_url,
        "checksum_url": checksum_url,
        "asset": asset_name,
        "installer_url": setup_url,
        "installer_asset": setup_name,
        "installer_checksum_url": setup_sums_url,
    }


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
        "installer_url": "",
        "installer_asset": "",
        "installer_checksum_url": "",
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
    info["installer_url"] = str(result.get("installer_url") or "")
    info["installer_asset"] = str(result.get("installer_asset") or "")
    info["installer_checksum_url"] = str(result.get("installer_checksum_url") or "")
    info["via"] = str(result.get("via") or "")
    return info


def fetch_checksums(text: str) -> dict[str, str]:
    """Parse a SHA256SUMS.txt text (``<hex>  <name>`` per line) into {name: hex}."""
    out: dict[str, str] = {}
    for line in str(text or "").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and len(parts[0]) == 64:
            out[parts[-1].lstrip("*/")] = parts[0].lower()
    return out


def download_and_verify(download_url: str, checksum_url: str, dest_dir: Path, timeout: float = 30.0) -> dict:
    """Download the update archive and its SHA256SUMS.txt, verify the SHA-256, keep it only when it matches.

    Never raises: returns ``{ok, path, asset, sha256, bytes, error}``. A mismatch or a
    missing checksum removes the partial file so a bad archive is never installed.
    """
    import hashlib
    import os
    import urllib.request

    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    asset = str(download_url or "").rsplit("/", 1)[-1].split("?")[0]
    def fail(error: str, sha: str = "", size: int = 0) -> dict:
        return {"ok": False, "path": "", "asset": asset, "sha256": sha, "bytes": size, "error": error}

    if not download_url or not checksum_url or not asset:
        return fail("the release has no download or checksum link")
    headers = {"User-Agent": f"crk-wraith/{__version__}"}
    final = dest / asset
    partial = dest / (asset + ".part")
    try:
        req = urllib.request.Request(checksum_url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as res:
            sums = fetch_checksums(res.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return fail(f"could not read SHA256SUMS.txt: {exc}")
    expected = sums.get(asset)
    if not expected:
        return fail(f"SHA256SUMS.txt has no line for {asset}")
    digest = hashlib.sha256()
    size = 0
    try:
        req = urllib.request.Request(download_url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as res, partial.open("wb") as out:
            while True:
                chunk = res.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        partial.unlink(missing_ok=True)
        return fail(f"download failed: {exc}", size=size)
    got = digest.hexdigest()
    if got != expected:
        partial.unlink(missing_ok=True)
        return fail(f"sha256 mismatch for {asset}: expected {expected}, got {got}", sha=got)
    os.replace(partial, final)
    return {"ok": True, "path": str(final), "asset": asset, "sha256": got, "bytes": size, "error": ""}


def swap_program(archive: Path, program_dir: Path) -> dict:
    """Extract the verified zip to a staging folder and swap it into the program folder.

    The old program folder is renamed aside first and removed only after the new files
    are in place; user data lives in %LOCALAPPDATA%\\crk-wraith, outside this folder, so
    it is never touched. Returns ``{ok, program, error}`` and never raises.
    """
    import shutil
    import zipfile

    archive = Path(archive)
    program = Path(program_dir)
    staging = program.with_name(program.name + ".new")
    backup = program.with_name(program.name + ".old")
    try:
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        with zipfile.ZipFile(archive) as zf:
            root = staging.resolve()
            for member in zf.namelist():
                target = (staging / member).resolve()
                if root not in target.parents and target != root:
                    raise ValueError(f"unsafe path in archive: {member}")
            zf.extractall(staging)
        if backup.exists():
            shutil.rmtree(backup)
        if program.exists():
            program.rename(backup)
        try:
            staging.rename(program)
        except OSError:
            if backup.exists() and not program.exists():
                backup.rename(program)
            raise
        if backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
        return {"ok": True, "program": str(program), "error": ""}
    except (OSError, zipfile.BadZipFile, ValueError) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        return {"ok": False, "program": str(program), "error": f"swap failed: {exc}"}
