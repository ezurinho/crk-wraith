"""Config model for CRK Wraith: one JSON file, validated on every write."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .scheduler import clean_days, clean_times
from urllib.parse import urlsplit

NAME_RE = re.compile(r"[^a-z0-9_-]+")
TAP_RE = re.compile(r"^\s*(-?\d+)\s*,\s*(-?\d+)\s*$")
SWIPE_RE = re.compile(r"^\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)\s*,\s*(-?\d+)(?:\s*,\s*(\d+))?\s*$")
SWIPE_DEFAULT_MS = 300
SWIPE_MAX_MS = 5000
HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
DEFAULT_PORT = 16384
WEBHOOK_EVENTS: tuple[str, ...] = ("started", "stopped", "failure_limit", "auto_restart", "daily_goal")
# `started` is opt-in: a fresh default config keeps the three end-of-run events only.
DEFAULT_WEBHOOK_EVENTS: tuple[str, ...] = ("stopped", "failure_limit", "auto_restart")
MAX_WEBHOOK_URL = 2048
# Windows device names: a template called "con" would open the console device, not a file
RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)


def sanitize_name(raw: str) -> str:
    """Lowercase slug used for template files and action names."""
    name = NAME_RE.sub("-", str(raw).strip().lower()).strip("-_")
    name = re.sub(r"-{2,}", "-", name)
    if not name:
        raise ValueError("name is empty after sanitising")
    name = name[:32]
    if name.lower() in RESERVED_NAMES:
        name = f"{name}-tpl"
    return name


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _as_int_default(value, default: int) -> int:
    """Optional int where 0 is a meaningful value (0 = off), so None/missing falls back to the default."""
    if value is None:
        return default
    if isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def _float_or_default(value, default: float) -> float:
    """Strict float field: null/missing falls back to the default, garbage still raises ValueError."""
    if value is None or isinstance(value, bool):
        return default
    return float(value)


def _int_or_default(value, default: int) -> int:
    """Strict int field: null/missing falls back to the default, garbage still raises ValueError."""
    if value is None or isinstance(value, bool):
        return default
    return int(value)


def _as_bool(value: object) -> bool:
    # JSON clients sometimes send "false"/"0" strings; bool("false") would flip them on
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _as_bool_default(value: object, default: bool) -> bool:
    """Optional bool: null/missing falls back to the field default instead of flipping it off."""
    if value is None:
        return default
    return _as_bool(value)


PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9._]*$")


def clean_webhook_url(raw: object) -> str:
    """Blank turns webhooks off; anything else must be an http(s) URL with a host."""
    text = str(raw or "").strip()
    if not text:
        return ""
    if len(text) > MAX_WEBHOOK_URL:
        raise ValueError("webhook_url is too long")
    parts = urlsplit(text)
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        raise ValueError("webhook_url must start with http:// or https://")
    return text


def clean_webhook_events(raw: object) -> list[str]:
    """Known event names only, deduped, canonical order; None/missing means the default three."""
    if raw is None:
        return list(DEFAULT_WEBHOOK_EVENTS)
    if isinstance(raw, str):
        items: list = [raw]
    elif isinstance(raw, (list, tuple)):
        items = list(raw)
    else:
        raise ValueError("webhook_events must be a list of event names")
    chosen: set[str] = set()
    for item in items:
        name = str(item).strip().lower()
        if not name:
            continue
        if name not in WEBHOOK_EVENTS:
            raise ValueError(f"unknown webhook event: {name!r} (use {', '.join(WEBHOOK_EVENTS)})")
        chosen.add(name)
    return [event for event in WEBHOOK_EVENTS if event in chosen]


def clean_hhmm(raw: object, label: str) -> str:
    """Optional clock time HH:MM (00:00-23:59); blank stays blank."""
    text = str(raw or "").strip()
    if not text:
        return ""
    if not HHMM_RE.match(text):
        raise ValueError(f"{label} must look like HH:MM (00:00-23:59) — got {text!r}")
    return text


def parse_point(raw: object, label: str) -> list[int] | None:
    """[x, y] or 'x,y' -> [int, int]; null/blank -> None; anything else raises ValueError."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    if isinstance(raw, str):
        match = TAP_RE.match(raw)
        if not match:
            raise ValueError(f"{label} must look like '640,360' — got {raw!r}")
        return [int(match.group(1)), int(match.group(2))]
    if isinstance(raw, (list, tuple)) and len(raw) == 2:
        return [int(raw[0]), int(raw[1])]
    raise ValueError(f"{label} must be [x, y] or null")


@dataclass
class ActionSpec:
    name: str
    template: str
    threshold: float = 0.82
    cooldown_ms: int = 900
    cooldown_jitter_pct: int = 0          # random +-% on the cooldown actually applied after each fire
    tap: list[int] | None = None          # fixed device point; wins over the match centre
    swipe: list[int] | None = None        # [x1, y1, x2, y2, ms]; swipe instead of tapping
    offset: list[int] = field(default_factory=lambda: [0, 0])
    roi: list[int] | None = None          # [x, y, w, h] search window; None = whole screen
    require_gone: bool = False            # after firing, wait until the template leaves the screen
    tap_all: bool = False                 # tap every match above threshold, not just the best
    confirm_ticks: int = 1                # consecutive matching ticks required before firing
    max_fires: int = 0                    # fire at most N times per run (counted per fire, not per hit); 0 = unlimited
    gate_template: str | None = None      # only fire while this template is on screen (whole frame, same threshold)
    settle_ms: int = 0                    # wait after this action's tap; 0 = use the global post_tap_ms
    hold_ms: int = 0                      # long press for this action's tap; 0 = use the global tap_hold_ms
    enabled: bool = True

    def normalised(self) -> ActionSpec:
        name = sanitize_name(self.name)
        tap = None
        if self.tap is not None:
            if len(self.tap) != 2:
                raise ValueError(f"{name}: tap needs [x, y]")
            tap = [int(self.tap[0]), int(self.tap[1])]
        swipe = None
        if self.swipe is not None:
            if not isinstance(self.swipe, (list, tuple)) or len(self.swipe) not in (4, 5):
                raise ValueError(f"{name}: swipe needs [x1, y1, x2, y2] or [x1, y1, x2, y2, ms]")
            try:
                sx1, sy1, sx2, sy2 = (int(value) for value in self.swipe[:4])
                sms = int(self.swipe[4]) if len(self.swipe) == 5 else SWIPE_DEFAULT_MS
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{name}: swipe coordinates must be numbers") from exc
            swipe = [max(0, sx1), max(0, sy1), max(0, sx2), max(0, sy2), int(clamp(sms, 1, SWIPE_MAX_MS))]
        offset = list(self.offset) if self.offset is not None else [0, 0]
        if len(offset) != 2:
            raise ValueError(f"{name}: offset needs [dx, dy]")
        roi = None
        if self.roi is not None:
            if len(self.roi) != 4:
                raise ValueError(f"{name}: roi needs [x, y, w, h]")
            rx, ry, rw, rh = (int(v) for v in self.roi)
            if rw < 4 or rh < 4:
                raise ValueError(f"{name}: roi is smaller than 4x4")
            roi = [max(0, rx), max(0, ry), int(clamp(rw, 4, 8192)), int(clamp(rh, 4, 8192))]
        return ActionSpec(
            name=name,
            template=sanitize_name(self.template),
            threshold=round(clamp(float(self.threshold), 0.05, 0.999), 3),
            cooldown_ms=int(clamp(int(self.cooldown_ms), 0, 600_000)),
            cooldown_jitter_pct=int(clamp(_as_int_default(self.cooldown_jitter_pct, 0), 0, 100)),
            tap=tap,
            swipe=swipe,
            offset=[int(offset[0]), int(offset[1])],
            roi=roi,
            require_gone=bool(self.require_gone),
            tap_all=bool(self.tap_all),
            confirm_ticks=int(clamp(int(self.confirm_ticks), 1, 10)),
            max_fires=int(clamp(_as_int_default(self.max_fires, 0), 0, 1_000_000)),
            gate_template=sanitize_name(self.gate_template) if str(self.gate_template or "").strip() else None,
            settle_ms=int(clamp(_as_int_default(self.settle_ms, 0), 0, 10_000)),
            hold_ms=int(clamp(_as_int_default(self.hold_ms, 0), 0, 3000)),
            enabled=bool(self.enabled),
        )

    def to_json(self) -> dict:
        return {
            "name": self.name,
            "template": self.template,
            "threshold": self.threshold,
            "cooldown_ms": self.cooldown_ms,
            "cooldown_jitter_pct": self.cooldown_jitter_pct,
            "tap": list(self.tap) if self.tap else None,
            "swipe": list(self.swipe) if self.swipe else None,
            "offset": list(self.offset),
            "roi": list(self.roi) if self.roi else None,
            "require_gone": self.require_gone,
            "tap_all": self.tap_all,
            "confirm_ticks": self.confirm_ticks,
            "max_fires": self.max_fires,
            "gate_template": self.gate_template,
            "settle_ms": self.settle_ms,
            "hold_ms": self.hold_ms,
            "enabled": self.enabled,
        }

    @classmethod
    def from_json(cls, raw: dict) -> ActionSpec:
        if not isinstance(raw, dict):
            raise ValueError("action must be a JSON object")
        try:
            tap = raw.get("tap")
            if isinstance(tap, str):
                match = TAP_RE.match(tap)
                if not match:
                    raise ValueError(f"tap must look like '640,360' — got {tap!r}")
                tap = [int(match.group(1)), int(match.group(2))]
            elif tap is not None and len(tap) != 2:
                raise ValueError("tap must be [x, y] or null")
            swipe = raw.get("swipe")
            if isinstance(swipe, str):
                match = SWIPE_RE.match(swipe)
                if not match:
                    raise ValueError(
                        f"swipe must look like 'x1,y1,x2,y2' or 'x1,y1,x2,y2,ms' — got {swipe!r}"
                    )
                swipe = [int(match.group(i)) for i in (1, 2, 3, 4)]
                if match.group(5) is not None:
                    swipe.append(int(match.group(5)))
            elif swipe is not None and (not isinstance(swipe, (list, tuple)) or len(swipe) not in (4, 5)):
                raise ValueError("swipe must be [x1, y1, x2, y2] or [x1, y1, x2, y2, ms] or null")
            roi = raw.get("roi")
            if roi is not None and len(roi) != 4:
                raise ValueError("roi must be [x, y, w, h] or null")
            offset = raw.get("offset")
            return cls(
                name=str(raw["name"]),
                template=str(raw["template"]),
                threshold=_float_or_default(raw.get("threshold"), 0.82),
                cooldown_ms=_int_or_default(raw.get("cooldown_ms"), 900),
                cooldown_jitter_pct=_as_int_default(raw.get("cooldown_jitter_pct"), 0),
                tap=tap,
                swipe=swipe,
                offset=list(offset) if offset is not None else [0, 0],
                roi=list(roi) if roi is not None else None,
                require_gone=_as_bool_default(raw.get("require_gone"), False),
                tap_all=_as_bool_default(raw.get("tap_all"), False),
                confirm_ticks=int(raw.get("confirm_ticks") or 1),
                max_fires=_as_int_default(raw.get("max_fires"), 0),
                gate_template=raw.get("gate_template") or None,
                settle_ms=_as_int_default(raw.get("settle_ms"), 0),
                hold_ms=_as_int_default(raw.get("hold_ms"), 0),
                enabled=_as_bool_default(raw.get("enabled"), True),
            )
        except KeyError as exc:
            raise ValueError(f"action is missing '{exc.args[0]}'") from exc


@dataclass
class Config:
    confidence: float = 0.82
    tick_ms: int = 700
    template_width: int = 0               # 0 = templates already match the device resolution
    tap_jitter_px: int = 0                # random +-px on every tap
    tick_jitter_pct: int = 0              # random +-% on the tick period
    fast_capture: bool = True             # raw screencap, falls back to PNG on failure
    match_grayscale: bool = False         # match on luminance only: ~1.7x faster, colour-blind
    require_package: str = ""             # pause unless this android package is in front
    start_delay_s: int = 0                # 0 = off; seconds to wait before the first tick
    launch_on_start: bool = False         # open the game before the engine starts
    wake_on_start: bool = True            # wake the screen and dismiss the lock screen before the engine starts
    max_runtime_s: int = 0                # 0 = run until stopped
    idle_limit_ticks: int = 0             # 0 = never stop on misses
    post_tap_ms: int = 0                  # minimum settle time after any tap
    tap_hold_ms: int = 0                  # 0 = input tap; 1..3000 = long press for that many ms
    retry_base_ms: int = 1000             # first wait after a failed tick; doubles each failure
    retry_max_ms: int = 15000             # cap on the failure backoff
    reconnect_after: int = 3              # try device.connect() every N consecutive failures; 0 = never
    max_failures: int = 0                 # 0 = unlimited; consecutive failed ticks before the run stops
    stop_template: str = ""               # stop when this template matches at `confidence`
    quiet_template: str = ""              # expected idle screen (battle): holds off stuck recovery
    auto_restart: bool = False            # a stop condition starts a fresh run instead of ending the loop
    auto_restart_wait_s: int = 0          # pause before that fresh run
    auto_restart_max: int = 0             # 0 = unlimited; stop after N automatic restarts
    daily_tap_goal: int = 0               # 0 = off; target for taps counted today
    stop_at_daily_goal: bool = False      # stop the engine when today's taps reach daily_tap_goal
    save_stop_frame: bool = True          # keep the last frame as reports/stop-<stamp>.png on a natural stop
    stop_frame_keep: int = 10             # 1..50 stop frames kept under reports/
    full_auto: bool = False               # self-driving loop: kingdom, missions, gifts, arena, stages, repeat
    full_auto_rounds: int = 0             # 0 = keep repeating forever
    full_auto_daily_rounds: int = 0       # 0 = unlimited; top bot stops after N rounds per day
    full_auto_launch: bool = True         # open the game when another app is in front
    schedule_enabled: bool = False        # run routine automatically every schedule_every_min minutes
    schedule_every_min: int = 60          # 5..1440 minutes between automatic routine runs
    schedule_max_runs: int = 0            # 0 = unlimited; disarm the schedule after N automatic runs
    schedule_times: str = ""              # "09:00,21:30"; non-empty runs at those clock times instead of every_min
    schedule_window_start: str = ""       # "HH:MM"; blank = any time (window needs both ends)
    schedule_window_end: str = ""
    schedule_days: str = "1234567"        # ISO weekdays the schedule may fire on; 1=Mon .. 7=Sun
    schedule_profile: str = ""            # saved profile loaded before each automatic run (blank = current config)
    webhook_url: str = ""                 # http(s) URL for run events; blank = off
    webhook_events: list[str] = field(default_factory=lambda: list(DEFAULT_WEBHOOK_EVENTS))
    event_name: str = ""                  # current in-game event name shown on the event card; blank = none
    event_from: str = ""                  # "YYYY-MM-DD HH:MM" local start of the event; blank = unknown
    event_to: str = ""                    # "YYYY-MM-DD HH:MM" local end of the event; blank = unknown
    stuck_after_ticks: int = 0            # 0 = off; consecutive idle ticks before a blind recovery tap
    recover_max: int = 3                  # ceiling on recovery taps per run before the engine stops
    recover_tap: list[int] | None = None  # blind tap point [x, y] used when nothing matches
    recover_taps: list[list[int]] = field(default_factory=list)  # close-tap sequence tried in order (max 4)
    recover_wait_ms: int = 0              # wait before the first recovery tap; doubles per attempt
    recover_wait_max_ms: int = 8000       # cap on that exponential recovery backoff
    actions: list[ActionSpec] = field(default_factory=list)

    def recovery_points(self) -> list[list[int]]:
        """Recovery tap sequence, oldest single-point config included."""
        if self.recover_taps:
            return [list(point) for point in self.recover_taps]
        if self.recover_tap:
            return [list(self.recover_tap)]
        return []

    def normalised(self) -> Config:
        actions = [action.normalised() for action in self.actions]
        seen: set[str] = set()
        for action in actions:
            if action.name in seen:
                raise ValueError(f"duplicate action name: {action.name}")
            seen.add(action.name)
        package = str(self.require_package or "").strip().lower()
        if package and not PACKAGE_RE.match(package):
            raise ValueError(f"require_package is not an android package: {package!r}")
        stop_template = str(self.stop_template or "").strip()
        if stop_template:
            try:
                stop_template = sanitize_name(stop_template)
            except ValueError:
                stop_template = ""      # punctuation only / empty slug: treat as no stop gate
        quiet_template = str(self.quiet_template or "").strip()
        if quiet_template:
            try:
                quiet_template = sanitize_name(quiet_template)
            except ValueError:
                quiet_template = ""
        recover_point = parse_point(self.recover_tap, "recover_tap") if self.recover_tap is not None else None
        if self.recover_taps is None:
            raw_taps: list = []
        elif isinstance(self.recover_taps, (list, tuple)):
            raw_taps = list(self.recover_taps)
        else:
            raise ValueError("recover_taps must be a list of [x, y] points")
        recover_points: list[list[int]] = []
        for item in raw_taps:
            point = parse_point(item, "recover_taps")
            if point is not None:
                recover_points.append(point)
        recover_points = recover_points[:4]
        raw_profile = str(self.schedule_profile or "").strip()
        try:
            schedule_profile = sanitize_name(raw_profile) if raw_profile else ""
        except ValueError:
            schedule_profile = ""
        window_start = clean_hhmm(self.schedule_window_start, "schedule_window_start")
        window_end = clean_hhmm(self.schedule_window_end, "schedule_window_end")
        if bool(window_start) != bool(window_end):
            raise ValueError("schedule window needs both schedule_window_start and schedule_window_end")
        if window_start and window_start == window_end:
            raise ValueError("schedule window start and end cannot be the same time")
        webhook_url = clean_webhook_url(self.webhook_url)
        webhook_events = clean_webhook_events(self.webhook_events)
        retry_base = int(clamp(int(self.retry_base_ms), 200, 60_000))
        retry_max = int(clamp(int(self.retry_max_ms), 1_000, 120_000))
        if retry_max < retry_base:
            retry_max = retry_base
        recover_wait = int(clamp(int(self.recover_wait_ms), 0, 30_000))
        recover_wait_max = int(clamp(int(self.recover_wait_max_ms), 0, 120_000))
        if recover_wait_max < recover_wait:
            recover_wait_max = recover_wait
        return Config(
            confidence=round(clamp(float(self.confidence), 0.05, 0.999), 3),
            tick_ms=int(clamp(int(self.tick_ms), 150, 10_000)),
            template_width=int(clamp(int(self.template_width), 0, 8192)),
            tap_jitter_px=int(clamp(int(self.tap_jitter_px), 0, 64)),
            tick_jitter_pct=int(clamp(int(self.tick_jitter_pct), 0, 75)),
            fast_capture=bool(self.fast_capture),
            match_grayscale=bool(self.match_grayscale),
            require_package=package,
            start_delay_s=int(clamp(_as_int_default(self.start_delay_s, 0), 0, 30)),
            launch_on_start=_as_bool(self.launch_on_start),
            wake_on_start=_as_bool(self.wake_on_start),
            max_runtime_s=int(clamp(int(self.max_runtime_s), 0, 86_400)),
            idle_limit_ticks=int(clamp(int(self.idle_limit_ticks), 0, 1_000_000)),
            post_tap_ms=int(clamp(int(self.post_tap_ms), 0, 10_000)),
            tap_hold_ms=int(clamp(int(self.tap_hold_ms), 0, 3000)),
            retry_base_ms=retry_base,
            retry_max_ms=retry_max,
            reconnect_after=int(clamp(int(self.reconnect_after), 0, 100)),
            max_failures=int(clamp(_as_int_default(self.max_failures, 0), 0, 10_000)),
            stop_template=stop_template,
            quiet_template=quiet_template,
            auto_restart=bool(self.auto_restart),
            auto_restart_wait_s=int(clamp(_as_int_default(self.auto_restart_wait_s, 0), 0, 3600)),
            auto_restart_max=int(clamp(_as_int_default(self.auto_restart_max, 0), 0, 1000)),
            daily_tap_goal=int(clamp(_as_int_default(self.daily_tap_goal, 0), 0, 1_000_000)),
            stop_at_daily_goal=_as_bool(self.stop_at_daily_goal),
            save_stop_frame=_as_bool(self.save_stop_frame),
            stop_frame_keep=int(clamp(_as_int_default(self.stop_frame_keep, 10), 1, 50)),
            full_auto=_as_bool(self.full_auto),
            full_auto_rounds=int(clamp(_as_int_default(self.full_auto_rounds, 0), 0, 1000)),
            full_auto_daily_rounds=int(clamp(_as_int_default(self.full_auto_daily_rounds, 0), 0, 1000)),
            full_auto_launch=_as_bool(self.full_auto_launch),
            schedule_enabled=_as_bool(self.schedule_enabled),
            schedule_every_min=int(clamp(_as_int_default(self.schedule_every_min, 60), 5, 1440)),
            schedule_max_runs=int(clamp(_as_int_default(self.schedule_max_runs, 0), 0, 10000)),
            schedule_times=clean_times(self.schedule_times),
            schedule_window_start=window_start,
            schedule_window_end=window_end,
            schedule_days=clean_days(self.schedule_days),
            schedule_profile=schedule_profile,
            webhook_url=webhook_url,
            webhook_events=webhook_events,
            event_name=str(self.event_name or "").strip()[:80],
            event_from=str(self.event_from or "").strip()[:32],
            event_to=str(self.event_to or "").strip()[:32],
            stuck_after_ticks=int(clamp(_as_int_default(self.stuck_after_ticks, 0), 0, 1000)),
            recover_max=int(clamp(_as_int_default(self.recover_max, 3), 0, 100)),
            recover_tap=recover_point,
            recover_taps=recover_points,
            recover_wait_ms=recover_wait,
            recover_wait_max_ms=max(recover_wait, recover_wait_max),
            actions=actions,
        )

    def to_json(self) -> dict:
        return {
            "confidence": self.confidence,
            "tick_ms": self.tick_ms,
            "template_width": self.template_width,
            "tap_jitter_px": self.tap_jitter_px,
            "tick_jitter_pct": self.tick_jitter_pct,
            "fast_capture": self.fast_capture,
            "match_grayscale": self.match_grayscale,
            "require_package": self.require_package,
            "start_delay_s": self.start_delay_s,
            "launch_on_start": self.launch_on_start,
            "wake_on_start": self.wake_on_start,
            "max_runtime_s": self.max_runtime_s,
            "idle_limit_ticks": self.idle_limit_ticks,
            "post_tap_ms": self.post_tap_ms,
            "tap_hold_ms": self.tap_hold_ms,
            "retry_base_ms": self.retry_base_ms,
            "retry_max_ms": self.retry_max_ms,
            "reconnect_after": self.reconnect_after,
            "max_failures": self.max_failures,
            "stop_template": self.stop_template,
            "quiet_template": self.quiet_template,
            "auto_restart": self.auto_restart,
            "auto_restart_wait_s": self.auto_restart_wait_s,
            "auto_restart_max": self.auto_restart_max,
            "daily_tap_goal": self.daily_tap_goal,
            "stop_at_daily_goal": self.stop_at_daily_goal,
            "save_stop_frame": self.save_stop_frame,
            "stop_frame_keep": self.stop_frame_keep,
            "full_auto": self.full_auto,
            "full_auto_rounds": self.full_auto_rounds,
            "full_auto_daily_rounds": self.full_auto_daily_rounds,
            "full_auto_launch": self.full_auto_launch,
            "schedule_enabled": self.schedule_enabled,
            "schedule_every_min": self.schedule_every_min,
            "schedule_max_runs": self.schedule_max_runs,
            "schedule_times": self.schedule_times,
            "schedule_window_start": self.schedule_window_start,
            "schedule_window_end": self.schedule_window_end,
            "schedule_days": self.schedule_days,
            "schedule_profile": self.schedule_profile,
            "webhook_url": self.webhook_url,
            "webhook_events": list(self.webhook_events),
            "event_name": self.event_name,
            "event_from": self.event_from,
            "event_to": self.event_to,
            "stuck_after_ticks": self.stuck_after_ticks,
            "recover_max": self.recover_max,
            "recover_tap": list(self.recover_tap) if self.recover_tap else None,
            "recover_taps": [list(point) for point in self.recover_taps],
            "recover_wait_ms": self.recover_wait_ms,
            "recover_wait_max_ms": self.recover_wait_max_ms,
            "actions": [action.to_json() for action in self.actions],
        }

    @classmethod
    def from_json(cls, raw: dict) -> Config:
        if not isinstance(raw, dict):
            raise ValueError("config must be a JSON object")
        actions_raw = raw.get("actions")
        if actions_raw is None:
            actions_raw = []
        if not isinstance(actions_raw, list):
            raise ValueError("actions must be a list")
        return cls(
            confidence=_float_or_default(raw.get("confidence"), 0.82),
            tick_ms=_int_or_default(raw.get("tick_ms"), 700),
            template_width=_int_or_default(raw.get("template_width"), 0),
            tap_jitter_px=_int_or_default(raw.get("tap_jitter_px"), 0),
            tick_jitter_pct=_int_or_default(raw.get("tick_jitter_pct"), 0),
            fast_capture=_as_bool_default(raw.get("fast_capture"), True),
            match_grayscale=_as_bool_default(raw.get("match_grayscale"), False),
            require_package=str(raw.get("require_package") or ""),
            start_delay_s=_as_int_default(raw.get("start_delay_s"), 0),
            launch_on_start=_as_bool_default(raw.get("launch_on_start"), False),
            wake_on_start=_as_bool_default(raw.get("wake_on_start"), True),
            max_runtime_s=_int_or_default(raw.get("max_runtime_s"), 0),
            idle_limit_ticks=_int_or_default(raw.get("idle_limit_ticks"), 0),
            post_tap_ms=_as_int_default(raw.get("post_tap_ms"), 0),
            tap_hold_ms=_as_int_default(raw.get("tap_hold_ms"), 0),
            retry_base_ms=_as_int_default(raw.get("retry_base_ms"), 1000),
            retry_max_ms=_as_int_default(raw.get("retry_max_ms"), 15000),
            reconnect_after=_as_int_default(raw.get("reconnect_after"), 3),
            max_failures=_as_int_default(raw.get("max_failures"), 0),
            stop_template=str(raw.get("stop_template") or ""),
            quiet_template=str(raw.get("quiet_template") or ""),
            auto_restart=_as_bool_default(raw.get("auto_restart"), False),
            auto_restart_wait_s=_as_int_default(raw.get("auto_restart_wait_s"), 0),
            auto_restart_max=_as_int_default(raw.get("auto_restart_max"), 0),
            daily_tap_goal=_as_int_default(raw.get("daily_tap_goal"), 0),
            stop_at_daily_goal=_as_bool_default(raw.get("stop_at_daily_goal"), False),
            save_stop_frame=_as_bool_default(raw.get("save_stop_frame"), True),
            stop_frame_keep=_as_int_default(raw.get("stop_frame_keep"), 10),
            full_auto=_as_bool_default(raw.get("full_auto"), False),
            full_auto_rounds=_as_int_default(raw.get("full_auto_rounds"), 0),
            full_auto_daily_rounds=_as_int_default(raw.get("full_auto_daily_rounds"), 0),
            full_auto_launch=_as_bool_default(raw.get("full_auto_launch"), True),
            schedule_enabled=_as_bool_default(raw.get("schedule_enabled"), False),
            schedule_every_min=_as_int_default(raw.get("schedule_every_min"), 60),
            schedule_max_runs=_as_int_default(raw.get("schedule_max_runs"), 0),
            schedule_times=str(raw.get("schedule_times") or ""),
            schedule_window_start=str(raw.get("schedule_window_start") or ""),
            schedule_window_end=str(raw.get("schedule_window_end") or ""),
            schedule_days=str(raw.get("schedule_days") or "1234567"),
            schedule_profile=str(raw.get("schedule_profile") or ""),
            webhook_url=str(raw.get("webhook_url") or ""),
            webhook_events=(raw["webhook_events"] if "webhook_events" in raw else list(DEFAULT_WEBHOOK_EVENTS)),
            event_name=str(raw.get("event_name") or "")[:80],
            event_from=str(raw.get("event_from") or "")[:32],
            event_to=str(raw.get("event_to") or "")[:32],
            stuck_after_ticks=_as_int_default(raw.get("stuck_after_ticks"), 0),
            recover_max=_as_int_default(raw.get("recover_max"), 3),
            recover_tap=parse_point(raw.get("recover_tap"), "recover_tap"),
            recover_taps=raw.get("recover_taps") or [],
            recover_wait_ms=_as_int_default(raw.get("recover_wait_ms"), 0),
            recover_wait_max_ms=_as_int_default(raw.get("recover_wait_max_ms"), 8000),
            actions=[ActionSpec.from_json(item) for item in actions_raw],
        ).normalised()

    @classmethod
    def load(cls, path: Path) -> Config:
        path = Path(path)
        if not path.is_file():
            return default_config()
        return cls.from_json(json.loads(path.read_text(encoding="utf-8")))

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(self.to_json(), indent=2) + "\n"
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)


# First-run outline. Actions stay listed even before the PNG exists so the
# dashboard shows what is still missing; the engine warns once per template.
DEFAULT_ACTIONS: tuple[tuple[str, int], ...] = (
    ("claim", 1500),
    ("confirm", 1200),
    ("ok", 1000),
    ("replay", 1500),
    ("ready", 1800),
    ("play", 2000),
)


def default_config() -> Config:
    return Config(
        actions=[
            ActionSpec(name=name, template=name, cooldown_ms=cooldown)
            for name, cooldown in DEFAULT_ACTIONS
        ]
    )


def default_home() -> Path:
    """Repository root: config/, templates/ and shots/ sit beside the package."""
    return Path(__file__).resolve().parent.parent
