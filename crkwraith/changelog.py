"""Update check: bundled short changelog plus an optional GitHub latest-release lookup."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__

RELEASES_PAGE = "https://github.com/ezurinho/crk-wraith/releases"
LATEST_URL = "https://api.github.com/repos/ezurinho/crk-wraith/releases/latest"
LATEST_PAGE = "https://github.com/ezurinho/crk-wraith/releases/latest"
CHANGELOG_PATH = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
MAX_VERSIONS = 4
MAX_BULLETS = 3
_VERSION_RE = re.compile(r"^##\s+([0-9]+\.[0-9]+\.[0-9]+)\b\s*(?:[—-]\s*(.*))?$")
_MARKUP_RE = re.compile(r"[`*_]")

# Fallback for installed copies without CHANGELOG.md: the same short list the dashboard shows.
BUNDLED: list[dict] = [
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
    {
        "version": "1.70.0",
        "date": "2026-12-18",
        "bullets": [
            "watch time card: clean time today and over the last seven days from the finished runs",
            "today against week bar and clean run count; 180 ms rise, off under reduced motion",
        ],
    },
    {
        "version": "1.69.0",
        "date": "2026-12-18",
        "bullets": [
            "personal bests strip: fastest clean run, fewest taps and average clean time from the finished runs",
            "every cell names its taps, time or clean run count; 180 ms rise, off under reduced motion",
        ],
    },
    {
        "version": "1.68.0",
        "date": "2026-12-18",
        "bullets": [
            "clean streak strip under the run comparison: current streak, best streak and the last 24 runs",
            "teal ticks are clean, amber stopped, red failed; every tick has a tooltip",
        ],
    },
    {
        "version": "1.65.0",
        "date": "2026-12-17",
        "bullets": [
            "pin finished runs and sort pinned first, stored in the browser",
            "tools menu: copy the runs shown as a markdown table or a plain list",
        ],
    },
    {
        "version": "1.62.0",
        "date": "2026-12-16",
        "bullets": [
            "run journal: tag and note each finished run, search and filter by tag or note",
        ],
    },
    {
        "version": "1.61.0",
        "date": "2026-12-16",
        "bullets": [
            "run breakdown bars for stop reasons and action fires; click a finished run for its detail",
        ],
    },
    {
        "version": "1.60.0",
        "date": "2026-12-16",
        "bullets": [
            "the last connected adb port is remembered and reused on the next connect",
        ],
    },
    {
        "version": "1.59.0",
        "date": "2026-12-16",
        "bullets": [
            "fixed schedule times: HH:MM list runs at clock times instead of every N minutes",
        ],
    },
    {
        "version": "1.58.0",
        "date": "2026-12-16",
        "bullets": [
            "copy report: the markdown session report goes to the clipboard without a download",
        ],
    },
    {
        "version": "1.57.0",
        "date": "2026-12-16",
        "bullets": [
            "daily tap goal: config target and today strip progress cell",
        ],
    },
    {
        "version": "1.56.0",
        "date": "2026-12-16",
        "bullets": [
            "auto connect: one click scans the MuMu ports and attaches to the first emulator that answers",
        ],
    },
    {
        "version": "1.55.0",
        "date": "2026-12-16",
        "bullets": [
            "history search, filter and sort; template quality check; diagnostics bundle download",
        ],
    },
    {
        "version": "1.54.0",
        "date": "2026-12-16",
        "bullets": [
            "keyboard shortcuts: ? lists them, r runs the routine, s stops, u opens the update panel",
        ],
    },
    {
        "version": "1.53.0",
        "date": "2026-12-16",
        "bullets": [
            "scan ports button probes the MuMu ADB range and fills the first emulator that answers",
        ],
    },
    {
        "version": "1.52.0",
        "date": "2026-12-16",
        "bullets": [
            "stop frame history chips: open or delete one frame without clearing the rest",
        ],
    },
    {
        "version": "1.51.0",
        "date": "2026-12-16",
        "bullets": [
            "report: recoveries section lists the stuck-recovery taps with time, backoff and outcome",
        ],
    },
    {
        "version": "1.50.0",
        "date": "2026-12-16",
        "bullets": [
            "preset picker in settings: load a bundled farm/daily preset with one click",
        ],
    },
    {
        "version": "1.49.0",
        "date": "2026-12-16",
        "bullets": [
            "--report-html prints the standalone html report from the command line",
        ],
    },
    {
        "version": "1.48.1",
        "date": "2026-12-16",
        "bullets": [
            "run comparison vs the previous run, frame-free template health, over the 1.48.0 html report",
        ],
    },
    {
        "version": "1.48.0",
        "date": "2026-12-16",
        "bullets": [
            "html report: standalone dark page with theme and accent switches, no remote assets",
        ],
    },
    {
        "version": "1.47.0",
        "date": "2026-12-16",
        "bullets": [
            "tag-triggered release workflow: source zip plus release notes from the changelog",
        ],
    },
    {
        "version": "1.46.0",
        "date": "2026-12-16",
        "bullets": [
            "auto_restart_max: cap the automatic restarts so an idle loop cannot spin forever",
        ],
    },
    {
        "version": "1.45.0",
        "date": "2026-12-16",
        "bullets": [
            "webhook: opt-in started event fires as soon as a run (live or dry) begins",
        ],
    },
    {
        "version": "1.44.0",
        "date": "2026-12-16",
        "bullets": [
            "schedule days: pick the weekdays the automatic routine may fire on",
        ],
    },
    {
        "version": "1.43.0",
        "date": "2026-12-16",
        "bullets": [
            "template thumbnails in the actions editor, with a red ? when the template is missing",
        ],
    },
    {
        "version": "1.42.0",
        "date": "2026-12-16",
        "bullets": [
            "restore zip: load a backup back into this home — config, templates, history and schedule",
        ],
    },
    {
        "version": "1.41.0",
        "date": "2026-12-16",
        "bullets": [
            "backup zip: config, templates, run history and schedule counter in one download",
        ],
    },
    {
        "version": "1.40.0",
        "date": "2026-12-16",
        "bullets": [
            "history summary: runs, clean percent, averages, failures, recoveries and top stop reason",
            "history export: download every finished run as CSV or JSON",
        ],
    },
    {
        "version": "1.39.0",
        "date": "2026-12-16",
        "bullets": [
            "duplicate action button: copy an action right below with a unique name",
        ],
    },
    {
        "version": "1.38.0",
        "date": "2026-12-16",
        "bullets": [
            "stop frames keep their reason in a sidecar and show it under the thumbnail",
        ],
    },
    {
        "version": "1.37.0",
        "date": "2026-12-16",
        "bullets": [
            "start-hidden.vbs: double-click launcher with no console window or popups",
        ],
    },
    {
        "version": "1.36.0",
        "date": "2026-12-16",
        "bullets": [
            "themes panel: amber, teal, lime, sky, rose and rgb accents, dark by default",
        ],
    },
    {
        "version": "1.35.0",
        "date": "2026-12-16",
        "bullets": [
            "per-action hold_ms: a single action can long press while the rest keep tapping",
        ],
    },
    {
        "version": "1.34.0",
        "date": "2026-12-16",
        "bullets": [
            "dashboard verified at 1024-1920 widths; clear-frames button wraps at 1280 instead of overflowing",
        ],
    },
    {
        "version": "1.33.0",
        "date": "2026-12-16",
        "bullets": [
            "tap_hold_ms: long press in place via input swipe for buttons that need a hold",
        ],
    },
    {
        "version": "1.32.0",
        "date": "2026-12-15",
        "bullets": [
            "stop_frame_keep setting: how many stop frames stay under reports/ (1-50, default 10)",
        ],
    },
    {
        "version": "1.31.0",
        "date": "2026-12-15",
        "bullets": [
            "schedule counter persists in reports/schedule.json so the max-runs cap holds across restarts",
        ],
    },
    {
        "version": "1.30.0",
        "date": "2026-12-16",
        "bullets": [
            "four new synthetic blocker scenes: maintenance, update, session expired and tutorial",
            "recovery diagnostics: recovery_log records every blind tap, backoff and whether the screen moved on",
            "presets include update/login/skip actions that detect known blockers before blind recovery",
        ],
    },
    {
        "version": "1.29.0",
        "date": "2026-12-15",
        "bullets": [
            "clear history: DELETE /api/history drops the finished runs and removes reports/runs.jsonl",
        ],
    },
    {
        "version": "1.28.0",
        "date": "2026-12-15",
        "bullets": [
            "clear stop frames: DELETE /api/report/frames and a clear frames button on the Routine card",
        ],
    },
    {
        "version": "1.27.0",
        "date": "2026-12-15",
        "bullets": [
            "run report gains a History block listing the newest ten finished runs",
        ],
    },
    {
        "version": "1.26.0",
        "date": "2026-12-15",
        "bullets": [
            "--report and --report-json print the run report for a home folder and exit",
        ],
    },
    {
        "version": "1.25.0",
        "date": "2026-12-15",
        "bullets": [
            "run history and the today strip survive a restart via reports/runs.jsonl",
        ],
    },
    {
        "version": "1.24.0",
        "date": "2026-12-15",
        "bullets": [
            "run report gains a Schedule block, a Today block and their markdown tables",
        ],
    },
    {
        "version": "1.23.0",
        "date": "2026-12-15",
        "bullets": [
            "schedule_max_runs: the auto routine scheduler disarms itself after N automatic runs",
        ],
    },
    {
        "version": "1.22.0",
        "date": "2026-12-15",
        "bullets": [
            "deleting a referenced template warns in the dashboard toast what still uses it",
        ],
    },
    {
        "version": "1.21.0",
        "date": "2026-12-15",
        "bullets": [
            "deleting a template reports what still references it and warns in the log",
        ],
    },
    {
        "version": "1.20.0",
        "date": "2026-12-15",
        "bullets": [
            "per-action cooldown_jitter_pct: the cooldown after each fire varies +- that percent",
            "cooldown jitter column in the actions table",
        ],
    },
    {
        "version": "1.19.0",
        "date": "2026-12-15",
        "bullets": [
            "recovery backoff: wait doubles before each retry up to a cap, a real match resets it, Stop cuts it",
            "synthetic scenes for popup, connection lost, mailbox and battle, with a headless stuck-recovery proof",
            "recovery backoff fields in settings and an end-to-end popup + disconnect recovery test",
        ],
    },
    {
        "version": "1.18.0",
        "date": "2026-12-15",
        "bullets": [
            "auto routine scheduler: every N min inside an optional HH:MM window, Routine card toggle and countdown",
            "webhook events (stopped, failure_limit, auto_restart) with a send test button, and stop-frame snapshots",
            "today strip in the header (runs, taps, failures) and a crk-daily preset",
        ],
    },
    {
        "version": "1.17.0",
        "date": "2026-12-15",
        "bullets": [
            "retry cap: max_failures stops a run after N failed ticks with a clear reason",
            "recovery sequence: up to 4 close points tried in order, one per recovery",
            "per-action settle_ms, stop_kind taxonomy, check templates button, log filter and scene timing bars",
        ],
    },
    {
        "version": "1.16.0",
        "date": "2026-12-15",
        "bullets": [
            "stuck recovery: bounded blind taps on an unknown screen, quiet template for battles",
            "routine card: run routine once, step timeline with ms, stop reason, run history",
            "routine demo: popup recovery and mail popup scenes, 19 taps per two rounds",
        ],
    },
    {
        "version": "1.14.0",
        "date": "2026-12-15",
        "bullets": [
            "per-action gate_template: fire only while another template is on screen",
            "gate column in the actions table",
        ],
    },
    {
        "version": "1.13.0",
        "date": "2026-12-15",
        "bullets": [
            "run report: GET /api/report (JSON) and ?format=md (markdown sheet)",
            "run report button in the Log card",
            "full farm routine proof: tap_all tiles, confirm gate, lag + require_gone, stop template",
            "--routine demo seeds its templates and config on first start",
        ],
    },
    {
        "version": "1.12.0",
        "date": "2026-12-15",
        "bullets": [
            "per-action max_fires cap: an action parks after N fires per run",
            "session reset logs a marker line in the Log card",
        ],
    },
    {
        "version": "1.11.0",
        "date": "2026-12-15",
        "bullets": [
            "manual pause and resume from the Engine card (POST /api/engine/pause)",
            "copy log button next to download log",
        ],
    },
    {
        "version": "1.10.0",
        "date": "2026-12-15",
        "bullets": [
            "reset counters button in the Engine card (POST /api/engine/reset)",
            "startup profile: --profile NAME loads a saved config on boot",
            "action reorder buttons in the actions table",
        ],
    },
    {
        "version": "1.9.0",
        "date": "2026-12-15",
        "bullets": [
            "template rename: repoints actions, stop template and saved profiles",
            "doctor in the dashboard and from the CLI (--doctor) with the retry settings",
            "self-healing engine: exponential backoff and automatic adb reconnect",
            "grayscale matching, about 1.7x faster per template",
        ],
    },
    {
        "version": "1.8.0",
        "date": "2026-12-15",
        "bullets": [
            "rgb theme toggle: a hue that animates across the panel, off in reduced-motion",
            "update button with short changelog and an optional github release check",
            "adb retries a failed capture once, clamps taps to the screen and explains connect errors",
            "per-action fire counters in the engine stats",
        ],
    },
    {
        "version": "1.7.0",
        "date": "2026-12-15",
        "bullets": [
            "self-healing engine: failure backoff and automatic reconnect",
            "--doctor diagnostics pass",
        ],
    },
    {
        "version": "1.6.0",
        "date": "2026-12-15",
        "bullets": [
            "match_grayscale option compares luminance only",
            "grayscale toggle in the settings card",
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


def update_info(check: bool = False) -> dict:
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
    result = check_latest()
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
