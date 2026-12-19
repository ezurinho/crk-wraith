"""Self-contained HTML report: one file, dark by default, theme panel with an animated RGB accent."""
from __future__ import annotations

from html import escape

from .changelog import changelog_entries

_THEME_CSS = """
:root{--bg:#0e1116;--card:#161b22;--line:#232a34;--fg:#e6edf3;--muted:#8b949e;--accent:#f0a020;--good:#3fb950;--bad:#e5534d}
:root[data-accent="teal"]{--accent:#2bb6a8}
:root[data-accent="lime"]{--accent:#9ccc3c}
:root[data-accent="sky"]{--accent:#4aa8ff}
:root[data-accent="rose"]{--accent:#ff6b8b}
:root[data-accent="rgb"]{animation:accent 8s linear infinite}
@keyframes accent{
  0%{--accent:#f0a020}25%{--accent:#3fb950}50%{--accent:#4aa8ff}75%{--accent:#ff6b8b}100%{--accent:#f0a020}
}
:root[data-theme="light"]{--bg:#f6f8fa;--card:#ffffff;--line:#d8dee4;--fg:#1f2328;--muted:#57606a}
*{box-sizing:border-box}
body{margin:0;padding:24px;background:var(--bg);color:var(--fg);
  font:14px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
h1{font-size:20px;margin:0}
h2{font-size:15px;margin:24px 0 8px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
header{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}
.brand{display:flex;align-items:baseline;gap:10px}
.ver{color:var(--accent);font-weight:700}
.tools{display:flex;flex-wrap:wrap;gap:8px}
button{font:inherit;padding:6px 12px;border-radius:8px;border:1px solid var(--line);
  background:var(--card);color:var(--fg);cursor:pointer;transition:transform .12s ease,opacity .12s ease}
button:hover{transform:translateY(-1px)}
button:active{transform:translateY(0);opacity:.85}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}
.card b{display:block;font-size:22px;margin-bottom:2px}
.card span{color:var(--muted);font-size:12px}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);
  border-radius:12px;overflow:hidden;margin-top:8px}
th,td{text-align:left;padding:8px 12px;border-bottom:1px solid var(--line);font-size:13px}
th{color:var(--muted);font-weight:600;text-transform:uppercase;font-size:11px;letter-spacing:.04em}
tr:last-child td{border-bottom:0}
.yes{color:var(--good)}
.no{color:var(--bad)}
footer{margin-top:28px;color:var(--muted);font-size:12px}
#whatsnew{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-top:16px}
#whatsnew[hidden]{display:none}
#whatsnew ul{margin:8px 0 0;padding-left:18px}
@media (prefers-reduced-motion: reduce){
  button{transition:none}
  :root[data-accent="rgb"]{animation:none;--accent:#4aa8ff}
}
"""

_THEME_JS = """
(function(){
  var root = document.documentElement;
  var order = ['amber','teal','lime','sky','rose','rgb'];
  var themes = ['dark','light'];
  try {
    var saved = localStorage.getItem('crk-report-accent');
    if (saved) root.dataset.accent = saved;
  } catch (e) {}
  document.getElementById('btnTheme').addEventListener('click', function(){
    var now = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    root.setAttribute('data-theme', now);
    this.textContent = 'theme: ' + now;
  });
  document.getElementById('btnAccent').addEventListener('click', function(){
    var current = root.getAttribute('data-accent') || 'amber';
    var next = order[(order.indexOf(current) + 1) % order.length];
    root.setAttribute('data-accent', next);
    try { localStorage.setItem('crk-report-accent', next); } catch (e) {}
    this.textContent = 'accent: ' + next;
  });
  document.getElementById('btnWhatsNew').addEventListener('click', function(){
    var box = document.getElementById('whatsnew');
    box.hidden = !box.hidden;
  });
})();
"""


def _cell(value: object) -> str:
    if value is None or value == "":
        return "-"
    return escape(str(value))


def _table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def render_html(report: dict) -> str:
    """Render a report dict as a standalone HTML page (no external assets, no network)."""
    engine = report.get("engine") or {}
    config = report.get("config") or {}
    device = report.get("device") or {}
    schedule = report.get("schedule") or {}
    today = report.get("today") or {}
    actions = report.get("actions") or []
    history = report.get("history") or []
    version = escape(str(report.get("version") or ""))
    generated = escape(str(report.get("generated_at") or ""))
    entries = changelog_entries()
    latest = entries[0] if entries else {"version": version, "bullets": []}
    bullets = "".join(f"<li>{escape(str(item))}</li>" for item in latest.get("bullets", []))

    cards = [
        (str(today.get("runs", 0)), "runs today"),
        (str(today.get("taps", 0)), "taps today"),
        (str(today.get("failures", 0)), "failures today"),
    ]
    if int(today.get("tap_goal") or 0) > 0:
        cards.append((f"{today.get('goal_pct', 0)}%",
                      f"tap goal {today.get('taps', 0)}/{today.get('tap_goal')}"))
    cards += [
        ("running" if engine.get("running") else "idle", "engine"),
        (f"{device.get('width', 0)}x{device.get('height', 0)}", "screen"),
    ]
    cards_html = "".join(f'<div class="card"><b>{escape(value)}</b><span>{escape(label)}</span></div>'
                         for value, label in cards)

    engine_rows = [
        [_cell("running"), _cell("yes" if engine.get("running") else "no")],
        [_cell("paused"), _cell("yes" if engine.get("paused") else "no")],
        [_cell("ticks"), _cell(engine.get("ticks", 0))],
        [_cell("taps"), _cell(engine.get("taps", 0))],
        [_cell("failures"), _cell(engine.get("failures", 0))],
        [_cell("recoveries"), _cell(engine.get("recoveries", 0))],
        [_cell("restarts"), _cell(engine.get("restarts", 0))],
        [_cell("stop reason"), _cell(engine.get("stop_reason") or "-")],
    ]
    actions_rows = [
        [_cell(a.get("name")), _cell("yes" if a.get("enabled") else "no"), _cell(a.get("template")),
         _cell(a.get("threshold")), _cell(a.get("fires", 0)), _cell(a.get("hold_ms", 0)),
         _cell("yes" if a.get("parked") else "no")]
        for a in actions
    ]
    config_keys = ["tick_ms", "confidence", "max_failures", "auto_restart", "auto_restart_max",
                   "schedule_enabled", "schedule_every_min", "schedule_times", "schedule_days",
                   "tap_hold_ms", "save_stop_frame", "stop_frame_keep", "daily_tap_goal"]
    config_rows = [[_cell(key), _cell(config.get(key))] for key in config_keys if key in config]
    history_rows = [
        [_cell(run.get("started_at")), _cell(run.get("duration_s")), _cell(run.get("taps")),
         _cell(run.get("failures")), _cell(run.get("stop_reason") or "-"),
         _cell(run.get("tag") or "-"), _cell(run.get("note") or "-")]
        for run in history
    ]
    times = str(schedule.get("times") or "").strip()
    schedule_line = escape(
        (f"at {times}" if times else f"every {schedule.get('every_min', 0)} min")
        + f" · days {schedule.get('days', '1234567')}"
        + ("" if times else
           f" · window {schedule.get('window_start') or 'any'}-{schedule.get('window_end') or 'any'}")
        + f" · runs {schedule.get('runs_done', 0)}/{schedule.get('max_runs', 0)}")

    recoveries = engine.get("recovery_log") or []
    recovery_rows = [
        [_cell(entry.get("at")), _cell(f"({entry.get('x')}, {entry.get('y')})"), _cell(entry.get("attempt")),
         _cell(entry.get("backoff_ms")), _cell(entry.get("stuck_ticks")),
         "yes" if entry.get("resolved") else "no"]
        for entry in recoveries[-8:]
    ]
    parts = [
        "<!doctype html>",
        '<html lang="en" data-theme="dark" data-accent="amber">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>CRK Wraith report {version}</title>",
        f"<style>{_THEME_CSS}</style>",
        "</head>",
        "<body>",
        '<header><div class="brand"><h1>CRK Wraith report</h1>'
        f'<span class="ver">v{version}</span></div>',
        '<div class="tools">'
        '<button id="btnTheme" type="button">theme: dark</button>'
        '<button id="btnAccent" type="button">accent: amber</button>'
        '<button id="btnWhatsNew" type="button">what\'s new</button>'
        "</div></header>",
        '<div class="tools" id="reportTools">'
        '<a class="tool-link" href="/api/history/export?format=md" download>history markdown</a>'
        '<a class="tool-link" href="/api/report?format=md" download>report markdown</a>'
        '<a class="tool-link" href="/api/report?format=html" download>report html</a>'
        "</div>",
        f'<div id="whatsnew" hidden><b>{escape(str(latest.get("version", version)))}</b>'
        f"<ul>{bullets or '<li>no changelog bundled</li>'}</ul></div>",
        f'<div class="cards">{cards_html}</div>',
        "<h2>Engine</h2>",
        _table(["field", "value"], engine_rows),
        "<h2>Actions</h2>",
        _table(["name", "on", "template", "threshold", "fires", "hold ms", "parked"], actions_rows)
        if actions_rows else "<p>No actions configured.</p>",
        "<h2>Schedule</h2>",
        f"<p>{schedule_line}</p>",
        "<h2>Config</h2>",
        _table(["key", "value"], config_rows) if config_rows else "<p>No config values.</p>",
        "<h2>Recoveries</h2>",
        _table(["at", "tap", "attempt", "backoff ms", "stuck ticks", "resolved"], recovery_rows)
        if recovery_rows else "<p>No recovery taps this run.</p>",
        "<h2>History</h2>",
        f'<p class="muted">{escape(str(report.get("history_line") or ""))}</p>' if report.get("history_line") else "",
        _table(["started", "duration s", "taps", "failures", "stop reason", "tag", "note"], history_rows)
        if history_rows else "<p>No finished runs yet.</p>",
        f"<footer>generated {generated} · crk-wraith {version}"
        " · offline file, no scripts beyond the theme buttons</footer>",
        f"<script>{_THEME_JS}</script>",
        "</body>",
        "</html>",
    ]
    return "\n".join(parts) + "\n"
