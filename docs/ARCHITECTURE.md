# Architecture

CRK Wraith is a single-process Python app: one FastAPI server, one engine
thread that only exists while autoplay runs, and a static dashboard with no
build step. Everything travels through `adb` — no root, no device-side agent.

## Modules

- `changelog.py` — short changelog parser (`parse_changelog`, max 4 versions, max 3 bullets each, markdown stripped), bundled fallback list, and `check_latest()` (GitHub `releases/latest`, 4 s timeout, errors returned as `{ok: False, error}`). `update_info(check)` powers `GET /api/update`: without `check=true` it never touches the network.

- `updater.py` — real auto-update. `pick_asset` picks the installer (frozen app) or the source zip (source run); `download_update` downloads and checks SHA-256, size, GitHub digest, zip `__version__` and installer `MZ`; `apply_source_swap` / `restore_source_swap` move only the app files and keep user data, `.venv` and `.git`; `write_frozen_helper` builds the hidden PowerShell helper that runs the Setup exe silently and rolls back on failure; `Updater` runs the background check/install loop, the manual `apply()` and the `pending.json` boot reconcile. `updater_helper.py` is the hidden helper process for source runs.

| Module | Responsibility | State it owns |
|---|---|---|
| `crkwraith/adb.py` | Find adb, attach to a MuMu instance (`127.0.0.1:16384 + 32·n`), read `wm size`, capture (`screencap` raw or `-p` PNG), read the focused package from `dumpsys window`, `input tap`, `input swipe` (`press` holds in place, `swipe` drags between two clamped points). `decode_raw_screencap` parses the raw RGBA buffer. | `Device.size`, `Device.connected`. Raises `AdbError` on any adb or emulator failure. |
| `crkwraith/matcher.py` | Pure OpenCV matching. `_score_map` (the similarity map: CCOEFF_NORMED, SQDIFF_NORMED fallback for flat templates), `_correlate` (best score + centre off that map), `best_score` (score + centre, optional ROI), `best_match` (threshold + geometry), `all_matches` (every distinct hit above threshold, greedy non-max suppression with a blanking radius of `max(4, min(tw, th) // 2)` around each accepted hit, `limit` cap, optional ROI), `resize_template`. | Nothing. |
| `crkwraith/config.py` | `ActionSpec` and `Config` dataclasses, validation and clamping in `normalised()`, JSON round-trip, atomic save (tmp + `replace`), `sanitize_name`, `default_config` / `default_home`. `Config` top-level fields: `confidence`, `tick_ms`, `tap_jitter_px`, `tick_jitter_pct`, `template_width`, `fast_capture`, `match_grayscale`, `require_package`, `max_runtime_s`, `idle_limit_ticks`, `auto_restart`, `auto_restart_wait_s`, `quiet_template`, `stuck_after_ticks`, `recover_max`, `recover_tap`, `post_tap_ms`, `retry_base_ms`, `retry_max_ms`, `reconnect_after`, `stop_template`, `actions`; `quiet_template` (sanitised slug or empty) holds off stuck recovery on an expected idle screen, `stuck_after_ticks` (0–1000, default 0) and `recover_max` (0–100, default 3) bound the blind recovery taps, and `recover_tap` (`[x, y]`, `"x,y"` or null, parsed by `parse_point`) is the point they tap and `recover_taps` (up to 4 points) is the sequence tried in order via `recovery_points()`; `max_failures` (0–10000, default 0) caps consecutive failed ticks; `retry_base_ms` (200–60000, default 1000) and `retry_max_ms` (1000–120000, default 15000) drive the engine's failure backoff, `retry_max_ms` is raised to the base when set lower, and `reconnect_after` (0–100, default 3) is read through `_as_int_default` so `0` (never reconnect) survives instead of falling back to the default; `auto_restart` (bool, default `false`) is read through `_as_bool` and `auto_restart_wait_s` (int, 0–3600, default `0`, clamped in `normalised()`) through `_as_int_default`, both carried by `to_json()`; `ActionSpec` fields: `name`, `template`, `threshold`, `cooldown_ms`, `tap`, `swipe` (`[x1, y1, x2, y2, ms]` or null; fires a swipe instead of a tap), `offset`, `roi`, `require_gone`, `tap_all`, `confirm_ticks` (clamped 1–10 in `normalised()`; `from_json` reads `int(raw.get("confirm_ticks") or 1)` so pre-1.4 configs default to 1), `max_fires` (0–1_000_000, default 0 = unlimited, read through `_as_int_default` so missing/null/bool fall back to 0 and carried by `to_json()`), `gate_template` (sanitised slug or `None`, carried by `to_json()` and read with `raw.get("gate_template") or None` so missing/null/empty all land on `None`), `settle_ms` (0–10000, default 0 = use the global `post_tap_ms`), `enabled`. | The config file on disk. |
| `crkwraith/templates.py` | `TemplateStore`: owns `templates/*.png`, decodes and caches images in memory, re-scans mtimes for hot reload, caches resized copies per scale, atomic PNG writes, 4 MB data-URL guard. `rename(old, new) -> TemplateInfo` sanitizes both names, returns the existing info when the sanitized names match (or raises `ValueError` `no template named <old>` if it is missing), refuses a missing source and a collision (`template <new> already exists`) without touching either file, then moves the PNG with `os.replace` and `reload()`s so the cache, mtime map and scale cache follow the new name. | In-memory images + scale cache, protected by an `RLock`. |
| `crkwraith/engine.py` | `FrameHub`: single-flight frame cache with a lock, fast-capture toggle callback, tap and swipe passthrough (a device without `swipe` falls back to a tap at the start point), foreground package passthrough. `Engine`: the autoplay thread, stats, stop conditions, stop template, focus gate, jitter, cooldown bookkeeping, `require_gone` arming, `confirm_ticks` confirmation streaks, `max_fires` parking (once `stats.action_counts[name] >= max_fires` the action is parked — checked after a match is found and before `matched = True`, so a parked action does not count as busy and `idle_limit_ticks` can still trip; one log line per action per run, `<name> reached max_fires (N) — parked`, guarded by a local `capped` set cleared on epoch change; a fire is one fire event, so a `tap_all` batch counts once), per-action gate (`gate_template`: one `best_match` on the whole frame with the action's own `threshold` per gate template per tick through a per-tick `gate_cache` dict, so actions sharing a gate pay one match; a closed gate — including a missing gate PNG — discards the `require_gone` hold and the confirmation streak like a miss and `continue`s before `matched = True`, so it leaves the idle accounting untouched; missing gate templates join `missing_names` — one `template missing: X.png` warning and `stats.missing`), post-tap settle, `TAP_ALL_LIMIT` (12) capping a `tap_all` batch, failure handling (`_failed_tick` backoff, `_reconnect`), stuck recovery (after `stuck_after_ticks` consecutive idle ticks with no match and no `quiet_template` hit, tap `recover_tap` up to `recover_max` times per run, log `stuck-recovery · tap (x, y)`, bump `stats.recoveries` and add a `stuck-recovery` step to `stats.recent`; once the budget is spent stop with `stuck recovery exhausted (N taps)`), step timeline (`stats.recent`, 12 entries with `gap_ms`) and run history (`Engine.history()`, 20 archived runs with duration, counters and stop reason), `reset_stats()` (under the engine lock: replaces `self.stats` with a fresh `EngineStats` carrying `running`, `dry`, a new `started_at` — and `stop_reason` only when a stop is already in flight — then clears `_fired` and bumps `_epoch`, so the loop drops `gone_waiting`, `streaks` and its idle streak on the next tick and a failed-tick backoff wait is cut short; cooldowns and per-action memory forgotten, the run itself untouched; logs `engine counters reset`; clearing `action_counts` also re-arms every `max_fires` cap), manual pause (`pause() -> bool`, `resume() -> bool`, the `paused` property): `pause()` returns `False` when the thread is not running, otherwise sets the `_pause` event, marks `stats.paused = True` and logs `engine paused (manual)`; `resume()` clears the event, sets `stats.paused = False` immediately, logs `engine resumed` and returns whether it was paused; `start()` clears `_pause`, and `_run` checks it right after the config read — before the focus gate — setting `paused`, counting the tick and waiting one period with no capture and no taps. Auto-restart: `_restart_after(reason, cfg, log) -> bool` waits `auto_restart_wait_s` on the `_stop` event, logs `auto-restart in <wait>s — <reason>`, returns `False` when Stop was pressed during the wait, otherwise clears `stats.stop_reason`, resets `stats.started_at` (fresh uptime and `max_runtime_s`), bumps `_epoch` (cooldowns, `streaks`, `gone_waiting`, parked announcements clear) and logs `auto-restarted after <reason>`. Called from both stop sites when `cfg.auto_restart` is on — the `stop_template` match branch and the `_stop_reason()` branch (`max_runtime_s` / `idle_limit_ticks`) — where a `True` return `continue`s the loop instead of setting `_stop`; ticks, taps and `action_counts` keep accumulating across restarts. | `EngineStats` (incl. `failures`, `reconnects`, `last_error`, `paused`), `_fired` timestamps, `gone_waiting`, `streaks` (consecutive matching ticks per action), the per-tick `gate_cache` (local to the tick loop), `_epoch` (bumped by `reset_state()`, `reset_stats()` and `_restart_after()`), `_stop` event, `_pause` event. |
| `crkwraith/probe.py` | `suggest_threshold(score, margin=0.05)`: threshold just under an observed score (None under 0.5). `probe_actions`: score every configured action against one frame, compute the predicted tap point and `suggested`. `check_templates`: score every saved template PNG on one frame (best score, ok vs `confidence`, point), same scaling/grayscale path. Pure functions over frame/config/store. | Nothing. |
| `crkwraith/report.py` | Pure report builders: `CONFIG_KEYS` (the 14 config fields carried into a report), `build_report(snap, generated_at=None)` turns a dashboard snapshot into `{generated_at, version, device{demo,connected,serial,port,width,height}, engine (full engine JSON copy incl. action_counts/parked), actions[{name, template, enabled, threshold, cooldown_ms, confirm_ticks, max_fires, require_gone, tap_all, fires, parked}], config (subset of CONFIG_KEYS), templates (names)}`, `render_markdown(report)` renders `# CRK Wraith run report — <ts>`, the version/device/templates lines, `## Engine` (`No engine in this session.` when there is none), the `## Actions` table (`No actions configured.` when empty) and `## Config`; `None`/empty cells become `-` and pipes are escaped. | Nothing. |
| `crkwraith/scheduler.py` | Pure schedule clock helpers: `parse_hhmm`, `in_window`, `seconds_to_window`, `next_eligible_at`. | No I/O. |
| `crkwraith/webhook.py` | Event webhook payload, `post_webhook`, `WebhookNotifier` (subscription filter, off-thread delivery, log-once failures, `test`). | Loopback HTTP POST, 3 s timeout. |
| `crkwraith/doctor.py` | Environment diagnostics behind `--doctor` and `GET /api/doctor`: `Check` (frozen: `name`, `status` `ok`/`warn`/`fail`, `detail`, `hint`), `check_python` (interpreter ≥ `MIN_PYTHON` 3.10 plus `cv2`/`numpy`/`fastapi`/`uvicorn`), `check_config` (missing file → warn + defaults, unreadable → fail, else action counts and `confidence`), `check_templates` (PNG count and every template reference resolved, missing names listed), `check_adb` (detection or an explicit path), `check_device` (`connect()`, screen size, one raw capture timed against `CAPTURE_WARN_MS` 900 ms, focus-gate package), `run_checks(home, port, adb_path, probe_device=True)` (full sweep, never raises; `probe_device=False` skips the `Device` probe and therefore the `emulator` row while the `adb` row still runs), `has_failures`, `format_report` (ASCII rows, `-> hint` under anything not ok). | Nothing — reads the filesystem and talks to adb. |
| `crkwraith/state.py` | `AppState`: the composition root. Holds device, hub, engine, config, template store, event log; exposes the operations the HTTP layer calls (`connect`, `set_config`, `frame`, `probe`, `engine_start/stop`, `engine_pause`, `engine_reset`, `engine_run_routine` (reset the scene when the device has `reset_scene()`, fail closed when the routine cannot end), `device_tap(x, y, hold_ms=0)` (clamp to the screen, refuse while the engine is running unless manually paused, `tap` or `press`, log `manual tap (x, y)` / `manual hold (x, y, N ms)` at tap level), `device_swipe(x1, y1, x2, y2, ms=300)` (clamp both points, same engine check, `swipe` or fallback tap, log `manual swipe (x1, y1) -> (x2, y2) · N ms`), macros (`list_macros`, `save_macro`, `delete_macro`, `play_macro` in a `crk-macro` daemon thread, `stop_macro`, `macro_status`; `engine_start`, `engine_run_routine` and `shutdown` stop a playing macro first), `save_template`, `rename_template`, `delete_template`, `list_profiles`, `profile_name`, `save_profile`, `load_profile`, `delete_profile`, `doctor`, `report`, `report_markdown`, `snapshot`, `shutdown`). `report()` builds the run summary from `snapshot()` through `build_report` (device, engine block, per-action fires/parked, config subset, template names) and `report_markdown()` renders it with `render_markdown`. `engine_pause(paused=True)` takes the state lock, raises `StateError("no device connected")` when `self.engine is None` and `StateError("engine is not running")` when the thread is idle, then calls `engine.pause()` / `engine.resume()` and returns `snapshot()["engine"]`. `engine_reset()` holds the state lock, raises `StateError("no device connected")` when `self.engine is None`, calls `engine.reset_stats()` and logs `session reset (counters zeroed)` after zeroing, and returns `snapshot()["engine"]`, so the caller gets the zeroed counters in one round-trip. `rename_template(old, new)` renames the PNG then repoints every `action.template` and `stop_template` equal to the old sanitized name, saves the config only when something changed, logs `template renamed: <old>.png -> <new>.png` (plus ` (config updated)`), rewrites matching entries in `profiles/*.json`, and returns `{"template", "config", "repinned", "profiles_updated"}` (same-slug rename returns early with `repinned: false`; a config save failure rolls back the PNG and the repin); `ValueError` becomes `StateError`. `doctor()` holds a non-blocking lock (one sweep at a time, a second caller gets the cached result), runs `run_checks(self.home, port=device.port or DEFAULT_PORT, adb_path=None if self.demo else getattr(device, "adb_path", None), probe_device=not self.demo)` and returns `{"checks": [{name, status, detail, hint}], "failures", "ok", "cached"}`. Raises `StateError` for anything the dashboard can fix. | Runtime wiring behind an `RLock`, plus the profile files under `<home>/profiles/`. |
| `crkwraith/server.py` | FastAPI app: static dashboard, JSON API (including `GET /api/profiles`, `POST /api/profiles/{name}`, `POST /api/profiles/{name}/load`, `DELETE /api/profiles/{name}`, `POST /api/engine/reset` → 200 engine JSON / 400 on `StateError`, `POST /api/engine/pause` with `{"paused": bool}` (default `true`) → 200 engine JSON / 400 on `StateError`, `POST /api/device/tap` with `{x, y, hold_ms?}` → 200 `{ok, x, y, hold_ms}` / 400 on `StateError` / 502 on `AdbError`, `POST /api/device/swipe` with `{x1, y1, x2, y2, ms?}` → 200 `{ok, x1, y1, x2, y2, ms}` / 400 / 502, `GET /api/macros`, `POST /api/macros`, `POST /api/macros/{name}/play`, `POST /api/macros/stop`, `DELETE /api/macros/{name}`, `POST /api/templates/rename` with `{old, new}` → 200 `{template, config, repinned, profiles_updated}` / 400 on `StateError`, `GET /api/doctor` → `{checks, failures, ok, cached}`, `GET /api/report` → JSON report with `Cache-Control: no-store` and `GET /api/report?format=md|markdown` → the markdown sheet as `text/markdown; charset=utf-8` with `Content-Disposition: attachment; filename="crk-report-<YYYYMMDD-HHMMSS>.md"`), JPEG frame, MJPEG stream, OpenAPI docs, lifespan hook that stops the engine on shutdown. | Nothing beyond the app object. |
| `crkwraith/events.py` | `EventLog`: thread-safe ring buffer (`deque(maxlen=400)`), monotonic `seq`, incremental `since(cursor)`. | The ring buffer behind a `Lock`. |
| `crkwraith/routine.py` | `RoutineDevice` (`DemoDevice` subclass): the six-scene farm routine (home with three reward tiles + play, battle, ready, result, reward with one lagged capture on confirm, empty out-of-tickets dialog) with `capture_log`, `tap_log` and `transitions` timestamps. `routine_config`, `template_data_urls`, `seed_routine`, `run_routine` (real engine via `AppState`), `validate_routine` (tap order, tile coverage, fire counts, transition order, confirm gate, lag + `require_gone`, post-tap floor, untapped stop frame, event log). | Routine scene machine and its history lists. |
| `crkwraith/demo.py` | `DemoDevice`: drop-in replacement for `Device` — 1280×720 synthetic screen, core scenes (home → result → reward) plus trap scenes `disconnect`, `popup`, `mail`, `battle`, `maintenance`, `update`, `login`, `tutorial`; answers taps by changing scene, records swipes in `swipes`, reports package `com.devsisters.ck` while `focused` is true. `RoutineDevice` in `routine.py` extends it with the six-scene farm routine. | Scene, tap list. |
| `crkwraith/cli.py` | argparse (`--host`, `--port`, `--home`, `--demo`, `--autoconnect`, `--no-browser`, `--profile`, `--doctor`, `--adb`, `--adb-port`, `--version`). `--adb PATH` sets `CRK_WRAITH_ADB` before anything else, so detection in the doctor, the server and `--autoconnect` all see it. `--doctor` calls `run_checks(home, port=adb_port, adb_path=args.adb)` with `adb_port` from `--adb-port` (default 16384, the MuMu instance-0 adb port — not the dashboard port), prints `format_report(...)` and returns `1` when `has_failures(...)`, `0` otherwise, without touching `AppState` or uvicorn. Otherwise it builds `AppState`, calls `load_profile(args.profile)` before `--autoconnect` when `--profile` was given (a failure logs `could not load profile <name>: <exc>` at error level and the server still starts), optionally autoconnects, opens the browser, runs uvicorn. | Nothing. |
| `web/index.html`, `web/style.css`, `web/app.js` | Dashboard: four views (Control, Actions, Templates, Speed), sticky transport bar (`#transport`, `data-state` idle / running / paused / dry / offline, `#enginePill`, `#transportNote`, Start / Stop / Pause), polled state every 600 ms, events every 800 ms, MJPEG `<img>` stream with a `live` badge and an auto-connect empty state, canvas overlay with one mode helper (`canvasMode()`: crop, ROI draw, point pick, tap screen, swipe screen; `exitCanvas()` clears every mode; `tap screen` clicks send `POST /api/device/tap` and draw a short marker; `swipe screen` drags send `POST /api/device/swipe` and draw a line with an arrow; the Macros card records those taps and swipes, saves them under a name and plays them back; the Device card lists scanned emulators as connect buttons; `◎` pick buttons write `action.tap` / `recover_tap` / `recover_taps`; `crop template` loads `/api/report/frames/latest` into the crop overlay), Probe panel (rows carry `suggested` and a `use 0.XX` button that writes the draft threshold), six named settings sections (timing, matching and focus, failures and recovery, auto restart, schedule and daily goal, stop frame and webhook), actions table (thirteen columns, including the `max` column — `th.c-max` header, per-row `.a-max` number input `0`–`1000000` carrying `max_fires`, `#btnAddAction` default `0`, `.c-max` width rule in `style.css`; and the `gate` column right after `template` — `th.c-gate` header, per-row `select.a-gate` rendered by `gateOptions(current)` with `(none)`, every template name and `(missing)` for an unknown name, `#btnAddAction` default `gate_template: null`, `.c-gate` / `.c-gate .a-gate` width rules in `style.css`; `session reset (counters zeroed)` needs no special rendering, it lands in the Log card as an info event),with per-row `↑`/`↓` reorder buttons in `td.c-order`, `.a-up`/`.a-down`, swapping entries in the draft and marking it dirty; the first row's `↑` and the last row's `↓` are disabled), template grid with a per-card rename (`✎`, posts `/api/templates/rename` and adopts the returned config) and delete button (`.tpl-actions`), Doctor card on Control (`#btnDoctor`, `#doctorSummary`, `#doctorRows`; CSS `.doc-*`), Log card, hotkey hint. Engine card head has `.card-tools` with `#btnResetStats` (ghost sm, **reset counters**) beside the engine pill: disabled while `state.resetBusy` or `!dev.connected`, clicks `POST /api/engine/reset`, toasts `counters reset` and re-polls state; the button works when the engine is idle too, since resetting counters does not need a run. The engine row carries `#btnPause` between `#btnStop` and `#btnStart`: disabled unless `engine.running`, label `Pause` / `Resume` from `engine.paused`, guarded by `state.pauseBusy`, posts `POST /api/engine/pause` and toasts `engine paused` / `engine resumed`. The Log card has `#btnLogCopy` (**copy log**) next to `#btnLogExport`; both share `fetchAllEvents()` and `buildLogText(events)` so the clipboard text is the same `[date time] LEVEL text` export, with toast `log copied` or `clipboard blocked — use download log`. `#btnReport` (**run report**) sits beside them: it fetches `/api/report?format=md`, takes the filename from the response's `Content-Disposition` via `reportFilename(res)` (local `crk-report-<stamp>.md` from `reportStamp()` when the header is stripped), triggers the download as `text/markdown` and toasts `report saved` or `report failed: …`. The settings grid carries `#cfgAutoRestart` (checkbox, **auto restart**, reads/writes `draft.auto_restart`) and `#cfgAutoRestartWait` (number input 0–3600 step 1, **Restart wait (s)**, reads/writes `draft.auto_restart_wait_s`); `renderDraft()` fills both from the draft and the listeners `markDirty()` on change. | Browser-side draft config and UI state only. |

## Data flow

```
                 ┌────────────────────── FastAPI (threadpool workers) ──────────────────────┐
POST /api/probe ─┤ AppState.probe → hub.frame(max_age=0) → probe_actions → {"results":[…]}
GET /api/stream ─┤ generator loop → state.frame() → encode_jpeg → multipart frames
GET /api/state  ─┤ AppState.snapshot() (lock) → device / engine stats / templates / config / profiles
POST /api/engine/stop         ─┤ state.engine_stop() → stop + join
POST /api/engine/reset        ─┤ AppState.engine_reset → Engine.reset_stats() (lock, fresh stats, _fired cleared, _epoch++)
POST /api/routine/run         ─┤ AppState.engine_run_routine → reset_scene() when available + Engine.start(); 400 when the routine cannot end
POST /api/engine/pause        ─┤ AppState.engine_pause → Engine.pause()/resume() (the _pause event) → engine JSON
POST /api/device/tap          ─┤ AppState.device_tap → clamp → engine check → Device.tap/press → tap log
POST /api/device/swipe        ─┤ AppState.device_swipe → clamp → engine check → Device.swipe → tap log
POST /api/macros/{name}/play  ─┤ AppState.play_macro → run_macro in a crk-macro thread → tap/swipe log lines
PUT /api/config ─┤ AppState.set_config → Config.from_json().normalised() → atomic save
POST /api/profiles ─┤ save_profile → profiles/<slug>.json (tmp + replace)
POST /api/profiles/{name}/load ─┤ load_profile → Config.from_json → replace live config → save crk_config.json
POST /api/templates/rename ────┤ TemplateStore.rename → repoint actions/stop_template → save config only if repinned
GET  /api/doctor ──────────────┤ AppState.doctor → run_checks(home, port, adb_path, probe_device=not demo)
                 └───────────────────────────────────────────────────────────────────────────┘
                                          │ frame()
                                          ▼
                            FrameHub: Lock → cached frame if age ≤ max_age
                                     else Device.capture(fast=cfg.fast_capture)
                                     raw screencap → decode_raw_screencap → fallback PNG
                                          │
        Engine thread (crk-engine) ───────┘  every tick:
          cfg = self._config()                  (live read, no restart needed)
          _pause set?                           manual pause → paused, ticks++, wait one period, no capture, no tap
          focus gate (require_package)          dumpsys at most 1/s → paused when other app
          hub.frame(max_age=0)                  always a fresh frame each engine tick
          scale = width / template_width        store.scaled(scale) — cached per scale
          stop template (cfg.stop_template)     best_score(frame, template, None) >= confidence → log, stop_reason, stop
          for action in enabled, in order:
              gate_template set? → cached best_match(frame, gate, threshold) → closed gate skips (miss-like)
              tap_all → all_matches(frame, template, threshold, name, roi, limit=TAP_ALL_LIMIT)
              else    → [best_match(frame, template, threshold, name, scale_roi(action.roi, scale))]
              └─ TM_CCOEFF_NORMED (or TM_SQDIFF_NORMED for flat crops) on the ROI crop
              no hit → drop it from gone_waiting (re-arm), pop its confirm streak; hits → matched, streak++
              held while in gone_waiting; streak < confirm_ticks → held (matched, not idle)
              cooldown elapsed? → swipe set: hub.swipe(x1, y1, x2, y2, ms) once, log swipe event
              else per hit: target = tap override (tap_all ignores it) | hit centre + offset
              target += tap_jitter_px (uniform ±n) if set        (rolled per hit)
              hub.tap(x, y) unless dry → log tap event (" · xN" when hits > 1) → stats → break
          idle / tick counters → stop conditions → tick_jitter sleep
          sleep max(0, period - elapsed, post_tap_ms/1000 when a real tap landed)
```

The dashboard never taps on its own; it reads snapshots and posts commands.

## Threading model

| Owner | Concurrency | Notes |
|---|---|---|
| Engine thread (`crk-engine`, daemon) | One per `Engine.start()`. Loops until `_stop` is set. | Reads config through the callable every tick, so dashboard edits apply next tick with no restart. `AdbError` and any other exception go through `_failed_tick`: stats, backoff wait and a scheduled reconnect, then the loop continues. Only the requested exception classes are broad-caught on purpose: the thread must survive a bad config edit. |
| `FrameHub._lock` | Held during `device.capture` | One capture at a time across engine, `/api/frame`, `/api/probe` and the MJPEG generator. The engine asks for `max_age=0.0` (fresh); the preview reuses the frame up to 120 ms (`max_age`). A slow adb call serialises preview and engine — by design, because concurrent `screencap` on one emulator is slower and flakier. |
| `TemplateStore._lock` (`RLock`) | Guards image cache, mtime map and scale cache | `scaled()` keeps only the most recent scale key: the engine runs one resolution at a time. A scale change rebuilds the cache. |
| `EventLog._lock` (`Lock`) | Guards sequence counter and deque | `since(cursor)` returns `(latest_seq, events_after_cursor)`. The dashboard keeps `cursor` and never re-renders lines it already has. |
| `AppState._lock` (`RLock`) | Guards config, device, hub, engine references and snapshot | `connect()` stops the running engine (joining it) before swapping device/hub/engine, so the old engine never taps a new device. `set_config` validates before taking the lock. `save_profile` copies `config.to_json()` under the lock and writes the file outside it; `load_profile` replaces `self.config` and persists it under the lock, so the engine never sees a half-loaded config. |
| `Engine._lock` (`Lock`) | Guards `start`/`stop` and the thread handle | `start()` refuses while a healthy thread runs; if the previous run is still unwinding (`_stop` set but thread alive) it joins up to 2 s before starting a fresh run. `stop()` sets the stop event, joins up to 4 s and warns if the thread is mid-capture. The stop event is also the tick sleep primitive, so a stop lands within one tick. |
| FastAPI sync endpoints (`def`, not `async def`) | Run in the AnyIO threadpool | All `state.*` calls are synchronous; this keeps the event loop free. `snapshot()` takes the state lock only to copy references and serialise the stats, not to capture. |
| MJPEG generator (`/api/stream`) | Sync generator, one per connected client | Loops `encode_jpeg(state.frame(), quality=70)`, yields a multipart frame, sleeps 80 ms. `StateError`/`AdbError` sleep 400 ms and retry. Exits on `GeneratorExit` when the client disconnects. |
| Lifespan | Runs on server startup/shutdown | `yield` then `state.shutdown()` → stops and joins the engine before the process exits. |

Lock ordering rule: an `AppState` method may take the state lock, then call
into `Engine` or `FrameHub`; `FrameHub` never calls back into `AppState`. The
engine thread never holds a lock while sleeping — `self._stop.wait(period)` is
the only wait, and it is on the engine thread itself.

## Stuck recovery

When `stuck_after_ticks` is set and `recover_tap` is a point, the loop counts consecutive idle ticks with no match. `quiet_template` (a battle screen) resets that count, so an expected idle screen never taps. At the limit the engine taps the blind point (unless dry), logs `stuck-recovery · tap (x, y)`, bumps `stats.recoveries`, adds a `stuck-recovery` step to `stats.recent` and pays the post-tap settle. Once `recover_max` taps are spent, the next stuck tick stops the run with `stuck recovery exhausted (N taps)`; auto-restart, when on, applies to that stop like any other. `Engine.history()` archives each finished run (20 max) and `/api/state` exposes `engine.recent` and `engine.history` for the Routine card.

## Engine tick in detail

1. `cfg = self._config()` and `period = self._period(cfg)` (applies `tick_jitter_pct`).
1a. **Manual pause**, checked before anything else: when `self._pause` is set the tick sets
   `stats.paused = True`, increments `stats.ticks` and waits `period` on `_stop`, then `continue`s
   — no capture, no stop-template check, no taps. `stop()` while paused lands on that same wait and
   the loop end clears `stats.paused`.
2. **Focus gate**, only when `require_package` is non-empty:
   - re-read `hub.foreground_package()` if at least `FOCUS_CHECK_S` (1.0 s) since last read;
   - if the package is known and differs: set `paused`, log once per change, count the tick and an idle tick, check `max_runtime_s`, wait `period`, `continue`;
   - if the package is unknown (`None`): don't pause;
   - when it matches again: clear `paused`, log `resuming`.
3. `frame = hub.frame(max_age=0.0)`, compute `scale = width / template_width` when `template_width` is set.
4. `templates = store.scaled(scale)`; compute `missing` for enabled actions and log each once per run.
   When `cfg.match_grayscale` is on, the frame is converted with
   `cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)` and every scaled template the same way right
   after `store.scaled(scale)` — before the stop-template check and the action loop, so
   the stop template, `best_match` and `all_matches` all see single-channel data.
   `missing` also covers `a.gate_template` for every enabled action, so a gate whose PNG is
   absent lands in the same `missing_names` set, the same one-per-run warning and
   `stats.missing`.
4a. **Stop template**, only when `stop_template` is non-empty: look the template up in the
   scaled store and score it full-screen with `best_score(frame, template, None)` — no ROI,
   because the stop screen must be recognised wherever it lands. `score >= cfg.confidence`
   sets `stats.stop_reason = "stop template matched (<name>, score 0.XX)"`, logs, sets `_stop`
   and breaks out of the tick: nothing is tapped on a tick that hits the stop template. A
   missing file logs one `stop template missing: <name>.png` warning (tracked in a
   separate `stop:<name>` key of `missing_logged`) and the run continues normally.
   A missing stop template is also appended to `stats.missing`, so it shows in the
   dashboard's missing list next to action templates.
5. Iterate enabled actions in config order (first `gone_waiting.intersection_update(enabled_names)` —
   an action disabled mid-run loses its hold, so re-enabling it starts fresh — and every `streaks`
   entry whose name is no longer in `enabled_names` is popped, so a re-enabled action starts its
   confirmation count from zero):
   - **gate first**: when `action.gate_template` is set, the per-tick `gate_cache` (a local dict,
     one per tick) is consulted; a miss there runs `best_match(frame, gate_template,
     action.threshold, action.gate_template)` once on the whole frame with the action's own
     threshold and the result is cached under the gate name, so every other action pointing at the
     same gate reuses it. A closed gate — or a gate PNG that is not in the store, which fails
     closed — does `gone_waiting.discard(action.name)`, `streaks.pop(action.name, None)` and
     `continue` before `matched = True`, exactly like a miss, so the action leaves the idle
     accounting alone;
   - match lookup branches on `action.tap_all`: with it, `all_matches(frame, template,
     action.threshold, action.name, scale_roi(action.roi, scale), limit=TAP_ALL_LIMIT)` returns
     every distinct hit above threshold, best score first, capped at `TAP_ALL_LIMIT` (12);
     without it, `best_match(...)` returns at most one and it is wrapped as a one-element list.
     Either way no hits means `gone_waiting.discard(action.name)` — the button left the screen, so
     the action re-arms — plus `streaks.pop(action.name, None)`, the confirmation streak resets on
     that miss, then `continue`; when the template itself is missing, the name is also
     dropped from `gone_waiting` and `streaks.pop(action.name, None)` runs as well (a vanished
     template is a miss);
   - `matched = True` as soon as any action scores above threshold (even if confirming, cooling down or
     held by `require_gone`);
   - the streak increments on every matching tick, before any gate: `streak = streaks.get(name, 0) + 1`
     and `streaks[name] = streak`. The gates below all read that same tick's state, so a confirmed
     action still obeys `require_gone` and its cooldown, and the streak keeps counting while those
     hold it back; firing resets it (`streaks[name] = 0`), so every repeat tap re-earns its
     confirmation;
   - `action.require_gone` and the name is in `gone_waiting`: `continue` (matched, not idle, not fired);
   - `streak < action.confirm_ticks`: `continue` — the action is matched but still confirming, so it
     counts as matched (not idle) and simply cannot fire until it has matched on `confirm_ticks`
     consecutive ticks;
   - if `now - _fired[name] < cooldown_ms / 1000`: skip to the next action — the cooldown covers
     the whole action, so a `tap_all` batch fires as one unit and never per hit;
   - for each hit in the list (one iteration in `best_match` mode):
     target = `action.tap` when set **and `tap_all` is off** (`action.tap and not action.tap_all`),
     else `hit.cx + offset[0], hit.cy + offset[1]` — in `tap_all` mode the `tap` override is
     ignored and `offset` is applied to every hit;
     add uniform `±tap_jitter_px` to x and y when set, rolled per hit;
     tap unless dry, count the tap, update `last_score`/`last_target` to this hit, log the tap line
     (`<name> · score 0.XX · (x, y)` with ` · xN` appended when the action produced more than one
     hit, and ` · dry` when dry), then `break` out of the action loop once the batch has landed;
   - after the batch: record `_fired[name]`, add the name to `gone_waiting` when `require_gone` is
     set (holds the whole action to one batch until its template leaves the screen),
     `last_action` = the action name.
6. Counters: `fired` resets `idle_streak`; `not matched` increments it; `not matched` also increments `stats.idle`. `stats.ticks` always increments. FPS is an exponential moving average over tick duration. `post_tap = cfg.post_tap_ms / 1000` only when a real (non-dry) tap landed this tick, else `0.0`; the wait subtracts the time already spent since the tap (`tapped_at`), so the settle floor is measured from the tap itself.
7. Stop conditions: `max_runtime_s` (uptime ≥ setting) and `idle_limit_ticks` (idle streak ≥ setting) set `stats.stop_reason`, log, and stop the loop.
8. Sleep `max(0, period - elapsed, post_tap - (now - tapped_at))` on the stop event so a stop request interrupts the wait immediately, and a tap always gets at least `post_tap_ms` of settle time before the next capture even when the tick period is shorter.

Cooldown bookkeeping lives in `_fired`, a dict keyed by action name, cleared on
every `start()`. It is also cleared by `Engine.reset_stats()`, which bumps
`_epoch` on the same lock and replaces `self.stats` with a fresh `EngineStats`
that keeps only `running`, `dry` and a new `started_at` (plus `stop_reason` when
a stop is already in flight); on the next tick the loop sees the epoch change
and drops its per-run `gone_waiting`, `streaks` and `idle_streak`, so a reset
while the engine is running forgets cooldowns, confirmation streaks and the idle
count without restarting the run. The same epoch check slices the failed-tick
backoff wait, so a reset cuts a long retry wait short. A matched-but-cooling-down
action is not idle: the idle streak
only advances when nothing matched at all.

`gone_waiting` is a per-run `set[str]` of action names, created empty on every
`start()` alongside `_fired`. It implements `require_gone`: an action that
fired is added after the tap and stays there while its template keeps
matching, so a button that lingers on screen while the server lags is tapped
once and not again. The hold is released on the first tick where the action's
match lookup (`best_match` or `all_matches`) returns no hits, when the action
is disabled (pruned by `intersection_update(enabled_names)`), or when its
template file is missing.

`streaks` is a local `dict[str, int]` inside `Engine._run`, per run, holding
consecutive matching ticks per action name. It implements `confirm_ticks`: a
matching tick increments the entry, a tick with no hits pops it, and entries
for actions that are no longer enabled are pruned every tick. An action whose
`streak < confirm_ticks` is held the same way a `require_gone` hold or a
cooldown holds it — matched, not idle, not fired. The increment happens before
the `require_gone` and cooldown checks, so those gates still apply once the
streak is satisfied.

## Failure path

`Engine._run` keeps two locals for this: `fail_streak` (consecutive failed ticks,
reset to 0 on every good tick and after a successful reconnect) and `last_cfg`
(the config read at the top of the current tick, so a failure in the very first
tick — before `self._config()` returned — still backs off on the documented
defaults of 1000 ms base / 15000 ms cap).

Both `except` arms around the tick body (`AdbError` and `Exception`) do nothing
but `fail_streak = self._failed_tick(text, fail_streak, last_cfg)` and
`continue`, where `text` is `adb: <exc>` or `engine: <Type>: <exc>`.
`_failed_tick` then:

1. `streak += 1`, `stats.failures += 1`, `stats.last_error = text`.
2. Computes `wait = min(cap, base * 2 ** min(streak - 1, 16))` — the exponent is
   capped so a long outage cannot overflow, the `min` against `retry_max_ms`
   caps the wait at 15 s by default.
3. Logs the text **once per streak**, at error level, on `streak == 1` only.
   The capped backoff is announced too, but once: when this failure's wait
   reaches the cap and the previous step's wait did not (`prev < cap &&
   wait >= cap`), it logs `retry backoff capped at <cap>s — retrying every
   <cap>s`. Nothing is logged per tick while the wait sits at the cap.
4. When `cfg.reconnect_after` is non-zero and `streak % reconnect_after == 0`,
   calls `_reconnect()`. `_reconnect` returns `False` immediately when `_stop`
   is already set, then does `getattr(self._hub.device, "connect", None)` and
   stays silent when the device does not expose one — test doubles need not
   implement it (`Device` and `DemoDevice` both do). A `connect()` that raises
   logs `reconnect failed: <exc>` and returns `False`; a success bumps
   `stats.reconnects`, logs `adb reconnected — retrying` and returns `True`,
   which resets `streak` to 0 so the next failure logs at error level again.
   On a successful reconnect the wait is shortened to `min(base, 0.25)` s — a
   working reconnect should not sit out the old exponential backoff.
5. Waits `wait` on `self._stop`, so `stop()` still lands immediately.

The reconnect therefore happens *before* the wait and only on the scheduled
failure counts — a run whose `reconnect_after` is 0 never calls `connect()`.

Recovery is detected on the next good tick: when `fail_streak` is non-zero the
loop logs `recovered after <N> failed tick(s)`, resets the streak and clears
`stats.last_error`. A focus-gate pause counts as a good tick for the same
purpose: a paused tick also resets `fail_streak` and clears `last_error`, so a
stale `adb: …` line does not sit in the Engine card while the gate is waiting. `stats.failures` and `stats.reconnects` are counters for the
whole run; `last_error` is the *current* error, empty while healthy, and
`EngineStats.to_json()` carries all three so `/api/state` → `engine.failures`,
`engine.reconnects`, `engine.last_error` drives the dashboard's `failures` row
and the amber `#stError` line (shown only while `running` is true).

## Profiles

A profile is a saved copy of the whole config under `<home>/profiles/<slug>.json`,
written by `AppState.save_profile(name)`: the name goes through `sanitize_name`
(`StateError` → 400 when nothing slug-worthy is left), the live
`config.to_json()` is serialised, written to a sibling `.json.tmp` and swapped in
with `Path.replace`, so a crash mid-write never leaves a half-written profile.
`list_profiles()` returns the sorted file stems and `[]` when the folder is
absent — profiles are created on demand, nothing to set up.

`load_profile(name)` reads the file and parses it through `Config.from_json`,
which runs the normal validation and clamping; a missing file raises
`no profile named <slug>` and a bad one `profile <slug> is unreadable: …`, both
`StateError`, and the active config is left exactly as it was. On success the
new config replaces `self.config` under the state lock **and** is saved to
`config/crk_config.json`, so loading a profile persists it as the active config
on disk — a restart comes back to the profile you loaded. `delete_profile(name)`
unlinks the file or raises the same missing-profile `StateError`.

`snapshot()` includes `profiles: list[str]`, which is what `/api/state` and the
dashboard's profile select read. The HTTP routes are thin wrappers over these
four methods: `GET /api/profiles`, `POST /api/profiles/{name}`,
`POST /api/profiles/{name}/load` (returns `{config, profiles}` so the dashboard
can adopt the loaded config in one round-trip) and `DELETE /api/profiles/{name}`.
The engine reads config through the callable every tick, so loading a profile
while a run is active applies on the next tick — no restart.

Profiles store **config only**. Template PNGs stay in `templates/` and are
shared across every profile.

## Probe

`probe_actions(frame, cfg, store)` iterates **all** actions (including
disabled ones, flagged `enabled: false`), in config order. When
`cfg.match_grayscale` is on it converts the frame and every scaled template with
`cv2.cvtColor(..., cv2.COLOR_BGR2GRAY)` right after `store.scaled(scale)`, so the
probe sees the same single-channel data the engine does. For each: `missing`
if the template is absent, else `best_score(frame, template, scale_roi(action.roi, scale))` →
`score`, `hit` (score ≥ action threshold), `hits` (predicted taps in one fire:
`len(all_matches(...))` for a `tap_all` action, 1 on a normal hit, 0 otherwise),
and `point` = predicted tap target (`tap` override when `tap_all` is off, else
centre + offset). It never taps and never touches `_fired`. `POST /api/probe` calls `AppState.probe()`, which pulls a fresh
frame and raises `StateError` → 400 when no device is connected.

## Update check and device recovery

`GET /api/update?check=true` compares `version_tuple(latest)` with `version_tuple(__version__)` and returns `latest`, `update_available`, `url`, `checked` and `error`. The dashboard `update` button shows the last four changelog entries and the check result; Esc or an outside click closes the panel.

ADB recovery: `Device._exec` runs every adb call with `stdin=DEVNULL` and `CREATE_NO_WINDOW`. `connect()` parses `adb connect` output for failure words and raises a message that names the port formula; `get-state` failures name the serial. `Device.capture()` calls `_screencap_once`; on `AdbError` it calls `connect()` once and retries the capture. Only when the reconnect or the retry fails does it set `connected = False` and `last_error`, and the raised message carries both reasons. `Device.tap()` clamps to `[0, width-1] x [0, height-1]` when `size` is known and names the point on failure.

`EngineStats.action_counts` is a `{action_name: fires}` dict incremented once per fired action (dry run included, once per `tap_all` batch) and serialised in `to_json()`.

## Routine proof

`python tools/routine_check.py` (and `tests/test_routine.py`) builds `AppState(home, demo=True, routine=True)`, seeds the six templates cropped from `RoutineDevice.render_scene`, and starts the real engine. One round is: `tap_all` clears three identical reward tiles in one tick -> play -> two battle captures with no buttons -> ready (needs two consecutive matching captures because `confirm_ticks` is 2) -> claim -> confirm (one lagged capture still shows the reward screen; `require_gone` holds it even with cooldown 0) -> home again. After `max_loops` rounds the `empty` out-of-tickets dialog matches `stop_template` and the engine stops on that frame without tapping. `post_tap_ms` (260) is larger than `tick_ms` (150) on purpose so the settle floor binds; `validate_routine` reads the device's monotonic timestamps and the event log to prove every part.

## Routine scheduler

`config.schedule_enabled` (default off), `schedule_every_min` (5–1440, default 60) and an optional daily `schedule_window_start` / `schedule_window_end` pair (`HH:MM`, both or neither, start != end; a window past midnight wraps; the window is half-open `[start, end)`). `scheduler.py` is pure: `parse_hhmm`, `in_window(now, start, end)`, `seconds_to_window`, `next_eligible_at(candidate, start, end)`. `AppState` keeps `_next_run_at`, `_seen_running` and `_schedule_warned` under `_sched_lock`; `create_app`'s lifespan calls `state.scheduler_start()` (daemon thread `crk-scheduler`, 0.25 s wait on `_schedule_stop`, then `schedule_tick()`), and `shutdown()` stops the thread before the engine.

One `schedule_tick(now)` pass:

- schedule off -> `_next_run_at = None`, nothing starts.
- engine running -> remember `_seen_running = True`, return.
- engine stopped and it was running on the previous pass (natural stop, failure limit or manual Stop) -> `_next_run_at = now + every_min * 60`.
- no timer yet -> `_next_run_at = now`.
- timer due (`now >= _next_run_at`) and clock inside the window and device connected -> `engine_run_routine()`, then `_next_run_at = None`, `_seen_running = True`, log `schedule: routine started`. A `StateError` (no stop template, missing templates, already running) sets `_next_run_at = now + 30 s` and logs once per distinct reason (`schedule: routine not started — …`).

`PUT /api/config` and `load_profile` call `_sync_schedule_after_config(old, new)`: enabling arms due-now when idle or waits for the current run to end; disabling clears the timer. `engine_stop()` stops the engine and, when the schedule is on, re-arms `_next_run_at = now + every_min * 60` so Stop always resets the timer. `/api/state` exposes `schedule{enabled, every_min, window_start, window_end, in_window, next_run_at (eligible epoch), next_run_in_s}`; `next_run_in_s` accounts for the window (outside hours it counts to the next opening). The dashboard's Routine card `#routineAuto` toggle PUTs the saved config, `#routineSchedule` renders the countdown, and the Actions settings grid holds the same fields in the draft.

## Webhooks, stop frames and today

`webhook.webhook_payload(event, reason, taps, runtime_s, dry)` returns `{content, event, reason, taps, runtime_s, dry}`; `content` is `crk-wraith · [dry run · ]<event> — <reason>` capped at 1800 chars. `post_webhook` sends one JSON POST with a 3 s timeout and returns `(ok, detail)` for HTTP errors and network exceptions alike. `WebhookNotifier.notify` filters on `url` and `webhook_events`, delivers on a daemon thread unless `background=False`, logs `webhook sent · <event>` on success and `webhook failed · <event> · <detail>` once per `(event, reason)` (the key clears after a success). `WebhookNotifier.test` validates the URL (`clean_webhook_url`) and posts `{event: "test"}` synchronously; `POST /api/webhook/test` always answers 200 with `{ok, detail, url, status}`.

`Engine.__init__` accepts `on_event(event, reason, taps, runtime_s, dry)` and `on_stop_frame(frame, reason)`. `_run` keeps `last_capture` (the colour frame before grayscale conversion). On exit, when `stats.stop_reason` is non-empty, it calls `on_stop_frame(last_capture, reason)` and then emits `stopped` — or `failure_limit` when `stop_kind(reason) == "failure_limit"`. `_restart_after` emits `auto_restart` before resetting the run (no `stopped`). Manual Stop leaves `stop_reason` empty, so it emits and saves nothing. Callback exceptions are caught and logged, never raised into the loop.

`AppState._on_engine_event` reads the live `webhook_url` / `webhook_events`; `_on_stop_frame` checks `save_stop_frame` and calls `save_stop_frame(frame, reason, now=None)`: PNG encode, `reports/stop-<YYYYMMDD-HHMMSS-mmm>.png`, atomic tmp + replace, `-2`, `-3`… suffix on same-millisecond collisions, prune to `STOP_FRAMES_MAX` (10) oldest names, log `stop frame saved: <name> — <reason>`. `list_stop_frames()` returns newest-first `{name, url, bytes, saved_at}`; `stop_frame_path(name)` rejects anything that does not match `STOP_FRAME_RE` or resolves outside `reports/`. Routes: `GET /api/report/frames`, `/api/report/frames/latest`, `/api/report/frames/{name}`. `snapshot()` carries `stop_frames`; `report.py` copies it and adds the `last stop frame` markdown row and `## Stop frames` section.

`_today_summary(now=None)` uses the local calendar date: every `engine.history()` run whose `ended_at` is today counts (runs +1, taps, failures), plus the live `engine.stats` when `engine.running` and `stats.started_at` is today. A finished run is already archived, so it is never summed twice; a run that started yesterday is skipped. `snapshot()` exposes `today{date, runs, taps, failures}`; the header strip `#todayRuns` / `#todayTaps` / `#todayFailures` reads it every 600 ms poll.

## Extending

**A new config field.** Add the field with a default to the dataclass in
`config.py`, clamp/validate it in `normalised()`, add it to `to_json()` and
`from_json()` (with the same default so old config files keep loading), then
add an input to the settings grid in `web/index.html` plus the listeners and
`renderDraft` lines in `web/app.js`, and a test in `tests/test_config.py`.

**A new action behaviour** (say, a per-action delay before tap): add the field
to `ActionSpec`, wire it in the engine loop where the target is computed, and
cover it in `tests/test_engine.py` with a deterministic `random.Random(seed)`
if it randomises.

**A new probe datum:** compute it in `probe_actions` (keep it order-stable and
present for every action), render it in `probeRowHtml` in `app.js`, document
it in the README Probe section and `tests/test_probe.py`.

**A new matching strategy.** Add it to `matcher.py` beside `_correlate` and
route through `best_score` so the engine and the probe both get it; the probe
must show the same score the engine acts on.

**A new API route.** Add it to `server.py`, route everything stateful through
`AppState`, raise `StateError` (400) for user-fixable problems and `AdbError`
(502) for device failures, and test it with the `TestClient` demo fixture in
`tests/test_server.py`.

**A new template source** (e.g. import from URL): extend `TemplateStore` with
an atomic write through a temp file and `reload()`, keep the 4 MB guard, and
go through `AppState.save_template` when the capture should pin
`template_width`.

## Invariants worth not breaking

- The engine never blocks forever on a lock held by a slow capture: it waits
  on the stop event between ticks, and `stop()` gives up after 4 s with a log
  line instead of hanging the server shutdown.
- `FrameHub` asks for at most one capture at a time across all callers.
- `Engine.start()` returns `False` when a healthy engine is already running;
  `AppState.engine_start` logs a warning rather than raising.
- Config validation happens on every write (`Config.from_json(...).normalised()`),
  and a config that fails to load falls back to defaults with an error log line.
- The stop reason is data, not a log-only detail: it lives in
  `stats.stop_reason` and surfaces in `/api/state`.
