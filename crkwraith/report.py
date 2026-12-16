"""Session report: the current run summarised for a human — JSON for tools, markdown for reading."""
from __future__ import annotations

from datetime import datetime

from . import __version__

CONFIG_KEYS = (
    "confidence",
    "tick_ms",
    "tap_jitter_px",
    "tick_jitter_pct",
    "fast_capture",
    "match_grayscale",
    "max_runtime_s",
    "idle_limit_ticks",
    "post_tap_ms",
    "retry_base_ms",
    "retry_max_ms",
    "reconnect_after",
    "stop_template",
    "require_package",
)


HISTORY_ROWS = 10            # finished runs listed in the report's history table


def _history_row(run: dict) -> dict:
    """Keep the numeric fields and the stop reason of one finished run; timestamps are left out."""
    return {
        "duration_s": run.get("duration_s"),
        "taps": run.get("taps"),
        "ticks": run.get("ticks"),
        "failures": run.get("failures"),
        "stop_reason": run.get("stop_reason") or "",
        "dry": bool(run.get("dry", False)),
    }


def build_report(snap: dict, generated_at: str | None = None) -> dict:
    """Collect the run summary from a dashboard snapshot. Pure: no device, no clock unless asked."""
    now = generated_at or datetime.now().isoformat(timespec="seconds")
    engine = dict(snap.get("engine") or {})
    counts = dict(engine.get("action_counts") or {})
    parked = set(engine.get("parked") or [])
    actions = []
    for action in (snap.get("config") or {}).get("actions", []):
        name = action.get("name", "")
        actions.append({
            "name": name,
            "template": action.get("template", ""),
            "enabled": bool(action.get("enabled", True)),
            "threshold": action.get("threshold"),
            "cooldown_ms": action.get("cooldown_ms"),
            "confirm_ticks": action.get("confirm_ticks"),
            "max_fires": action.get("max_fires", 0),
            "gate_template": action.get("gate_template"),
            "hold_ms": int(action.get("hold_ms") or 0),
            "require_gone": bool(action.get("require_gone", False)),
            "tap_all": bool(action.get("tap_all", False)),
            "fires": int(counts.get(name, 0)),
            "parked": name in parked,
        })
    cfg = {key: (snap.get("config") or {}).get(key) for key in CONFIG_KEYS}
    device = snap.get("device") or {}
    return {
        "generated_at": now,
        "version": snap.get("version") or __version__,
        "device": {
            "demo": bool(device.get("demo", False)),
            "connected": bool(device.get("connected", False)),
            "serial": device.get("serial"),
            "port": device.get("port"),
            "width": device.get("width", 0),
            "height": device.get("height", 0),
        },
        "engine": engine,
        "actions": actions,
        "config": cfg,
        "templates": [t.get("name", "") for t in snap.get("templates", [])],
        "stop_frames": [dict(frame) for frame in (snap.get("stop_frames") or [])],
        "history": [_history_row(run) for run in (engine.get("history") or [])[:HISTORY_ROWS]],
        "schedule": dict(snap.get("schedule") or {}),
        "today": dict(snap.get("today") or {}),
    }


def _cell(value: object) -> str:
    if value is None or value == "":
        return "-"
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def _window_cell(sched: dict) -> str:
    """`HH:MM-HH:MM` when both ends are set, else `any time`."""
    start = sched.get("window_start") or ""
    end = sched.get("window_end") or ""
    return f"{start}-{end}" if start and end else "any time"


def render_markdown(report: dict) -> str:
    """Render a report dict as a markdown sheet: header, engine numbers, actions table, config."""
    engine = report.get("engine") or {}
    device = report.get("device") or {}
    frames = report.get("stop_frames") or []
    latest_frame = frames[0].get("name") if frames else None
    lines = [
        f"# CRK Wraith run report — {report.get('generated_at', '')}",
        "",
        f"- version: {report.get('version', '')}",
        (f"- device: demo ({device.get('width')}x{device.get('height')})" if device.get("demo")
         else f"- device: adb ({device.get('serial') or 'none'}, {device.get('width')}x{device.get('height')})"),
        f"- templates: {len(report.get('templates') or [])}",
        "",
    ]
    if not engine:
        lines += ["No engine in this session.", ""]
    else:
        state = "idle"
        if engine.get("running"):
            state = "paused" if engine.get("paused") else "running"
        if engine.get("paused_manual"):
            state = "paused (manual)"
        elif engine.get("paused") and engine.get("running"):
            state = "paused (waiting for package)"
        lines += [
            "## Engine",
            "",
            "| field | value |",
            "|---|---|",
            f"| state | {state}{' (dry run)' if engine.get('dry') else ''} |",
            f"| uptime | {engine.get('uptime', 0)} s |",
            f"| ticks | {engine.get('ticks', 0)} |",
            f"| taps | {engine.get('taps', 0)} |",
            f"| idle ticks | {engine.get('idle', 0)} |",
            f"| fps | {engine.get('fps', 0)} |",
            f"| failures | {engine.get('failures', 0)} |",
            f"| reconnects | {engine.get('reconnects', 0)} |",
            f"| stop reason | {_cell(engine.get('stop_reason') or '-')} |",
            f"| last action | {_cell(engine.get('last_action') or '-')} |",
            f"| last score | {engine.get('last_score', 0)} |",
            f"| last target | {_cell(engine.get('last_target') or '-')} |",
            f"| last error | {_cell(engine.get('last_error') or '-')} |",
            f"| missing | {_cell(', '.join(engine.get('missing') or []))} |",
            f"| last stop frame | {_cell(latest_frame or '-')} |",
            "",
        ]
    actions = report.get("actions") or []
    lines += ["## Actions", ""]
    if not actions:
        lines += ["No actions configured.", ""]
    else:
        lines += [
            "| action | template | gate | on | fires | max | parked | threshold | cooldown ms | confirm | gone | all |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for a in actions:
            lines.append(
                f"| {_cell(a['name'])} | {_cell(a['template'])} | {_cell(a['gate_template'])} "
                f"| {'yes' if a['enabled'] else 'no'} "
                f"| {a['fires']} | {_cell(a['max_fires'])} | {'yes' if a['parked'] else 'no'} "
                f"| {_cell(a['threshold'])} | {_cell(a['cooldown_ms'])} | {_cell(a['confirm_ticks'])} "
                f"| {'yes' if a['require_gone'] else 'no'} | {'yes' if a['tap_all'] else 'no'} |"
            )
        lines.append("")
    lines += [
        "## Config",
        "",
        "| key | value |",
        "|---|---|",
    ]
    for key, value in (report.get("config") or {}).items():
        lines.append(f"| {key} | {_cell(value)} |")
    lines.append("")
    history = report.get("history") or []
    lines += ["## History", ""]
    if history:
        lines += ["| stop reason | duration (s) | taps | ticks | failures | dry |",
                  "|---|---|---|---|---|---|"]
        for run in history:
            lines.append(
                f"| {_cell(run.get('stop_reason'))} | {_cell(run.get('duration_s'))} | "
                f"{_cell(run.get('taps'))} | {_cell(run.get('ticks'))} | "
                f"{_cell(run.get('failures'))} | {'yes' if run.get('dry') else 'no'} |")
    else:
        lines.append("No finished runs recorded yet.")
    lines.append("")
    sched = report.get("schedule") or {}
    today = report.get("today") or {}
    lines += [
        "## Schedule",
        "",
        "| field | value |",
        "|---|---|",
        f"| enabled | {'yes' if sched.get('enabled') else 'no'} |",
        f"| every | {_cell(sched.get('every_min'))} min |",
        f"| window | {_cell(_window_cell(sched))} |",
        f"| runs done | {_cell(sched.get('runs_done'))} |",
        f"| max runs | {_cell(sched.get('max_runs'))} |",
        f"| cap reached | {'yes' if sched.get('cap_reached') else 'no'} |",
        f"| next run | {_cell(sched.get('next_run_in_s'))} s |",
        "",
        "## Today",
        "",
        "| field | value |",
        "|---|---|",
        f"| date | {_cell(today.get('date'))} |",
        f"| runs | {_cell(today.get('runs'))} |",
        f"| taps | {_cell(today.get('taps'))} |",
        f"| failures | {_cell(today.get('failures'))} |",
        "",
    ]
    lines += ["## Stop frames", ""]
    if frames:
        lines += [f"- {_cell(frame.get('name'))} ({frame.get('bytes', 0)} bytes)" for frame in frames[:10]]
    else:
        lines.append("No stop frames saved.")
    lines.append("")
    return "\n".join(lines)
