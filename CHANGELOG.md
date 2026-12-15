# Changelog

## 1.2.0 — 2026-12-15

### Added

- **Post-tap settle** — `post_tap_ms` (0–10000, default 0): after a real tap the engine waits at least this long before the next capture (floor measured from the tap: `wait = max(period - elapsed, post_tap_ms/1000 - (now - tapped_at))`), so the game can react to the tap before the loop looks again. Dry-run ticks keep the plain period. Dashboard: settings card input `cfgPostTap` (`post-tap settle (ms)`).
- **Stop template** — `stop_template` (slug or `""`): scored full-screen at `confidence` every tick; on a hit the engine logs, sets `stop_reason = "stop template matched (<name>, score 0.XX)"` and stops. A missing stop-template file warns once and the run continues. Dashboard: settings card select `cfgStopTemplate`.
- **`require_gone`** — per-action bool (default `false`): after firing, the action is held in the engine's `gone_waiting` set and does not fire again while its template still matches; the first tick that misses drops the hold and re-arms it. Dashboard: Actions table `wait gone` checkbox column.

### Changed

- Engine loop order: the stop-template check runs after the missing-template scan and **before** action matching, so a stop screen is never tapped whatever the action order is.
- Idle accounting: a matched action held by `require_gone` still counts as matched (not idle), same as one cooling down.

### Fixed

- `stop_template: null` in a saved config came back as the slug `"none"` (armed a stop gate on a template called none.png); null/empty now means disabled, and a punctuation-only value (`"!!!"`) falls back to `""` instead of failing the save with 400.
- `post_tap_ms: null` no longer raises; action booleans sent as `"false"` / `"true"` strings parse as real booleans.
- `require_gone` can no longer wedge: the hold is dropped when the action is disabled mid-run (pruned against the enabled set) or when its template file is missing for a tick, so re-enabling it fires on the next match instead of waiting forever.
- A missing stop template now warns under its own key (an action sharing the name still warns separately) and is included in `stats.missing`.

### Tests

- 83 → 97 (`tests/test_config.py` 28 → 36, `tests/test_engine.py` 19 → 25): stop-template hit, miss and missing-file warning, post-tap wait, `require_gone` hold, re-arm on miss and on disable/re-enable, null/punctuation `stop_template`, string booleans, clamping and JSON round-trip of the new fields.

## 1.1.0 — 2026-12-15

### Added

- **Probe** — `crkwraith/probe.py` and `POST /api/probe` score every action against the current frame without tapping. Each row carries `name`, `template`, `threshold`, `enabled`, `missing`, `score`, `hit` and `point`, where `point` is the predicted tap target (the `tap` override when set, otherwise match centre + `offset`). Returns 400 when no device is connected. Dashboard Probe card shows score bars against threshold markers, hit/miss/missing badges, and the tap point.
- **ROI per action** — `ActionSpec.roi` (`[x, y, w, h]`, min 4×4, clamped) restricts the search rectangle; `best_score` / `best_match` accept `roi` and return the centre in full-screen coordinates. The Actions table gained an `roi (x,y,w,h)` column.
- **Jitter** — `tap_jitter_px` (0–64, random ±px on every tap) and `tick_jitter_pct` (0–75, random ±% on the tick period). Both default to 0 (inert).
- **Focus gate** — `require_package` (Android package, validated `^[a-z0-9][a-z0-9._]*$`). `Device.foreground_package()` reads the focused package from `dumpsys window`; the engine pauses while another app is in front, re-checking at most once per second, and reports `paused` in the stats.
- **Stop conditions** — `max_runtime_s` (0–86400) and `idle_limit_ticks` (0–1000000), enforced in the engine and reported via `stop_reason`; the dashboard shows the reason under the Engine card.
- **Fast raw capture** — `fast_capture` (default `true`) reads `screencap` without `-p` and decodes the raw RGBA buffer for 12- and 16-byte headers (`decode_raw_screencap`, RGBA → BGR), falling back to `screencap -p` PNG when the header is unexpected.
- **Default action outline** — fresh configs start with claim, confirm, ok, replay, ready, play (names and cooldowns, templates missing until captured).
- **Lifespan shutdown** — FastAPI lifespan hook calls `AppState.shutdown()`, stopping the engine when the server exits.
- **Docs** — `docs/ARCHITECTURE.md`, `docs/TEMPLATE_GUIDE.md`, `AGENTS.md`.
- **Tests** — expanded from 30 to 83 across `test_adb.py`, `test_config.py`, `test_engine.py`, `test_matcher.py`, `test_probe.py`, `test_server.py`, `test_templates.py`.

### Fixed

- Flat, constant-colour templates no longer score 1.0 everywhere: `_correlate` falls back to `TM_SQDIFF_NORMED` when the template standard deviation is near zero.
- Config state reset: a config written before 1.1 fields existed loads with inert defaults for the new keys instead of failing; `Config.from_json` round-trips every field.
- Engine start after stop: `Engine.start` waits for a still-unwinding previous thread (up to 2 s) before starting a fresh run instead of refusing or racing.
- Cooldown vs idle: a matching-but-cooling-down action no longer counts toward the idle streak, so `idle_limit_ticks` only fires after ticks where nothing matched at all.
- `EngineStats.to_json` exposes `paused` and `stop_reason` alongside the existing counters, `missing` and `last_target`.
- **FrameHub single-flight capture** — capture now runs outside the lock; concurrent callers (engine, probe, MJPEG stream) wait on the in-flight capture instead of each starting their own `screencap`. The stream reads at tick cadence (`AppState.stream_frame`) so an idle dashboard does not spin adb.
- **Scale guard** — `TemplateStore.scaled()` computes explicit target sizes with `max(1, round(...))` and skips templates that would scale below 2 px instead of letting `cv2.resize` throw and wedge the engine or 500 the Probe.
- **Template store races** — `_scan` tolerates files deleted between `glob` and `stat`; `save_png` writes a unique temp file and swaps it under the store lock.
- **Device.connected** — flips to `False` when `capture()` or `tap()` fails with `AdbError`, so a dead emulator stops reporting `online`; `connect()` sets it back to `True`.
- **Reconnect without freezing** — `AppState.connect()` stops the previous engine outside the state lock; `/api/state` polls no longer block up to 4 s on reconnect.
- **Focus gate edge** — clearing `require_package` mid-run clears a sticky `paused` flag; `max_runtime_s` is still enforced while paused.
- **ROI scales with resolution** — `roi` is expressed in template (capture) pixels and scaled by `scale_roi(roi, scale)` in the engine and the probe, so a rect drawn at capture resolution keeps covering the same element at another device width.
- **Windows device names** — `sanitize_name` appends `-tpl` to `con`, `prn`, `aux`, `nul`, `com1-9`, `lpt1-9` so template files never hit a reserved device path.
- **Payload guard** — template uploads larger than 4 MB are rejected.
- **Dashboard resilience** — probe results reset on external config change, silent poll failures surface as `server unreachable` in the sidebar after two misses, config input listeners guard against a null draft during first load, `pointercancel` clears a stuck crop drag, and drops outside the drop zone no longer navigate away.

## 1.0.0 — 2026-12-15

First release.

- **Engine** — capture → template match → tap loop over ADB, one fresh frame per tick, highest-priority match wins, per-action cooldown, bounded iteration, survives adb hiccups without dying.
- **Dashboard** — local FastAPI app at `http://127.0.0.1:8791/` with a live MJPEG preview, drag-to-crop template capture, action editor with sliders and ordering, template manager with drag-and-drop PNG import, log console, and engine start/stop/dry-run controls.
- **Templates** — PNG crops on disk, hot-reloaded when edited outside the app, auto-scaled from the captured reference width to the running device resolution.
- **Demo device** — `--demo` runs a synthetic 1280x720 screen with a three-scene state machine so the full pipeline and the UI can be exercised with no emulator.
- **Speed hack** — `tools/crk_speed.lua` for GameGuardian (2.5x local time).
- **Tests** — 30 tests across matcher, config, template store, engine and HTTP API.
