# AGENTS.md — CRK Wraith repo guide

Cookie Run Kingdom autoplay for MuMu Player 12: ADB capture → OpenCV template
match → `input tap`, with a FastAPI + vanilla JS dashboard. Version lives in
`crkwraith/__init__.py`; `pyproject.toml` is the package metadata.

## Layout

| Path | What |
|---|---|
| `crkwraith/adb.py` | adb discovery, `Device` (connect, size, `capture(fast)`, `foreground_package`, `tap`), `decode_raw_screencap` |
| `crkwraith/matcher.py` | `_correlate`, `best_score(..., roi)`, `best_match(..., roi)`, `resize_template` |
| `crkwraith/config.py` | `ActionSpec`, `Config` validation/clamping, atomic save, `DEFAULT_ACTIONS`, `default_home` |
| `crkwraith/templates.py` | `TemplateStore`: `templates/*.png`, mtime hot reload, `scaled()` cache, 4 MB guard, atomic writes |
| `crkwraith/engine.py` | `FrameHub` (one capture at a time, cache, tap/focus passthrough) and `Engine` thread + `EngineStats` |
| `crkwraith/probe.py` | `probe_actions` — score every action on one frame, predicted tap point |
| `crkwraith/state.py` | `AppState` composition root + `StateError` |
| `crkwraith/server.py` | FastAPI app, routes, MJPEG generator, lifespan shutdown |
| `crkwraith/events.py` | `EventLog` ring buffer |
| `crkwraith/demo.py` | `DemoDevice` 1280×720 synthetic screen, package `com.devsisters.ck` |
| `crkwraith/cli.py` | entry point (port 8791) |
| `web/` | `index.html`, `style.css`, `app.js` — no build step |
| `tools/crk_speed.lua` | GameGuardian 2.5× speed script |
| `tests/` | pytest suite (82 tests) |
| `docs/` | `ARCHITECTURE.md`, `TEMPLATE_GUIDE.md` |
| `config/`, `templates/` | runtime state, gitignored |

## Commands (Windows, PowerShell 7)

```pwsh
pip install -r requirements.txt
python -m crkwraith --autoconnect            # dashboard on http://127.0.0.1:8791/
python -m crkwraith --demo                   # synthetic device, no emulator
python -m crkwraith --demo --no-browser --port 8792
python -m pytest -q                          # 82 tests
```

Run a single test file: `python -m pytest -q tests/test_engine.py`. The CI
(.github/workflows/ci.yml) installs `opencv-python-headless` and runs the same
command plus a demo smoke test on Python 3.12.

## Conventions

- **Names are slugs.** `sanitize_name` in `config.py`: lowercase, non `[a-z0-9_-]` → `-`, collapse dashes, max 32 chars; empty raises. Applies to action names and template file stems. Template = `templates/<template>.png`.
- **Validate on every config write.** Any new `Config`/`ActionSpec` field must be added to `normalised()`, `to_json()` and `from_json()` with the same default, so old config files keep loading. Clamp numbers rather than raising when out of range; raise `ValueError` for structural problems (duplicate names, bad tap/roi shape, bad `require_package`).
- **Fail closed, bounded loops.** No unbounded reads: the engine caps templates and actions, the store scans `*.png` only, the decoder guards `MAX_DIM`, the event ring is fixed at 400, the template payload is capped at 4 MB, the dashboard log keeps 400 lines. A bad input or missing template returns `None`/miss, not an exception in the tick loop.
- **Atomic writes.** Config saves via `tmp` + `replace`; template PNGs write to a hidden tmp file + `os.replace`. Do not write directly to the live path.
- **Thread safety.** `FrameHub._lock` is held across an adb capture and serialises engine + preview + probe. `TemplateStore._lock` and `AppState._lock` are `RLock`; `EventLog._lock` and `Engine._lock` are `Lock`. Never capture a frame while holding `AppState._lock`. The engine thread reads config through the callable every tick; it must never hold a lock while sleeping (`_stop.wait(period)`). `state.connect()` stops the engine before swapping device/hub/engine.
- **Error surfaces.** `AdbError` (adb/device failure) → HTTP 502; `StateError` (user-fixable) → HTTP 400; in the engine loop both `AdbError` and generic exceptions are logged, the loop waits 1 s and continues. A missing template is logged once per run and reported in `stats.missing`.
- **Engine semantics.** First enabled action in config order that matches above its threshold and is off cooldown wins the tick. A matched-but-cooling action counts as activity (not idle). Target = `tap` override, else centre + `offset`, then ±`tap_jitter_px`. Stop reasons are strings in `stats.stop_reason` and surface in `/api/state`.
- **Probe must agree with the engine.** It uses the same `best_score`, the same scale, the same ROI, and returns the predicted tap point (tap override, else centre + offset). Adding a match feature means routing it through `matcher.py` so both get it.
- **Web has no build step.** `web/index.html` loads `/assets/style.css` and `/assets/app.js`. Escape anything inserted via `innerHTML` with the `esc()` helper. State polls every 600 ms, events every 800 ms, cursor-based. No frameworks, no bundler.
- **Tests.** New behaviour gets a test in the matching file: `test_config.py` for validation/round-trip, `test_matcher.py` for scoring/ROI, `test_engine.py` for loop behaviour (use a seeded `random.Random` when jitter is involved and a demo/tmp device), `test_probe.py` for probe rows, `test_server.py` for routes with `TestClient` + `AppState(tmp_path, demo=True)`. Never hit a real emulator in tests.

## Where things live

- Route list and status codes: `crkwraith/server.py`.
- Engine loop: `Engine._run` and `Engine._stop_reason` in `crkwraith/engine.py`.
- Stat keys (`to_json`): `running, dry, paused, ticks, taps, idle, fps, last_action, last_score, last_target, uptime, stop_reason, missing`.
- Settings UI ids (`cfg*`) and actions table: `web/index.html` + `web/app.js`.
- Docs to update when behaviour changes: `README.md` (config table, API table, Tests), `CHANGELOG.md`, `docs/ARCHITECTURE.md`, `docs/TEMPLATE_GUIDE.md`.
