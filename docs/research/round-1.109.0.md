# Round 1.109.0 research — run routine on all instances, auto backup, home / back / rotate tools, window size warning

What I looked at on the web before building this round, and what came out of it.

## 1. Run the routine on all running instances

- MuMuManager command guide (official) —
  https://mumu.163.com/help/20240726/35047_1170006.html
  and https://mumu.163.com/help/20240807/40912_1170006.html
  `MuMuManager.exe info -v all` returns one row per instance with
  `index`, `name`, `adb_port`, `is_process_started` and `is_android_started`.
  `control -v N launch` starts one instance and `control -v all launch`
  starts every instance. Each running instance listens on its own ADB port
  (16384, 16416, 16448 ...), so the bot can connect to each one in turn.
- MuMu multi-instance guide —
  https://www.mumuplayer.com/help/win/multi-instance-guide.html
  MuMu Player 12 runs several Android instances at once; each one is a
  separate emulator with its own window, settings and ADB port.
- Multi-account bots: PixelBotter (multi-instance bot) and Robotmon's
  Cookie Run: Kingdom auto farm both run the same loop on several accounts
  one after another, because one PC cannot play two accounts at the same
  time on the same screen. That is the gap this round fills: the dashboard
  could connect to one instance and run the routine, but there was no way
  to run the routine on every running instance without clicking connect
  and run routine once for each one.
- What shipped: `AppState.routine_all_start()` lists the running instances
  with an ADB port (`_routine_all_rows`, demo uses the fake rows),
  checks the routine setup with the same `_routine_problem()` that
  `engine_run_routine()` uses, and starts a background thread
  (`crk-routine-all`). For each instance it connects to that port when the
  bot is not already on it, runs `engine_run_routine()` and waits until the
  engine stops (`ROUTINE_ALL_POLL_S = 0.5`), then moves to the next one.
  A failed instance is recorded and the batch keeps going. The status
  (`running`, `total`, `done`, `current`, `current_name`, `current_port`,
  `results`, `error`, `started_at`, `finished_at`) is in
  `routine_all_status()` and in `snapshot()["routine_all"]`.
  `routine_all_stop()` sets the stop event, stops the engine and joins the
  thread. Routes: `POST /api/routine/all` and `POST /api/routine/all/stop`.
  Log lines: `routine all: starting N instance(s)`, `routine all: NAME (1/2)`,
  `routine all: NAME failed — ...`, `routine all: finished — N of M instance(s) done`,
  `routine all: stopped — N of M instance(s) done`, `routine all: stop asked`.
  Dashboard: `run on all` (`#btnRunAllRoutine`) in the Routine card turns
  into `stop all` while the batch runs, and `#routineAll` shows
  `all instances: 1 of 2 done — farm alt`, `all instances: 2 of 2 done`,
  `all instances: 2 of 2 done — 1 failed` or `all instances: stopped — 1 of 2 done`.

## 2. Auto backup

- The backup zip (config, templates, macros, profiles, app settings, run
  history and schedule counter) was only saved when the user clicked
  `backup zip`. A broken config or a deleted template folder lost
  everything since the last manual download.
- What shipped: `AppState.build_backup_zip()` builds the same zip the
  `GET /api/backup` route sends (the route now calls it), and
  `AppState.write_backup()` saves it in `<home>/backups/` as
  `crk-wraith-backup-YYYYMMDD-HHMMSS.zip` (a `-2`, `-3` suffix when two
  backups land in the same second), keeps the newest `BACKUP_KEEP = 5`
  zips and logs `backup saved: backups/<name> (N KB)`. The new app setting
  `auto_backup` (`auto backup` toggle in the App card, default off) turns
  on two triggers: `_auto_backup_tick()` in the scheduler loop saves one
  when the last backup is older than `AUTO_BACKUP_EVERY_S = 20 h` (checked
  every `AUTO_BACKUP_CHECK_S = 300 s`), and `_auto_backup_close()` in
  `shutdown()` saves one when the last backup is older than
  `AUTO_BACKUP_CLOSE_S = 30 min`. `app_info()["backup"]` reports
  `{auto, count, last, last_at, folder}` and the App card row `#appBackup`
  reads `auto on · last 2 h ago` or `auto on · no backup yet`.

## 3. Home, back and rotate window tools

- MuMuManager command guide (official) —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `control -v N tool func -n <name>` accepts `rotate`, `go_home`,
  `go_back`, `top_most`, `fullscreen`, `shake`, `screenshot`, `volume_up`,
  `volume_down` and `volume_mute`. The official MuMu control skill
  (https://skillbundle.dev/site/skills.mumu.163.com/mumu-control) lists the
  same names for `mumu-cli.exe`.
- What shipped: `mumu.TOOL_FUNCS` adds `go_home`, `go_back` and `rotate`;
  the `⋯` window tools row on each running MuMu row adds `home`, `back`
  and `rotate` buttons (`data-tool="go_home"`, `"go_back"`, `"rotate"`),
  and `AppState.mumu_tool` accepts the new names (error text:
  `tool must be top_most, fullscreen, volume_mute, go_home, go_back or rotate`).

## 4. Window size warning when tiling

- MuMuManager settings list (official) —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `window_size_fixed` is `设置中心-显示-窗口位置和大小-是否固定大小静止拉伸`
  (settings → display → window position and size → fix size, no stretch),
  default `false`; `window_save_rect` remembers the last window position
  and size. MuMu's window size help page —
  https://mumu.163.com/help/20210513/35047_947487.html — says the window
  size, DPI and display mode are set under device settings → display.
- With `window_size_fixed` off, resizing a window stretches the display to
  the new window size, so the game resolution can change and templates
  captured at another resolution stop matching. `tile windows` resizes
  every running window with `layout_window`, so it can trigger exactly
  that.
- What shipped: `mumu.window_fixed(settings)` returns `True`, `False` or
  `None` when the key is missing; `mumu.TILE_STRETCH_WARN` is
  `window size is not fixed — tiling can change the game resolution and break templates`.
  `AppState.mumu_tile()` reads the settings of each tiled window (with the
  manager path from `list_instances`, errors are skipped) and returns
  `warnings: [{index, name, text}]`; it logs
  `mumu: window size is not fixed on NAME — tiling can change the game resolution`.
  The hint reads `tiled N window(s) on 1920×1080 — window size is not fixed on NAME`
  with the fix as its title (`turn on fixed window size in MuMu settings: display → window position and size`),
  and the toast is a warning. Demo: the main instance has
  `window_size_fixed` off, the alt has it on.

## 5. Looked at for a later round: daily reset time

- Cookie Run: Kingdom daily reset is 00:00 KST (15:00 UTC) —
  https://cicerakes.github.io/Game-Time-Master/ and
  https://cookierun.fandom.com/wiki/Daily_Matchup!
  A "run at daily reset" schedule option would arm the routine right after
  15:00 UTC. Not shipped this round; the schedule already accepts clock
  times (`schedule_times`), so `15:05` works today.


## 6. UI/UX pass (design skills)

Read and followed the design skills in the captain drive:
`better-interface`, `better-layout`, `better-typography`, `better-colors`,
`better-ui`, `better-motion`, `better-writing`, `anti-slop-ui`,
`frontend-design`, `ui-ux-pro-max`, `critique-ui-screen`, `impeccable`
and `polish`.

What the audit found on the real screens (renders + source):

- **Simple was not simple.** Simple still showed the engine detail rows,
  the whole MuMu tools row and tips, the routine timing bars, the stop
  frame, the run list, the theme buttons and the fine app toggles. That is
  about ten screens of scrolling for a mode called simple.
- **Dim text failed contrast.** `--dim: #617085` measured 3.63:1 on
  `--panel`, 3.40:1 on `--panel-2` and 3.93:1 on `--bg` — below the 4.5:1
  body text bar (WCAG 1.4.3). Small labels (10.5–11.5 px) used it.
- **What's new cut its own sentences.** `shortBullet` cut every note at
  110 characters with `…`, and the 1.109.0 changelog notes started with
  code names (`#btnRunAllRoutine`, `AppState.buildBackupZip()`), so the
  card read like a commit log.
- **Empty states stopped at "no".** "no finished runs yet" and "no
  decisions yet" did not say what to do next.
- **Icon-only MuMu buttons had only `title`.** `▶`, `■`, `✎`, `⋯`, `↻`,
  `✕` had no `aria-label`.
- **Tiny type.** Stat labels, today labels, pills and the version line sat
  at 10–11 px; the type skill asks for 11–13 px captions and 13 px+ body.

What shipped:

- Simple hides the extra controls through `data-adv` (engine detail rows,
  MuMu tools row, MuMu tips, scan ports, restart game, routine timing
  bars, stop frame, frame list, run list, run detail, data folder row,
  connect on start, sound, global hotkeys, always on top, app hints) and
  CSS (`#btnThemes`, `#btnTheme`). A sidebar hint `#navSimpleHint` says
  "simple mode shows the basics." with a `show advanced` button
  (`#btnMoreMode`).
- `--dim` is `#7c8ba1`: 5.29:1 on `--panel`, 4.95:1 on `--panel-2`,
  5.72:1 on `--bg`, 5.58:1 on `--bg-soft`.
- `shortBullet` keeps the first plain sentence (up to 160 chars); the
  1.109.0 changelog notes and `BUNDLED` start with a short plain sentence.
- Empty states point forward: "no finished runs yet — press start engine
  or run routine once", "no decisions yet — turn on full auto".
- `aria-label` on the icon-only MuMu buttons.
- Small labels 11–13 px; the redundant `font-feature-settings: "tnum" 1`
  is gone (`font-variant-numeric: tabular-nums` stays).
- `tools/render_dashboard.py` also renders `simple-1920x1080.png` and
  `simple-390x844.png` so Simple mode is checked with real data.
