# Changelog

## 1.0.0 — 2026-12-15

First release.

- **Engine** — capture → template match → tap loop over ADB, one fresh frame per tick, highest-priority match wins, per-action cooldown, bounded iteration, survives adb hiccups without dying.
- **Dashboard** — local FastAPI app at `http://127.0.0.1:8791/` with a live MJPEG preview, drag-to-crop template capture, action editor with sliders and ordering, template manager with drag-and-drop PNG import, log console, and engine start/stop/dry-run controls.
- **Templates** — PNG crops on disk, hot-reloaded when edited outside the app, auto-scaled from the captured reference width to the running device resolution.
- **Demo device** — `--demo` runs a synthetic 1280x720 screen with a three-scene state machine so the full pipeline and the UI can be exercised with no emulator.
- **Speed hack** — `tools/crk_speed.lua` for GameGuardian (2.5x local time).
- **Tests** — 30 tests across matcher, config, template store, engine and HTTP API.
