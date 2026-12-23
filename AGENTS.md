# AGENTS.md — CRK Wraith repo guide

Cookie Run Kingdom autoplay for MuMu Player 12: ADB capture → OpenCV template
match → `input tap`, with a FastAPI + vanilla JS dashboard. Version lives in
`crkwraith/__init__.py`; `pyproject.toml` is the package metadata.

## Layout

| Path | What |
|---|---|
| `crkwraith/adb.py` | adb discovery, `Device` (connect with fix hints, size, `capture(fast)` with one-shot reconnect, `foreground_package`, `tap` / `press` / `swipe` clamped to screen), `scan_ports` (parallel probe, `SCAN_WORKERS = 8`), `decode_raw_screencap` |
| `crkwraith/matcher.py` | `_correlate`, `best_score(..., roi)`, `best_match(..., roi)`, `resize_template` |
| `crkwraith/config.py` | `ActionSpec`, `Config` validation/clamping, atomic save, `DEFAULT_ACTIONS`, `default_home` |
| `crkwraith/templates.py` | `TemplateStore`: `templates/*.png`, mtime hot reload, `scaled()` cache, 4 MB guard, atomic writes |
| `crkwraith/engine.py` | `FrameHub` (one capture at a time, cache, tap/swipe/focus passthrough) and `Engine` thread + `EngineStats`; `on_event` (webhook events), `on_stop_frame` (last colour frame on a natural stop) and `taps_today` (stop at daily goal) callbacks; `delete_run` removes one finished run from memory and `runs.jsonl`; an action with `swipe` swipes instead of tapping |
| `crkwraith/health.py` | pure `template_health`: referenced vs stored templates, missing, unused, duplicate PNG content |
| `crkwraith/probe.py` | `probe_actions` — score every action on one frame, predicted tap point, `suggested` threshold (`suggest_threshold`: score minus 0.05 when the score is at least 0.5); `check_templates` — score every template PNG, best first (`GET /api/templates/check`) |
| `crkwraith/state.py` | `AppState` composition root + `StateError`: scheduler thread (`schedule_tick`, `scheduler_start/stop`, `_goal_tick`), webhook notifier + `webhook_test`, `device_tap` / `device_swipe`, macros (`list_macros`, `save_macro`, `delete_macro`, `play_macro`, `stop_macro`, `macro_status`), stop-frame save/list/name-check, today summary, `delete_run` |
| `crkwraith/macros.py` | `MacroStore` (`<home>/macros/*.json`, atomic writes, max 100 steps), `clean_step` / `clean_steps`, `step_text`, `run_macro` (taps + swipes, delays, loops 1–50, speed 0.25–4x, injectable sleep/stop/log) |
| `crkwraith/scheduler.py` | pure clock helpers: `parse_hhmm`, `in_window`, `seconds_to_window`, `next_eligible_at` |
| `crkwraith/webhook.py` | `webhook_payload`, `post_webhook` (3 s timeout, never raises), `WebhookNotifier` (off-thread delivery, log-once failures, `test`) |
| `crkwraith/changelog.py` | short changelog parser, bundled fallback, GitHub latest-release check, download + SHA-256/size/digest checks |
| `crkwraith/updater.py` | auto-update: pick the asset (Setup exe when frozen, source zip from source), download + verify, source file swap and rollback, hidden PowerShell helper for the installed app, background check/install loop, pending marker |
| `crkwraith/updater_helper.py` | hidden helper for source runs: wait for the app to exit, swap files, start the app, roll back when it dies |
| `crkwraith/server.py` | FastAPI app, routes (`/api/update`, `/api/update/apply`, `/api/device/tap`, `/api/device/swipe`, `/api/history/delete`, `/api/macros`, `/api/macros/{name}/play`, `/api/macros/stop`), MJPEG generator, lifespan shutdown |
| `crkwraith/events.py` | `EventLog` ring buffer |
| `crkwraith/demo.py` | `DemoDevice` 1280×720 synthetic screen, package `com.devsisters.ck` |
| `crkwraith/cli.py` | entry point (port 8791) |
| `web/` | `index.html`, `style.css`, `app.js` — no build step; sticky transport bar (engine state + Start / Stop / Pause), Control column carries the Engine, Device (scan picker), Routine (run routine once, step timeline, stop reason, run history), Auto, Daily, Macros and Probe cards; live screen has tap screen and swipe screen modes; Actions view groups settings into six named sections and the table has a swipe column; Templates cards show usage badges |
| `tools/crk_speed.lua` | GameGuardian 2.5× speed script |
| `tools/ui_check.py`, `render_dashboard.py`, `demo_server.py`, `seed_demo.py` | headless Chromium e2e checks and 1920/1366 renders against a throwaway `--demo` server |
| `tests/` | pytest suite (763 tests across fifty files) |
| `docs/` | `ARCHITECTURE.md`, `TEMPLATE_GUIDE.md`, `renders/` |
| `config/`, `templates/` | runtime state, gitignored |

## Commands (Windows, PowerShell 7)

```pwsh
pip install -r requirements.txt
python -m crkwraith --autoconnect            # dashboard on http://127.0.0.1:8791/
python -m crkwraith --demo                   # synthetic device, no emulator
python -m crkwraith --demo --no-browser --port 8792
python -m pytest -q                          # 763 tests
python tools/ui_check.py                     # headless end-to-end dashboard check (435 checks)
python tools/render_dashboard.py             # dark renders at 1920x1080, 1366x768 and 1280x800
```

Run a single test file: `python -m pytest -q tests/test_engine.py`. The CI
(.github/workflows/ci.yml, workflow name `check`) runs `ruff check .` and
`python -m pytest -q` on Python 3.11 and 3.12, and a `ui` job installs Chromium
with Playwright and runs `python tools/ui_check.py`.

## Conventions

- **Names are slugs.** `sanitize_name` in `config.py`: lowercase, non `[a-z0-9_-]` → `-`, collapse dashes, max 32 chars; empty raises. Applies to action names and template file stems. Template = `templates/<template>.png`.
- **Validate on every config write.** Any new `Config`/`ActionSpec` field must be added to `normalised()`, `to_json()` and `from_json()` with the same default, so old config files keep loading. Clamp numbers rather than raising when out of range; raise `ValueError` for structural problems (duplicate names, bad tap/roi shape, bad `require_package`).
- **Fail closed, bounded loops.** No unbounded reads: the engine caps templates and actions, the store scans `*.png` only, the decoder guards `MAX_DIM`, the event ring is fixed at 400, the template payload is capped at 4 MB, the dashboard log keeps 400 lines. A bad input or missing template returns `None`/miss, not an exception in the tick loop. `scan_ports` probes the MuMu ports in parallel with `SCAN_WORKERS = 8` workers, keeps the rows in port order and skips a port that times out.
- **Atomic writes.** Config saves via `tmp` + `replace`; template PNGs and macro JSON files write to a hidden tmp file + `os.replace`. Do not write directly to the live path.
- **Swipe and macros.** `POST /api/device/swipe` → `AppState.device_swipe(x1, y1, x2, y2, ms=300)`: clamps both points to the device size, refuses while the engine is running unless manually paused, calls `Device.swipe` (fallback tap at the start point), logs `manual swipe (x1, y1) -> (x2, y2) · N ms` at tap level. `ActionSpec.swipe` is `[x1, y1, x2, y2, ms]` (4 or 5 ints, or a string); the engine fires one swipe per match and ignores `tap_all` / `tap`. Macros live in `<home>/macros/<name>.json`; `play_macro` runs `run_macro` in a `crk-macro` daemon thread, refuses while the engine runs, and `engine_start` / `engine_run_routine` / `shutdown` stop a playing macro first. The Macros card records manual taps and swipes client-side (`state.macroSteps`) and posts them to `POST /api/macros`.
- **Thread safety.** `FrameHub._lock` is held across an adb capture and serialises engine + preview + probe. `TemplateStore._lock` and `AppState._lock` are `RLock`; `EventLog._lock` and `Engine._lock` are `Lock`. Never capture a frame while holding `AppState._lock`. The engine thread reads config through the callable every tick; it must never hold a lock while sleeping (`_stop.wait(period)`). `state.connect()` stops the engine before swapping device/hub/engine.
- **Error surfaces.** `AdbError` (adb/device failure) → HTTP 502; `StateError` (user-fixable) → HTTP 400; in the engine loop both `AdbError` and generic exceptions are logged, the loop waits 1 s and continues. A missing template is logged once per run and reported in `stats.missing`.
- **Scheduler.** `schedule_enabled` arms `AppState._next_run_at`; the `crk-scheduler` daemon thread (0.25 s, started in the FastAPI lifespan) calls `schedule_tick()`: due + idle + device connected + inside the window -> `engine_run_routine()`. Enabling while idle is due now; a run that ends (or Stop) arms the next one a full `schedule_every_min` later; a blocked start logs once and retries in 30 s. `schedule_tick(now)` takes an explicit clock for tests. Never hold `_sched_lock` while calling `_schedule_json()` or `engine_run_routine()` (lock order is `_lock` then `_sched_lock`).
- **Webhooks and stop frames.** Engine events: natural stop -> `stopped`, `stop_kind == failure_limit` -> `failure_limit`, `_restart_after` -> `auto_restart` (no `stopped`), manual Stop -> nothing. `daily_goal` is opt-in (not in `DEFAULT_WEBHOOK_EVENTS`): `AppState.snapshot()` calls `_maybe_goal_webhook(today)` and sends one `daily_goal` webhook when `tap_goal > 0` and `taps >= tap_goal`, remembering the day in `reports/goal_day.json` (a skipped send does not mark the day). `Config.webhook_url` blank or event not in `webhook_events` -> no POST. Stop frames: `reports/stop-<YYYYMMDD-HHMMSS-mmm>.png` (atomic write, `-2` suffix on collisions, newest 10 kept, name regex `STOP_FRAME_RE`), only when `save_stop_frame` is on and the run ended on its own. `today{date, runs, taps, failures}` = history runs ended today + the live run when `engine.running` (never double-count a finished run).
- **Engine semantics.** First enabled action in config order that matches above its threshold and is off cooldown wins the tick. A matched-but-cooling action counts as activity (not idle). Target = `tap` override, else centre + `offset`, then ± `tap_jitter_px`. Stop reasons are strings in `stats.stop_reason` and surface in `/api/state`. Stuck recovery (`stuck_after_ticks`, `recover_max`, `recover_tap` / `recover_taps` sequence) taps a blind point after N idle ticks, bounded per run; `quiet_template` marks an expected idle screen (battle) so it never trips. `max_failures` caps consecutive failed ticks; per-action `settle_ms` overrides `post_tap_ms`; `stats.stop_kind` names how the run ended. `stats.recent` keeps the last 12 steps and `Engine.history()` the last 20 finished runs; `/api/routine/run` resets the scene when the device has `reset_scene()` and fails closed when the routine cannot end.
- **Manual tap and frame modes.** `POST /api/device/tap` → `AppState.device_tap(x, y, hold_ms=0)`: clamps to the device size, refuses while the engine is running unless manually paused, uses `Device.press` for `hold_ms > 0` (0–3000) and logs at tap level. The preview canvas has one mode helper (`canvasMode()`): crop, ROI draw, point pick and tap screen share the overlay, the hint line and `Esc`; `exitCanvas()` clears every mode. The `◎` pick buttons write `action.tap`, `recover_tap` or the next `recover_taps` point (max 4) into the draft. `crop template` on the last stop frame loads `/api/report/frames/latest` into the crop overlay and saves through `POST /api/templates`. Probe rows carry `suggested`; the `use 0.XX` button writes it into the draft threshold.
- **Probe must agree with the engine.** It uses the same `best_score`, the same scale, the same ROI, and returns the predicted tap point (tap override, else centre + offset). Adding a match feature means routing it through `matcher.py` so both get it.
- **Web has no build step.** `web/index.html` loads `/assets/style.css` and `/assets/app.js`. Escape anything inserted via `innerHTML` with the `esc()` helper. State polls every 600 ms, events every 800 ms, cursor-based. No frameworks, no bundler.
- **Visual rules.** Dark by default; RGB is an optional skin through `:root[data-theme="rgb"]` and the animated `--crk-hue` (static under reduce-motion, saved in `localStorage` `crk-theme`). No gradients, no box-shadow/text-shadow accents. Labels are lowercase through CSS `text-transform`, numbers use `tabular-nums`. Transitions touch only `transform`/`opacity` at 120–220 ms (`.btn` transitions stay transform/opacity only); `prefers-reduced-motion: reduce` disables animation and transitions. The UI refresh layer lives at the end of `style.css`: warm dark tokens (`--panel`, `--panel-2`, `--line`, `--text`, `--muted`, `--dim`), the cookie-ghost brand mark, the sticky transport bar (`#transport` with `data-state` idle / running / paused / dry / offline), skip link, `:focus-visible` rings, `aria-current` on the active nav button, `aria-live` on `#toasts` and `#routineStop`, and progress bars for the daily checklist and today goal. Keep the existing CSS hook lines that tests pin; add overrides at the end instead of rewriting them. `tools/ui_check.py` asserts these rules, keep it passing. The 1.90.0 polish layer at the very end sets the type scale (26 px page title, 15 px card titles, 12 px section titles with an amber marker), flat hairline routine sections, the missing variable aliases (`--accent`, `--border`, `--surface-2`, `--fg`, `--danger`), two-column right-column grids at 1500 px and below, and full-width transport buttons at 560 px and below. Simple mode hides the deep routine history sections, Auto fine settings and history, export/copy day buttons, reset counters and the hotkey hint; the header mode pill has a state dot and saves `crk-mode`. The 1.91.0 layer adds the log search box (`#logSearch`, `.log-line.no-match`, `.log.no-match::after` empty state, full-row on phones). The daily checklist follows the game reset (00:00 KST / 15:00 UTC): `CRK_RESET_UTC_HOUR = 15`, `dailyResetAt`, `dailyResetText`, `dailyDay` adds 9 hours and reads the UTC date; eleven items include friend gifts, fountain reward and balloon expedition; `#dailyReset` shows `reset in Xh Ym` (`dailyResetIn`, `dailyResetInText`, `paintDailyReset`). The 1.92.0 layer adds `.daily-reset` and `.run-detail-tools`. `/` focuses `#logSearch` and Esc clears it. `stop_at_daily_goal` ends a run with `daily tap goal reached (N/M taps)` (stop kind `daily_goal`) through `Engine._stop_reason` and `AppState._taps_today`; `_goal_tick` in the scheduler loop sends `daily_goal` even without a dashboard poll. `POST /api/history/delete` removes one finished run (run detail `delete run`).
- **Update check.** `crkwraith/changelog.py` owns parsing and the GitHub lookup; `/api/update` must never 500 on network errors (they go into `error`). Do not add network calls without `check=true`.
- **Renders.** `python tools/render_dashboard.py` writes `docs/renders/{control,actions}-{1920x1080,1366x768}.png` plus `rgb-1920x1080.png`; look at them before pushing UI changes. The actions table has a 1260 px minimum width and scrolls inside its card on narrow screens.
- **Tests.** New behaviour gets a test in the matching file: `test_config.py` for validation/round-trip, `test_matcher.py` for scoring/ROI, `test_engine.py` for loop behaviour (use a seeded `random.Random` when jitter is involved and a demo/tmp device), `test_probe.py` for probe rows, `test_server.py` for routes with `TestClient` + `AppState(tmp_path, demo=True)`. Never hit a real emulator in tests.

## Where things live

- Route list and status codes: `crkwraith/server.py`.
- Engine loop: `Engine._run` and `Engine._stop_reason` in `crkwraith/engine.py`.
- Stat keys (`to_json`): `running, dry, paused, ticks, taps, idle, fps, last_action, last_score, last_target, uptime, stop_reason, missing, action_counts`.
- Settings UI ids (`cfg*`) and actions table: `web/index.html` + `web/app.js`.
- Docs to update when behaviour changes: `README.md` (config table, API table, Tests), `CHANGELOG.md`, `docs/ARCHITECTURE.md`, `docs/TEMPLATE_GUIDE.md`.
