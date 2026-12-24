# Round 1.107.0 research — tile MuMu windows, hide or show all, start or close the game, webhook formats, wake mid-run

What I looked at on the web before building this round, and what came out of it.

## 1. Tile MuMu windows

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe control -v N layout_window -px X -py Y -sw W -sh H` moves
  and resizes one instance window: `-px` / `-py` are the top-left corner on
  the screen (origin = top-left) and `-sw` / `-sh` are the width and height.
  `-v 2,4,6` or `-v all` work too, and any flag can be left out to keep that
  value.
- What shipped: `mumu.TILE_TITLE_BAR = 32`, `TILE_MAX_W = 1280`,
  `TILE_MIN_CELL_H = 180`; `mumu.tile_rects(count, screen_w=1920,
  screen_h=1080)` builds a grid of 16:9 rects (`cols = ceil(sqrt(count))`,
  `rows = ceil(count / cols)`, each row centred, the grid centred, room for
  a title bar per row, tiles capped at 1280x720 so a 4K screen stays light);
  `mumu.layout_window(index, x, y, w, h, manager=None, timeout=8.0)` runs
  `[path, "control", "-v", str(index), "layout_window", "-px", x, "-py", y,
  "-sw", w, "-sh", h]` hidden and returns `(ok, detail)`;
  `desktop.screen_size()` reads the primary screen with
  `GetSystemMetrics(0/1)` (scaled by `GetDpiForSystem()` when the process is
  DPI-unaware) and falls back to 1920x1080; `AppState.mumu_tile()` lists the
  running instances, lays them out and logs `mumu: tiled N window(s)` (demo
  uses 1920x1080 and the fake rows); `POST /api/mumu/tile` returns `{ok,
  tiled, screen, windows, failed}`. Dashboard: `#btnMumuTile` (`tile
  windows`, title `move every running MuMu window into a grid on this
  screen`) toasts `tiled N window(s)` and sets the hint `tiled N window(s)
  on 1920x1080`.

## 2. Hide or show all MuMu windows

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe control -v all hide_window` hides every instance window
  and `control -v all show_window` shows them again (`-v 2,4,6` works for a
  list).
- What shipped: `mumu.window_all(action, manager=None, timeout=8.0)` runs
  `[path, "control", "-v", "all", f"{action}_window"]` hidden;
  `AppState.mumu_window_all(action)` logs `mumu: hiding all instances` /
  `mumu: showing all instances`, raises `StateError` on failure and logs
  `mumu: could not <action> all instances — <detail>`; `POST
  /api/mumu/windows` with `{action}` (400 on a bad action, 422 on a bad
  body). Dashboard: `#btnMumuWindows` toggles `hide all` / `show all` (title
  `hide every MuMu window with MuMuManager` / `show every MuMu window with
  MuMuManager`), marks every running row hidden or clears the set, toasts
  `hiding all MuMu windows` / `showing all MuMu windows`.

## 3. Start or close the game on one instance

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe control -v N app launch -pkg PKG` starts an app and
  `control -v N app close -pkg PKG` closes it (`-v all` works for every
  instance).
- What shipped: `mumu.APP_ACTIONS = ("launch", "close")`;
  `mumu.app_control(index, action, package, manager=None, timeout=15.0)`
  runs `[path, "control", "-v", str(index), "app", action, "-pkg", pkg]`
  hidden; `AppState.mumu_app(index, action)` uses `require_package` (or
  `com.devsisters.ck`), logs `mumu: launched <pkg> on instance N` / `mumu:
  closed <pkg> on instance N`, re-reads the app state for the reply and
  raises `StateError` on failure (`could not launch Cookie Run: Kingdom on
  instance N: ...`); demo keeps `_demo_app_states` (launch on `not_installed`
  fails, closing or restarting an instance stops the game); `POST
  /api/mumu/app` with `{index, action}` (400 on a bad index or action, 422
  on a bad body). Dashboard: a `.mumu-game` pill with `game stopped` gets a
  `▶` button (`.mumu-game-start`, title `start Cookie Run: Kingdom on NAME
  with MuMuManager`) and `game running` gets `■` (`.mumu-game-close`, title
  `close Cookie Run: Kingdom on NAME with MuMuManager`); the click posts
  `/api/mumu/app`, updates the pill and toasts `game started on NAME` /
  `game closed on NAME`.

## 4. Webhook formats for Slack, ntfy and Discord embeds

- Slack, Sending messages using incoming webhooks —
  https://api.slack.com/messaging/webhooks
  A Slack incoming webhook reads the message from the JSON `text` field
  (`{"text": "Hello, world."}`).
- ntfy, Publishing —
  https://docs.ntfy.sh/publish/
  A plain publish is a POST to `https://ntfy.sh/<topic>` with the message as
  the text body and the title in the `Title` header; non-ASCII headers can
  be RFC 2047 encoded. Publishing as JSON must go to the ntfy root URL and
  needs a `topic` field, so a JSON body posted to a topic URL is not the
  JSON publish path.
- Discord, Webhook Resource —
  https://discord.com/developers/docs/resources/webhook
  Execute webhook takes `content` and `embeds` (each with `title`,
  `description`, `color` and `fields`).
- What shipped: `webhook.webhook_payload` keeps `content` (Discord) and adds
  `text` (Slack), `title` (`crk-wraith · <event>`, with `dry run · ` when
  dry), `message` (same as content) and `embeds` (one card: title,
  description, a colour per event and `taps` / `runtime` fields);
  `webhook.runtime_text(seconds)` formats `4.2s`, `1m 5s`, `1h 2m`;
  `webhook.is_ntfy_url(url)` matches `ntfy.sh`, `*.ntfy.sh` and `ntfy.*`
  hosts; `webhook.webhook_request(url, payload)` returns a plain text body
  with an RFC 2047 `Title` header for ntfy and JSON for everything else;
  `post_webhook` uses it. The settings hint reads `works with Discord, Slack
  and ntfy webhooks`.

## 5. Wake the screen when it sleeps mid-run

- PhoneGrid, ADB commands: Wake a black screen and keep it on —
  https://phonegrid.id/en/docs/adb-commands/black
  `input keyevent KEYCODE_WAKEUP` (224) wakes the screen and does not turn
  it off when it is already on; `dumpsys power` shows the wakefulness.
- auto-mobile issue #879, Automatic wakefulness check and unlock on Android
  emulator boot — https://github.com/kaeawc/auto-mobile/issues/879
  An emulator can sit in `mWakefulness=Asleep` while the app keeps running;
  the screen stays black until `KEYCODE_WAKEUP` is sent.
- Stack Overflow, Turn on screen on device —
  https://stackoverflow.com/questions/7585105/turn-on-screen-on-device
  `KEYCODE_WAKEUP` (224) only wakes, unlike `KEYCODE_POWER` (26) which
  toggles.
- What shipped: `FrameHub.wake_if_asleep()` asks the device `screen_on()`;
  when it is False it calls `wake()` (or `shell("input", "keyevent", "224")`
  when the device has no `wake`) and returns True, never raising;
  `Engine._wake_if_asleep(cfg, dry)` skips dry runs and `wake_on_start` off,
  logs `screen was off — waking it`; the idle branch checks every
  `WAKE_CHECK_TICKS = 5` idle ticks and right before a blind recovery tap,
  then resets the idle and stuck streaks so a sleeping screen is not counted
  as stuck and never gets blind taps.
