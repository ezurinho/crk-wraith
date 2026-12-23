# Round 1.103.0 research — turn on low CPU tips, CPU cap, restart game

What I looked at on the web before building this round, and what came out of it.

## 1. MuMuManager can write one setting

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe setting -v N -k <key> -val <value>` writes one setting of
  instance N. The guide shows `setting -v 2 -k window_size_fixed -val true`
  and a multi-key form (`-k key1 -val v1 -k key2 -val v2`). The writable keys
  include `system_disk_readonly`, `dynamic_adjust_frame_rate` and
  `system_volume_close`, the same three tips the 1.102.0 low CPU check reads.
- pymumu (Python API for MuMu Player) —
  https://pypi.org/project/pymumu/
  `mumu.set_setting("root_permission", "true", index=0)` wraps the same
  `setting -v N -k KEY -val VALUE` call, so one key per call is the normal
  shape.
- The low CPU check from 1.102.0 showed which tips were off but the user had
  to open MuMu settings to flip them. Now every missing tip has a **turn on**
  button and the row has **turn on all**. `mumu.set_setting(index, key,
  value)` runs the command hidden (`CREATE_NO_WINDOW`) and returns
  `(ok, detail)`; `AppState.mumu_fix_cpu(index, keys=None)` turns on the
  chosen keys (or all three when no key is given), logs `mumu: turned on
  <key> for instance N`, re-reads the settings and returns the fresh report
  with `applied` and `failed`. `POST /api/mumu/cpu` with `{index, keys?}`
  (400 on a bad index or key, 422 on a bad body). Demo mode keeps the fake
  settings in memory so the panel updates like the real one.

## 2. MuMuManager can cap one instance's CPU

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe control -v N tool downcpu -c <cap>` limits the CPU of
  instance N to a percentage from 1 to 100 (`control -v 2 tool downcpu -c
  50`). The same guide lists `control -v N show_window` and `hide_window`.
- pymumu — https://pypi.org/project/pymumu/
  `mumu.tool_downcpu(cap=50, index=0)` wraps the same `control ... tool
  downcpu` call.
- MuMu Player help, improve multi-instance performance —
  https://mumu.163.com/help/20230328/35047_1080210.html
  Fewer cores and less RAM per instance, a read-only system disk, dynamic
  frame rate (non-active windows drop to 15 fps) and no system sound keep
  many instances light on CPU. A CPU cap is the runtime lever on top of
  those settings.
- Each low CPU row now has a **cpu cap** select (`no cap`, `75%`, `50%`,
  `25%`). `mumu.cap_cpu(index, percent)` clamps the value to 1–100 and runs
  the downcpu tool hidden; `AppState.mumu_cap_cpu(index, percent)` logs
  `mumu: cpu cap N% for instance M` and raises `StateError` with the
  MuMuManager detail when the call fails. `POST /api/mumu/cap` with `{index,
  percent}` (400 on a bad index, 422 on a bad body). The cap lasts until the
  instance restarts, so the select title says so.

## 3. Restart the game with force-stop and the launcher intent

- Android developer docs, adb —
  https://developer.android.com/tools/adb
  `adb shell am force-stop <package>` force-stops everything associated with
  the package. The app already opens the game with `monkey -p <package> -c
  android.intent.category.LAUNCHER 1` (1.95.0), so a restart is force-stop
  followed by the same launcher intent.
- A stuck black screen, a login loop or a frozen popup is fixed by closing
  the game and opening it again; before this round the dashboard could only
  open the game, not close it.
- `Device.restart_game(package)` runs `am force-stop <package>` and then
  `launch_game(package)`; `DemoDevice.restart_game` bumps `restarts` and
  `launched` and goes back to the home scene. `AppState.device_restart_game()`
  logs `game restarted (<package>)` and returns `{ok, package, detail}`;
  `POST /api/device/restart` maps `StateError` to 400 and `AdbError` to 502.
  The Device card has a **restart game** button next to **open game**, and
  the command palette has `restart the game`.
