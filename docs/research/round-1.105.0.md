# Round 1.105.0 research — wake the screen, keep it on, MuMu window tools

What I looked at on the web before building this round, and what came out of it.

## 1. A sleeping emulator shows a black screen

- PhoneGrid, ADB commands: Wake a black screen and keep it on —
  https://phonegrid.id/en/docs/adb-commands/black
  `input keyevent KEYCODE_WAKEUP` wakes the screen and does not turn it off
  when it is already on; `wm dismiss-keyguard` dismisses a lock screen that
  has no PIN, pattern or password; `svc power stayon true` keeps the screen
  on while plugged in (`false` = back to normal); `dumpsys display | grep
  mScreenState` says whether the screen is ON or OFF.
- auto-mobile issue #879, Automatic wakefulness check and unlock on Android
  emulator boot — https://github.com/kaeawc/auto-mobile/issues/879
  An emulator can boot with `sys.boot_completed=1` but stay in an `Asleep`
  or `Dozing` state with the lock screen up. `dumpsys power | grep
  mWakefulness` shows `mWakefulness=Asleep`; the fix is `input keyevent
  KEYCODE_WAKEUP`, then `wm dismiss-keyguard`, then `svc power stayon true`.
- Stack Overflow, Turn on screen on device —
  https://stackoverflow.com/questions/7585105/turn-on-screen-on-device
  `KEYCODE_POWER` (26) toggles the screen, so calling it twice turns it off
  again; `KEYCODE_WAKEUP` (224) only wakes.
- Stack Overflow, How to enable Stay awake in the developer options using
  ADB — https://stackoverflow.com/questions/18269769/
  `svc power stayon true` sets the stay-awake-while-plugged-in setting; the
  raw value is `settings get global stay_on_while_plugged_in` (0 = off).
- MuMu Player developers manual —
  https://www.mumuplayer.com/help/win/developers-essentials-manual.html
  `adb shell input keyevent <value>` sends keys; `adb shell dumpsys package
  <package>` prints the version.
- What shipped: `adb.WAKE_KEY = 224`; `Device.wake()` runs `input keyevent
  224` then `wm dismiss-keyguard` (a keyguard error is ignored);
  `Device.wakefulness()` reads `mWakefulness=...` from `dumpsys power`
  (`WAKE_RE`); `Device.screen_on()` returns True for `Awake`, False for
  `Asleep`/`Dozing`, None when unknown; `Device.stay_on()` reads
  `stay_on_while_plugged_in`; `Device.set_stay_on(on)` runs `svc power
  stayon true|false`. `DemoDevice` keeps `screen_awake`, `stay_on`, `wakes`
  and `keyguards`. `AppState._read_screen(device)` stores `screen_awake` and
  `stay_on` on the device after connect, after a wake and after a stay-on
  change; `snapshot()` adds both fields. `AppState.device_wake()` logs
  `screen woken` and returns `{ok, awake}`; `AppState.device_stay_on(on)`
  logs `keep screen on: on` / `keep screen on: off` and returns `{ok,
  stay_on}`. Routes `POST /api/device/wake` and `POST /api/device/stayon`
  with `{on}` (400 with no device, 502 on adb failure). Dashboard: the
  Device card shows a `power` row (`#devPower`: `on` / `off` / `—`), a
  **wake screen** button (`#btnWakeScreen`) and a **keep screen on** toggle
  (`#devStayOn`); the palette has `wake the screen` and `toggle keep screen
  on`. Doctor adds a `screen` row (`on · stay on` / `off · stay off`, warn
  when off with the hint `press wake screen in the Device card`) and a
  `game` row (`com.devsisters.ck 7.12.0` or warn `not installed`).

## 2. Wake the screen before the engine starts

- The same auto-mobile flow runs the wake check right after boot and before
  any automation: read `mWakefulness`, and when it is not `Awake`, send
  `KEYCODE_WAKEUP` and dismiss the keyguard.
- What shipped: `Config.wake_on_start` (default on). `AppState.
  _wake_for_start()` runs before `_launch_for_start()` in `engine_start`
  and `engine_run_routine` (full auto uses the routine path): it reads
  `wakefulness()`, returns when the screen is already `Awake`, else calls
  `wake()` and logs `woke the screen before start`; any failure logs `could
  not wake the screen before start: …` and never blocks the start. The
  Actions settings "On start" field has a `wake screen on start` toggle
  (`#cfgWakeOnStart`).

## 3. MuMuManager window tools

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe control -v N tool func -n NAME` triggers one toolbar
  action: `rotate`, `go_home`, `go_back`, `top_most`, `fullscreen`, `shake`,
  `screenshot`, `volume_up`, `volume_down`, `volume_mute`.
- What shipped: `mumu.TOOL_FUNCS = ("top_most", "fullscreen", "volume_mute")`;
  `mumu.tool_func(index, name, manager=None, timeout=8.0)` runs `[path,
  "control", "-v", str(index), "tool", "func", "-n", tool]` hidden and
  returns `(ok, detail)` (`unknown tool: …`, `MuMuManager not found`, last
  line or `exit code N`). `AppState.mumu_tool(index, name)` validates the
  tool (`StateError("tool must be top_most, fullscreen or volume_mute")`),
  logs `mumu: tool <name> on instance N`, and raises `StateError` with the
  detail on failure (`mumu: could not run <name> on instance N — …`).
  `POST /api/mumu/tool` with `{index, name}` (400 on a bad index or tool,
  422 on a bad body). Dashboard: every running MuMu row has a `⋯` button
  (`.mumu-tools-toggle`, title `window tools for NAME with MuMuManager`)
  that opens a `.mumu-tools` line with `on top`, `fullscreen` and `mute`
  buttons (`.mumu-tool`); the click handler posts `/api/mumu/tool`, sets the
  hint and toasts `on top: MuMu 12`, `fullscreen: MuMu 12` or `mute: MuMu
  12`.
