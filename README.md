<h1 align="center">CRK Wraith</h1>

<p align="center"><b>Cookie Run Kingdom autoplay for MuMu Player — ADB capture, template match, tap, one dark dashboard.</b></p>

<p align="center">
  <a href="https://github.com/ezurinho/crk-wraith/actions/workflows/ci.yml"><img alt="ci" src="https://github.com/ezurinho/crk-wraith/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.11%2B-1f6feb">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-47d98a">
  <img alt="tests" src="https://img.shields.io/badge/tests-30%20passing-47d98a">
</p>

![CRK Wraith control panel](assets/screenshot-control.png)

---

## What it does

CRK Wraith watches your MuMu Player screen over ADB, finds the buttons you
cropped once, and taps them for you. No root, no memory writes, no injection,
no Xposed, no GameGuardian required for the bot itself — just `screencap` in,
`input tap` out. That is why it keeps working after a game update: only the
cropped PNGs need refreshing, never the engine.

- **Live screen** — MJPEG feed of the emulator, straight into the dashboard.
- **Capture templates by dragging** — name it, drag a box over the button, done. The crop is saved as `templates/<name>.png`.
- **Priority engine** — actions run top to bottom, first match above threshold wins, per-action cooldown, fixed tick.
- **Dry run** — logs every match and score without tapping, so you can tune thresholds safely.
- **Resilient** — adb hiccups are logged and retried; a missing template is reported, not fatal.
- **Demo mode** — `--demo` drives a synthetic 1280×720 screen with a three-scene state machine. Whole UI and engine testable with no emulator.
- **Speed hack** — `tools/crk_speed.lua` for GameGuardian (2.5× local time, farm only).

## Quick start

```pwsh
cd crk-wraith
pip install -r requirements.txt
python -m crkwraith --autoconnect
```

The dashboard opens at `http://127.0.0.1:8791/`.

1. MuMu 12 → **Settings → Other → ADB debugging** on. Keep the resolution fixed from now on.
2. Run the command above. If the emulator is listening, the status pill turns **online** and the preview comes alive.
3. Open Cookie Run Kingdom on the emulator.
4. Control → type a name → **Capture template** → drag a box around the button (e.g. the Play button) → it saves instantly.
5. Repeat for the buttons you want tracked, then hit **Start engine**.

### No emulator handy?

```pwsh
python -m crkwraith --demo
```

Synthetic screen, same API, same dashboard. Capture the PLAY / REPLAY / CLAIM / CONFIRM buttons off the demo feed and watch the engine walk the scenes.

## How the loop works

```
every tick (tick_ms, default 700 ms)
  ├─ screencap -p                     one fresh frame, cached 120 ms for the preview
  ├─ scale templates                  device_width / template_width (0 = no scaling)
  ├─ for action in enabled, in order:
  │     cooldown elapsed?
  │     matchTemplate(screen, template) >= threshold?
  │     → tap: fixed tap override, or match centre + offset
  │     → log line, stats, stop scanning this tick
  └─ no match → idle counter, sleep the rest of the tick
```

Matching is `TM_CCOEFF_NORMED` (normalised cross-correlation). Constant-colour
crops fall back to `TM_SQDIFF_NORMED`, otherwise a flat template scores 1.0
everywhere. Templates larger than the screen return no match instead of raising.

## Templates

| Where | What |
|---|---|
| `templates/<name>.png` | One crop per button. The filename stem **is** the template name. |
| Dashboard → Templates | Thumbnail grid: dimensions, delete, drag-and-drop PNG import. |
| `template_width` in config | Reference resolution of the crops. Set automatically to the device width on the first capture. `0` means templates already match the device. |

Rules of thumb:

- Crop tight: the button, not the whole bar.
- Avoid animated areas — if the button glows or has a timer, crop the static part.
- Score 0.95+ is a pixel-identical crop; after a UI change recapture instead of lowering the threshold below ~0.80.

## Config

Stored in `config/crk_config.json`, edited live from the dashboard, validated on every write.

```json
{
  "confidence": 0.82,
  "tick_ms": 700,
  "template_width": 1280,
  "actions": [
    { "name": "claim",   "template": "claim",   "threshold": 0.85, "cooldown_ms": 1500, "tap": null, "offset": [0, 0], "enabled": true },
    { "name": "confirm", "template": "confirm", "threshold": 0.85, "cooldown_ms": 1200, "tap": null, "offset": [0, 0], "enabled": true },
    { "name": "replay",  "template": "replay",  "threshold": 0.86, "cooldown_ms": 1500, "tap": [420, 598], "offset": [0, 0], "enabled": true }
  ]
}
```

| Field | Range | Meaning |
|---|---|---|
| `confidence` | 0.05 – 0.999 | Default threshold for new actions. |
| `tick_ms` | 150 – 10000 | Time between loop iterations. 700 ms is a calm, safe default. |
| `template_width` | 0 – 8192 | Width the crops were taken at; 0 disables scaling. |
| `action.threshold` | 0.05 – 0.999 | Minimum match score that fires this action. |
| `action.cooldown_ms` | 0 – 600000 | Minimum time between two fires of this action. |
| `action.tap` | `[x, y]` or `null` | Fixed point to tap instead of the match centre. |
| `action.offset` | `[dx, dy]` | Added to the match centre when `tap` is null. |

Action names and template names are slugged (`Play Button!` → `play-button`).
Duplicate action names are rejected with a 400.

## Speed hack (optional)

GameGuardian inside the emulator plus `tools/crk_speed.lua`:

```lua
gg.setRanges(gg.REGION_ANONYMOUS | gg.REGION_C_ALLOC | gg.REGION_C_BSS)
gg.setSpeed(2.5)
gg.toast("CRK speed 2.5x set")
```

2.5× is the sweet spot. Above 4× the server timers desync and runs are lost.
Leave it off in arena; the bot's own taps are what farm.

## CLI

```
python -m crkwraith [--host 127.0.0.1] [--port 8791] [--home DIR]
                    [--demo] [--autoconnect] [--no-browser] [--version]
```

| Flag | Effect |
|---|---|
| `--demo` | Synthetic device, no emulator. |
| `--autoconnect` | Try `127.0.0.1:16384` on startup. |
| `--home` | Folder holding `config/` and `templates/` (default: repo root). |
| `--port` | Dashboard port. |
| `--no-browser` | Do not open the browser. |

MuMu 12 instance ports: instance 0 → `16384`, 1 → `16416`, 2 → `16448`
(`16384 + 32 × n`). Type the port in the Device card and hit **Connect**.

## HTTP API

The dashboard is a thin client over a plain JSON API — usable from scripts too.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/state` | Device, engine stats, templates, config |
| POST | `/api/device/connect` | `{ adb_path?, port? }` |
| GET | `/api/frame` | Current frame, JPEG |
| GET | `/api/stream` | MJPEG live feed |
| POST | `/api/engine/start` | `{ dry: bool }` |
| POST | `/api/engine/stop` | Stop and join |
| GET / PUT | `/api/config` | Read / validate + save config |
| GET / POST / DELETE | `/api/templates[/{name}]` | List, upload `{ name, png }`, delete |
| GET | `/api/events?since=N` | Incremental log lines |

## Layout

```
crk-wraith/
├─ crkwraith/
│  ├─ adb.py         MuMu adb bridge: connect, wm size, screencap, input tap
│  ├─ matcher.py     best_match / resize_template
│  ├─ config.py      ActionSpec + Config: validation, atomic save
│  ├─ templates.py   TemplateStore: PNGs on disk, hot reload, scale cache
│  ├─ engine.py      FrameHub cache + Engine thread
│  ├─ state.py       AppState wiring (device, engine, config, log)
│  ├─ server.py      FastAPI app, MJPEG stream, JSON API
│  ├─ demo.py        Synthetic 1280×720 screen with scene transitions
│  ├─ events.py      Ring-buffer log
│  └─ cli.py         argparse + uvicorn
├─ web/              index.html · style.css · app.js  (no build step)
├─ tools/            crk_speed.lua
├─ templates/        your crops (*.png, gitignored)
├─ config/           crk_config.json (gitignored)
└─ tests/            30 tests, pytest
```

## Tests

```pwsh
python -m pytest -q
```

Covers the matcher (including the flat-template trap), config validation and
round-trip, template store scaling and hot reload, the engine loop (match
centre, cooldown, fixed tap, dry run, missing template, disabled action), and
the HTTP API end to end against the demo device.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `adb not found` | PATH has no adb | Set `CRK_WRAITH_ADB` to `adb.exe`, or install MuMu 12 in the default path. |
| Connect fails, `get-state: unknown` | ADB debugging off, wrong port | Enable ADB debugging in MuMu; port is `16384 + 32 × instance`. |
| Preview black / `no signal` | No device connected | Hit **Connect**; in demo mode check `--demo`. |
| `template missing: ok.png` | Action points at a crop that does not exist | Capture `ok` from the live screen or disable the action. |
| Engine stays `[idle]` | Threshold too high, crop mismatch, wrong `template_width` | Dry run + recapture tight; check the missing row; reset `template_width` to the capture resolution. |
| `[idle]` after a game update | UI moved or changed | Recapture the templates. The engine does not need touching. |
| Taps land off-target | Resolution changed after capture | Keep MuMu at a fixed size, or set `template_width` to the original capture width. |

## License

MIT — see [LICENSE](LICENSE).
