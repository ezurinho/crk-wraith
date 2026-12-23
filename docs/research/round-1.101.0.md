# Round 1.101.0 research — MuMu instance restart and close, weekly checklist, doctor MuMuManager check

What I looked at on the web before building this round, and what came out of it.

## 1. MuMuManager can restart and close an instance

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe control [--vmindex <vmindex>] <subcommand>` drives one
  instance. The subcommands include `launch [-pkg <package>]`, `shutdown`,
  `restart`, `show_window`, `hide_window`, `layout_window -px -py -sw -sh` and
  `app install / uninstall / launch / close / info`. The short flag `-v N` is
  the same as `--vmindex N`.
- MuMu Player 12 developer notes —
  https://mumu.163.com/help/20240807/40912_1086360.html
  `info -v all` prints one JSON row per instance with `index`, `name`,
  `is_main`, `is_process_started`, `is_android_started`, `player_state`,
  `adb_host_ip`, `adb_port`, `created_timestamp`, `launch_err_code` and
  `launch_err_msg`. The 1.99.0 reader already uses these fields.
- MuMu Player help, improve multi-instance performance —
  https://www.mumuplayer.com/help/win/improve-multi-instance-performance.html
  Fewer cores and less RAM per instance, a read-only system disk, lower
  resolution and dynamic frame rate, and no system sound keep many instances
  light on CPU. The Device card lists these tips since 1.100.0.
- The Device card could start a stopped instance and connect to a running one,
  but a stuck or heavy instance had to be closed or restarted by hand in MuMu.
  Now every running row has two small buttons: `↻` restart and `✕` close.
  `mumu.control_instance(index, action)` runs `control -v N restart` or
  `control -v N shutdown` hidden (`CREATE_NO_WINDOW`) with a 15 s timeout and
  returns `(ok, detail)` like the other MuMuManager calls.
  `AppState.mumu_restart` and `AppState.mumu_shutdown` log the action, raise
  `StateError` on a bad index or a failed call, and the new routes
  `POST /api/mumu/restart` and `POST /api/mumu/shutdown` answer 400 on a
  `StateError` and 422 on a bad body. After a restart the dashboard waits for
  the ADB port again (`waitForMumu`); after a close it reloads the list, so the
  row turns into `name · start` and can be opened again. Demo mode keeps a
  closed set so the checks work with no emulator.

## 2. Weekly reset is Monday 00:00 KST (Sunday 15:00 UTC)

- Gamertag Mythras, Cookie Run: Kingdom daily checklist and timers —
  https://multiverse.gamertagmythras.com/spaces/game-strategies
  The game day resets at 00:00 GMT+9 (15:00 UTC), and the weekly reset lands
  on Monday 00:00 GMT+9 — Sunday 15:00 UTC for players in the Americas.
- Cookie Run: Kingdom wiki, patch notes —
  https://cookierun.wiki/mw/index.php?title=Patch_Notes_(Kingdom)
  The weekly chores are the weekly quests and mission passes, the guild
  battle weekly rewards, the arena season rewards and the weekly shop stock.
- The Daily card only tracked the sixteen dailies. It now has a **Weekly
  checklist** block under them (`#weeklyBlock`) with four items: weekly
  quests, guild battle weekly rewards, arena season rewards and weekly shop
  stock. It is saved in `localStorage` under `crk-weekly-v1` with the week
  start day (`weeklyDay`), so a new week starts fresh. `weeklyStartKst` shifts
  the clock by 9 hours, finds the Monday of that KST week and returns the UTC
  time of Monday 00:00 KST; `weeklyResetAt` adds seven days and shifts back 9
  hours. The block shows `reset in Nd Nh` (or `Nh Nm` / `Nm`), a `0/4` pill, a
  progress line and a bar, and a reset button. The countdown refreshes every
  minute with `refreshWeekly`.

## 3. Doctor should say where MuMuManager is

- `python -m crkwraith --doctor` checked python, config, templates, adb and
  the emulator, but not MuMuManager, so a missing or moved tool only showed up
  when someone pressed **find MuMu** in the dashboard.
- `doctor.check_mumu()` uses `mumu.find_manager()` (env
  `CRK_WRAITH_MUMU_MANAGER` first, then the usual install folders) and adds
  one row: `ok` with the path, or `warn` with the hint to install MuMu Player
  12 (4.0.0+) or set the env variable. `run_checks` adds it right after the
  adb row, so `--doctor` and the dashboard doctor card both show it.
