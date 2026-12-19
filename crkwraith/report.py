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
    "daily_tap_goal",
    "schedule_times",
)


HISTORY_ROWS = 10            # finished runs listed in the report's history table
RECOVERY_ROWS = 8            # recovery taps listed in the report (engine keeps at most this many)


def _history_row(run: dict) -> dict:
    """Keep the numeric fields and the stop reason of one finished run; timestamps are left out."""
    row = {
        "duration_s": run.get("duration_s"),
        "taps": run.get("taps"),
        "ticks": run.get("ticks"),
        "failures": run.get("failures"),
        "stop_reason": run.get("stop_reason") or "",
        "dry": bool(run.get("dry", False)),
    }
    tag = str(run.get("tag") or "").strip()
    note = str(run.get("note") or "").strip()
    if tag:
        row["tag"] = tag
    if note:
        row["note"] = note
    return row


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


def build_diagnostics(snapshot: dict, health: dict, quality: dict, events: list[dict], now: str | None = None) -> dict:
    """One JSON bundle for troubleshooting: no config secrets, just live numbers and checks."""
    engine = snapshot.get("engine") or {}
    history = summarize_history(engine.get("history") or [])
    keep = ("running", "dry", "paused", "taps", "failures", "recoveries", "stop_reason",
            "duration_s", "action_counts", "parked")
    return {
        "schema": "crk-diagnostics",
        "version": snapshot.get("version") or __version__,
        "generated_at": now or datetime.now().isoformat(timespec="seconds"),
        "device": dict(snapshot.get("device") or {}),
        "engine": {key: engine.get(key) for key in keep if key in engine},
        "schedule": dict(snapshot.get("schedule") or {}),
        "today": dict(snapshot.get("today") or {}),
        "templates": {
            "count": len(snapshot.get("templates") or []),
            "health": health,
            "quality": quality,
        },
        "history": history,
        "events": [dict(event) for event in (events or [])[-80:]],
    }


def _cell(value: object) -> str:
    if value is None or value == "":
        return "-"
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def _clock(epoch: object) -> str:
    """Epoch seconds as local HH:MM:SS; anything unreadable becomes a dash."""
    try:
        return datetime.fromtimestamp(float(epoch)).strftime("%H:%M:%S")
    except (TypeError, ValueError, OSError, OverflowError):
        return "-"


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
        lines += ["| stop reason | duration (s) | taps | ticks | failures | dry | tag | note |",
                  "|---|---|---|---|---|---|---|---|"]
        for run in history:
            lines.append(
                f"| {_cell(run.get('stop_reason'))} | {_cell(run.get('duration_s'))} | "
                f"{_cell(run.get('taps'))} | {_cell(run.get('ticks'))} | "
                f"{_cell(run.get('failures'))} | {'yes' if run.get('dry') else 'no'} | "
                f"{_cell(run.get('tag'))} | {_cell(run.get('note'))} |")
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
    ]
    if str(sched.get("times") or "").strip():
        lines.append(f"| times | {_cell(sched.get('times'))} |")
    lines += [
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
    ]
    if int(today.get("tap_goal") or 0) > 0:
        lines.append(f"| tap goal | {_cell(today.get('goal_pct'))}% "
                     f"({_cell(today.get('taps'))} / {_cell(today.get('tap_goal'))}) |")
    lines += [""]
    recoveries = (report.get("engine") or {}).get("recovery_log") or []
    lines += ["## Recoveries", ""]
    if recoveries:
        lines += ["| time | tap | attempt | backoff ms | stuck ticks | resolved |", "|---|---|---|---|---|---|"]
        for entry in recoveries[-RECOVERY_ROWS:]:
            lines.append(
                f"| {_cell(_clock(entry.get('at')))} | ({entry.get('x')}, {entry.get('y')}) | "
                f"{_cell(entry.get('attempt'))} | {_cell(entry.get('backoff_ms'))} | "
                f"{_cell(entry.get('stuck_ticks'))} | {'yes' if entry.get('resolved') else 'no'} |")
    else:
        lines.append("No recovery taps this run.")
    lines.append("")
    lines += ["## Stop frames", ""]
    if frames:
        lines += [f"- {_cell(frame.get('name'))} ({frame.get('bytes', 0)} bytes)" for frame in frames[:10]]
    else:
        lines.append("No stop frames saved.")
    lines.append("")
    return "\n".join(lines)


def summarize_history(runs: list[dict], limit: int = HISTORY_ROWS) -> dict:
    """Aggregate the newest finished runs: totals, averages and stop reasons. Pure."""
    recent = [run for run in list(runs or [])[:limit] if isinstance(run, dict)]
    count = len(recent)

    def total(key: str) -> float:
        value = 0.0
        for run in recent:
            try:
                value += float(run.get(key) or 0)
            except (TypeError, ValueError):
                continue
        return value

    reasons: dict[str, int] = {}
    for run in recent:
        reason = str(run.get("stop_reason") or "").strip() or "stopped by hand"
        reasons[reason] = reasons.get(reason, 0) + 1
    clean = reasons.get("stopped by hand", 0)
    top_reason = ""
    if reasons:
        top_reason = sorted(reasons.items(), key=lambda item: (-item[1], item[0]))[0][0]
    duration = total("duration_s")
    taps = total("taps")
    return {
        "runs": count,
        "window": limit,
        "clean_runs": clean,
        "clean_pct": round(clean / count * 100, 1) if count else 0.0,
        "duration_s_total": round(duration, 1),
        "duration_s_avg": round(duration / count, 1) if count else 0.0,
        "taps_total": int(taps),
        "taps_avg": round(taps / count, 1) if count else 0.0,
        "failures_total": int(total("failures")),
        "recoveries_total": int(total("recoveries")),
        "top_stop_reason": top_reason,
        "stop_reasons": dict(sorted(reasons.items())),
    }


def _num(value: object) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def filter_history(runs: list[dict], tag: str = "", q: str = "") -> list[dict]:
    """Keep the finished runs that carry ``tag`` exactly and match the text ``q``. Pure."""
    want_tag = str(tag or "").strip().lower()
    needle = str(q or "").strip().lower()
    rows: list[dict] = []
    for run in runs or []:
        if not isinstance(run, dict):
            continue
        run_tag = str(run.get("tag") or "").strip().lower()
        if want_tag and run_tag != want_tag:
            continue
        if needle:
            hay = " ".join(str(run.get(key) or "") for key in
                           ("stop_reason", "tag", "note", "phase", "reason")).lower()
            if needle not in hay:
                continue
        rows.append(run)
    return rows


def breakdown_history(runs: list[dict]) -> dict:
    """Aggregate stop reasons and action fires across the finished-run history. Pure."""
    rows = [run for run in list(runs or []) if isinstance(run, dict)]
    count = len(rows)
    reasons: dict[str, int] = {}
    actions: dict[str, dict] = {}
    for run in rows:
        reason = str(run.get("stop_reason") or "").strip() or "stopped by hand"
        reasons[reason] = reasons.get(reason, 0) + 1
        counts = run.get("action_counts")
        if not isinstance(counts, dict):
            continue
        for raw_name, raw_fires in counts.items():
            name = str(raw_name or "").strip()
            if not name:
                continue
            try:
                fires = int(raw_fires or 0)
            except (TypeError, ValueError):
                continue
            if fires <= 0:
                continue
            row = actions.setdefault(name, {"name": name, "fires": 0, "runs": 0})
            row["fires"] += fires
            row["runs"] += 1
    stop_rows = [
        {"reason": reason, "count": hits, "share": round(hits / count * 100, 1) if count else 0.0}
        for reason, hits in sorted(reasons.items(), key=lambda item: (-item[1], item[0]))
    ]
    fires_total = sum(row["fires"] for row in actions.values())
    action_rows = [
        {**row, "share": round(row["fires"] / fires_total * 100, 1) if fires_total else 0.0}
        for row in sorted(actions.values(), key=lambda item: (-item["fires"], item["name"]))
    ]
    return {"runs": count, "stop_reasons": stop_rows, "actions": action_rows,
            "action_fires_total": fires_total}


COMPARE_FIELDS = ("duration_s", "taps", "failures", "recoveries")


def compare_latest_runs(runs: list[dict]) -> dict:
    """Compare the newest finished run against the one before it. Pure, lower is better."""
    recent = [run for run in list(runs or [])[:2] if isinstance(run, dict)]
    if len(recent) < 2:
        return {"ready": False, "runs": len(recent), "fields": {},
                "latest_reason": "", "previous_reason": ""}
    latest, previous = recent[0], recent[1]
    fields: dict[str, dict] = {}
    for key in COMPARE_FIELDS:
        new = _num(latest.get(key))
        old = _num(previous.get(key))
        if key == "duration_s":
            new, old = round(new, 1), round(old, 1)
            delta = round(new - old, 1)
        else:
            new, old = round(new), round(old)
            delta = new - old
        fields[key] = {
            "latest": new,
            "previous": old,
            "delta": delta,
            "trend": "same" if delta == 0 else ("better" if delta < 0 else "worse"),
        }
    return {
        "ready": True,
        "runs": len(recent),
        "fields": fields,
        "latest_reason": str(latest.get("stop_reason") or "").strip() or "stopped by hand",
        "previous_reason": str(previous.get("stop_reason") or "").strip() or "stopped by hand",
    }


def compare_latest_vs_average(runs: list[dict]) -> dict:
    """Compare the newest finished run against the average of the older ones. Pure, lower is better."""
    rows = [run for run in list(runs or []) if isinstance(run, dict)]
    if len(rows) < 2:
        return {"ready": False, "runs": len(rows), "fields": {}}
    latest, older = rows[0], rows[1:]
    fields: dict[str, dict] = {}
    for key in COMPARE_FIELDS:
        new = _num(latest.get(key))
        values = [_num(run.get(key)) for run in older]
        avg = sum(values) / len(values)
        if key == "duration_s":
            new = round(new, 1)
            avg = round(avg, 1)
            delta = round(new - avg, 1)
        else:
            new = round(new)
            avg = round(avg, 1) if abs(avg - round(avg)) > 1e-9 else round(avg)
            delta = round(new - avg, 1) if isinstance(avg, float) else new - avg
        fields[key] = {
            "latest": new,
            "average": avg,
            "delta": delta,
            "trend": "same" if delta == 0 else ("better" if delta < 0 else "worse"),
        }
    return {"ready": True, "runs": len(rows), "older": len(older), "fields": fields}


def _csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    if any(ch in text for ch in (",", chr(34), chr(13), chr(10))):
        return chr(34) + text.replace(chr(34), chr(34) * 2) + chr(34)
    return text


def _stamp(epoch: object) -> str:
    try:
        return datetime.fromtimestamp(float(epoch)).isoformat(timespec="seconds")
    except (TypeError, ValueError, OSError):
        return ""


def _md_cell(value: object) -> str:
    """One markdown table cell: pipes escaped, newlines folded to spaces."""
    text = "" if value is None else str(value)
    text = text.replace(chr(13), " ").replace(chr(10), " ").strip()
    return text.replace("|", chr(92) + "|")


def render_history_markdown(runs: list[dict], generated_at: str | None = None) -> str:
    """Finished-run history as a small Markdown sheet: summary line, average, trend and a table."""
    now = generated_at or datetime.now().isoformat(timespec="seconds")
    rows = [run for run in list(runs or []) if isinstance(run, dict)]
    summary = summarize_history(rows)
    compare = compare_latest_runs(rows)
    lines = [f"# CRK Wraith history ({len(rows)} runs)", "", f"generated {now}", ""]
    if not rows:
        lines.append("No finished runs yet.")
        return chr(10).join(lines) + chr(10)
    counts = summary.get("count") or {}
    lines.append(f"- average time: {summary.get('avg_duration_s', 0)} s, "
                 f"total taps: {summary.get('total_taps', 0)}, total failures: {summary.get('total_failures', 0)}, "
                 f"clean runs: {counts.get('clean', 0)}/{len(rows)}")
    if compare.get("ready"):
        parts = []
        fields_list = (
            ("duration_s", "time"),
            ("taps", "taps"),
            ("failures", "failures"),
            ("recoveries", "recoveries"),
        )
        for key, label in fields_list:
            field = (compare.get("fields") or {}).get(key) or {}
            parts.append(f"{label} {field.get('delta', 0):+} ({field.get('trend', 'same')})")
        lines.append("- newest vs previous: " + ", ".join(parts))
    lines += ["", "| started | duration s | taps | failures | recoveries | stop reason | tag | note |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for run in rows[:HISTORY_ROWS]:
        cells = [_md_cell(v) for v in (
            _stamp(run.get("started_at")), run.get("duration_s"), run.get("taps"), run.get("failures"),
            run.get("recoveries", 0), run.get("stop_reason") or "-", run.get("tag") or "-", run.get("note") or "-",
        )]
        lines.append("| " + " | ".join(cells) + " |")
    return chr(10).join(lines) + chr(10)


def render_history_csv(runs: list[dict]) -> str:
    """CSV with one row per finished run, newest first, stable columns. Pure."""
    header = ("started_at", "ended_at", "duration_s", "ticks", "taps", "failures",
              "reconnects", "recoveries", "stop_reason", "tag", "note")
    lines = [",".join(header)]
    for run in list(runs or []):
        if not isinstance(run, dict):
            continue
        cells = [
            _stamp(run.get("started_at")),
            _stamp(run.get("ended_at")),
            str(run.get("duration_s") if run.get("duration_s") is not None else ""),
            str(run.get("ticks") if run.get("ticks") is not None else ""),
            str(run.get("taps") if run.get("taps") is not None else ""),
            str(run.get("failures") if run.get("failures") is not None else ""),
            str(run.get("reconnects") if run.get("reconnects") is not None else ""),
            str(run.get("recoveries") if run.get("recoveries") is not None else ""),
            str(run.get("stop_reason") or "").replace("\r", " ").replace("\n", " "),
            str(run.get("tag") or ""),
            str(run.get("note") or "").replace("\r", " ").replace("\n", " "),
        ]
        lines.append(",".join(_csv_cell(cell) for cell in cells))
    return "\n".join(lines) + "\n"
