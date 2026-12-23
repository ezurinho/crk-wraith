# Round 1.102.0 research — MuMu low CPU check, back and home keys, kingdom pass daily

What I looked at on the web before building this round, and what came out of it.

## 1. MuMuManager can read every instance setting

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe setting -v N -a` prints every setting of instance N as
  JSON. The writable keys include `performance_mode` (`low` / `middle` /
  `high` / `custom`), `performance_cpu.custom`, `performance_mem.custom`,
  `max_frame_rate`, `dynamic_adjust_frame_rate`,
  `dynamic_low_frame_rate_limit`, `system_disk_readonly`,
  `system_volume_close`, `resolution_mode`, `resolution_width.custom`,
  `resolution_height.custom` and `player_name`. `setting -v N -k <key> -val
  <value>` writes one key.
- MuMuManager CLI Menu (PowerShell) —
  https://github.com/genrihx2/MuMuManager-CLI-Menu
  `mumu-ui.ps1` reads the real output: `setting -v N -a` answers with JSON
  lines like `"key": "value",` (it parses them line by line), and
  `setting -v N -k max_frame_rate` answers `{"max_frame_rate":"60"}` or a
  bare number. `Get-SettingsMap` keeps every `"key": "value"` pair.
- MuMu Player help, improve multi-instance performance —
  https://www.mumuplayer.com/help/win/improve-multi-instance-performance.html
  The low CPU tips from 1.100.0: fewer cores and less RAM per instance,
  read-only system disk, lower resolution and dynamic frame rate, turn off
  system sound.
- The Device card told the user to flip those settings but never showed
  whether an instance actually had them. Now **low CPU check** next to
  **find MuMu** reads `setting -v N -a` for every running instance:
  `mumu.parse_settings(text)` reads the JSON (a log line before it is
  skipped; a broken JSON falls back to `"key": "value"` lines),
  `mumu.read_settings(index)` runs the command hidden and returns
  `{manager, index, settings, error}`, and `mumu.low_cpu_report(settings)`
  checks the three boolean tips (`system_disk_readonly`,
  `dynamic_adjust_frame_rate`, `system_volume_close`) plus a summary line
  (`performance`, `cpu`, `mem`, `fps`, `resolution`). `AppState.mumu_settings`
  and `GET /api/mumu/settings?index=N` return `{index, settings, checks,
  score, total, info, error, demo}`. The panel (`#mumuCpu`) shows one row per
  running instance with a `N/3 tips` pill, the info line, `✓` / `✕` per tip
  and a title that says where to turn a missing tip on. Demo mode has fake
  settings: the main instance misses two tips, the alt has all three on.

## 2. Android back and home keys over adb

- Android developer docs, `KeyEvent` —
  https://developer.android.com/reference/android/view/KeyEvent
  `KEYCODE_HOME` is 3 and `KEYCODE_BACK` is 4. `adb shell input keyevent 4`
  sends the back key and `input keyevent 3` sends home, the same way
  `input tap` and `input swipe` already drive the screen.
- MuMuManager also has `adb -v N -c go_back` / `go_home`, but the plain
  `input keyevent` works on any adb device (and on the demo device), so the
  app uses that: `Device.keyevent(key)` (`KEY_CODES = {"back": 4, "home": 3}`),
  `DemoDevice.keyevent` records the key, `AppState.device_key(key)` refuses
  while the engine is running (unless paused) and logs `manual key back` /
  `manual key home` at tap level. `POST /api/device/key` with `{key}` (400 on
  a bad key or no device, 502 on adb failure). The live screen tools row has
  **back** and **home** buttons next to **tap screen** and **swipe screen**,
  and the command palette has `press the back key` / `press the home key`.

## 3. Kingdom Pass daily missions

- Cookie Run Wiki, Kingdom Pass —
  https://cookierun.wiki/w/Kingdom_Pass
  Players get 6 set daily missions (play in the Arena, complete 2 Bounties,
  use 40 Stamina Jellies, use 20 Juicy Stamina Jellies, claim a Fountain
  reward, produce something, send a Balloon Expedition, use a Time Jumper)
  worth 400 Mission Points a day, resetting at midnight GMT+9.
- Cookie Run Wiki, patch notes 7.12 —
  https://cookierun.wiki/w/Patch_Notes_(Kingdom)/7.12
  The December 16 update kept the daily board and added the Sugar Powder
  Pass, Super Bounties and the holiday bingo events.
- The daily checklist had sixteen items and no Kingdom Pass row, so the
  daily board was easy to forget. It now has seventeen items:
  `['pass', 'kingdom pass missions']` sits right after `daily quests`.
  `#dailyPill` starts at `0/17`.
