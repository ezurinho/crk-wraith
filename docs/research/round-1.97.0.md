# Round 1.97.0 research — tray-friendly performance and smoother runs

Date: 2026-12-23 · Version: 1.97.0

## 1. A hidden window should sleep (Page Visibility API)

- MDN, Page Visibility API — https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API
  `document.hidden` and `visibilitychange` tell a page when the window is minimized or hidden.
  MDN names "an application showing a dashboard of information doesn't want to poll the server for
  updates when the page isn't visible" as a main use case. Browsers throttle timers in hidden tabs,
  but an MJPEG stream that is already open is not a timer: it keeps pulling frames.
- Chrome, Heavy throttling of chained JS timers beginning in Chrome 88 —
  https://developer.chrome.com/blog/timer-throttling-in-chrome-88
  Hidden pages get 1 s timer alignment, and after 5 minutes hidden on battery they get intensive
  throttling (timers once per minute). Throttling does not close an open `<img>` stream.
- Starlette, StreamingResponse — https://www.starlette.io/responses/#streamingresponse
  and Kludex/starlette discussion #3678 —
  https://github.com/Kludex/starlette/discussions/3678
  a generator behind StreamingResponse stops being advanced when the client goes away; its
  `GeneratorExit` / `finally` can run later (garbage collection), so the generator only does
  expensive work inside the loop body, which is exactly how `api_stream` is built.

### What CRK Wraith did before

- `web/app.js` kept `<img id="stream">` pointed at `/api/stream` while the device was connected,
  even when the window was hidden in the tray. `pollState` (600 ms) and `pollEvents` (800 ms) ran
  on `setInterval` with no visibility check.
- `crkwraith/server.py` `api_stream` encodes a JPEG and calls `state.stream_frame()` every 80 ms
  (about 12.5 fps). Hidden in the tray, the server kept capturing from MuMu (one adb screencap per
  frame when the hub cache is older than `max_age`) and encoding JPEGs for nobody.
- Measured with a local uvicorn server + demo state: 10 `stream_frame` calls in 0.8 s while the
  socket was open (about 12.5 per second); after closing the socket, 1 in-flight call and then
  0 more over the next 2.2 s.

### What 1.97.0 does

- `sleepPreview()` on `visibilitychange` when `document.hidden`: removes `src` from `#stream` so the
  browser closes the MJPEG connection, and sets `state.streamPaused` so a snapshot render cannot
  re-open it while hidden.
- `pollState`, `pollEvents` and the 10-minute update check skip while `document.hidden`.
- `wakePreview()` when the window is visible again: refreshes state and events at once and the
  preview stream starts again on the next snapshot.

## 2. Finish this run (soft stop)

- Bot and auto clicker UIs keep "stop now" and "stop after this run" apart: the current pass ends
  naturally (stop template, idle limit, max runtime, daily goal) and no auto-restart or next
  full-auto pass starts after it.
- `Engine._finish` event: `Engine.finish(on=True/False)` toggles it while a run is alive.
  `_restart_after` checks it before the auto-restart limit and inside the auto-restart wait (sliced
  every 0.25 s), so pressing finish during the delay ends the run right away.
  `start()` and `stop()` clear the flag; `stop_reason` keeps the natural reason.
- Full auto: when the awaited pass ends and `engine.finishing` is set, the plan stops with
  "finish after this pass" instead of starting the next pass.
- Snapshot exposes `engine.finishing`; the transport bar gets `#btnFinish` (Finish / Cancel finish),
  the pill shows `finishing`, and the note says `finishing after this run — it stops on its own`.
- API: `POST /api/engine/finish` with `{"on": true|false}` (400 when the engine is not running).

## 3. Recapture a template

- Game updates (events, new banners, patches) change button art and break crops. The Templates view
  already had rename and delete, but re-cropping meant going back to Control, typing the exact name
  and capturing again; a new name would leave the old reference pointing at the stale PNG.
- Each template card gets a `↻` recapture button (`tpl-rec`): it fills `#tplName` with the template
  name, switches to Control, scrolls the preview into view and opens the crop overlay. Saving
  overwrites the same PNG through the existing `POST /api/templates`, so actions keep working.

## Sources

- https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API
- https://developer.chrome.com/blog/timer-throttling-in-chrome-88
- https://www.starlette.io/responses/#streamingresponse
- https://github.com/Kludex/starlette/discussions/3678
