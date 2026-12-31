<h1 align="center">CRK Wraith</h1>

<p align="center"><b>Cookie Run Kingdom autoplay for MuMu Player — ADB capture, template match, tap, one dark desktop app.</b></p>

<p align="center">
  <a href="https://github.com/ezurinho/crk-wraith/actions/workflows/ci.yml"><img alt="ci" src="https://github.com/ezurinho/crk-wraith/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="python" src="https://img.shields.io/badge/python-3.11%2B-1f6feb">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-47d98a">
  <img alt="version" src="https://img.shields.io/badge/version-1.124.0-ffb347">
  <img alt="tests" src="https://img.shields.io/badge/tests-1324%20passing-47d98a">
</p>

<p align="center">
  <a href="https://github.com/ezurinho/crk-wraith/releases/latest"><img alt="Download CRK Wraith" src="https://img.shields.io/badge/Download-CRK--Wraith--Setup--1.124.0-ffb347?style=for-the-badge&logo=github"></a>
</p>

![CRK Wraith control panel](docs/renders/control-1920x1080.png)

*Renders are from the current desktop app (1.124.0: repo agent learns faster with decayed kind exploration and a gitattributes check, repo agent learns faster with kind evidence decay and a CI dependency check, repo agent learns faster with decayed exploration, workflow job timeouts and safer docs links, repo agent learns faster with time-aware context decay and workflow hardening checks, repo agent learns faster with UCB exploration and an AGENTS layout check, repo agent learns faster with proven-pair protection, what's new and docs links checks and a saved test inventory, repo agent learns faster with adaptive recency, requirements and agent docs checks and a saved smoke cache, repo agent learns faster with context rates, cooldowns, confidence and new checks, repo agent with observe, decide, act, learn and the sidebar agent line, preview a saved backup before restore, download and import a saved backup, saved backups list with restore and delete, simple mode with the sidebar hint, run routine on all running instances, auto backup, home / back / rotate window tools, tile window size warning, start all MuMu instances, stopped-instance low CPU rows, find newer MuMu installs, backup with macros and profiles, tile MuMu windows, hide or show all MuMu windows, start or close the game on each MuMu row, webhook for Slack / ntfy / Discord embeds, wake the screen mid-run, game update notice in the Device card, MuMu instance rename, game state on each MuMu row, keep PC awake toggle, background keep-alive warning, wake screen and keep screen on in the Device card, wake screen on start, MuMu window tools on top / fullscreen / mute, show or hide a MuMu window, game version in the Device card, cookie alliance daily, turn on low CPU tips and cpu cap in the low CPU panel, restart game button, low CPU check for MuMu instances, back and home keys, kingdom pass daily, restart and close MuMu instances from the Device card, weekly checklist in the Daily card, command palette with Ctrl+K, tray icon dots for running and paused, window title state, MuMu tips in the Device card, find MuMu instances in the Device card, taskbar progress for the daily goal, next run in the tray tooltip, Ctrl+S saves the config, finish from the tray or Ctrl+Alt+F, schedule profile select, connect on start toggle, p pause and f finish keys, finish button in the transport bar, recapture button on template cards, hidden window sleeps the preview and the polls, start delay countdown, launch game on start, sound when a run ends, skip this version in the update panel, Ctrl+Alt+R run routine hotkey, today's taps in the tray tooltip, what's new card after an update, get started card with three steps, open game button, tray run routine once, start with Windows opens in the tray, tray icon with close to tray, global hotkeys, run end notify, always on top, open data folder, App card with seven toggles, arena and guild presets, eighteen dailies with cookie alliance tickets and kingdom pass missions, wafflephone daily gifts, gift workshop crafts, daily bounties, super bounties and wish tree; sticky transport bar with the engine state and Start / Stop / Pause / Finish, Auto card with day stats, **left today**, **this week**, **rounds this session**, **copy day**, **copy settings** and **export day**, Macros card, **swipe screen** and the scan picker): dark by default, RGB skin below; the Engine card also has **reset counters** and **Pause**, and the Log card has **copy log** and a search box.*

![CRK Wraith run journal](docs/renders/journal-1440x900.png)

*Run journal: click a finished run to add a lowercase tag and a short note; both persist in `runs.jsonl` and travel in exports and reports.*

![CRK Wraith daily checklist](docs/renders/daily-1440x900.png)

*Daily checklist: the eighteen Cookie Run: Kingdom dailies plus the four weeklies, saved on this PC, reset at 00:00 KST (15:00 UTC) and Monday 00:00 KST, with a live reset countdown.*

---

## What it does

CRK Wraith watches your MuMu Player screen over ADB, finds the buttons you
cropped once, and taps them for you. No root, no memory writes, no injection,
no Xposed, no GameGuardian required for the bot itself — just `screencap` in,
`input tap` out. That is why it keeps working after a game update: only the
cropped PNGs need refreshing, never the engine.

- **Live screen** — MJPEG feed of the emulator, straight into the dashboard. When the window is hidden (tray or minimized) the dashboard closes the stream (`#stream` loses `src`), so the server stops capturing frames and encoding JPEGs, and the state poll, event poll and update check pause (`document.hidden` + `visibilitychange`); coming back refreshes at once and restarts the preview.
- **Fast port scan** — **scan ports** and **auto** in the Device card probe the 35 MuMu ports in parallel (8 at a time), keep the rows in port order, skip a port that times out and show how long the scan took. Every emulator that answers shows as a button under the hint; one click connects to that port.
- **Transport bar** — the sticky bar under the title always shows the engine state (`idle`, `running`, `paused`, `dry run`), the last match, fps and the Start / Stop / Pause / Finish buttons, so the main action never scrolls away. The Engine card repeats the state as a plain sentence.
- **Grouped settings** — the Actions view splits the engine settings into six named sections (timing, matching and focus, failures and recovery, auto restart, schedule and daily goal, stop frame and webhook), keeps the table header and the save bar on screen, and shows how many actions are on.
- **Template usage badges** — every template card says what uses the crop (`used by play`, `gate of claim`, `stop`, `quiet`, or `unused`), and the header counts used and unused crops.
- **Live feedback** — today's goal cell and the daily checklist draw a progress bar, the log filter chips count each level, the run rows carry a clean / stopped / failed dot, and changed numbers bump once. Skip link, visible focus rings, `aria-current` on the active view and `aria-live` toasts keep the dashboard keyboard and screen-reader friendly.
- **Capture templates by dragging** — name it, drag a box over the button, done. The crop is saved as `templates/<name>.png`.
- **Tap the live screen** — **tap screen** in the Live screen card turns the frame into a remote control: click anywhere to send one tap to the emulator (`POST /api/device/tap` with `{x, y, hold_ms?}`). The tap lands at the device point under the pointer, clamps to the screen, logs `manual tap (x, y)` at tap level and draws a short marker on the frame. The preview foot shows the device coordinates under the pointer. `Esc` or **cancel tap** leaves the mode. A manual tap is refused while the engine is running (`engine is running — stop or pause it first`); a manual pause lets it through. `hold_ms` (0–3000) uses a long press when the device has `press`.
- **Swipe the live screen** — **swipe screen** in the Live screen card turns the frame into a drag pad: drag on the frame to send one swipe to the emulator (`POST /api/device/swipe` with `{x1, y1, x2, y2, ms?}`). The swipe clamps to the screen, logs `manual swipe (x1, y1) -> (x2, y2) · N ms` at tap level and draws a line with an arrow. The duration follows the drag length (150–1200 ms). `Esc` or **cancel swipe** leaves the mode. A manual swipe is refused while the engine is running; a manual pause lets it through.
- **Back and home keys** — **back** and **home** in the Live screen card send the Android back key (`input keyevent 4`) and home key (`input keyevent 3`) to the emulator (`POST /api/device/key` with `{key}`; 400 on a bad key or no device, 502 on adb failure). They log `manual key back` / `manual key home` at tap level, toast `back key sent` / `home key sent`, and are refused while the engine is running (a manual pause lets them through). The command palette has `press the back key` and `press the home key`.
- **Restart game** — **restart game** next to **open game** in the Device card closes Cookie Run: Kingdom and opens it again (`am force-stop <package>` then the launcher intent, `POST /api/device/restart`; 400 with no device, 502 on adb failure). It logs `game restarted (<package>)`, toasts `game restarted (com.devsisters.ck)`, and the command palette has `restart the game`.
- **Show and hide MuMu window** — every running row in the Device card's MuMu list has a **hide** / **show** button: `POST /api/mumu/window` with `{index, action}` runs `MuMuManager.exe control -v N show_window` or `hide_window` hidden, logs `mumu: hiding instance N` / `mumu: showing instance N`, and toasts `hiding MuMu 12` or `showing MuMu 12`; 400 on a bad index or action, 422 on a bad body. The button flips between `hide` and `show`; a restart, close or start clears the flag.
- **Game version** — the Device card shows the installed Cookie Run: Kingdom version (`game version 7.12.0`): `Device.package_version(package)` runs `dumpsys package <package>` and reads `versionName=...`, `AppState._read_game_version` stores it on the device after connect and after **restart game**, and `/api/state` `device.game_version` carries it. See when the game updates and templates may need a new crop.
- **Wake screen** — **wake screen** in the Device card (`#btnWakeScreen`) wakes the emulator screen and dismisses a lock screen with no PIN: `POST /api/device/wake` runs `input keyevent 224` (KEYCODE_WAKEUP, which never turns the screen off) and `wm dismiss-keyguard`, logs `screen woken` and toasts `screen woken`; 400 with no device, 502 on adb failure. The Device card shows a `power` row (`#devPower`: `on` / `off` / `—`) from `dumpsys power` (`mWakefulness=...`), read on connect, after a wake and after a stay-on change; the palette has `wake the screen`.
- **Keep screen on** — the **keep screen on** toggle (`#devStayOn`) in the Device card keeps the emulator screen on while plugged in: `POST /api/device/stayon` with `{on}` runs `svc power stayon true` or `false`, logs `keep screen on: on` / `keep screen on: off` and toasts `keep screen on` / `keep screen off`; 400 with no device, 502 on adb failure. `snapshot()` adds `device.screen_awake` and `device.stay_on`; the palette has `toggle keep screen on`.
- **Wake screen on start** — `wake_on_start` (default on, Actions → matching and focus → On start → `wake screen on start`): before the engine starts, `AppState._wake_for_start()` reads `mWakefulness` and, when the screen is not `Awake`, sends KEYCODE_WAKEUP + `wm dismiss-keyguard` and logs `woke the screen before start`; a failure logs `could not wake the screen before start: …` and never blocks the start.
- **MuMu window tools** — every running MuMu row has a `⋯` button that opens `on top`, `fullscreen`, `mute`, `home`, `back` and `rotate`: `POST /api/mumu/tool` with `{index, name}` runs `MuMuManager.exe control -v N tool func -n NAME` hidden (`top_most`, `fullscreen`, `volume_mute`, `go_home`, `go_back`, `rotate`), logs `mumu: tool <name> on instance N` and toasts `on top: MuMu 12`, `fullscreen: MuMu 12`, `mute: MuMu 12`, `home: MuMu 12`, `back: MuMu 12` or `rotate: MuMu 12`; 400 on a bad index or tool, 422 on a bad body.
- **Game update notice** — crk-wraith remembers the last game version in `reports/game_version.txt`. When the version changes, `connect()` and `restart game` log `game updated: 7.12.0 → 7.13.0 — check your templates`, set `device.game_updated` and the Device card shows `#devGameHint` (`game updated to 7.13.0 — check your templates`); the connect toast says the same as a warning. `snapshot()` adds `device.game_updated`.
- **MuMu instance rename** — every MuMu row has a `✎` button (`.mumu-rename`) that asks for the new name and posts `POST /api/mumu/rename` with `{index, name}` (`MuMuManager.exe rename -v N -n NAME`), logs `mumu: renamed instance N to NAME` and toasts `renamed to NAME`; names are trimmed, spaces collapsed and limited to 32 characters; 400 on a bad index or name, 422 on a bad body.
- **Game state on each MuMu row** — a `check game` button (`#btnMumuGame`) asks `MuMuManager.exe control -v N app info -pkg PKG` for every instance (`GET /api/mumu/app?index=N`) and puts a pill on each row: `game running`, `game stopped` or `no game`; the hint and toast read `game running on 1 of 3 instance(s)`; the palette has `check the game on MuMu`.
- **Keep PC awake** — every low CPU row has a `keep PC awake` toggle (`.mumu-sleep`) that writes MuMu's `prevent_sleep` setting (`POST /api/mumu/setting` with `{index, key, value}`), logs `mumu: set prevent_sleep to true for instance N` and toasts `keep PC awake: on for NAME` / `keep PC awake: off for NAME`.
- **Background keep-alive warning** — MuMu's `app_keptlive` setting keeps apps running in the background, but with it on screenshot scripts can fail. A low CPU row with it on shows `background keep-alive is on — screenshot scripts can fail` with a `turn off` button that writes `app_keptlive=false` and toasts `background keep-alive off for NAME`; the MuMu tips list adds `other: turn off background keep-alive — it can break screenshot scripts`.
- **Find newer MuMu installs** — `mumu.find_manager()` now finds `mumu-cli.exe` (the new MuMu CLI name) and `MuMuManager.exe` in `MuMu Player 12`, `MuMuPlayer-12.0` and `MuMu` folders under the Netease roots on C:, D: and E:, and reads the install folder from the registry `UninstallString` (`HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\MuMuPlayer`, also WOW6432Node); `mumu.manager_in(folder)` prefers `mumu-cli.exe` in `nx_main`, then `MuMuManager.exe` in `nx_main`, then `shell`. `adb.detect_adb()` also checks the `nx_main\adb.exe` paths and looks for `adb.exe` next to the MuMu CLI it found. The doctor row reads `MuMu CLI at <path>`.
- **Settings only save while the instance is stopped** — MuMu answers `key not writable` when a setting is written while the instance runs. `mumu.setting_error(detail)` maps that answer (and `"errcode": -101`) to `MuMu only saves settings while the instance is stopped — close it first`, and `mumu.set_setting`, `AppState.mumu_fix_cpu` and `AppState.mumu_setting` return it. The low CPU panel shows `.mumu-cpu-note` (`MuMu only saves settings while the instance is stopped — close it, turn on the tips, then start it again.`), the MuMu tips list adds the same rule, and the low CPU check reads stopped instances into `#mumuCpuStopped` (`stopped instances — settings can be changed now`) with their tips and `turn on` buttons, so the tips can be turned on while the instance is stopped.
- **Backup with macros, profiles and app settings** — `GET /api/backup` adds `macros/<name>.json`, `profiles/<name>.json` and `config/app.json` when they exist; `POST /api/restore` accepts the `macros` and `profiles` top-level folders, restores macros (`state.macros.save`), profiles (`AppState.restore_profile`) and app settings (`AppState.restore_app_settings`), skips bad files and returns `{config, templates, macros, profiles, app_settings, history_added, schedule}`; the toast adds `N macros`, `N profiles` and `app settings`.
- **Start all MuMu instances** — `start all` (`#btnMumuStartAll`) in the Device card runs `MuMuManager.exe control -v all launch` hidden (`mumu.launch_all`, `AppState.mumu_start_all`, `POST /api/mumu/start-all`), logs `mumu: starting all instances`, toasts `starting all MuMu instances` and reloads the instance list.
- **Run the routine on all running instances** — `run on all` (`#btnRunAllRoutine`) in the Routine card runs the routine on every running MuMu instance, one by one: `POST /api/routine/all` connects to each running port when needed, runs `engine_run_routine()` and waits until the engine stops, then moves to the next one; a failed instance is recorded and the batch keeps going. `POST /api/routine/all/stop` stops the batch and the engine. The button turns into `stop all` while it runs and `#routineAll` shows `all instances: 1 of 2 done — farm alt`, `all instances: 2 of 2 done` or `all instances: stopped — 1 of 2 done`.
- **Auto backup** — `auto backup` (`#appAutoBackup`) in the App card saves a backup zip in `<home>/backups/` when the app closes and once a day while it runs, and keeps the newest `backup_keep` (default 5) (`AppState.write_backup()`, `_auto_backup_tick()`, `_auto_backup_close()`). `save backup` (`#btnSaveBackup`, `POST /api/backup/save`) writes one now; the App card row `#appBackup` shows `auto on · last 2 h ago` or `auto off · no backup yet`.
- **Saved backups list** — the App card lists every backup zip in `<home>/backups/` (`#backupList`, newest first) with its date, size and `download` / `restore` / `delete` buttons. `download` saves the zip through `GET /api/backups/{name}/download` (`AppState.read_backup(name)`); `restore` asks first, then `POST /api/backups/{name}/restore` applies the zip through `AppState.restore_backup(name)` and `AppState.restore_zip(raw)`; `delete` asks first, then `DELETE /api/backups/{name}` removes the zip (`AppState.delete_backup(name)`). `GET /api/backups` returns `{backups, info}` and `backup_info()` adds `items`.
- **Download and import a backup** — `download` on a saved backup row saves `crk-wraith-backup-*.zip` to this PC (`GET /api/backups/{name}/download`, `Content-Disposition: attachment`, `AppState.read_backup(name)`; 404 on a missing or bad name). `import backup` (`#btnImportBackup`) in the App card loads a zip from a file into `<home>/backups/` so it joins the saved backups list: `POST /api/backups/import` calls `AppState.import_backup(raw)`, which runs the same checks as `restore_zip` (`empty body`, `body is not a zip archive`, `not a CRK Wraith backup zip`, `config in the backup is invalid: …`) plus a 64 MB size cap (`BACKUP_MAX_BYTES`) and a 1 MB bounded config read (`BACKUP_CONFIG_MAX`), ignores the uploaded name, writes a fresh `crk-wraith-backup-YYYYMMDD-HHMMSS.zip` with tmp + replace, prunes to `backup_keep` and logs `backup imported: backups/<name> (N KB)`. The toast reads `backup imported: <name>` or `import failed: …`. The App card actions row wraps on narrow screens so the extra button never overflows.
- **Preview a saved backup** — every row in the App card's saved backups list has a `preview` button that opens a panel under the row with what the zip holds before you restore it: `config: N actions (M on) · tick X ms · stop NAME`, templates, macros and profiles with `new` / `replace` counts against this home, app settings, history runs (and how many are new), the schedule counter, and `restore would add N files and replace M files`. `AppState.preview_backup_zip(raw)` runs the same checks as restore and reads extra members with the 1 MB `BACKUP_CONFIG_MAX` cap; `AppState.preview_backup(name)` adds `name`, `bytes` and `mtime`; `GET /api/backups/{name}/preview` answers 200, 404 with `backup not found: <name>` or 400 on a broken zip. The button turns into `hide` while the panel is open and a second click closes it; restore clears open panels and delete drops that row's panel. Preview never changes the home, the config, the templates, the backups or the log.
- **Tile MuMu windows** — `tile windows` (`#btnMumuTile`) in the Device card moves every running MuMu window into a grid on the screen: `POST /api/mumu/tile` runs `MuMuManager.exe control -v N layout_window -px X -py Y -sw W -sh H` hidden for each running instance (`mumu.tile_rects` builds the 16:9 grid, centred, with room for a title bar per row and tiles capped at 1280x720; `desktop.screen_size()` reads the primary screen and falls back to 1920x1080), logs `mumu: tiled N window(s)` and toasts `tiled N window(s)`; the hint reads `tiled N window(s) on 1920×1080`. When `window_size_fixed` is off on a tiled instance the reply carries `warnings: [{index, name, text}]` (`window size is not fixed — tiling can change the game resolution and break templates`), the log says `mumu: window size is not fixed on NAME — tiling can change the game resolution`, the hint adds the names with the fix as its title and the toast is a warning; 400 when no instance is running or every layout fails.
- **Hide or show all MuMu windows** — `hide all` (`#btnMumuWindows`) runs `MuMuManager.exe control -v all hide_window` and turns into `show all` (`control -v all show_window`): `POST /api/mumu/windows` with `{action}`, logs `mumu: hiding all instances` / `mumu: showing all instances`, toasts `hiding all MuMu windows` / `showing all MuMu windows` and flips every running row; 400 on a bad action, 422 on a bad body.
- **Start or close the game on one instance** — a `game stopped` pill gets a `▶` button (`.mumu-game-start`) and `game running` gets `■` (`.mumu-game-close`): `POST /api/mumu/app` with `{index, action}` runs `MuMuManager.exe control -v N app launch -pkg PKG` or `app close -pkg PKG` hidden, logs `mumu: launched <pkg> on instance N` / `mumu: closed <pkg> on instance N` and toasts `game started on NAME` / `game closed on NAME`; 400 on a bad index or action, 422 on a bad body.
- **Webhook for Slack, ntfy and Discord embeds** — the JSON body keeps `content` (Discord) and adds `text` (Slack), `title` (`crk-wraith · <event>`), `message` and `embeds` (a Discord card with title, description, a colour per event and `taps` / `runtime` fields); ntfy URLs (`ntfy.sh`, `*.ntfy.sh`, `ntfy.*`) get a plain text body with an RFC 2047 `Title` header, the way ntfy asks for. The settings hint reads `works with Discord, Slack and ntfy webhooks`.
- **Wake the screen mid-run** — when the screen sleeps during a run, the engine wakes it instead of tapping a black screen: `FrameHub.wake_if_asleep()` asks `screen_on()` and calls `wake()` (or `input keyevent 224`), `Engine._wake_if_asleep` skips dry runs and `wake_on_start` off, logs `screen was off — waking it` and resets the idle and stuck streaks; it checks every 5 idle ticks and right before a blind recovery tap.
- **Swipe actions** — every action can carry `swipe: [x1, y1, x2, y2, ms]` (edited in the **swipe** column of the actions table). When the action matches, the engine swipes instead of tapping, so a bot can scroll mail, friends, shop or guild lists. One swipe per fire; `tap_all` and the `tap` override are ignored. Probe rows show the swipe path.
- **Macros** — the Macros card (advanced mode) records the taps and swipes you send from the live screen, saves them under a name in `<home>/macros/<name>.json` (up to 100 steps), and plays them back with **play** / **stop** (`POST /api/macros/{name}/play`, loops 1–50, speed 0.25–4x). Playback refuses while the engine is running and stops on a device error. Good for fixed sequences: claim mail, open a shop, walk a menu.
- **Pick points on the frame** — the `◎` button in the tap override cell and beside the two recovery tap fields jumps to Control, loads one frame and writes the clicked device point into the draft: `action.tap = [x, y]`, `recover_tap = [x, y]`, or the next `recover_taps` point (up to 4; a full sequence says so). Nothing is saved until **Save config**.
- **Crop a template from a stop frame** — **crop template** in the last stop frame block loads the saved frame into the crop overlay: type a template name, drag a box, and the crop is saved as `templates/<name>.png` like a live capture. A popup that stopped a run becomes a template without waiting for it to show up live again.
- **Probe threshold suggestion** — every probe row carries `suggested` (the score minus 0.05, only when the score is at least 0.5) and a `use 0.XX` button that writes it into the action threshold in the draft; save the config to keep it.
- **Priority engine** — actions run top to bottom, first match above threshold wins, per-action cooldown, fixed tick.
- **Probe** — score every action against the current frame, no taps. Shows the score against the threshold, whether the action would fire, and the exact point the tap would land.
- **ROI** — restrict an action to a rectangle of the screen so a common-looking button cannot match in the wrong place.
- **Jitter** — random tap offset (±px) and tick period variation (±%) so the input pattern is not perfectly regular.
- **Focus gate** — pause while another app owns the screen. The engine only taps while `require_package` (CRK: `com.devsisters.ck`) is in front.
- **Stop conditions** — stop after `max_runtime_s` or after `idle_limit_ticks` consecutive ticks with no match; the reason is reported in the stats and shown on the dashboard. **Stop at daily goal** (`stop_at_daily_goal`, default off) also ends the run when today's taps reach `daily_tap_goal` with reason `daily tap goal reached (N/M taps)`; the stop frame is saved and the `stopped` webhook fires.
- **Auto-restart** — `auto_restart` on turns every stop condition (`max_runtime_s`, `idle_limit_ticks`, `stop_template`) into a fresh run instead of the end of the session: the engine logs `auto-restart in <wait>s — <reason>`, waits `auto_restart_wait_s` on the stop event (pressing **Stop** during the wait still ends the run), clears `stop_reason`, resets `started_at` so uptime and `max_runtime_s` start over, clears `_fired` and `action_counts` (a fresh run starts with cooldowns and `max_fires` caps re-armed), bumps the epoch (confirmation streaks, `require_gone` waits and parked announcements clear), pays one tick period so a persistent stop template cannot spin, bumps `stats.restarts` and logs `auto-restarted after <reason>` (first restart and every 20th, so an idle loop does not flood the log). Ticks and taps keep accumulating across restarts. A manually paused run ends on `max_runtime_s` rather than restarting. Off by default — nothing changes unless you turn it on.
- **Stuck recovery with backoff** — `stuck_after_ticks` (0 = off) counts consecutive idle ticks with no match; at the limit the engine re-reads the screen and taps the next point of `recover_taps` (or `recover_tap`) up to `recover_max` times per run, logs `stuck-recovery · tap (x, y)` and adds it to the step timeline. `recover_wait_ms` (0 = off, default 0) waits before each attempt and doubles after every unproductive tap up to `recover_wait_max_ms` (default 8000); a real action match resets the step, and Stop cuts the wait short. `quiet_template` marks an expected idle screen (battle) so it never trips recovery. When the budget is gone the run stops with `stuck recovery exhausted (N taps)`. The demo device adds `disconnect`, `popup`, `mail`, `battle`, `maintenance`, `update`, `login` and `tutorial` scenes; `python tools/stuck_check.py` proves popup + disconnect blind recovery, maintenance + login state detection and exhaustion headlessly, and `tests/test_recovery_scenes.py` covers the same paths. Each blind attempt lands in `engine.recovery_log` (last 8: point, backoff, stuck ticks, resolved) and the log prints `stuck recovery worked after N tap(s)` when a real action fires; the Engine card shows `recoveries · last (x, y) · worked/no change`. Known blockers (`ok`, `update`, `login`, `skip` actions) are handled by template detection before blind taps run. What is still needed on real MuMu is listed in `docs/MUMU_PENDING.md`.
- **Routine card** — the Control column shows a live step timeline (last 12 fires with the gap in ms), the stop reason and the finished-run history (last 20 runs: time, duration, taps, failures, stop reason). **run routine once** (`POST /api/routine/run`) resets the scene when the device supports it and starts the engine; it fails closed with a clear 400 when the config has no stop template, no enabled actions or a missing template.
- **Manual pause / resume** — **Pause** in the engine row (`#btnPause`, between **Stop** and **Start engine**, disabled unless the engine is running) posts `POST /api/engine/pause` with `{"paused": true|false}`: ticks keep counting uptime but nothing is captured or tapped, and a second click resumes the loop. The label flips `Pause` / `Resume` from `engine.paused`, the log gets `engine paused (manual)` / `engine resumed`, and stopping while paused clears the flag.
- **Finish this run** — **Finish** in the transport bar (`#btnFinish`, `POST /api/engine/finish` with `{"on": true|false}`) lets the current run end on its own (stop template, idle limit, max runtime, daily goal) and then stays stopped instead of auto-restarting: `Engine._finish` is checked before the auto-restart limit and inside the sliced auto-restart wait, so pressing it during the delay ends the run within 1 s. Press again (`Cancel finish`) to keep auto-restart. The pill shows `finishing`, the note says `finishing after this run — it stops on its own`, the log gets `finish requested — this run will stop on its own` / `finish cancelled — auto-restart stays on` / `finish requested — stopping after this run (<reason>)`, and `/api/state` reports `engine.finishing`. In full auto the pass finishes, then the plan stops with `finish after this pass`. Stop and Start clear the flag; the stop reason stays the natural one.
- **Stop template** — `stop_template` names a crop that means "the run is done" (the out-of-tickets dialog, a refill prompt). It is scored full-screen every tick before any action is matched; a hit stops the engine with its own `stop_reason` and taps nothing.
- **Tap hold** — `tap_hold_ms` (0..3000, default 0): above 0 every tap goes through `AdbDevice.press(x, y, ms)` (`input swipe x y x y ms` in place), so buttons that need a press-and-hold work; devices without `press` fall back to a plain tap. Settings → **Tap hold**. Each action can override it with its own `hold_ms` (0 = global), edited in the **hold ms** column of the actions table.
- **Post-tap settle** — `post_tap_ms` holds the next capture for at least that long after a real tap, so the game has time to paint the new screen before the loop looks again.
- **`require_gone`** — per-action: fire once, then wait until the template leaves the screen before firing again. Stops double taps on a button that lingers while the server lags.
- **`tap_all`** — per-action: tap every match in one tick, best score first, instead of just the best. Built for screens with repeated identical buttons — a row of chests, a grid of claim/reward tiles — where one action should clear all of them. `offset` applies to every hit, the `tap` override is ignored, and the log line gains ` · xN`.
- **`confirm_ticks`** — per-action 1–10 (default 1): consecutive matching ticks required before the action may fire. A miss resets the streak, and firing resets it too (every repeat re-confirms); a matched-but-confirming action counts as matched, not idle. Waiting out animations, fades and popups without softening the threshold.
- **`max_fires`** — per-action 0–1 000 000 (default 0 = unlimited): the action parks once `stats.action_counts[name] >= max_fires`. The cap is checked after a match is found and before the action counts as matched, so a parked action no longer makes the engine look busy (`idle_limit_ticks` can still trip while its template sits on screen). One park log line per cap value — `<name> reached max_fires (N) — parked` (re-announced if the cap changes mid-run); `engine.parked` in `/api/state` lists the parked actions; a fire is one fire event, so a `tap_all` batch counts once; `reset_stats()` re-arms every cap.
- **`gate_template`** — per-action gate: the action only fires while that template is on screen. One `best_match` on the whole frame with the action's own `threshold` per `(gate, threshold)` pair per tick (so two actions sharing a gate with different thresholds each get their own verdict), no ROI. Renaming or deleting a template repoints the gate in the live config and saved profiles. A closed gate is handled like a miss — the `require_gone` hold is dropped and the confirmation streak popped — and it `continue`s before the action counts as matched, so an action behind a closed gate leaves the idle accounting untouched. A gate PNG that is missing fails closed (never fires), joins the `template missing` warnings and `engine.missing`. Empty = no gate.
- **Config profiles** — named config presets in `<home>/profiles/<name>.json`: save the live config under a name, load one to swap the whole config (it becomes the active config), delete it. Farm config and arena config side by side, one click each. Templates are shared across profiles.
- **Startup profile** — `--profile NAME` on `python -m crkwraith` loads `<home>/profiles/<name>.json` before `--autoconnect` runs, so the bot can boot straight into a saved config. A name that does not load logs `could not load profile <name>: …` at error level and the server starts anyway — fix it from the dashboard.
- **Reset counters** — `reset counters` in the Engine card head (`#btnResetStats`, next to the engine pill, disabled while a reset is in flight or no device is connected) hits `POST /api/engine/reset` and zeroes the run's counters in place: ticks, taps, fires, per-action fire counts, failures, reconnects, `last_error`, `stop_reason`, uptime. `running` and `dry` are kept, so a live run keeps tapping — but cooldowns, `require_gone` holds, `confirm_ticks` streaks and the idle streak are forgotten (`_fired` cleared, epoch bumped, a running failure backoff cut short). A stop already in flight keeps its `stop_reason`. The toast reads `counters reset`; the log gets `engine counters reset`, followed by `session reset (counters zeroed)` from `AppState.engine_reset()`, so the Log card keeps a visible boundary between sessions.
- **Row reorder** — `↑` / `↓` in each action row (`td.c-order`, `.a-up` / `.a-down`) swap the action with its neighbour in the draft, so priority order is edited without retyping; the first row's `↑` and the last row's `↓` are disabled, and the new order is written on **save** like any other draft edit.
- **Starter preset** — `presets/crk-farm.json`: thirteen CRK actions (`claim`, `confirm`, `ok`, `next`, `skip`, `replay`, `play`, `ready`, `auto`, `rewards` as `tap_all`, `update`, `login`, `tickets-empty` as the `stop_template` with its action disabled) with the focus gate on `com.devsisters.ck`, jitter, `post_tap_ms` 350, `confirm_ticks` 2 on the stage buttons and `require_gone` on the lingering ones. Import it from the Actions view and capture templates with the same names.
- **Desktop app** — `python -m crkwraith` opens the native window (WebView2) when pywebview is installed; `--web` serves the browser dashboard, `--no-browser` stays server-only and `--background` starts minimized. One window per PC (a second launch wakes the open window), the window title shows the engine state (`CRK Wraith — running` / `— paused` / `— finishing`), the window size and position are saved in `config/window.json`, the exe and installer carry the cookie icon, and a frozen build that cannot open writes `startup-error.log` and shows a native message box. The App card shows the version, mode, data folder, saved window size and a `start with Windows` toggle (`GET /api/app`, `POST /api/app/autostart` with `{enabled}`; one HKCU Run value, no admin rights).
- **Tray icon and close to tray** — a native Windows tray icon (no pystray, no new package) with a menu: open CRK Wraith, run routine once, start or stop engine, pause or resume, finish run (cancel finish while armed), quit. Left click opens the window, the tooltip follows the engine state (`idle`, `running · N taps`, `paused`, `finishing · N taps`) plus today's taps and the daily goal (`today 120/400`), the icon shows a green dot while running and an amber dot while paused, and the icon comes back after Explorer restarts. Clicking the X hides the window to the tray and the bot keeps running; the tray menu **quit** and the updater exit hook really close the app. `--no-tray` turns the icon off.
- **Global hotkeys** — `Ctrl+Alt+S` start or stop, `Ctrl+Alt+P` pause or resume, `Ctrl+Alt+F` finish this run (or cancel finish), `Ctrl+Alt+R` run the routine once and `Ctrl+Alt+O` show the window, from any app. The App card has a `global hotkeys` toggle and shows `in use by another app: …` when Windows refuses a key.
- **Connect on start** — App card toggle `connect on start` (`connect_on_start` in `config/app.json`, default on): when the app opens it asks MuMuManager for a running instance port (the last used port when it is one of them, else the main instance), falls back to the last MuMu port (or 16384), and tries 6 times, 5 s apart, while the emulator boots, so the window opens already connected; a failure logs `auto connect failed: …` and never blocks the start. `--autoconnect` still connects before the window opens.
- **MuMu instances** — **find MuMu** in the Device card runs `MuMuManager.exe info -v all` (found through `CRK_WRAITH_MUMU_MANAGER` or the usual `Program Files\Netease\MuMuPlayer-12.0\shell` and `Program Files\Netease\MuMu\nx_main` folders) and lists every instance with its name, index, ADB port and state. A running instance reads `name · port · connect` and connects to that port; a stopped one reads `name · start`, starts with the game package (`require_package`) and polls until its `adb_port` shows up (`name is up on port N — click connect`). Every call runs hidden (`CREATE_NO_WINDOW`); `GET /api/mumu/instances` and `POST /api/mumu/launch` (`{index}`; 400 on a bad index or a failed start). Demo mode returns three fake instances (two running, one stopped). A running row also has `↻` restart and `✕` close buttons: `POST /api/mumu/restart` and `POST /api/mumu/shutdown` (`{index}`; 400 on a bad index or a failed call) run `control -v N restart` / `control -v N shutdown`; after a restart the row waits for its port again, after a close it turns into `name · start`. **low CPU check** next to **find MuMu** reads `MuMuManager.exe setting -v N -a` for every running instance and shows one row per instance (`#mumuCpu`): a `N/3 tips` pill, the info line (`performance middle · cpu 4 · mem 6 GB · fps 60 · 1600x900`) and `✓` / `✕` for the three low CPU tips (read-only system disk, dynamic frame rate, system sound off); a missing tip says where to turn it on in MuMu settings. `GET /api/mumu/settings?index=N` returns `{index, settings, checks, score, total, info, error, demo}`; 400 on a bad index, 422 on a bad query.
- **Turn on low CPU tips** — every missing tip in the low CPU panel has a **turn on** button and the row has **turn on all**: `POST /api/mumu/cpu` with `{index, keys?}` runs `MuMuManager.exe setting -v N -k KEY -val true` hidden, logs `mumu: turned on <key> for instance N`, re-reads the settings and returns the fresh report with `applied` and `failed`; 400 on a bad index or key, 422 on a bad body. The hint reads `low CPU tips: 5/6 on across 2 running instance(s)` and the toast says `turned on 1 tip(s) for MuMu 12` or `low CPU tips: 6/6 on`.
- **CPU cap** — each low CPU row has a **cpu cap** select (`no cap`, `75%`, `50%`, `25%`): `POST /api/mumu/cap` with `{index, percent}` runs `MuMuManager.exe control -v N tool downcpu -c N` hidden (1–100, clamped), logs `mumu: cpu cap N% for instance M`, and toasts `cpu cap 50% for MuMu 12` or `cpu cap off for MuMu 12`; 400 on a bad index, 422 on a bad body. The cap lasts until the instance restarts; the select keeps the stored cap after a new low CPU check.
- **Taskbar progress** — while the engine runs the taskbar button shows progress toward the daily tap goal (or the max runtime when no goal is set), paused runs show the paused state, and an idle engine or a closed window clears the bar. `crkwraith/taskbar.py` wraps Windows `ITaskbarList3` (`SetProgressValue` / `SetProgressState`); a 1 s `crk-taskbar` thread in `desktop.py` applies it only when the value changes and swallows every COM failure.
- **Next run in the tray tooltip** — when the engine is idle and the schedule is armed the tooltip reads `CRK Wraith — idle · next run in 12m · today 120/400` (`tray.next_run_text`: `45s`, `12m`, `1h`, `1h 5m`); running and paused keep their own text.
- **Ctrl+S saves the config** — Ctrl+S / Cmd+S clicks **save config** when the draft is dirty, even while the cursor is in a field; the `?` shortcut list names it.
- **Command palette** — Ctrl+K / Cmd+K opens a search box over the dashboard (`#palette`, `#paletteInput`, `#paletteList`): every command (start or stop the engine, pause, finish, run the routine once, connect, auto connect, scan ports, find MuMu, open game, probe, save the config, reset the draft, advanced mode, rgb theme, update panel, shortcut list, copy or download the report, backup zip, open the data folder, log copy / download / clear) and the four views. Type to filter, arrow keys move, Enter or a click runs, Esc or a click on the backdrop closes; the `?` shortcut list names it and the hotkey hint line shows `Ctrl+K commands`.
- **Window title and tray icon state** — the window title reads `CRK Wraith — running`, `CRK Wraith — paused` or `CRK Wraith — finishing` while a run is active (`desktop.window_title`, 1 s `crk-title` thread with `SetWindowTextW`), and the tray icon shows a green dot while running and an amber dot while paused (`assets/icon-running.ico`, `assets/icon-paused.ico`; `tray.state_icon_name`, `TrayIcon._sync_icon`). The App card hint reads `tray icon: green dot running · amber dot paused · plain idle`.
- **MuMu tips for low CPU** — the Device card has a collapsible `MuMu tips for low CPU` block (`#mumuTips`): batch settings (fewer cores and less RAM per instance), read-only system disk, lower resolution and dynamic frame rate, turn off system sound.
- **Real window lookup** — `desktop.find_window` enumerates top-level windows with `EnumWindows`, skips the hidden `CRKWraithTray` window and matches the base title or the base title plus ` — state`, so the taskbar progress and `wake_window` always land on the app window.
- **Run end notify and always on top** — a tray balloon when a run ends on its own (`stopped`, `failure_limit`, `daily_goal`) while the window is hidden or minimized, and an `always on top` toggle that keeps the window over the emulator. Both live in the App card with `close to tray`, `global hotkeys` and `start with Windows`; the settings are saved in `config/app.json` (`POST /api/app/settings`).
- **Open data folder** — one button in the App card opens `%LOCALAPPDATA%\crk-wraith` (or the repo home from source) in File Explorer (`POST /api/app/open-folder`; refused in demo mode).
- **What's new after an update** — after the app updates, the Control view shows a `What's new in v1.95.0` card with up to three bullets from the bundled changelog and a **got it** button. It only shows when a previous version was already seen (`localStorage` `crk-seen-version` differs from the running version) and the version was not dismissed (`crk-whatsnew`); a fresh install just remembers the version.
- **Get started card** — a fresh install gets a three-step checklist at the top of Control with live state: connect MuMu (**auto connect**), capture a template (**capture** focuses the template name and scrolls to the live screen) and start the engine. Done connect and run steps get a check mark and a disabled button (capture stays ready for another template); the card hides itself when all three are done or after **dismiss**.
- **Open game** — **open game** in the Device card runs `adb shell monkey -p <require_package> -c android.intent.category.LAUNCHER 1` to bring Cookie Run: Kingdom to the front (`POST /api/device/launch`; 400 with no device, 502 on adb failure).
- **Tray: run routine once** — the tray menu has **run routine once** (gray while the engine is running) next to start or stop, pause or resume and quit. With the tray icon up, `start with Windows` opens in the tray instead of a minimized taskbar button.
- **Start delay** — `start_delay_s` (0–30 s, default 0): after any engine start the loop waits that long before the first tick so you can bring the game to the front. The transport bar says `starting in N s — bring the game to the front`, the Engine card says `starting in N s — the first tick is on its way` and the engine pill shows `starting Ns`; **Stop** cancels the wait.
- **Launch game on start** — `launch_on_start` (default off): before the engine starts (Start, run routine once, tray, hotkey, schedule) the app runs the open game command and logs `game launched (<package>)`; a failure logs `could not open the game before start: …` and the start goes on.
- **Sound when a run ends** — App card toggle `sound when a run ends` (`notify_sound` in `config/app.json`, default off): when a run ends on its own while the window is hidden or minimized, Windows plays a short chime next to the tray balloon, for when Do Not Disturb hides banners. Demo mode never beeps.
- **Skip this version** — the update panel has a **skip** button next to **update now** (it becomes **unskip**). A skipped version stays listed (`vX is out on github (skipped)`, `you skipped vX — auto update stays off for this version`) but the background updater logs `update: vX skipped` and does not install it; a newer release is offered as usual, and **update now** still installs on demand (`skipped_version` in `config/app.json`). On phones the update panel hugs the screen instead of hanging off the left edge.
- **Today in the tray tooltip** — the tray tooltip adds today's taps and the daily goal (`CRK Wraith — idle · today 120/400`).
- **One-click launcher** — `start.ps1` / `start.bat` create `.venv`, install `requirements.txt` and start the desktop app, passing arguments through. `start-hidden.vbs` does the same double-click with no console window or popup: it runs the venv's `pythonw -m crkwraith` hidden (or `start.ps1` in a hidden PowerShell once to build the venv) and forwards arguments.
- **Log export** — **report html** beside **run report** downloads the same report as `crk-report-<stamp>.html`
(`GET /api/report?format=html`): a standalone dark page with a theme switch, an accent
switch that can cycle rgb, a what's-new panel with the bundled changelog and Engine /
Actions / Schedule / Config / History tables — no remote assets.

**download log** in the Log card pulls `/api/events?since=0` and saves `crk-wraith-log.txt`, one line per event: `[YYYY-MM-DD HH:MM:SS] LEVEL  text` (date is the export day, time comes from the event). **copy log** (`#btnLogCopy`, next to it) writes the same text to the clipboard and toasts `log copied`, or `clipboard blocked — use download log` when the browser refuses clipboard access.
- **Run report** — **run report** in the Log card (`#btnReport`, next to **download log** and **copy log**) fetches `/api/report?format=md` and saves the markdown sheet under the server's stamped name (`crk-report-YYYYMMDD-HHMMSS.md`, local stamp as fallback), toasting `report saved` or `report failed: …`. `GET /api/report` returns the same run as JSON: `generated_at`, `version`, `device{demo,connected,serial,port,width,height}`, the full `engine` block, `actions[]` (name, template, enabled, threshold, cooldown_ms, `confirm_ticks`, `max_fires`, `require_gone`, `tap_all`, `fires`, `parked`), the `config` key subset and the template names. The markdown sheet carries `# CRK Wraith run report — <ts>`, the device/version/templates lines, `## Engine`, `## Actions` and `## Config` tables, `None`/empty cells as `-`, and pipes escaped.
- **Fast capture** — raw `screencap` (RGBA, no PNG encode on the device) by default, transparent fallback to PNG when the header is unexpected.
- **Grayscale matching** — `match_grayscale: true` converts the frame and templates to luminance before matching: about 1.7× faster per template, at the cost of hue — two buttons that differ only in colour score 1.0 against each other.
- **Dry run** — logs every match and score without tapping, so you can tune thresholds safely.
- **Self-healing** — a failed tick does not spin: `retry_base_ms` doubles per consecutive failure up to `retry_max_ms`, and every `reconnect_after` consecutive failures the engine calls `device.connect()` to re-attach a dropped emulator. A reconnect that works resets the streak and retries after at most 250 ms instead of sitting out the grown backoff. The first failure logs at error level, the capped backoff is announced once, a reconnect logs `adb reconnected — retrying`, and a good tick logs `recovered after N failed tick(s)`. `failures`, `reconnects` and `last_error` are in the stats, and the Engine card shows a `failures` row plus the current error in amber while the engine runs.
- **Template rename** — the `✎` button on a template card renames the PNG and the server repoints every action and the `stop_template` that referenced the old name, saving the config only when something changed. `POST /api/templates/rename` with `{ old, new }` returns the renamed template, the updated config, `repinned` and `profiles_updated` (saved profiles that referenced the old name are rewritten too); a missing source, a name that already exists or a same-slug rename (`play` → `Play`) is handled without touching the config.
- **Template recapture** — the `↻` button on a template card fills the template name, jumps to Control, scrolls the preview into view and opens the crop overlay on the live frame; saving overwrites the same PNG through `POST /api/templates`, so actions, stop template and gates keep working after a game UI change.
- **Doctor** — `python -m crkwraith --doctor` runs one pass over python and its deps, config, templates and their references, adb, MuMuManager, the emulator, capture speed, screen power, the game version and the focus gate, prints a row per check with a `-> hint` under anything not ok, and exits 1 if any row failed. The same sweep runs from the dashboard: Control → **Doctor** → **Run checks** hits `GET /api/doctor` and renders the rows; in demo mode the emulator row is skipped.
- **Resilient** — adb hiccups are logged and retried with the backoff above; a missing template is reported, not fatal.
- **Doctor** — `python -m crkwraith --doctor` runs one pass over python and its deps, config, templates and their references, adb, MuMuManager, the emulator, capture speed, screen power, the game version and the focus gate, prints a row per check with a `-> hint` under anything not ok, and exits 1 if any row failed.
- **Resilient** — adb hiccups are logged and retried with the backoff above; a failed capture also reconnects once (`adb connect`, `get-state`, `wm size`) and retries before the device is marked offline. Connect errors say what to fix (port, ADB debugging, unlock); taps clamp to the screen bounds; a missing template is reported, not fatal.
- **Latest vs average** — under the finished-run history (right below **vs previous run**) the dashboard shows a `latest vs average` strip: the newest run against the average of every older run in the list, for time, taps, failures and recoveries. Each cell reads `average → latest` with the difference; green border when lower, red when higher, plain when equal. Hidden until there are two runs, updates live with the history, and `GET /api/history/vs-average` returns the same numbers as JSON (`{ready, runs, older, fields{duration_s, taps, failures, recoveries}{latest, average, delta, trend}}`, no-store).
- **Fires per action** — the Engine card shows `fires — play ×3 · claim ×1`, counted every time an action fires (dry run included; a `tap_all` batch counts once).
- **RGB panel theme** — the `rgb` button switches the accent set to a hue that animates across brand mark, slider knobs, probe bars and the 1 px shell frame (`@property --crk-hue`, 12 s loop). Dark is the default; the choice is saved in `localStorage` (`crk-theme`). Under `prefers-reduced-motion: reduce` the hue stays fixed and no transition or animation runs.
- **Automatic update check** — the dashboard checks GitHub by itself on open, every 10 minutes, and when the window regains focus or the tab becomes visible again (throttled to one automatic check per minute). When a newer release exists the pill shows `update vX.Y.Z`, the tab title becomes `update vX.Y.Z · CRK Wraith`, and a toast says `update vX.Y.Z is out · open update`; when the version is current or the check fails nothing shows. The server caches the last good answer for 60 s (`update_info(..., use_cache=True)`), so focus bursts never burn the GitHub rate limit.
- **Auto-update** — the app updates itself: on boot and every 10 minutes it asks GitHub for the latest release, downloads the right file (Setup exe when installed, source zip from source), checks the SHA-256 against the release checksum file and the GitHub API digest and size, checks the file contents, then installs and restarts. The installed app runs the Setup exe hidden from a PowerShell helper; source runs swap the app files with a hidden Python helper and keep user data, `.venv` and `.git`. A failed install rolls back to the old version; a bad file fails closed and is deleted. While the bot is running the update waits. The update panel has `update now` and shows the live state.
- **Update button** — `update` opens a short changelog (newest four versions, max three bullets each) and the download link points at the real release asset plus `SHA256SUMS-crk.txt`; **check github** compares `/api/update?check=true` against `releases/latest`; a newer release or a network error shows in the panel, never as a crash.
- **Daily checklist** — the card under Routine lists the eighteen Cookie Run: Kingdom dailies (login reward + mail, spend energy below cap, daily quests, kingdom pass missions, free shop pulls, friend gifts, wafflephone daily gifts, gift workshop crafts, guild check-in, arena tickets, guild battle, cookie alliance tickets, event dailies, fountain reward, balloon expedition, daily bounties, super bounties, wish tree). Click to tick; the line reads `2 of 18 done · 16 left` or `all done today · next reset at 09:00` (local time); the card head shows a live countdown (`reset in 2h 10m`) to the 00:00 KST / 15:00 UTC reset; saved in `localStorage` (`crk-daily-v1`) with the game day so a new day starts at the real reset; **reset** clears today. Local only, visible in Simple and Advanced. A **Weekly checklist** block under the dailies lists the four weeklies (weekly quests, guild battle weekly rewards, arena season rewards, weekly shop stock), saved in `localStorage` (`crk-weekly-v1`) with the week start day, with a countdown to Monday 00:00 KST (Sunday 15:00 UTC) and its own **reset**.
- **Headless report** — `python -m crkwraith --report --home <dir>` prints the run report markdown for that home (config, actions, schedule, today, persisted run history, templates, stop frames) and exits 0; `--report-json` prints the same report as JSON and `--report-html` prints it as the
standalone dark HTML page (`> report.html` and open it). No dashboard, no run.
- **Demo mode** — `--demo` drives a synthetic 1280×720 screen with a three-scene state machine. Whole UI and engine testable with no emulator.
- **Routine demo** — `--routine` runs a complete farm loop on the synthetic device: three reward tiles cleared in one `tap_all` tick, play, a two-capture battle (the `quiet_template`), a `confirm_ticks: 2` ready gate, claim, confirm with one lagged capture held by `require_gone`, an unknown event popup closed by one bounded stuck-recovery tap, a mail popup claimed once and closed once, and an out-of-tickets dialog that ends the run through `stop_template` with no tap. Templates and config are seeded on first start, so the dashboard's Start button runs the whole routine; **run routine once** resets the scene and runs it again. `python tools/routine_check.py` proves it headlessly in a few seconds with a timestamped tap timeline (19 taps, 27 proof points).
- **Auto routine scheduler** — `schedule_enabled`, `schedule_every_min` (5–1440, default 60) and optional `schedule_window_start` / `schedule_window_end` (`HH:MM`, both or neither; a window past midnight wraps). `schedule_profile` (blank = current config) loads a saved profile before each automatic run and keeps the live schedule settings, so different profiles can share one schedule; a missing profile logs `schedule: profile <name> not loaded — …` and the run goes on with the current config. The Routine card's **auto** toggle arms it and the row below shows `auto every N min · next mm:ss` (or `window opens in mm:ss` outside hours, `running now` during a run). After each run ends — stop template, failure limit or manual **Stop** — the next one is due a full interval later; Stop while idle resets the timer too. A routine that cannot start is logged once and retried after 30 s. `/api/state` exposes `schedule{enabled, every_min, window_start, window_end, in_window, next_run_at, next_run_in_s, runs_done, max_runs, cap_reached}`. `schedule_max_runs` (0..10000, default 0 = unlimited) caps the automatic runs since the schedule was armed: at the cap the scheduler stops arming (`cap_reached`), the Routine row reads `auto off · max runs reached · N/N`, and the log prints `schedule: max runs reached (N) — disarmed`; switching the schedule off resets the counter. The counter itself persists in `reports/schedule.json` (`{"runs_done": N}`) and is read back at startup, so a capped schedule stays capped across restarts.
- **Webhook notifications** — `webhook_url` (http/https, blank = off) and `webhook_events` (any of `started`, `stopped`, `failure_limit`, `auto_restart`, `daily_goal`; missing = the three end-of-run events, `started` and `daily_goal` are opt-in). `daily_goal` sends one ping per day when today's taps reach `daily_tap_goal` (from the scheduler loop or the dashboard poll) and remembers the day in `reports/goal_day.json`. One compact JSON POST off the engine thread with a 3 s timeout: `{content, event, reason, taps, runtime_s, dry}` — `content` is the line Discord reads (`crk-wraith · stopped — …`, prefix `dry run · ` for a dry run). A `max_failures` stop sends `failure_limit`; an auto-restart sends `auto_restart` and no `stopped`; manual Stop sends nothing. Failures are logged once per event/reason and never raise. Actions → **send test** (`POST /api/webhook/test`, body `{url?}`) shows ok / failed in the toast and status line.
- **Stop-frame snapshot** — `save_stop_frame` (default on): when a run ends on its own the engine saves its last captured colour frame to `reports/stop-<stamp>.png`, keeps the newest 10 and logs `stop frame saved: …`. `GET /api/report/frames` lists them newest first, `GET /api/report/frames/latest` serves the newest PNG (404 when none), `GET /api/report/frames/{name}` serves a name-checked frame. Each frame keeps its stop reason in a `<name>.json` sidecar, so the frame list, the report and the thumbnail caption (`stop reason: …`) say why the run stopped. The Routine card shows a **last stop frame** thumbnail; the JSON report and markdown sheet (`last stop frame` row, `## Stop frames` section) list them. `stop_frame_keep` (1..50, default 10) sets how many stop frames stay under `reports/`: saving prunes to that count and `GET /api/report/frames` lists that many (50 is the ceiling). `DELETE /api/report/frames` clears every saved frame (`{removed, count}`), and the Routine card has a **clear frames** button that calls it, toasts the count and hides the thumbnail. The report also lists the newest ten finished runs as a `history` array and a `## History` table (`stop reason`, `duration (s)`, `taps`, `ticks`, `failures`, `dry`), or `No finished runs recorded yet.` when empty. The report also carries the `schedule` block (`runs_done`, `max_runs`, `cap_reached`, next run) and the `today` block, each rendered as its own markdown table (`## Schedule`, `## Today`) with the window shown as `HH:MM-HH:MM` or `any time`.
- **History summary** — the Routine card draws a flat summary grid above the finished-run rows: runs, clean percent, average time, average taps, total failures, total recoveries and the top stop reason, backed by `GET /api/history/summary`.
- **Run breakdown** — the Routine card shows a flat `run breakdown` panel above the finished-run filters: `stop reasons` bars (count and share per reason, blank reads `stopped by hand`) and `action fires` bars (total fires, runs and share per action from the `action_counts` saved with each finished run). Backed by `GET /api/history/breakdown` (`{runs, stop_reasons, actions, action_fires_total}`) and attached to `/api/state` as `engine.breakdown`; an honest empty group reads `no action counts saved yet`.
- **Run detail** — clicking a finished-run row, or focusing it and pressing Enter/Space, opens a `run detail` panel with started/ended clock time, duration, ticks, taps, failures, reconnects, recoveries, action fires and stop reason; `close` or Escape hides it and clears the row state (`aria-pressed`). **delete run** removes just that run from memory and `reports/runs.jsonl` (`POST /api/history/delete` with `{started_at, ended_at}`; 404 when no run matches), unpins it and keeps the other runs.
- **Run journal** — the open run detail carries a `tag` select (`no tag`, `farm`, `arena`, `event`, `test`, `issue`) and a `note` input (up to 240 characters) with **save note** (Enter saves). `POST /api/history/annotate` with `{started_at, ended_at, tag, note}` returns `{run}` (`no-store`; 400 for an unknown tag or a long note, 404 when no run matches; empty values clear it). The row shows a tag chip and a `note` mark, search matches reason, tag and note, the filter gains `with tag or note`, the summary gains `tagged`, and CSV/JSON exports, the markdown sheet, the HTML report and `/api/state` `engine.journal` carry both fields. `Engine.annotate_run()` rewrites only the matching JSONL line and keeps older file-only rows.
- **History CSV/JSON export** — **export csv** and **export json** buttons on the finished-runs header download every finished run newest first (`crk-history-<stamp>.csv/.json`) backed by `GET /api/history/export?format=csv|json`; CSV quoting is RFC-style and JSON carries `{runs, summary}`.
- **Run history on disk** — finished runs are appended to `reports/runs.jsonl` (one compact JSON line each) and the newest 20 load back at engine start, so the finished-run history, the routine card and the `today` strip survive a restart. Malformed lines are skipped, the file trims to the newest 200 lines, and a write failure logs `run history not saved (…)` without stopping the run. `DELETE /api/history` clears the history in memory and deletes the file (`{removed, count}`), wired to the **clear history** button on the finished-runs header.
- **Today strip** — three header cells (`runs today`, `taps today`, `failures today`) from `/api/state` `today{date, runs, taps, failures}`: finished runs in `engine.history` ended today plus the live run when the engine is running (no double count; a run that began yesterday stays out).
- **Daily preset** — `presets/crk-daily.json`: schedule on (60 min, 08:00–23:00), placeholder webhook URL with all three events, stop frame on, `max_failures` 5, `recover_taps` `1120,640` then `1090,620`, `quiet_template` battle, `recover_max` 2. Replace the webhook URL before use.
- **Speed hack** — `tools/crk_speed.lua` for GameGuardian (2.5× local time, farm only).

## Install (desktop app)

1. Download `CRK-Wraith-Setup-1.124.0.exe` from the [latest release](https://github.com/ezurinho/crk-wraith/releases/latest).
2. Run it. It needs no administrator rights: it installs for your user in `%LOCALAPPDATA%\Programs\CRK Wraith`, adds the Start menu and desktop shortcuts with the cookie icon, shows up in Settings > Apps (Uninstall) and has Open file location.
3. Open **CRK Wraith** from the Start menu. The app opens in its own native window (WebView2). No browser tab and no fixed port. One window per PC: opening it again brings the open window back. The window size and position are remembered.
4. Open the **App** card in Control: `start with Windows` starts the app in the tray with Windows (one HKCU Run value, no admin rights), `close to tray` keeps the bot running when you click the X, `notify when a run ends` shows a tray message, `global hotkeys` turns on `Ctrl+Alt+S` / `Ctrl+Alt+P` / `Ctrl+Alt+O`, `always on top` pins the window and `open data folder` opens `%LOCALAPPDATA%\crk-wraith`.

Settings, templates, reports and history live in `%LOCALAPPDATA%\crk-wraith`, outside the program folder. An update, reinstall or uninstall keeps them.

## Quick start (from source)

```pwsh
cd crk-wraith
pip install -r requirements.txt
python -m crkwraith --autoconnect
```

`python -m crkwraith` opens the native desktop window when `pywebview` is installed (it is on Windows from `requirements.txt`). Use `--web` for the browser dashboard, `--no-browser` for a server with no window, `--background` to start minimized, `--no-tray` to skip the tray icon, or `--desktop` to force the window.

1. MuMu 12 → **Settings → Other → ADB debugging** on. Keep the resolution fixed from now on.
2. Run the command above. If the emulator is listening, the status pill turns **online** and the preview comes alive.
3. Open Cookie Run Kingdom on the emulator.
4. Control → type a name → **Capture template** → drag a box around the button (e.g. the Play button) → it saves instantly.
5. Repeat for the buttons you want tracked, then hit **Start engine**. **Pause** beside it holds the run without stopping it (no capture, no taps) and turns into **Resume**.

### One-click launcher (Windows)

```pwsh
.\start.ps1          # or double-click start.bat
.\start-hidden.vbs   # same launch, no console window at all
.\start.ps1 --demo   # synthetic screen
```

The launcher creates `.venv` on first run, installs `requirements.txt` and starts the desktop app with any arguments passed through (`--web` for the browser dashboard).

### Starter preset

`presets/crk-farm.json` is a ready outline of thirteen CRK actions — `claim`, `confirm`, `ok`, `next`, `skip`, `replay`, `play`, `ready`, `auto`, `rewards` (`tap_all`), `update`, `login`, `tickets-empty` — with the focus gate set to `com.devsisters.ck`, tap/tick jitter, `post_tap_ms` 350, `confirm_ticks` 2 on the stage buttons and `require_gone` on the buttons that linger. `tickets-empty` is wired as `stop_template` (its action is shipped disabled), so the out-of-tickets dialog ends the run instead of being tapped. Import it from the Actions view (**import json**), then capture templates with the same names; the actions light up as you capture.

### Daily preset

`presets/crk-daily.json` wraps the same template names in an unattended daily loop: schedule on (`schedule_every_min` 60, window `08:00`–`23:00`), `max_runtime_s` 600, `max_failures` 5, `recover_taps` `1120,640; 1090,620`, `quiet_template` battle, stop frame on and a webhook placeholder URL (replace it with your Discord webhook or another http(s) endpoint; events `stopped`, `failure_limit`, `auto_restart`). Import it from the Actions view, capture templates with those names, then press **auto** in the Routine card.

### Collect preset

`presets/crk-collect.json` is a one-click collect loop for the daily pickups: 8 actions (`claim`, `confirm`, `ok`, `mail`, `fountain`, `balloon`, `wishes`, `trains`), a 180 s runtime cap and an 8-tick idle stop. Capture templates with those names (the mail icon, fountain, balloon, wish tree and trains), then load it from the preset picker in the Actions view.

### Arena preset

`presets/crk-arena.json` is the arena ticket loop: 8 actions (`claim`, `confirm`, `ok`, `arena`, `refresh`, `fight`, `skip`, `next`), `stop_template` `tickets-empty` (the out-of-tickets dialog ends the run), `quiet_template` `battle` (the fight animation is an expected idle screen), a 300 s runtime cap and a 10-tick idle stop. Capture templates with those names (the arena button, refresh, fight, skip and next), then load it from the preset picker.

### Guild preset

`presets/crk-guild.json` is the guild check-in and battle loop: 9 actions (`claim`, `confirm`, `ok`, `guild`, `checkin`, `battle`, `start`, `skip`, `done`), `stop_template` `guild-done` (the "already done" screen ends the run), `quiet_template` `battle`, a 300 s runtime cap and a 10-tick idle stop. Capture templates with those names (guild, check-in, guild battle, start, skip, done), then load it from the preset picker.

### Config profiles

Named config presets live in `<home>/profiles/<name>.json`. In the Actions view: type a name and **save profile** snapshots the live config, the select + **load** swaps the whole config (and persists it as the active one), **delete** removes it. The API is `GET /api/profiles`, `POST /api/profiles/{name}`, `POST /api/profiles/{name}/load`, `DELETE /api/profiles/{name}`; `/api/state` also lists `profiles`.

### No emulator handy?

```pwsh
python -m crkwraith --demo
python -m crkwraith --routine         # six-scene farm routine, templates and config ready
python tools/routine_check.py        # headless proof of the full routine, no browser, no window
python tools/stuck_check.py          # headless proof: state-detected + blind stuck recovery
```

Synthetic screen, same API, same dashboard. Capture the PLAY / REPLAY / CLAIM / CONFIRM buttons off the demo feed and watch the engine walk the scenes. The demo device reports package `com.devsisters.ck`, so the focus gate can be tested with `require_package` set as well.

### Synthetic stuck recovery proof

`python tools/stuck_check.py` builds templates from the demo scenes and runs the real engine against a scripted device that replaces the result screen with the `popup` and then the `disconnect` scene. It checks that the close and retry recovery points bring the run back, that the backoff waits the base 80 ms twice (a real match resets the step), that a normal round reaches `confirm`, and that a dead screen stops with `stuck recovery exhausted`. What is still needed on real MuMu: ADB connection, templates captured from Cookie Run Kingdom itself, and a live game run to confirm the coordinates and close points.

`--routine` swaps the three-scene demo for the six-scene routine (home, battle, ready, result, reward, empty), seeds its six templates and config when the home folder is empty, and stops on the out-of-tickets dialog after two rounds. `tools/routine_check.py` runs the same routine through the real engine and prints every tap with its millisecond offset; it exits non-zero if any proof point fails.

## How the loop works

```
every tick (tick_ms, default 700 ms, ± tick_jitter_pct)
  ├─ manual pause (self._pause set):
  │     stats.paused = True, ticks + 1, wait one tick, no capture, no taps
  ├─ focus gate (if require_package set):
  │     re-read foreground package at most once per second
  │     another app in front → paused, no capture, wait one tick
  ├─ screencap (raw RGBA by default, PNG fallback)   one fresh frame, cached 120 ms for the preview
  ├─ scale templates                  device_width / template_width (0 = no scaling)
  ├─ stop template (if stop_template set):
  │     matchTemplate(screen, stop_template) >= confidence (full screen, before any action)
  │     → hit: log, stop_reason "stop template matched (<name>, score 0.XX)", stop, no tap this tick
  ├─ for action in enabled, in order:
  │     gate_template set? → best_match(screen, gate, threshold) hit?
  │                no → drop require_gone hold + confirm streak, skip (not matched)
  │     matchTemplate(screen[roi], template) >= threshold?
  │     tap_all? → all_matches(...) taps every distinct hit (max 12, NMS), best score first
  │                offset on each hit, tap override ignored, log line gets " · xN"
  │     otherwise → best_match only, tap override or match centre + offset
  │     → no match: re-arm the action if it was held by require_gone, reset its confirm streak
  │     → match: streak++ (matched, so never idle)
  │     → held by require_gone? wait for the template to leave the screen
  │     → streak < confirm_ticks? hold (matched, not idle), next action
  │     → cooldown elapsed?  (streak is already counted, so it keeps building)
  │     → target: fixed tap override, or match centre + offset, + tap_jitter_px (per hit)
  │     → tap (unless dry), log line, stats, stop scanning this tick
  ├─ nothing matched → idle streak + 1; a matched-but-cooling or -waiting action resets nothing
  ├─ stop conditions: max_runtime_s reached / idle_limit_ticks consecutive misses
  │     auto_restart on → wait auto_restart_wait_s on the stop event, reset started_at,
  │     bump epoch (cooldowns, streaks, holds, parked announcements clear), keep running
  └─ sleep the rest of the tick, and at least post_tap_ms after any real tap

on a failed tick (adb or engine exception):
  stats.failures++, stats.last_error = the text
  first failure in the streak logs at error level
  wait min(retry_max_ms, retry_base_ms × 2^(streak-1)) on the stop event
  every reconnect_after failures: device.connect()  → stats.reconnects++, streak reset, retry within 250 ms
  the next good tick logs "recovered after N failed tick(s)" and clears last_error
```

Matching is `TM_CCOEFF_NORMED` (normalised cross-correlation). Constant-colour
crops fall back to `TM_SQDIFF_NORMED`, otherwise a flat template scores 1.0
everywhere. Templates larger than the screen (or the ROI) return no match
instead of raising.

## Probe

Control → **Probe** → **Probe now** scores every configured action against the
current frame without tapping anything. One row per action:

| Element | Meaning |
|---|---|
| badge | `hit` (score ≥ threshold), `miss`, or `missing` (no PNG for the template). Disabled actions are listed dimmed. |
| bar | score as a filled bar, threshold as a marker line |
| score text | `score / threshold`, or `no template` |
| point | on a hit, the exact screen point the engine would tap — the `tap` override if set, otherwise match centre + `offset` |

How to tune with it:

1. Put the game on the screen that shows the button.
2. Probe. Read the score and where the bar sits against the threshold marker.
3. Hit with a lot of headroom (score 0.95+) → keep the threshold, or set it just under the observed score minus a small margin.
4. Miss or barely a hit → tighten the crop, add an ROI around the button, or recapture; only lower the threshold if the UI genuinely varies.
5. If the point is not on the button, set a `tap` override to the correct device coordinates or adjust `offset`.
6. Probe is manual — it never runs on the poll loop and is never active while the engine is tapped; re-probe after changing templates or config. `hits` is the predicted tap count for one fire: `len(all_matches(...))` on a `tap_all` action, 1 on a normal hit, 0 otherwise.

Control → **Live screen** → **check templates** scores every saved template PNG on the current frame (best score anywhere, `ok` against `confidence`, predicted point, sorted best first) and shows a bar, score and `ok` / `below` pill per template. Nothing is tapped or saved. `GET /api/templates/check` returns `{ templates: [{name, score, ok, point}], confidence, count }`.

`POST /api/probe` returns the same data as JSON:

```json
{"results": [
  {"name": "play", "template": "play", "threshold": 0.82, "enabled": true,
   "missing": false, "score": 0.9873, "hit": true, "hits": 1, "point": [640, 508]}
]}
```

## Templates

| Where | What |
|---|---|
| `templates/<name>.png` | One crop per button. The filename stem **is** the template name. |
| Dashboard → Templates | Thumbnail grid: dimensions, rename, delete, drag-and-drop PNG import. |
| `template_width` in config | Reference resolution of the crops. Set automatically to the device width on the first capture. `0` means templates already match the device. |

Rules of thumb: crop tight; avoid animated areas; after a UI change recapture
instead of lowering the threshold below ~0.80. The full workflow, thresholds
per situation and the resolution rules live in [docs/TEMPLATE_GUIDE.md](docs/TEMPLATE_GUIDE.md).

Rename a template with `✎` on its card. The server moves the PNG and updates
every `action.template` and `stop_template` that pointed at the old name (the
config is written only when something was repinned), and the dashboard adopts
the rewritten config — a dirty draft is replaced, and the toast says so. The
API is `POST /api/templates/rename` with `{"old", "new"}` → `{"template",
"config", "repinned", "profiles_updated"}`; a same-slug rename is a no-op; a missing source or a colliding target name is a 400
and leaves both files untouched.

## Config

Stored in `config/crk_config.json`, edited live from the dashboard, validated on every write. Saving is atomic (tmp file + replace). Missing keys fall back to the defaults, so older config files keep loading.

Named profiles live beside it in `<home>/profiles/<name>.json` — the same JSON shape, written atomically, validated through `Config.from_json` on load and then saved over `config/crk_config.json` so it becomes the active config. Only config is stored in a profile; templates stay in `templates/` and are shared. A profile carries `template_width`, so loading one saved on another resolution rescales the shared templates against that width — keep the emulator resolution fixed.

**backup zip** beside it downloads `crk-wraith-backup-YYYYMMDD-HHMMSS.zip`
(`GET /api/backup`): `config/crk_config.json` built from the live config, every
template PNG under `templates/`, `macros/<name>.json`, `profiles/<name>.json` and
`config/app.json` when they exist, plus `reports/runs.jsonl` and
`reports/schedule.json` — enough to rebuild the home folder.

**restore zip** posts a backup back to `POST /api/restore`: config (validated),
templates, macros, profiles, app settings, merged history rows and the schedule
counter; bad macros, profiles or app settings are skipped, and anything else in
the zip or a non-zip body is rejected with 400.

The App card keeps saved backup zips in `<home>/backups/` (`backup_info()`,
`GET /api/backups`). Each row has **preview**, **download**, **restore** and
**delete**: **preview** opens a panel under the row with what the zip holds
(`GET /api/backups/{name}/preview`, `AppState.preview_backup(name)`): the
config summary, templates, macros and profiles with `new` / `replace` counts
against this home, app settings, history runs and the schedule counter, plus
`restore would add N files and replace M files`. `preview` turns into `hide`
while open and a second click closes it. **download** saves that zip to this
PC (`GET /api/backups/{name}/download`, `Content-Disposition: attachment`);
**import backup** (`#btnImportBackup`) reads a zip from a file and posts it to
`POST /api/backups/import`, which runs the same checks as restore plus a 64 MB
size cap and a 1 MB config read cap, saves it under a fresh
`crk-wraith-backup-YYYYMMDD-HHMMSS.zip` name and prunes to `backup_keep`.
Import only stores the zip; restore stays a separate button with its own
confirm. The preview reads `config/app.json`, `reports/runs.jsonl` and
`reports/schedule.json` with the same 1 MB cap and skips bad or oversized
extra members; it never writes a file, changes the config or logs an event.

**export json** in the save bar downloads the current config as
`crk-wraith-config.json`; **import json** parses a file and PUTs it to
`/api/config`, then reloads the dashboard. Invalid JSON or a config the
validator rejects (400) leaves the stored config untouched and shows a toast.
**download log** in the Log card does the same for the event ring: it fetches
`/api/events?since=0` and saves `crk-wraith-log.txt`, one line per event
formatted `[YYYY-MM-DD HH:MM:SS] LEVEL  text` (the date is the day of the
export, the time is the event's own `t`). **copy log** beside it puts the same
text on the clipboard (`navigator.clipboard.writeText`), sharing `buildLogText`
and the `fetchAllEvents` pull. Both downloads go through one `downloadText`
helper.

```json
{
  "confidence": 0.82,
  "tick_ms": 700,
  "template_width": 1280,
  "tap_jitter_px": 4,
  "tick_jitter_pct": 10,
  "fast_capture": true,
  "require_package": "com.devsisters.ck",
  "start_delay_s": 0,
  "launch_on_start": false,
  "max_runtime_s": 0,
  "idle_limit_ticks": 0,
  "auto_restart": false,
  "auto_restart_wait_s": 0,
  "quiet_template": "",
  "stuck_after_ticks": 0,
  "recover_max": 3,
  "recover_tap": null,
  "actions": [
    { "name": "claim",   "template": "claim",   "gate_template": null, "threshold": 0.85, "cooldown_ms": 1500, "tap": null, "offset": [0, 0], "roi": null, "require_gone": false, "max_fires": 0, "enabled": true },
    { "name": "confirm", "template": "confirm", "gate_template": null, "threshold": 0.85, "cooldown_ms": 1200, "tap": null, "offset": [0, 0], "roi": [400, 380, 480, 180], "enabled": true },
    { "name": "replay",  "template": "replay",  "gate_template": null, "threshold": 0.86, "cooldown_ms": 1500, "tap": [420, 598], "offset": [0, 0], "roi": null, "enabled": true }
  ]
}
```

### Top-level fields

| Field | Range | Default | Meaning |
|---|---|---|---|
| `confidence` | 0.05 – 0.999 | 0.82 | Default threshold applied to new actions added in the dashboard. |
| `tick_ms` | 150 – 10000 | 700 | Base time between loop iterations. 700 ms is a calm, safe default. |
| `template_width` | 0 – 8192 | 0 | Width the crops were taken at; 0 disables scaling. First template capture pins it to the device width. |
| `tap_jitter_px` | 0 – 64 | 0 | Random ±px added to every tap coordinate. 0 taps the exact target. |
| `tick_jitter_pct` | 0 – 75 | 0 | Random ±% applied to the tick period each iteration. 0 is a perfectly regular tick. |
| `fast_capture` | bool | `true` | Raw `screencap` RGBA decode instead of `screencap -p` PNG. Falls back to PNG automatically on any unexpected header. |
| `match_grayscale` | bool | `false` | Convert frame and templates to grayscale before matching: about 1.7× faster per template, but two buttons that differ only in hue look identical. Solid-colour crops collapse to flat luminance and match anything within ~15% of that brightness. |
| `require_package` | `""` or `^[a-z0-9][a-z0-9._]*$` | `""` | Focus gate: pause unless this Android package is in front. Lowercased, validated. Empty disables the gate. |
| `start_delay_s` | 0 – 30 | 0 | Wait this many seconds before the first tick after Start, run routine or any engine start, so you can bring the game to the front. 0 = off. The transport bar, Engine card and pill show the countdown; Stop cancels it. |
| `launch_on_start` | bool | `false` | Run the open game command (`monkey -p <require_package> …`) before the engine starts. A failure logs `could not open the game before start: …` and the start goes on. |
| `max_runtime_s` | 0 – 86400 | 0 | Stop the engine after this many seconds of uptime. 0 = run until stopped. |
| `max_failures` | 0 – 10 000 | 0 | Stop after this many consecutive failed ticks with `failure limit reached (N failed ticks)` (`stop_kind: failure_limit`). 0 = retry forever. With `auto_restart` on, the fresh run starts instead. A successful reconnect resets the streak. |
| `idle_limit_ticks` | 0 – 1000000 | 0 | Stop the engine after this many consecutive ticks with no match. 0 = never stop on misses. |
| `auto_restart` | bool | `false` | A stop condition starts a fresh run instead of ending the loop: wait `auto_restart_wait_s`, clear the stop reason, reset uptime, bump the epoch. **Stop** during the wait still ends the run. |
| `auto_restart_max` | 0 – 1000 | 0 | Stop the loop after this many automatic restarts (`stop_reason: auto-restart limit reached (N)`). 0 = restart forever. |
| `auto_restart_wait_s` | 0 – 3600 | 0 | Seconds to wait on the stop event before the fresh run starts. Clamped 0 – 3600. |
| `save_stop_frame` | bool | `true` | Save the last captured frame as `reports/stop-<stamp>.png` when a run ends on its own (manual Stop saves nothing); newest 10 kept. |
| `schedule_enabled` | bool | `false` | Auto-run the routine every `schedule_every_min` minutes inside the window. Same switch as the Routine card **auto** toggle. |
| `schedule_every_min` | 5 – 1440 | 60 | Minutes between automatic routine runs, counted from the end of the last run (or from Stop). |
| `schedule_profile` | slug or `""` | `""` | Saved profile loaded before each automatic run; the live schedule settings stay. Blank = current config. |
| `schedule_window_start` | `HH:MM` or `""` | `""` | Daily window opening; needs both ends. Blank = any time. Past-midnight windows (`22:00`–`06:00`) wrap. |
| `schedule_window_end` | `HH:MM` or `""` | `""` | Daily window close (half-open: `23:00` stops firing at 23:00). Same time as start raises. |
| `webhook_url` | `http(s)://…` or `""` | `""` | POST target for run events; blank = off. Non-http(s) schemes raise on save. |
| `webhook_events` | list of `started`, `stopped`, `failure_limit`, `auto_restart` | `stopped`, `failure_limit`, `auto_restart` | Events that trigger a webhook; unknown names raise, duplicates are dropped, blank falls back to the default three (so `started` stays opt-in). |
| `quiet_template` | slug or `""` | `""` | Expected idle screen (a battle in progress): while it matches, idle ticks never count toward stuck recovery. Empty = off. |
| `stuck_after_ticks` | 0 – 1000 | 0 | Consecutive idle ticks with no match before a blind recovery tap. 0 = off. |
| `recover_max` | 0 – 100 | 3 | Ceiling on recovery taps per run; once spent, the engine stops with `stuck recovery exhausted (N taps)`. |
| `recover_tap` | `[x, y]`, `"x,y"` or `null` | `null` | Blind tap point used by stuck recovery (e.g. a popup corner). Null = off. Ignored when `recover_taps` is set. |
| `recover_taps` | list of up to 4 points (`[x, y]` or `"x,y"`) | `[]` | Close-tap sequence tried in order, one point per recovery (wraps around); a second close button for an unknown popup. Blank entries are skipped, bad points raise. |
| `post_tap_ms` | 0 – 10000 | 0 | Minimum wait after any real tap before the next capture, so the game has time to react instead of the loop matching the old screen again. |
| `retry_base_ms` | 200 – 60000 | 1000 | First wait after a failed tick (adb error or any engine exception); it doubles on each consecutive failure. |
| `retry_max_ms` | 1000 – 120000 | 15000 | Ceiling on that backoff. Raised to `retry_base_ms` when set lower. |
| `reconnect_after` | 0 – 100 | 3 | After this many consecutive failed ticks, call `device.connect()` once before retrying. `0` never reconnects. |
| `stop_template` | slug or `""` | `""` | Stop template: when this template matches at `confidence`, the engine stops and sets `stop_reason` (`stop template matched (<name>, score 0.93)`). Empty = disabled. |
| `actions` | list | default outline | Ordered action list. First match wins. |

### Action fields

| Field | Range | Default | Meaning |
|---|---|---|---|
| `name` | slug (≤ 32 chars) | required | Action name, slugified (`Play Button!` → `play-button`). Duplicates are rejected with 400. |
| `template` | slug | required | Template file stem, slugified. |
| `gate_template` | template name or empty | empty | Gate: the action only fires while this template is on screen. Scored once per `(gate, threshold)` per tick on the whole frame with the action's own `threshold`; a closed gate drops the `require_gone` hold and the confirmation streak like a miss and does not count as matched. A missing gate PNG fails closed and is reported in `engine.missing`. Empty = no gate. |
| `threshold` | 0.05 – 0.999 | 0.82 | Minimum match score that fires this action. |
| `cooldown_ms` | 0 – 600000 | 900 | Minimum time between two fires of this action. |
| `cooldown_jitter_pct` | 0 – 100 | 0 | Vary the cooldown applied after each fire by ± this percent (picked once per fire with the engine RNG, remembered until the next fire). 0 = the exact `cooldown_ms`. Cleared with `_fired` on reset, config swap, epoch change and auto-restart. |
| `cooldown_jitter_pct` | 0 – 100 | 0 | Vary the cooldown applied after each fire by ± this percent (picked once per fire with the engine RNG). 0 = the exact `cooldown_ms`. Cleared with `_fired` on reset, config swap and auto-restart. |
| `tap` | `[x, y]` or `null` | `null` | Fixed point to tap instead of the match centre. Wins over `offset`. |
| `swipe` | `[x1, y1, x2, y2]` or `[x1, y1, x2, y2, ms]` or `null` | `null` | Swipe instead of tapping when the action fires. Coordinates are clamped to 0 and up; `ms` is clamped 1–5000 (default 300). One swipe per fire; `tap_all` and `tap` are ignored. |
| `offset` | `[dx, dy]` | `[0, 0]` | Added to the match centre when `tap` is null. |
| `roi` | `[x, y, w, h]` or `null`, min 4×4 | `null` | Restrict the search to this rectangle, in template (capture) pixels; scaled with `template_width`. Blank = whole screen. |
| `enabled` | bool | `true` | Disabled actions are never matched and never reported as missing. |
| `require_gone` | bool | `false` | After firing, do not fire again until the template leaves the screen. Stops double-taps on buttons that stay visible while the server lags. |
| `tap_all` | bool | `false` | Tap every distinct match above threshold in one tick (up to 12, non-max suppressed), not just the best. `tap` override is ignored; `offset` applies to every hit. All hits come from one captured frame, so use it on grids that do not re-flow after the first tap. |
| `confirm_ticks` | 1 – 10 | 1 | Consecutive matching ticks required before the action may fire. 1 fires on the first match; higher values wait out animations and transitions. A miss resets the streak; matched-but-confirming still counts as matched (not idle). |
| `settle_ms` | 0 – 10 000 | 0 | Wait after this action's tap before the next capture; `0` uses the global `post_tap_ms`. |
| `max_fires` | 0 – 1 000 000 | 0 | Fire this action at most N times per run; `0` is unlimited. Once reached the action is parked (checked after the match, before it counts as matched), so it no longer keeps the engine busy. One park line per cap value; `engine.parked` lists parked actions; a `tap_all` batch counts as one fire; `reset_stats()` re-arms the cap. |

`tap` also accepts the dashboard's `"640,360"` string form. `roi` values are
clamped: `x`/`y` at 0, `w`/`h` to 4 – 8192.

### Default actions

A fresh install starts with an outline of six actions — names and cooldowns
only, templates missing until you capture them:

| Name | Cooldown |
|---|---|
| `claim` | 1500 ms |
| `confirm` | 1200 ms |
| `ok` | 1000 ms |
| `replay` | 1500 ms |
| `ready` | 1800 ms |
| `play` | 2000 ms |

The dashboard shows the missing ones under Engine → **missing**; the engine
logs each missing template once per run.

![CRK Wraith actions view](docs/renders/actions-1920x1080.png)

### ROI

`roi: [x, y, w, h]` in **template (capture) pixels** limits where the matcher
looks for one action. When `template_width` is set and the device runs at a
different width, the ROI is scaled by the same factor as the templates, so a
rect drawn at capture resolution keeps pointing at the same UI element. The
returned centre is still in full-screen device coordinates, so `offset`, `tap`
and the tap itself need no adjustment. A match outside the ROI is invisible to
that action. ROI smaller than the template, or entirely off-screen, returns no
match.

Instead of typing the numbers, click the `▭` button in that action's ROI cell:
the Actions view jumps to Control, the next drag on the live frame becomes the
ROI, and the box is converted from frame pixels to template pixels by
`template_width / frameWidth` before it is written. `Esc` cancels, and a drag
smaller than 6 px stays armed for another go.

### Jitter

- `tap_jitter_px` adds an independent uniform integer in `[-n, +n]` to x and y on every tap, after `tap`/`offset`/match centre. Bounds are inclusive; n is clamped 0–64.
- `tick_jitter_pct` multiplies the tick period by `1 + uniform(-p, +p)` each iteration, where `p = tick_jitter_pct / 100`. At 700 ms and 10%, each wait is 630–770 ms. The minimum wait after a tick is 0 ms (the tick never sleeps negative).

### Focus gate

`require_package` reads the foreground Android package with
`dumpsys window` (patterns for `mCurrentFocus` / `mFocusedApp`; tries
`dumpsys window displays` then `dumpsys window`). At most once per second —
`FOCUS_CHECK_S = 1.0` — so the adb cost stays negligible.

- Package differs from `require_package` → engine enters **paused** (pill turns `paused`), logs once per change, counts the tick as idle, skips capture and matching, waits one tick.
- Package matches again → logs `focused on <pkg> — resuming`, clears `paused`.
- Focus cannot be read (`None`) → the gate does not pause; the engine runs normally.
- `max_runtime_s` is still enforced while paused.

Cookie Run Kingdom's package is `com.devsisters.ck` — put it in
`require_package` so the bot idles in the launcher or while you switch apps.

### Stop conditions

| Setting | Stops when | `stop_reason` |
|---|---|---|
| `max_runtime_s` > 0 | uptime ≥ setting (wall clock since start) | `max runtime reached (<n>s)` |
| `idle_limit_ticks` > 0 | consecutive ticks with no match ≥ setting | `idle limit reached (<n> ticks with nothing to fire)` |
| `stop_template` set | that template scores ≥ `confidence` full-screen | `stop template matched (<name>, score 0.XX)` |

The idle streak only counts ticks where **nothing matched**. A matched action
that is still cooling down or waiting out a `require_gone` hold counts as
activity, not idle. A fired action resets the streak to 0. The reason is in
`GET /api/state` → `engine.stop_reason` and shown in the Engine card as
`stopped — <reason>`.

The stop template is checked before the action list every tick, so the screen
that ends the run is never tapped on the way out. A missing stop-template PNG
logs one `stop template missing: <name>.png` warning and the run continues.

With `auto_restart` on, none of the three stop conditions ends the run. The
engine logs `auto-restart in <wait>s — <reason>`, waits `auto_restart_wait_s`
on the stop event, clears `stop_reason`, resets `started_at` (fresh uptime and
`max_runtime_s`), bumps the epoch so cooldowns, confirmation streaks,
`require_gone` waits and parked announcements clear, and logs
`auto-restarted after <reason>`. Ticks, taps and fire counters keep
accumulating. Pressing **Stop** during the wait ends the run and keeps the
reason. The controls are the **auto restart** toggle (`#cfgAutoRestart`) and
**Restart wait (s)** (`#cfgAutoRestartWait`, 0 – 3600, step 1) in the
**Engine settings** card.

### Fast capture

`fast_capture: true` (default) runs `exec-out screencap` without `-p` and
decodes the raw buffer: a 12- or 16-byte header (`width`, `height`, `format`,
optional colorspace), then RGBA_8888 rows, swapped to BGR for OpenCV. Width or
height 0 or above 8192, a header that is neither 12 nor 16 bytes, or a
truncated buffer all return `None` and the capture falls straight back to
`screencap -p` PNG in the same call. Nothing to configure per device; turn it
off only if you want to pin the PNG path.

### Grayscale matching

`match_grayscale: true` (default `false`; checkbox **grayscale match** next to
**raw screencap** in the **Engine settings** card, alongside the **auto restart**
toggle and **Restart wait (s)** field) converts the frame and every
scaled template with `cv2.COLOR_BGR2GRAY` right after `store.scaled(scale)`,
before the stop-template check and the action loop — the stop template,
`best_match` and `all_matches` all run on single-channel data, and the probe
does the same conversion. Measured at 1280×720: 1.7–1.8× faster per
`matchTemplate` (6-template tick ≈ 226 ms → 111 ms on the dev box).

Use it to keep CPU low on big frames. Don't use it when two buttons differ only
by colour (an enabled red **OK** and a disabled grey one): both collapse to the
same luminance and score 1.0 against each other. The same goes for a flat
solid-colour crop — in grayscale it matches any region within roughly ±15% of
its brightness.

### Hotkeys (dashboard)

| Key | Action |
|---|---|
| `Ctrl+Enter` | Start / stop the engine |
| `Ctrl+S` | Save the config (works while typing in a field) |
| `Ctrl+K` | Open the command palette |
| `1` – `4` | Control / Actions / Templates / Speed view |
| `Esc` | Cancel template crop or ROI draw mode |
| `Enter` (in the template name field) | Start a template capture |

Hotkeys are ignored while typing in an input.

## Speed hack (optional)

GameGuardian inside the emulator plus `tools/crk_speed.lua`:

```lua
gg.setRanges(gg.REGION_ANONYMOUS | gg.REGION_C_ALLOC | gg.REGION_C_BSS)
gg.setSpeed(2.5)
gg.toast("CRK speed 2.5x set")
```

2.5× is the sweet spot. Above 4× the server timers desync and runs are lost.
Leave it off in arena; the bot's own taps are what farm. The Speed view in the
dashboard has the same steps and a copy button.

## CLI

```
python -m crkwraith [--host 127.0.0.1] [--port 8791] [--home DIR]
                    [--demo] [--routine] [--autoconnect] [--no-browser]
                    [--desktop] [--web] [--background] [--no-tray]
                    [--profile NAME]
                    [--doctor] [--adb PATH] [--adb-port 16384] [--version]
```

| Flag | Effect |
|---|---|
| `--host` | Bind address (default `127.0.0.1`). |
| `--port` | Dashboard port (default `8791`). |
| `--home` | Folder holding `config/`, `templates/` and `profiles/` (default: repo root). |
| `--demo` | Synthetic device, no emulator. |
| `--routine` | Demo device with the full farm routine; seeds its templates and config on a fresh home. Implies demo. |
| `--autoconnect` | Try `127.0.0.1:16384` on startup. |
| `--no-browser` | Do not open the browser. |
| `--desktop` | Open the native desktop window (default when pywebview is installed). |
| `--web` | Serve the browser dashboard instead of the desktop window. |
| `--background` | Start the desktop window minimized (used by start with Windows). |
| `--no-tray` | Do not show the tray icon (desktop window only). |
| `--profile` | Load a saved profile from `<home>/profiles/` on startup, before `--autoconnect`. A name that fails to load logs an error and the server still starts (so you can pick another profile from the dashboard). |
| `--doctor` | Run diagnostics, print the report, exit — 1 when any row is `fail`, 0 otherwise. Never starts the server. The dashboard's Control → Doctor card runs the same sweep; in demo mode the emulator row is skipped. |
| `--adb` | Path to `adb.exe` for this run, overriding detection (sets `CRK_WRAITH_ADB`, so the doctor, the server and `--autoconnect` all use it). |
| `--adb-port` | MuMu adb port the doctor probes (default `16384`, instance 0 — `16384 + 32 × n`). |
| `--version` | Print `crk-wraith <version>` and exit. |

MuMu 12 instance ports: instance 0 → `16384`, 1 → `16416`, 2 → `16448`
(`16384 + 32 × n`). Type the port in the Device card and hit **Connect**. `adb`
is discovered from `CRK_WRAITH_ADB`, the MuMu install paths, then `PATH`.

## HTTP API

The dashboard is a thin client over a plain JSON API — usable from scripts too.

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Dashboard (`web/index.html`) |
| GET | `/assets/{asset}` | `style.css`, `app.js` from `web/` |
| GET | `/api/state` | Version, device, engine stats, templates, config (`no-store`) |
| GET | `/api/app` | Desktop app info: version, mode, data folder, saved window, autostart and the `desktop` block (tray state, toggles, hotkey line, keys another app owns, skipped update version) |
| GET | `/api/agent` | Repo agent summary from `.agent/memory.json`: `{hit_rate, wins, tries, per_kind, contexts, blocked, cycles, last, last_cycle, last_decision, report_line, memory_file}` (`no-store`); per-kind and per-context stats carry `confidence`; the sidebar line shows `report_line` |
| POST | `/api/app/autostart` | `{enabled}` — turn start with Windows on or off (HKCU Run value, no admin rights) → app info; 400 when Windows refuses it, 422 on a bad body |
| POST | `/api/app/settings` | `{close_to_tray?, notify_run_end?, notify_sound?, hotkeys?, on_top?, connect_on_start?, auto_backup?, skipped_version?}` — save the desktop settings to `config/app.json` and apply them → app info; 400 when nothing to change, 422 on a bad body |
| POST | `/api/app/open-folder` | Open the data folder in File Explorer → `{opened}`; 400 in demo mode or outside Windows |
| GET | `/api/adb` | Detected adb path and whether one was found |
| GET | `/api/update?check=false` | `{version, changelog, latest, update_available, url, checked, error, download_url, checksum_url, asset, size, digest, installer_url, installer_asset, installer_size, installer_digest, installer_checksum_url, via, skipped_version, skipped, updater}`; `check=true` asks GitHub `releases/latest` (4 s timeout, errors returned in `error`); the asset URLs, sizes and API digests come from the release assets, and when the API fails the releases page redirect supplies the tag |
| POST | `/api/update/apply` | Start the auto-update in the background (`updater.apply()`): `{ok, state, latest, message, error}`; progress shows in `GET /api/update` and `/api/state` `updater` |
| POST | `/api/device/connect` | `{ adb_path?, port? }` |
| POST | `/api/device/tap` | One manual tap from the dashboard: `{x, y, hold_ms?}` → `{ok, x, y, hold_ms}`; clamps to the screen, logs `manual tap (x, y)` at tap level; 400 when no device is connected or the engine is running (a manual pause lets it through), 502 on adb failure |
| POST | `/api/device/launch` | Open Cookie Run: Kingdom on the emulator (`adb shell monkey -p <require_package> -c android.intent.category.LAUNCHER 1`) → `{ok, package, detail}`; 400 with no device, 502 on adb failure |
| POST | `/api/device/restart` | Close Cookie Run: Kingdom and open it again (`am force-stop <require_package>` then the launcher intent) → `{ok, package, detail}`; logs `game restarted (<package>)`; 400 with no device, 502 on adb failure |
| POST | `/api/device/key` | Send one Android navigation key (`back` → `input keyevent 4`, `home` → `input keyevent 3`) with `{key}` → `{ok, key}`; logs `manual key back` / `manual key home` at tap level; 400 on a bad key, no device or a running engine, 502 on adb failure |
| POST | `/api/device/wake` | Wake the emulator screen and dismiss a lock screen with no PIN (`input keyevent 224` + `wm dismiss-keyguard`) → `{ok, awake}`; logs `screen woken`; 400 with no device, 502 on adb failure |
| POST | `/api/device/stayon` | Keep the emulator screen on while plugged in (`svc power stayon true` or `false`) with `{on}` → `{ok, stay_on}`; logs `keep screen on: on` / `keep screen on: off`; 400 with no device, 502 on adb failure |
| GET | `/api/mumu/instances` | MuMu instances from `MuMuManager.exe info -v all` → `{manager, instances[{index, name, port, running, android, main, state}], error, demo}`; demo returns three fake rows |
| GET | `/api/mumu/settings?index=N` | One MuMu instance's settings from `MuMuManager.exe setting -v N -a` → `{index, settings, checks[{key, label, where, on}], score, total, info{performance, cpu, memory, fps, resolution}, keptlive, prevent_sleep, error, demo, cap}`; 400 on a bad index, 422 on a bad query |
| POST | `/api/mumu/cpu` | Turn on low CPU tips for one MuMu instance (`setting -v N -k KEY -val true`) with `{index, keys?}` → `{index, settings, checks, score, total, info, error, demo, applied, failed, cap}`; 400 on a bad index or key, 422 on a bad body |
| POST | `/api/mumu/cap` | Limit one MuMu instance's CPU (`control -v N tool downcpu -c N`, 1–100) with `{index, percent}` → `{ok, index, percent}`; 400 on a bad index, 422 on a bad body |
| POST | `/api/mumu/window` | Show or hide one MuMu instance window (`control -v N show_window` / `hide_window`) with `{index, action}` → `{ok, index, action}`; logs `mumu: hiding instance N` / `mumu: showing instance N`; 400 on a bad index or action, 422 on a bad body |
| POST | `/api/mumu/tool` | Trigger one MuMu window tool (`control -v N tool func -n NAME`: `top_most`, `fullscreen`, `volume_mute`, `go_home`, `go_back`, `rotate`) with `{index, name}` → `{ok, index, tool}`; logs `mumu: tool <name> on instance N`; 400 on a bad index or tool, 422 on a bad body |
| POST | `/api/mumu/rename` | Rename one MuMu instance (`rename -v N -n NAME`) with `{index, name}` → `{ok, index, name}`; logs `mumu: renamed instance N to NAME`; 400 on a bad index or name, 422 on a bad body |
| POST | `/api/mumu/setting` | Write one safe MuMu setting (`setting -v N -k KEY -val VALUE`: `app_keptlive` or `prevent_sleep`, `true` or `false`) with `{index, key, value}` → `{ok, index, key, value}`; logs `mumu: set <key> to <value> for instance N`; 400 on a bad index, key or value (MuMu only saves settings while the instance is stopped — `key not writable` becomes `MuMu only saves settings while the instance is stopped — close it first`), 422 on a bad body |
| GET | `/api/mumu/app?index=N` | Check whether the game is running on one MuMu instance (`control -v N app info -pkg PKG`) → `{ok, index, package, state, error}` (`running`, `stopped`, `not_installed`); 400 on a bad index, 422 on a bad query |
| POST | `/api/mumu/app` | Launch or close the game on one MuMu instance (`control -v N app launch` / `app close -pkg PKG`) with `{index, action}` → `{ok, index, action, package, state}`; logs `mumu: launched <pkg> on instance N` / `mumu: closed <pkg> on instance N`; 400 on a bad index or action, 422 on a bad body |
| POST | `/api/mumu/windows` | Show or hide every MuMu window (`control -v all show_window` / `hide_window`) with `{action}` → `{ok, action}`; logs `mumu: hiding all instances` / `mumu: showing all instances`; 400 on a bad action, 422 on a bad body |
| POST | `/api/mumu/tile` | Move every running MuMu window into a grid (`control -v N layout_window -px X -py Y -sw W -sh H`) → `{ok, tiled, screen, windows[{index, name, col, row, x, y, w, h}], failed, warnings[{index, name, text}]}`; logs `mumu: tiled N window(s)` and `mumu: window size is not fixed on NAME — tiling can change the game resolution`; 400 when no instance is running or every layout fails |
| POST | `/api/mumu/start-all` | Start every MuMu instance (`control -v all launch`) → `{ok}`; logs `mumu: starting all instances`; 400 when MuMu refuses it |
| POST | `/api/mumu/launch` | Start one MuMu instance (`control -v N launch -pkg <require_package>`) with `{index}` → `{ok, index}`; 400 on a bad index or a failed start |
| POST | `/api/mumu/restart` | Restart one MuMu instance (`control -v N restart`) with `{index}` → `{ok, index}`; 400 on a bad index or a failed call |
| POST | `/api/mumu/shutdown` | Close one MuMu instance (`control -v N shutdown`) with `{index}` → `{ok, index}`; 400 on a bad index or a failed call |
| POST | `/api/device/swipe` | One manual swipe from the dashboard: `{x1, y1, x2, y2, ms?}` → `{ok, x1, y1, x2, y2, ms}`; clamps both points to the screen, `ms` 1–5000 (default 300), logs `manual swipe (x1, y1) -> (x2, y2) · N ms` at tap level; 400 when no device is connected or the engine is running, 502 on adb failure |
| GET | `/api/frame` | Current frame, JPEG |
| GET | `/api/stream` | MJPEG live feed |
| POST | `/api/probe` | `{"results": […]}` — score every action, no taps; each row carries `suggested` (score minus 0.05, or `null` when the score is under 0.5); 400 with no device |
| POST | `/api/engine/start` | `{ dry: bool }` |
| POST | `/api/engine/stop` | Stop and join |
| POST | `/api/engine/pause` | `{"paused": bool}` (default `true`) — hold the loop without stopping it, or resume → 200 engine JSON; 400 when no device is connected or the engine is not running |
| POST | `/api/engine/finish` | `{"on": bool}` (default `true`) — let this run end on its own, then stay stopped instead of auto-restarting (`on: false` cancels) → 200 engine JSON with `finishing`; 400 when no device is connected or the engine is not running |
| POST | `/api/engine/reset` | Zero the engine's counters in place, keep `running`/`dry`, forget cooldowns → 200 engine JSON; 400 when no device is connected |
| POST | `/api/routine/run` | Run one full routine pass: reset the scene when the device supports it, then start the engine → 200 engine JSON; 400 with a clear reason when the setup is not a routine (no stop template, no enabled actions, missing templates) or the engine is already running |
| POST | `/api/routine/all` | Run the routine on every running MuMu instance, one by one, in the background → routine_all status (`{running, total, done, current, current_name, current_port, results, error, started_at, finished_at}`); 400 when the setup is not a routine, the engine is already running, the batch is already running or no MuMu instance is running |
| POST | `/api/routine/all/stop` | Stop the all-instances routine batch and the engine it is running → routine_all status |
| POST | `/api/backup/save` | Save a backup zip in `<home>/backups/` now (prunes to `backup_keep`) → `{ok, name, bytes, removed, backup}`; logs `backup saved: backups/<name> (N KB)`; 400 when the zip cannot be written |
| GET | `/api/backups/{name}/download` | Download one saved backup zip → `application/zip` with `Content-Disposition: attachment; filename="<name>"`; 404 with `backup not found: <name>` for a missing or bad name |
| GET | `/api/backups/{name}/preview` | Preview one saved backup zip → `{ok, name, bytes, mtime, config, templates, macros, profiles, app_settings, history, schedule, changes}`; `templates` / `macros` / `profiles` carry `{count, names, new, replaces}` against this home, `changes` totals `{new, replaces}`; 404 with `backup not found: <name>` for a missing or bad name, 400 for a broken zip or bad config |
| POST | `/api/backups/import` | Save an uploaded backup zip in `<home>/backups/` after the restore checks (max 64 MB, max 1 MB config read) → `{ok, name, bytes, removed, backup}`; logs `backup imported: backups/<name> (N KB)`; 400 on `empty body`, `body is not a zip archive`, `not a CRK Wraith backup zip`, `config in the backup is invalid: …` or `backup zip is too big (max 64 MB)` |
| POST | `/api/webhook/test` | Send a test notification now (`{url?}`; blank uses the saved URL) → 200 `{ok, detail, url, status}`; delivery problems are `ok: false`, never a 500 |
| GET | `/api/macros` | `{macros: [{name, steps, updated}], macro: {playing, name, step, total, loop, loops, error, stopped, steps_done}}` |
| POST | `/api/macros` | Save a macro `{name, steps}` → `{macro: {name, steps}, macros}`; 400 on a bad step, an empty list or more than 100 steps |
| POST | `/api/macros/{name}/play` | Play a saved macro `{loops?, speed?}` (loops 1–50, speed 0.25–4x) → macro status; 400 when the engine is running, no device is connected, the macro is missing or another macro is playing |
| POST | `/api/macros/stop` | Stop the macro that is playing now → macro status |
| DELETE | `/api/macros/{name}` | Delete a saved macro → `{deleted, macros}`; 404 when missing |
| GET / PUT | `/api/config` | Read / validate + save config (400 on validation error) |
| GET | `/api/profiles` | `{"profiles": [...]}` — saved config presets |
| POST | `/api/profiles/{name}` | Snapshot the live config as a profile |
| POST | `/api/profiles/{name}/load` | Replace the live config with a profile → `{config, profiles}` |
| DELETE | `/api/profiles/{name}` | Delete a profile |
| GET | `/api/templates` | List templates with dimensions and mtime |
| GET | `/api/templates/check` | Score every saved template on the current frame: `{templates: [{name, score, ok, point}], confidence, count}`, best score first, same scaling/grayscale path as the engine; 400 with no device, 502 on adb |
| GET | `/api/templates/{name}` | Template PNG |
| POST | `/api/templates` | Upload `{ name, png }`, `png` is a base64 data URL; 4 MB guard |
| POST | `/api/templates/rename` | `{ old, new }` → `{ template, config, repinned, profiles_updated }`; repoints actions, `stop_template` and saved profiles; same-slug rename is a no-op with `repinned: false`; 400 on missing source or collision |
| DELETE | `/api/templates/{name}` | Delete; 404 when missing |
| GET | `/api/doctor` | `{ checks: [{name, status, detail, hint}], failures, ok }` — environment diagnostics; demo mode skips the emulator probe |
| GET | `/api/report/frames` | Saved stop frames newest first: `{frames: [{name, url, bytes, saved_at}], count, latest}` (`no-store`) |
| GET | `/api/report/frames/latest` | Newest stop frame PNG, `image/png`; 404 when none saved yet |
| GET | `/api/report/frames/{name}` | One saved stop frame PNG (name-checked against `stop-<stamp>.png`); 404 otherwise |
| GET | `/api/events?since=N` | Incremental log: `{ cursor, events }` |
| POST | `/api/history/annotate` | `{started_at, ended_at, tag, note}` → `{run}` (`no-store`); tag one of empty/`farm`/`arena`/`event`/`test`/`issue`, note ≤ 240 chars; 400 on invalid values, 404 when no finished run matches; empty tag and note clear it |
| GET | `/api/report` | Run report JSON (`no-store`): `generated_at`, `version`, `device`, `engine`, `actions[]`, `config`, `templates`; `?format=md` (or `markdown`) returns the markdown sheet as `text/markdown; charset=utf-8` with `Content-Disposition: attachment; filename="crk-report-<stamp>.md"` |

OpenAPI docs at `/api/docs`. The scheduler thread and the engine are stopped on
server shutdown by the FastAPI lifespan hook. `/api/state` also carries
`schedule{…}`, `today{date, runs, taps, failures}` and `stop_frames[]` (newest first). `GET /api/state` includes `engine.action_counts`
(`{name: fires}`), `engine.failures`, `engine.reconnects`, `engine.last_error`,
`engine.recoveries`, `engine.stop_kind` (`stop_template`, `idle_limit`, `max_runtime`,
`stuck_exhausted`, `failure_limit`, `manual`, `other` or empty), `engine.recent`
(last 12 steps with `gap_ms`), `engine.history` (finished runs, newest first;
includes failed runs with no ticks) and `device.last_error` (empty string when healthy).

## Layout

```
crk-wraith/
├─ crkwraith/
│  ├─ adb.py         MuMu adb bridge: connect, wm size, screencap (raw + PNG), dumpsys focus, input tap / swipe hold
│  ├─ matcher.py     _correlate / best_score / best_match / resize_template, flat-template fallback, ROI
│  ├─ config.py      ActionSpec + Config: validation, clamping, atomic save, default outline
│  ├─ templates.py   TemplateStore: PNGs on disk, rename, hot reload, scale cache, 4 MB payload guard
│  ├─ engine.py      FrameHub cache + Engine thread: focus gate, cooldown, jitter, stop conditions, stuck recovery, step timeline, run history, reset_stats, pause/resume
│  ├─ probe.py       probe_actions (score every action on one frame, suggested threshold) + check_templates (score every template, best first)
│  ├─ doctor.py      environment checks: python/deps, config, templates, adb, MuMuManager, emulator (skippable), capture ms, focus gate
│  ├─ state.py       AppState wiring (device, engine, config, templates, profiles, log, scheduler, webhook, stop frames, today summary), engine_reset, engine_pause, engine_run_routine, device_tap, rename_template, doctor + StateError
│  ├─ scheduler.py   pure clock helpers for the auto routine schedule (window, next eligible time)
│  ├─ webhook.py     compact event webhook payload/post/notifier with log-once failures
│  ├─ report.py      build_report / render_markdown: session report JSON and markdown sheet
│  ├─ server.py      FastAPI app, MJPEG stream, JSON API, lifespan shutdown
│  ├─ demo.py        Synthetic 1280×720 screen with scene transitions
│  ├─ events.py      Ring-buffer log
│  ├─ routine.py     RoutineDevice, routine config/templates and the end-to-end proof checks
│  ├─ desktop.py     native window: pywebview, ephemeral local server, window memory, window title state, taskbar progress, tray wiring, close to tray
│  ├─ tray.py        native Windows tray icon (state icons), tooltip and global hotkeys (Shell_NotifyIconW, RegisterHotKey)
│  ├─ app_settings.py config/app.json: close to tray, run end notify, hotkeys, always on top
│  ├─ autostart.py   start with Windows: one HKCU Run value, read-back check, memory backend for demo
│  ├─ window_state.py config/window.json: saved size, position and maximized
│  ├─ single_instance.py one window per PC: Windows mutex per data folder, pid lock fallback
│  ├─ agent.py       repo agent: observe, decide, act, learn, memory and the CLI (python -m crkwraith.agent)
│  └─ cli.py         argparse (--doctor, --adb, --demo, --routine, --profile, --no-tray …) + uvicorn
├─ agent.py          convenience shim: same as python -m crkwraith.agent
├─ .agent/           memory.json (repo agent memory, committed) · last-tests.json (gitignored)
├─ web/              index.html · style.css · app.js  (no build step)
├─ docs/             ARCHITECTURE.md · TEMPLATE_GUIDE.md
├─ presets/          crk-farm.json (starter outline) · crk-daily.json (scheduled daily loop) · crk-collect.json · crk-arena.json · crk-guild.json · SHA256SUMS.txt
├─ docs/renders/     dark 1920x1080 and 1366x768 renders (control, actions, rgb)
├─ tools/            crk_speed.lua, demo_server.py, seed_demo.py, routine_check.py, ui_check.py, render_dashboard.py
├─ start.ps1         Windows launcher: venv, install, run
├─ start.bat         double-click wrapper for start.ps1
├─ start-hidden.vbs  silent double-click launcher (pythonw, no console)
├─ templates/        your crops (*.png, gitignored)
├─ config/           crk_config.json (gitignored)
├─ profiles/         saved config profiles (<name>.json, gitignored)
├─ reports/          stop-frame snapshots (stop-*.png, newest 10, gitignored)
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the threading and data
flow, [docs/TEMPLATE_GUIDE.md](docs/TEMPLATE_GUIDE.md) for the crop workflow,
and [AGENTS.md](AGENTS.md) for the repository conventions.

## Tests

```pwsh
python -m pytest -q   # 1324 tests
```

1324 tests across eighty-two files:
| File | Tests | Covers |
|---|---|---|
| `tests/test_round1124.py` | 20 | gitattributes check pass, catches missing rule, catches missing file, ignores comment lines, fix adds rule and is dry-run safe and idempotent, fix creates missing file, fix multiple rules and keeps other lines, decide candidate and skip, real cycle fixes missing rule, exploration bonus grows for old kind evidence, flat for recent or missing kind evidence, flat for bad or missing timestamps, very old kind reaches max, context still uses context decay, decide uses decayed kind exploration, quiet cycle with 25 checks, real cycle quiet, committed memory, short what's new bullets, research note and docs |
| `tests/test_round1123.py` | 20 | CI deps check pass, catches missing runtime dep, catches missing dev dep in both jobs, catches missing ci and no jobs and no pip lines, ignores env-marked optional deps, fix adds missing dep and is dry-run safe and idempotent, fix multiple jobs, honest failure without ci or jobs or pip, pyproject errors, decide candidate and skip, real cycle fixes missing CI dep, kind decay flat for recent or missing, half-life decay, bad timestamps flat, old kind evidence moves rate toward prior, very old kind evidence falls back to prior, flat without history or bad history, decide uses decayed kind rate, real cycle quiet with 25 checks, committed memory and docs |
| `tests/test_round1122.py` | 20 | workflow timeouts check pass, one missing job timeout, all missing timeouts, missing workflows and no jobs, fix adds timeout and is dry-run safe and idempotent, fix multiple jobs and workflows, honest failure without workflows, decide candidate and skip, real cycle fixes missing timeout, exploration bonus grows for old context, flat for bad or missing timestamps, very old context reaches max, decide uses decayed exploration, docs links ignore inline code, fix docs links skips inline code and fixes a real link, real cycle quiet, quiet cycle with 25 checks, committed memory, short what's new bullets, research note and docs |
| `tests/test_round1121.py` | 20 | context decay flat for recent or missing, context decay uses half-life, context decay bad timestamps flat, old context gets less weight in rate, very old context falls back toward kind rate, decide uses time-aware context rate, workflow hardening check pass, catches unpinned action, catches missing permissions, catches pull_request_target, catches missing timeout, catches missing workflows, allows local actions, ignores commented uses, check only, real cycle quiet on clean copy, quiet cycle with 25 checks, committed memory, short what's new bullets, research note and docs |
| `tests/test_round1120.py` | 20 | context-aware exploration uses context tries, fallback to kind tries, rare context beats tried context, decide uses context explore, changelog notes check pass, catches missing link, catches missing section, fix inserts link and keeps other lines, dry-run safe, honest failure without changelog, honest failure without notes, honest failure when section missing, idempotency, multiple sections, decide candidate, real cycle fixes drift, quiet cycle with 25 checks, committed memory, short what's new bullets, research note and docs |
| `tests/test_round1119.py` | 20 | recency weights flat for short span, half-life decay for old rows, bad timestamps fall back flat, recent rate uses half-life decay, rate rises with new wins, recency weight boosts streak with time decay, recent rate uses last five rows, stale rows check pass, stale rows check catches extra rows, fix removes only stale rows, dry-run safe, honest failure without README, idempotency, multiple stale rows, decide candidate, real cycle fixes stale row, quiet cycle with 25 checks, committed memory, short what's new bullets, research note and docs |
| `tests/test_round1118.py` | 20 | exploration bonus zero on empty memory, untried higher than tried, bounded value, priority fields, decide order, cycle exploration choice, dry-run exploration, agents layout check pass, missing module, fix action adds rows, honest failure, idempotency, dry-run, new candidate, real cycle fixing new drift, quiet cycle with 25 checks, committed memory, short what's new bullets, research note and docs |
| `tests/test_round1117.py` | 20 | proven pair block threshold, fresh pair threshold, what's new check pass, mismatch and missing section, sync_whats_new repair and idempotency, docs links check and repair, honest failure, saved inventory reuse and invalidation, new candidates, real cycle fixing new drift, quiet cycle with 25 checks, committed memory, short what's new bullets, research note and docs, external link skipping |
| `tests/test_round1116.py` | 20 | adaptive recency weight, dependency parsing, requirements check clean, missing, mismatch and optional mismatch, fix_requirements action and idempotency, agent docs check and fix for README section, missing CLI needle, dashboard line and honest failure, saved smoke reuse and invalidation, observe saving smoke, decide new candidates, real cycle fixing new drift, quiet cycle with 25 checks, agent route fields, committed memory, short what's new bullets, research note and docs |
| `tests/test_round1115.py` | 20 | context-aware rates, failure streak reset, recency weighting, cooldown before retry, lower-ranked exploration, status confidence, gitignore check and action, memory health and compact action, changelog style check, observation timing and summary, optional memory fields, cycles on quiet runs, CLI skip-tests, real cycle with new drift, agent route fields, committed memory, short what's new bullets, research note and docs |
| `tests/test_round1114.py` | 20 | initial rate 0.5 and score formula, real decision rules, learning changes the choice, block after two failures, success clears a block, blocked candidates skipped, memory persistence, dry-run writes nothing, bad memory repair with archive, every real action idempotent, real cycle on a repo copy, real repo signals, English check, CLI commands, status and report line, committed memory valid, agent route and UI hooks, ui_check coverage, short what's new bullets, research note and docs |
| `tests/test_round1113.py` | 11 | full summary, new vs replace against the current home, a partial zip with history and schedule, bad names and bad zips, the member read caps and bad extras, the home left untouched, the preview route with 404 and 400, UI hooks, ui_check coverage, short what's new bullets, research note and docs |
| `tests/test_round1112.py` | 10 | read a saved zip, import and restore it, bad payloads, the 64 MB size cap, the 1 MB config read cap, pruning on import, the download and import routes, UI hooks, ui_check coverage, short what's new bullets, research note and docs |
| `tests/test_round1111.py` | 8 | keep choices, normalise, save and load, pruning to 3 and 10, the settings clean, the API round trip, the App card wiring and the docs |
| `tests/test_round1110.py` | 12 | backup info items, backup_path name checks, restore of config, macros, profiles and app settings, missing and bad names, bad zip payloads, delete, the /api/backups routes, the /api/restore errors, UI hooks, ui_check coverage, research note and docs |
| `tests/test_round1109.py` | 29 | tool_func with go_home / go_back / rotate, window_fixed, demo settings window size, mumu_tool new names, tile warnings (real and demo), routine_all rows, setup and instance checks, the demo batch, the real batch with connect / run / wait, skipping connect on the same port, a failed instance, stop, the routes, write_backup keeping five, the daily tick, close backup, app info backup fields, the auto_backup setting and route, save backup route, backup zip files, UI hooks, ui_check coverage, research note and docs |
| `tests/test_round1108.py` | 18 | uninstall_dir, manager_in, find_manager with registry and default folders, registry_dirs with a fake winreg, adb candidates and adb beside the manager, the doctor row, setting_error, set_setting and launch_all, demo and real mumu_start_all, the locked setting message in mumu_fix_cpu and mumu_setting, the backup zip with macros, profiles and app.json, restore of macros, profiles and app settings, restore skipping bad files, the start-all route, UI hooks, ui_check coverage, research note and docs |
| `tests/test_round1107.py` | 18 | tile_rects grids and centering, layout_window / window_all / app_control args and errors, screen_size fallback and DPI scaling, demo and real mumu_tile with logs and failures, demo and real mumu_window_all, demo and real mumu_app with logs and failures, the webhook payload fields and embed colours, runtime_text, is_ntfy_url and webhook_request, FrameHub.wake_if_asleep, the engine waking a sleeping screen, wake_on_start off and dry runs not waking, waking before a blind recovery tap, the tile / windows / app routes with 400 and 422, UI hooks, ui_check coverage, research note and docs |
| `tests/test_round1106.py` | 16 | clean_name and rename_instance args and errors, demo and real mumu_rename with logs and failures, parse_app_state and app_state args and errors, demo and real mumu_app_state, keptlive and prevent_sleep helpers and low_cpu_report, demo settings and demo instance names, demo and real mumu_setting with logs and failures, the rename / setting / app routes with 400 and 422, the game update notice with snapshot and repeat reads, demo connect with and without a previous version, UI hooks, ui_check coverage, research note and docs |
| `tests/test_round1105.py` | 20 | wake args and errors, wakefulness and screen_on parsing, stay_on read and write, the demo device screen methods, demo and real device_wake and device_stay_on with logs and failures, the wake and stayon routes with 400 and 422, the wake_on_start config round trip, engine start waking an asleep screen, skipping when awake or off, a wake failure not blocking the start, tool_func args and errors, demo and real mumu_tool with logs and failures, the tool route, the doctor screen and game rows, UI hooks, ui_check coverage, research note and docs |
| `tests/test_round1104.py` | 14 | window_action args and errors, demo and real mumu_window with logs and failures, the window route with 400 and 422, package_version parsing and errors, the demo device version, connect reading the version, the snapshot field, the restart refresh, the cpu cap memory and clear, UI hooks, eighteen dailies with the Cookie Alliance row, ui_check coverage, research note and docs |
| `tests/test_round1103.py` | 17 | set_setting args and errors, cap_cpu args, clamping and errors, the low CPU key list, demo and real mumu_fix_cpu with logs and failures, the cpu route with 400 and 422, demo and real mumu_cap_cpu, the cap route, Device.restart_game args and errors, the demo device restart, demo and real device_restart_game paths, the restart route with 400 and 502, UI hooks, ui_check coverage, research note and docs |
| `tests/test_round1102.py` | 16 | settings JSON and line parsing, read_settings args and errors, the low CPU report checks and info, demo settings, demo and real mumu_settings with logs, the settings route with 400 and 422, Device.keyevent args and errors, the demo device keys, device_key demo with logs and refusals, the key route, UI hooks, eighteen dailies with the Kingdom Pass row, ui_check coverage, the render script low CPU check, research note and docs |
| `tests/test_round1101.py` | 13 | control_instance args, timeout and errors, demo instances with started and closed sets, demo restart/shutdown/launch state and logs, real restart/shutdown calls and failures, the two routes with 400 and 422, check_mumu ok and warn, run_checks including the mumu row, UI hooks, the four weekly items and KST week math, ui_check coverage, the render script ticking weeklies, research note and docs |
| `tests/test_round1100.py` | 18 | window title and match helpers, find_window skipping the tray class (fake rows and two hidden real windows on Windows), wake_window without a window, engine flags and the title loop, the title loop waiting for the window, tray state icon names and paths, valid ICO headers for the three icons, the icon script hooks, _sync_icon swapping and destroying icons, keeping the old icon on failure, refresh_tooltip syncing the icon, desktop title thread wiring, UI hooks, sixteen dailies, ui_check coverage, render script hooks, research note and docs |
| `tests/test_round199.py` | 18 | MuMu info parsing, manager lookup, list/launch args and errors, demo and real state rows with logs, routes, port preference, auto connect retries, CLI retries, tray next run text, taskbar progress state, the COM object on Windows, the taskbar spec and loop, desktop next run and taskbar wiring, UI hooks, ui_check coverage, research note and docs |
| `tests/test_round198.py` | 14 | tray finish menu/tooltip/hotkey/handlers, desktop finish toggle, schedule profile config round trip, schedule tick loads the profile and keeps schedule settings, missing and blank profile, connect on start setting/route/auto_connect/cli hook, UI hooks, ui_check coverage, research note and docs |
| `tests/test_round197.py` | 15 | finish toggle/cancel/wait/stop-after-run/start-clear, full auto finish after the pass and keeps going after a hand stop, finish with no engine or an idle engine, state flag round trip, finish route, transport button hooks, hidden preview sleep hooks, recapture card hooks, ui_check coverage, research note and docs |
| `tests/test_round196.py` | 20 | config round trip and clamp for `start_delay_s` / `launch_on_start`, engine start countdown and stop cancel, launch on start on/off/failure, routine launch, app settings sound and skipped version, `set_app_settings` skip/unskip/sound, `/api/update` skipped flags, updater auto loop skipping and installing, routine hotkey and tooltip today, hotkey dispatch, desktop sound beep and demo silence, desktop engine state today/goal, UI hooks, ui_check coverage, research note and docs |
| `tests/test_round195.py` | 14 | `Device.launch_game` shell args, demo launch, `/api/device/launch` 200/400/502 and log line, `require_package` used, tray menu routine item, tray handlers, desktop tray run routine once and failure log, start with Windows hides on shown, what's new and get started UI hooks, ui_check coverage, render script, research note, version and docs |
| `tests/test_round194.py` | 20 | app settings defaults/normalise/round-trip, tray menu/tooltip/notify helpers, Win32 struct sizes and icon, tray start off Windows, window control show/hide/on top/quit, `/api/app` desktop block, `/api/app/settings` 200/400/422 and log lines, settings applied to window and tray, `/api/app/open-folder` demo 400 and Windows open, desktop tray wiring (open, start, pause, stop), close to tray cancels the close and quit destroys, closing without tray or setting, run end notify only when hidden and only for run end events, tray skipped in demo and with `--no-tray`, CLI `--no-tray`, arena and guild presets, App card UI hooks, ui_check coverage, research note, version and docs |
| `tests/test_round193.py` | 20 | autostart command for exe and source, memory backend, fail-closed writes, window state defaults/clamp/round-trip/corrupt file, single-instance file lock and Windows mutex, desktop restores and saves window state through events, second launch wakes the window, startup error log and box, desktop main reports errors and honors `--web`, CLI desktop default and flags, `/api/app` and `/api/app/autostart` 200/400/422 and log lines, App card UI hooks, sixteen dailies, today goal bar shows 1% for small progress, collect preset, icon and build hooks, ui_check coverage, research note, version and docs |
| `tests/test_round192.py` | 16 | `stop_at_daily_goal` config, `stop_kind` mapping, engine stops at the goal with the `stopped` event, toggle off / below goal / broken taps callable keep running, state wires `taps_today`, engine delete one run keeps the others and the journal, state delete route 200/404/422 and log line, delete UI hooks, reset countdown hooks, sixteen items with wafflephone, workshop, fountain, balloon, bounties, super bounties and wishes, `/` shortcut and Esc clear, `_goal_tick` sends once without the dashboard, stop at goal UI hooks, ui_check coverage, research note, version and docs |
| `tests/test_round191.py` | 13 | game reset daily checklist (00:00 KST / 15:00 UTC, local reset time, sixteen items with friend gifts, wafflephone, workshop, fountain, balloon, bounties and wishes), log search hooks and CSS layer, `daily_goal` webhook config/payload/once-per-day/restart/subscription, today summary keys unchanged, daily goal UI hooks and toast, ui_check coverage, research note, version and docs |
| `tests/test_round190.py` | 11 | 1.90.0 CSS layer hooks, no banned effects, every `var()` defined, old variable aliases, laptop and phone rules, state and motion rules, render script fixes, ui_check hooks, research note, version and docs |
| `tests/test_round189.py` | 16 | swipe: manual swipe clamp/log/refusals/route errors, `Device.swipe` shell args, `FrameHub.swipe` fallback, action swipe config round-trip and clamp, engine fires a swipe instead of a tap, probe swipe target; macros: store round-trip and validation, `run_macro` taps/swipes/delays/loops/speed/stop/error, routes save/play/stop/delete, play refused while the engine runs; UI hooks, dead full auto check gone, version and docs |
| `tests/test_round188.py` | 9 | parallel port scan: speed with a slow fake adb, port order when a later port answers first, a timed-out port skipped, empty port list, worker cap, dead `swap_program` and `/api/update/download` gone, scan hint time hooks, version and docs |
| `tests/test_ui_refresh.py` | 11 | UI refresh hooks: dark colour-scheme meta and skip link, transport bar ids and state helpers, cookie-ghost brand mark, nav badges and `aria-current`, focus rings and skip-link styles, no gradients or glows, six named settings sections with sticky table header and save bar, template usage badges, live log counts and progress bars, `aria-live` regions and icon labels, ui_check coverage |
| `tests/test_round187.py` | 9 | tap the live screen: manual tap clamp/scene/log, engine-running and no-device refusals, hold press and tap fallback, route 200/400/422/502, threshold suggestions, probe `suggested`, crop from a stop frame saved and matched, UI hooks, version and docs |
| `tests/test_round185.py` | 8 | rounds this session: session label clamps, settings text session line, driver status reports the limit, plan stops after the session limit, config round-trip and clamp, live sync on `set_config` keeping an explicit start override, `/api/fullauto/start` without body uses the saved limit, Auto card field and toggle pins, version 1.85.0 |
| `tests/test_round186.py` | 29 | auto-update: release asset `size` and `digest`, `parse_digest` and allowed URLs, asset choice for frozen and source, zip version/files/path checks, installer `MZ` check, download digest/size/cap/URL checks, source and frozen `download_update`, source swap keeps data/.venv/.git, swap rollback, restore, helper flow and rollback, pending marker boot reconcile, pid helpers, helper main, updater install/busy/error/boot/apply/auto loop, server endpoints, UI hooks, release workflows, CLI/desktop hooks, version and docs |
| `tests/test_round184.py` | 7 | this week cell: week text with all parts, singular and partial parts, empty and junk, ISO week rollover on the plan, driver keeps week counters across days and exposes `week_report`, Auto card cell and version pin 1.84.0, update reads keep the newest answer |
| `tests/test_round183.py` | 5 | copy settings in the Auto card: summary with switches and today's budget, unlimited and done, junk clamping, driver status carries `settings_report`, button and handler |
| `tests/test_round176.py` | 9 | full auto plan order and repeat, bounded rounds, driver start / wait / next, device wait and error retry, stop, state persistence and boot resume, API routes, web toggle |
| `tests/test_round176b.py` | 13 | desktop defaults and ephemeral port, no browser in the desktop path, data home and seed rules, installer contract (English, per-user, keeps data), build scripts and release workflow |
| `tests/test_round175.py` | 6 | run clock helpers (24 hour buckets, empty state, peak pick, labels), strip markup and mount order, motion contract, ui_check coverage, version and bundled changelog |
| `tests/test_round174.py` | 9 | automatic update check hooks (open, 10 min, focus, visibility), focus throttle, cache reuse / TTL / failure paths, local-only daily checklist helpers, sixteen items, date reset, accessibility and motion contract, bundled changelog starts with 1.74.0 |
| `tests/test_adb.py` | 29 | raw `screencap` decoder (12/16-byte headers, RGBA → BGR, size guards, truncated payloads); `Device.connect` messages for refused port, missing adb, non-device state and get-state failure; capture reconnect and both failure branches; empty / undecodable / raw-fallback screencap; tap clamping and tap error text; parallel port scan rows, order and timeouts |
| `tests/test_changelog.py` | 13 | version comparison, changelog parsing and limits, bundled fallback, `update_info` without network, newer / same-version / error replies, GitHub payload and network-error paths |
| `tests/test_config.py` | 90 | name slug, clamping, tap parsing, ROI validation, package validation, round-trip, atomic save, legacy configs, `post_tap_ms` clamp, `stop_template` slug, `require_gone` round-trip, `tap_all` round-trip, legacy default and string booleans, `confirm_ticks` legacy default, 1–10 clamp, JSON and disk round-trip, `match_grayscale` legacy default, string booleans and round-trip, retry defaults, retry disk round-trip, retry clamps, `retry_max_ms` raised to the base, `reconnect_after` `0` surviving the pipeline, missing/null falling back to 3, numeric strings, pre-1.7 configs on defaults, `max_fires` defaults / null / bool / numeric string / clamp / round-trip / legacy-zero, `gate_template` defaults / null / empty-string → `None`, slug normalisation, JSON and disk round-trip, legacy action loading with `None`, `auto_restart` defaults and `to_json`, missing/null keys falling back to `false` / `0`, string booleans and numeric strings, `0..3600` clamp, JSON and disk round-trip, pre-1.15 configs loading with auto-restart off |
| `tests/test_doctor.py` | 29 | python and dependency rows, missing/valid/corrupt config, missing and present template refs, adb detection and explicit paths, a connect failure as a `fail` row instead of a crash, happy path, wrong-package and right-package focus rows, `run_checks` clean and with no adb, `probe_device=False` never constructing a `Device` while the adb row still passes, `probe_device=True` probing the emulator, report formatting with `-> hint` lines, `has_failures` on `fail` rows only, frozen `Check`, CLI parser accepts `--doctor` / `--adb` / `--adb-port` / `--profile` (and defaults `profile` to `None`), `main --doctor` exits 1 and reports the adb port |
| `tests/test_engine.py` | 102 | every tap path plus dry run, cooldown, fixed tap, missing template, ROI, tap/tick jitter, focus gate, max runtime, idle limit, cooldown-vs-idle, stats JSON, stop template hit/miss/missing, post-tap wait, `require_gone` hold and re-arm, `tap_all` batch/cooldown/`require_gone`/offset and best-only when off, `confirm_ticks` first-tap delay, streak reset on miss and on fire, `require_gone` after confirmation, matched-but-confirming not idle, grayscale match on a colour template, grayscale colour-blindness on a hue-swapped screen, single grayscale match at the expected centre, flaky device recovering after two failures, `reconnect_after` calling `connect()`, `reconnect_after` 0 never reconnecting and a device without `connect`, waits growing between failed ticks, stats JSON exposing `failures`/`reconnects`/`last_error`, per-action fire counters, `reset_stats` when idle (counters zeroed, `running`/`dry` kept), `reset_stats` while running (cooldowns forgotten, the loop keeps tapping), `reset_stats` after a failed tick (clears `last_error`/`failures`, then recovers), pause on an idle engine as a no-op, manual pause skipping capture and taps with resume restoring the loop, resume when not paused returning `False` and logging nothing, stopping while paused clearing the flag, pause twice logging once, `reset_stats` keeping the hold, pause after stop returning `False`, `max_runtime_s` still stopping a paused engine, `max_fires` capping at 2 with one park line while an uncapped second action keeps firing, a parked action counting as idle → idle stop, `reset_stats()` re-arming the cap, a visible gate letting the action fire, a closed gate blocking it until the gate appears mid-run, a missing gate PNG skipping the action with one warning and landing in `stats.missing`, a closed gate resetting the confirmation streak (`confirm_ticks=2`, tap on the third capture), a flickering gate never firing, a closed gate counting as idle → idle stop, two actions sharing one gate both firing, only the action whose gate is visible firing, idle-limit auto-restart keeping the run alive and tapping once the button returns, max-runtime auto-restart resetting `started_at` and uptime, stop-template auto-restart logging and tapping after the dialog clears, `stop()` during a 5 s restart wait returning in under a second with the reason kept, `auto_restart=False` regression guards, a restart paying a tick period without spinning and `max_fires` re-armed after a restart for both stop sites |
| `tests/test_frames.py` | 15 | stop frame PNG write, newest-10 prune, same-millisecond suffix, `save_stop_frame` toggle and None guard, `/api/report/frames` list / latest / by-name endpoints, name checks and traversal rejection, report JSON and markdown (`last stop frame`, `## Stop frames`), routine stop saving one 1280×720 frame while manual Stop saves none, today summary (history + live run, yesterday excluded, midnight crossing), snapshot defaults |
| `tests/test_matcher.py` | 22 | patch + centre, threshold, ROI geometry and clipping, oversized templates, flat-template fallback, resize, `all_matches` ordering, NMS suppression, limit cap, threshold cut, ROI window, degenerate inputs |
| `tests/test_recovery_scenes.py` | 9 | demo scenes render and return home, `resume_scene`, backoff config defaults/round-trip/clamps, doubling/cap/exhaustion, popup + disconnect trap recovery with backoff reset, quiet battle, Stop cutting a 5 s wait, mail template isolation |
| `tests/test_presets.py` | 6 | `presets/crk-farm.json` validates, 13 unique actions, expected fields (focus gate, jitter, `post_tap_ms`, `confirm_ticks`, `require_gone`, `tap_all`), every action loading with `max_fires == 0`, `start.ps1` and `start.bat` present |
| `tests/test_probe.py` | 12 | probe rows (including `suggested`), ROI, threshold boundary, API probe on the demo frame, 400 without a device, `hits` for `tap_all` (count, `tap` override ignored, offset on every hit), normal hit (1 hit, override honoured), miss/missing (0 hits, null point), grayscale probe on luminance only, `check_templates` sorting/point/threshold/grayscale/empty store |
| `tests/test_profiles.py` | 35 | profile state round-trip, name sanitization, punctuation-only names rejected, `snapshot()` profile list, unknown/corrupt profile errors leave the live config untouched, delete, full HTTP lifecycle over `GET/POST/DELETE /api/profiles`, `rename_template` repointing actions and `stop_template` and saving to disk, an unreferenced rename leaving the config file untouched with `repinned` false, a missing template raising `StateError`, saved profiles rewritten on rename, a same-slug rename leaving the config byte-identical with `repinned` false, `paused_manual` in the snapshot round-trip, `engine_reset()` returning the engine JSON, `engine_reset()` raising `StateError("no device connected")` with no engine, `POST /api/engine/reset` 200 with zeroed counters, `engine_pause()` round-trip on the demo engine, `engine_pause()` raising `StateError("no device connected")` without one, `engine_reset()` logging the `session reset (counters zeroed)` marker, `template_references()` and `delete_template()` reporting and warning on dangling action/gate/stop references |
| `tests/test_health.py` | 6 | frame-free template health: stored vs referenced, missing and unused names, duplicate PNG content by SHA-256, `GET /api/templates/health`, template quality flags (flat/blurry/tiny/large/empty) |
| `tests/test_launchers.py` | 1 | `start-hidden.vbs` runs pythonw hidden and forwards arguments |
| `tests/test_release.py` | 3 | release workflow on `v*.*.*` tags (tag must match `__init__.py`, `contents: write`, ezurinho-created release via `gh release view`/`upload`, no `gh release create`), zip member list covers the runnable app and excludes `__pycache__`/`.pyc`, current version has a CHANGELOG section |
| `tests/test_report.py` | 32 | `build_report` fires/parked/missing engine/`generated_at`/config subset; `render_markdown` header and engine/actions/config sections, pipe escaping, `-` cells, parked `yes`, `No actions configured.`, all 14 engine rows, paused and idle state; `AppState` demo report; HTTP JSON and `?format=md` plus the `markdown` / `MARKDOWN` / `MD` variants ; `compare_latest_vs_average()` better/worse/same/junk cases, `/api/history/vs-average` endpoint and no-store header, and the dashboard hooks for the latest-vs-average card |
| `tests/test_schedule.py` | 21 | clock helpers (day, overnight, half-open, `seconds_to_window`, `next_eligible_at`), fake-clock scheduler (due now → running → interval after finish → second run, off clears the timer, Stop resets the interval, window holds an overdue run until it opens, window blocks outside hours, blocked routine retries in 30 s and warns once, enabling while running arms after it ends), and the real routine over HTTP with `TestClient` (toggle via `PUT /api/config`, history archived, next run armed at 300 s, today 1 run / 19 taps, stop frame saved and served) |
| `tests/test_server.py` | 30 | demo device, assets, frame, template lifecycle, config validation, demo autoplay, events cursor, stop conditions end to end, `/api/update` with and without `check`, `POST /api/templates/rename` 200 with the repinned config, rename 400 for a missing source and a colliding name, `GET /api/doctor` in demo mode (rows, `failures`, `ok`, no `emulator` row, no bogus `demo` adb path), `POST /api/engine/pause` round-trip and 400 while idle, `/api/templates/check` scoring and empty/400 paths, config round-trip of `max_failures`/`recover_taps`/`settle_ms` |
| `tests/test_routine.py` | 14 | routine config validation and `post_tap_ms > tick_ms`, quiet/stuck fields, mail actions, distinct template crops, the RoutineDevice scene machine and reset, the popup + mail walk, first-start auto-seed, the two-round run end to end (19 taps, tap order, `tap_all` batch, confirm gate, lag + `require_gone`, popup recovery, mail claim/close, post-tap gaps, stop-template reason, transitions, recent steps), recovery exhaustion with a wrong point, mail disabled, `require_gone` off double-tapping the lagged frame, `validate_routine` rejections, parser accepts `--routine`, the routine over the HTTP API, and `POST /api/routine/run` twice plus its 400 guards |
| `tests/test_templates.py` | 12 | save/list/scale/delete, data URL round-trip, bad payloads, external file edits, rename preserving PNG bytes and the listing, same-name rename returning info, same-name rename of a missing template, missing source, collision keeping both files, sanitization of both names, noise crop staying readable |
| `tests/test_history_md.py` | 7 | history export as Markdown: header, rows, empty state, escaping |
| `tests/test_history_pins.py` | 6 | pinned runs: pin/unpin, cap, `pinned first` sort, count, storage |
| `tests/test_history_shown_stats.py` | 6 | shown stats strip: shown, success rate, avg time, avg taps, top tag, pinned |
| `tests/test_history_streak.py` | 6 | clean streak strip: current and best streak, last 24 ticks, clean / stopped / failed, 180 ms + reduced motion |
| `tests/test_event_average.py` | 8 | event card states and window math, config round trip, snapshot event block, run vs average helpers, card order, 180 ms + reduced motion, update asset and checksum links |
| `tests/test_watchtime.py` | 6 | watch time card: today and week clean time from the finished runs, format, empty state, 180 ms bar + reduced motion |
| `tests/test_history_tag_filter.py` | 5 | tag filter chips, counts, combined with search and sort |
| `tests/test_humanize.py` | 8 | human tap delay: bounded spread, occasional longer pause, seeded determinism |
| `tests/test_webhook.py` | 10 | payload shape and 1800-char cap; loopback HTTP stub delivery (path, headers, JSON body, 200/500, refused connection); notifier subscription, background delivery and log-once failure throttle; `test()` validation; engine events `started` / `stopped` / `failure_limit` / `auto_restart` (no `stopped` on auto-restart) plus the last colour frame passed to the stop-frame callback; `POST /api/webhook/test` with saved-URL fallback and failure replies; state delivery of configured events |
| `tests/test_history_bests.py` | 6 | personal bests strip under the clean streak strip |
| `tests/test_round177.py` | 17 | autonomous top bot (attach without relaunch, game wait, lost window, daily budget, decision history), Auto card in Simple and Advanced, and the update e2e (download, SHA-256, restart keeping user data) |
| `tests/test_round178.py` | 5 | updater picks the installer and the right checksum file by name |
| `tests/test_round179.py` | 6 | day stats in the Auto card: time today, sessions and last stop on the Auto card, credit_time with a 30 s gap cap, the day file |
| `tests/test_round180.py` | 5 | copy day report in the Auto card: a plain-text summary of today's auto day on the clipboard |
| `tests/test_round181.py` | 5 | export day in the Auto card: a CSV of today's auto decisions (day, time, state, scene, rounds) |
| `tests/test_round182.py` | 5 | left today in the Auto card: rounds left in the daily budget and an estimate of the time to finish |

### Headless browser checks and renders

```pwsh
python tools/routine_check.py      # full farm routine through the real engine, no window
python tools/ui_check.py          # 478 end-to-end checks in headless Chromium, no window
python tools/render_dashboard.py  # writes docs/renders/*.png at 1920x1080, 1440x900, 1366x768, 1280x800 and 390x844
```

Both start a throwaway `--demo` server on a free port in a temp folder, seed the
four demo templates, drive the real page with Playwright and stop the server
before exiting. `tools/ui_check.py` clicks every control: probe, start, stop,
Ctrl+Enter, view keys, add action, duplicate-name error, save, export, import,
reset, grayscale toggle, profile save/load/delete, template delete, connect
error toast, RGB toggle (hue changes over time, fixed under reduce-motion,
survives reload), update panel (changelog, newer release, error reply, Esc,
outside click), log export and the MJPEG feed. The refresh checks cover the skip link, the transport bar state and note while idle / running / paused / stopped, the engine card sentence, nav counts and `aria-current`, template usage badges, the daily and goal progress bars, log filter counts, the actions summary and the focus-ring rule. The reset check hits
`#btnResetStats` while the demo engine is running and confirms ticks dropped
while `running` stayed true; the reorder checks confirm `↑` is disabled on the
first row and `↓` on the last, and that a move-up saved through **save**
changes the stored action order. The pause checks confirm `#btnPause` is
disabled while idle, that clicking it flips the pill to `paused`, marks
`engine.paused` true with `running` still true and toasts `engine paused`, that
the second click resumes, that stopping after it stops the engine, and that
`#btnLogCopy` puts the formatted event text on the clipboard. The `max_fires`
checks confirm the `max` header column and the new row's `.a-max` defaulting to
`0`, and that typing `2` and saving writes `max_fires: 2` to the config; the
reset marker `session reset (counters zeroed)` is confirmed in the Log card. The
report checks confirm `#btnReport` sits in the Log card, that clicking it downloads
a `crk-report-*.md` file carrying the header and the Engine/Actions/Config sections,
that it toasts `report saved`, and that `GET /api/report` returns `engine` and an
`actions` list. The gate checks confirm the `gate` header sits right after
`template`, that a new row's `.a-gate` select renders `(none)`, that the select
lists `(none)` plus every template, that clearing a gate empties the row, that
saving writes `gate_template: "replay"` and clearing it writes `null`, and that
the header count is 14 with a `settle ms` column whose new row starts at `0` and
saves `settle_ms: 150`. The auto-restart checks confirm `#cfgAutoRestart` exists and
starts unchecked, that `#cfgAutoRestartWait` starts at `0` with `min=0` / `max=3600`
/ `step=1`, that toggling it on and typing `15` then saving writes
`auto_restart: true` / `auto_restart_wait_s: 15`, that the saved pair round-trips
back into the two inputs, and that toggling off with `0` and saving writes
`false` / `0`. The retry-cap and recovery checks fill `#cfgMaxFailures` `3` and
`#cfgRecoverTaps` `1120,640; 1090,620`, save, read both back from `/api/config` and
the inputs, then clear them. The routine dashboard section clicks **check templates**
and confirms one scored row per saved template sorted best first with `ok` / `below`
pills and a bar, and after the run it checks `stop_kind: stop_template`, the scene
timing bars in ms, and the Log card filters (tap keeps tap lines and hides info,
all shows both again).
The scheduler, frame and webhook checks confirm the three today cells and their lowercase labels, that saving the schedule/window/webhook fields and toggling an event round-trips through `/api/config` and the inputs, that **send test** posts the draft URL and shows both `webhook test ok` and `webhook test failed: …` toasts with the status line, that the Routine card **auto** toggle turns `schedule_enabled` off, and that the routine stop frame thumbnail loads from `/api/report/frames/latest` while the frames list and latest PNG endpoints respond. CI runs it in the `ui` job.

## Repo agent

This repo has one small autonomous agent. It has no LLM and is not a chatbot.
It runs the same loop as the other ezurinho repos:

1. **Observe**: read the version lines, `pyproject.toml`, `requirements.txt`
   against the pyproject dependencies, the README and AGENTS test counts and
   test table (including stale rows for missing test files), the docs index,
   the CHANGELOG research note links, the preset checksums, the English check, the
   memory file, the dependencies, the CI workflows and their action pins,
   permissions and timeouts, the workflow job timeouts, the CI dependency
   installs against `pyproject.toml`, `.gitignore`, `.gitattributes`, the
   changelog style, the README what's new bullets against `CHANGELOG.md`,
   local markdown links (inline code spans are ignored), the AGENTS layout
   table and a smoke test run (`--tests` runs the full pytest
   suite once, `--skip-tests` skips pytest for a fast cycle). A saved test
   inventory in `.agent/last-tests.json` is reused when the test fingerprint
   matches, and a passing smoke run is reused for six hours. Observation also
   reports `elapsed_ms`, the git head, the inventory source and a check summary.
2. **Decide**: score the real actions with simple rules. The score is
   `base * (0.25 + 0.75 * rate)`, where `rate` blends the Laplace rate
   `(wins + 1) / (wins + losses + 2)` for the action kind, a context-aware rate
   for the action scope and a recency-weighted rate over the last five results.
   The recency weight rises from 0.35 to 0.55 when the newest two results form
   a win or loss streak. When the last five results span more than an hour,
   older rows decay with a one-day half-life, so a new streak moves the rate
   faster while short windows keep the flat rate. Context evidence also
   decays with a one-day half-life when its last result is older than the
   newest history row, so recent context moves the rate more while old
   context falls back toward the kind rate. Kind evidence also decays with a
   one-day half-life when newer results exist, moving old wins and losses
   toward the neutral 0.5 prior while fresh kind evidence keeps full weight.
   Each candidate also gets a UCB-style exploration
   bonus (`explore`) for rarely tried action kinds and contexts (using
   time-decayed context tries when that context has data, else time-decayed
   kind tries), so stale context and kind evidence gets a fresh boost, and a `priority` of
   `score + 0.08 * explore`; the score formula itself does not change. The
   cycle picks the unblocked action with the highest priority, so a rarely
   tried action can win when two scores are close. A blocked action is still
   skipped and the next ranked action is explored.
3. **Act**: run the best action that is not blocked. Actions only fix repo
   files: sync the pyproject version, fix the README version lines, sync the
   bundled changelog, fix the README test counts and test rows, remove stale
   README test rows for missing test files, add missing research note links,
   link missing research notes in `CHANGELOG.md`, refresh `presets/SHA256SUMS.txt`, add missing
   `.gitignore` patterns, add missing `.gitattributes` rules, fix `requirements.txt` against `pyproject.toml`, fix
   missing agent docs in the README and dashboard line, add missing AGENTS
   layout rows from module docstrings, add `timeout-minutes: 20` to workflow
   jobs that miss it, add missing CI packages to each `pip install` line in
   `ci.yml`, sync the README what's new bullets from `CHANGELOG.md`,
   fix broken local docs links (inline code spans are ignored), compact memory
   and repair the memory. Nothing is destructive and nothing is published.
4. **Learn**: save every result in `.agent/memory.json`. A win raises the
   action rate and resets its failure streak; a pair that has already won
   once needs three failures in a row to block, while a fresh pair blocks after
   two. A blocked pair waits for a cooldown (one hour, doubling on each new
   failure, up to one day). After the cooldown the action can be retried, and a
   success clears the block. Status shows a confidence per kind and per
   context (`tries / (tries + 4)`), and every cycle saves an observation
   summary in memory even when there is nothing to do.

The dashboard sidebar shows one line from the saved memory:

`agent: fix docs index · hit rate 100% (4/4) · 0 blocked`

`GET /api/agent` returns the same summary as JSON, plus `contexts`, `cycles`,
`last_cycle` and per-kind `confidence`.

```pwsh
python -m crkwraith.agent run               # one cycle: observe, decide, act, learn
python -m crkwraith.agent run --dry-run     # observe and decide only, no writes
python -m crkwraith.agent run --json        # the full cycle report as JSON
python -m crkwraith.agent run --tests       # run the full pytest suite in observe first
python -m crkwraith.agent run --skip-tests  # skip pytest in observe for a fast cycle
python -m crkwraith.agent status            # hit rate, per-kind stats, confidence, blocked list, last result
python -m crkwraith.agent reset-memory      # archive memory and start fresh
```

`python agent.py run` is the same CLI. Memory file: `.agent/memory.json`
(schema version 1: `stats`, `contexts`, `blocked`, `history`, `cycles`; older
files without `contexts` or `cycles` still load). The last test result lives
in `.agent/last-tests.json` (not committed): a full run or a passing smoke run
with a test fingerprint, saved test inventory and timestamp, reused while the
test files stay the same. See
[docs/research/round-1.124.0.md](docs/research/round-1.124.0.md).

## Doctor / troubleshooting

```pwsh
python -m crkwraith --doctor
python -m crkwraith --doctor --adb "C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe"
```

One pass, one row per check, nothing started — the server does not come up and
no taps are sent. Exit code is **1** when any row is `fail`, **0** otherwise, so
a launcher or CI step can gate on it. `--adb PATH` (or `CRK_WRAITH_ADB`) points
the adb checks at a specific binary instead of detection.

The same sweep is in the dashboard: **Control → Doctor → Run checks** calls
`GET /api/doctor` and renders one row per check (status badge, name, detail,
and the hint under anything not `ok`) with a summary line — `all checks
passed` or the `ok · warn · fail` counts. It runs against the live state: the
attached device's adb path and port, or the defaults. In demo mode the
emulator row is skipped and the rest of the checks still run, so the panel is
usable with no MuMu running.

```
CRK Wraith doctor - MuMu adb port 16384
[ok  ] python          3.14.6
[ok  ] import cv2      importable
[warn] config          no config yet - defaults apply
                       -> the dashboard writes it on the first Save
[FAIL] template refs   missing: claim, confirm, ok, play, ready, replay
                       -> capture those crops in the dashboard Templates tab
[ok  ] adb             C:\…\adb.exe
[FAIL] emulator        adb -s 127.0.0.1:16384 get-state: error: device '127.0.0.1:16384' not found
                       -> start MuMu Player 12 and open Cookie Run Kingdom, then retry
```

The emulator, capture and focus rows only appear when adb itself resolved —
they need **MuMu Player 12 running** (and, for the focus row, Cookie Run
Kingdom in front, since the check reads the foreground package). The doctor
probes the MuMu adb port from `--adb-port` (default 16384, instance 0 — the
same `16384 + 32 × n` rule as the dashboard's Device card); `--port` stays the
dashboard port.

| Row | Status | What it means |
|---|---|---|
| `python` | ok / fail | Interpreter version; fails under 3.10 (`MIN_PYTHON`). |
| `import cv2`, `import numpy`, `import fastapi`, `import uvicorn` | ok / fail | One row per runtime dependency. A fail prints the exception and hints `pip install -r requirements.txt`. |
| `config` | ok / warn / fail | Action count, how many are enabled and the `confidence` in `config/crk_config.json`. `warn` when there is no config yet (defaults apply, the dashboard writes it on the first save) or when it holds no actions; `fail` when the file cannot be read. |
| `config stop template` | ok | Only shown when `stop_template` is set — names it. |
| `templates` | ok / warn | Count of `*.png` crops in `templates/` and the folder path. `warn` when the folder is empty. |
| `template refs` | ok / warn / fail | Templates referenced by enabled actions and the stop template. `fail` names the missing ones so you know which crop to recapture; `warn` when nothing references a template. |
| `adb` | ok / fail | The resolved `adb.exe` (flag, `CRK_WRAITH_ADB`, MuMu install paths, `PATH`). `fail` when it is not found or the path is not a file. |
| `emulator` | ok / fail | `device.connect()` on the port given to `--port` — serial and screen size from `wm size`. `fail` means MuMu is not running, ADB debugging is off, or the port is wrong (`16384 + 32 × n`). |
| `capture` | ok / warn / fail | One raw (`fast`) screencap: resolution and milliseconds. `warn` above 900 ms (`CAPTURE_WARN_MS`) — a capture that slow caps the tick rate under ~1 fps. |
| `focus` | ok / warn | Only when `require_package` is set: the foreground package. `ok` when it matches, `warn` when it is another app or unreadable (the gate will pause or not engage). |

It never raises: every problem becomes a row with a hint. For the engine's
side of the same story, the Engine card's `failures` row counts failed ticks
(as `N · M reconnected` once reconnects have happened) and the amber line under
it is the live `last_error` — `adb: …` or `engine: …` for the tick that failed.

## Troubleshooting

Start with `python -m crkwraith --doctor` — it answers most of the rows below
before you have to read a log. Then:

| Symptom | Cause | Fix |
|---|---|---|
| `adb not found` | PATH has no adb | Set `CRK_WRAITH_ADB` to `adb.exe`, or install MuMu 12 in the default path. |
| `emulator not listening on 127.0.0.1:…` | ADB debugging off, wrong port, emulator closed | Start the MuMu instance, enable ADB debugging, use port `16384 + 32 × instance`. |
| `not ready (get-state: offline)` | Emulator is booting or locked | Wait for the home screen and unlock it; the Connect button can be pressed again. |
| `screen capture failed (…); reconnect failed: …` | adb dropped and the one-shot reconnect did not bring it back | Read both halves of the message; the Device card keeps the reason under `last error`. |
| Connect fails, `get-state: unknown` | ADB debugging off, wrong port | Enable ADB debugging in MuMu; port is `16384 + 32 × instance`. |
| Preview black / `no signal` | No device connected | Hit **Connect**; in demo mode check `--demo`. |
| `template missing: ok.png` | Action points at a crop that does not exist | Capture `ok` from the live screen, or disable the action. |
| Engine stays `[idle]` | Threshold too high, crop mismatch, wrong `template_width`, over-tight ROI | Probe the frame, check the missing row, recapture tight; reset `template_width` to the capture resolution. |
| Engine stuck `paused` | `require_package` set and the game is not in front | Bring CRK to the foreground; check the log line for the package it actually sees. |
| Engine stops by itself | `max_runtime_s` or `idle_limit_ticks` fired | Read the `stopped — …` line in the Engine card; set the limit to 0 to disable. |
| `[idle]` after a game update | UI moved or changed | Recapture the templates. The engine does not need touching. |
| Taps land off-target | Resolution changed after capture | Keep MuMu at a fixed size, or set `template_width` to the original capture width. |
| Probe point off the button | Match on the wrong spot or offset problem | Add an ROI around the button, or set a `tap` override to the target coordinates. |

## License

MIT — see [LICENSE](LICENSE).

## What 1.124.0 changes

- **Agent learning** — exploration now discounts old kind tries with the same one-day half-life as the kind rate. Stale kind evidence gets a fresh UCB boost, fresh kind tries keep full weight, and the score formula stays exact.
- **Agent checks and actions** — new `gitattributes` check verifies `.gitattributes` keeps the line-ending and binary rules. The safe `fix_gitattributes` action adds missing rules, reports the change and is dry-run safe.
- **Tests** — `tests/test_round1124.py` (20 tests); 1324 tests across eighty-two files. Research note: [docs/research/round-1.124.0.md](docs/research/round-1.124.0.md).

## What 1.123.0 changes

- **Agent learning** — kind evidence now decays with a one-day half-life when newer results exist. Old kind wins and losses move back toward the neutral 0.5 prior, fresh kind evidence keeps its full weight, and the score formula stays exact.
- **Agent checks and actions** — new `ci_deps` check verifies every CI job installs the runtime and dev packages from `pyproject.toml`. The safe `fix_ci_deps` action adds missing packages to each job's `pip install` line, reports the change and is dry-run safe.
- **Tests** — `tests/test_round1123.py` (20 tests); 1304 tests across eighty-one files. Research note: [docs/research/round-1.123.0.md](docs/research/round-1.123.0.md).

## What 1.122.0 changes

- **Agent learning** — exploration now discounts old context tries with the same one-day half-life as the context rate. Stale context evidence gets a fresh UCB boost, recent context keeps its normal tries, and the score formula stays exact.
- **Agent checks and actions** — new `workflow_timeouts` check verifies every workflow job sets `timeout-minutes:`. The safe `fix_workflow_timeouts` action adds `timeout-minutes: 20` to each job that misses it, and `docs_links` now ignores links inside inline code spans.
- **Tests** — `tests/test_round1122.py` (20 tests); 1284 tests across eighty files. Research note: [docs/research/round-1.122.0.md](docs/research/round-1.122.0.md).

## What 1.121.0 changes

- **Agent learning** — context evidence now decays with a one-day half-life when its last result is older than the newest history row. Recent context moves the rate more, old context falls back toward the kind rate, and the score formula stays exact.
- **Agent checks** — new `workflow_hardening` check verifies action pins, permissions and no `pull_request_target` in every workflow. It checks that each `uses:` action is pinned to a full commit SHA, that workflows set `permissions:` and `timeout-minutes:`, and that local actions are allowed.
- **Tests** — `tests/test_round1121.py` (20 tests); 1264 tests across seventy-nine files. Research note: [docs/research/round-1.121.0.md](docs/research/round-1.121.0.md).

## What 1.120.0 changes

- **Agent learning** — UCB exploration now uses per-context tries when the context has data, so a rarely tried pair gets a bigger boost; the score stays exact.
- **Agent checks and actions** — new `changelog_notes` check verifies every research note is linked from its `CHANGELOG.md` section. The safe `fix_changelog_notes` action adds only missing links, reports the change and is dry-run safe.
- **Tests** — `tests/test_round1120.py` (20 tests); 1244 tests across seventy-eight files. Research note: [docs/research/round-1.120.0.md](docs/research/round-1.120.0.md).

## What 1.119.0 changes

- **Agent learning** — recency weighting now decays older results with a one-day half-life when the last five results span more than an hour. Old wins and losses count less, so a new streak moves the learned rate faster; short windows keep the flat rate.
- **Agent checks and actions** — new `stale_test_rows` check catches README test table rows for tests that no longer exist. The safe `fix_stale_test_rows` action removes only those rows, reports the change and does nothing in dry-run.
- **Tests** — `tests/test_round1119.py` (20 tests); 1224 tests across seventy-seven files. Research note: [docs/research/round-1.119.0.md](docs/research/round-1.119.0.md).

## What 1.118.0 changes

- **Agent learning** — a UCB-style exploration bonus gives rarely tried actions a small priority boost, so the agent tries new fixes. The score formula stays `base * (0.25 + 0.75 * rate)`; only the cycle choice uses the priority field.
- **Agent checks and actions** — new `agents_layout` check and safe `fix_agents_layout` action keep the `AGENTS.md` layout table complete. Every `crkwraith` module needs a row, and the fix adds missing rows from module docstrings.
- **Tests** — `tests/test_round1118.py` (20 tests); 1204 tests across seventy-six files. Research note: [docs/research/round-1.118.0.md](docs/research/round-1.118.0.md).

## What 1.117.0 changes

- **Agent learning** — a pair that has won before now needs three failures in a row to block, while a fresh pair still blocks after two. The score formula and cooldown stay the same, so a proven action gets one extra chance and a win still resets the streak.
- **Agent checks, actions and speed** — new `whats_new` and `docs_links` checks with safe `sync_whats_new` and `fix_docs_links` actions. Observe now reuses the saved test inventory when the test files did not change, so a cycle skips the test scan.
- **Tests** — `tests/test_round1117.py` (20 tests); 1184 tests across seventy-five files. Research note: [docs/research/round-1.117.0.md](docs/research/round-1.117.0.md).

## What 1.116.0 changes

- **Agent learning** — the repo agent now gives a streak more weight in the recency rate: after two wins or two losses in a row the weight rises from 0.35 to 0.55, so the score moves faster while mixed results keep the flat rate. The score stays `base * (0.25 + 0.75 * rate)` with the Laplace prior `(wins + 1) / (wins + losses + 2)`.
- **Agent checks, actions and speed** — a new `requirements` check compares `requirements.txt` with the runtime and optional dependencies in `pyproject.toml`, and a new `agent_docs` check verifies the README Repo agent section, the CLI command and the dashboard agent line. Safe `fix_requirements` and `fix_agent_docs` actions repair that drift, and observe reuses a passing smoke test result in `.agent/last-tests.json` for six hours when the test files did not change.
- **Tests** — `tests/test_round1116.py` (20 tests); 1164 tests across seventy-four files. Research note: [docs/research/round-1.116.0.md](docs/research/round-1.116.0.md).

## What 1.115.0 changes

- **Agent learning** — the repo agent now blends a context-aware rate, a recency-weighted rate over the last five results and a failure streak that resets on a win. The score is still `base * (0.25 + 0.75 * rate)` with the Laplace prior `(wins + 1) / (wins + losses + 2)`, and status shows per-kind and per-context confidence (`tries / (tries + 4)`).
- **Agent checks and actions** — new checks for `.gitignore`, memory health and changelog style, plus safe `fix_gitignore` and `compact_memory` actions. A blocked action now waits for a cooldown (one hour, doubling on each new failure, capped at one day), `run_cycle` tries the next ranked action when the top one is blocked, every cycle saves an observation summary in memory even when there is nothing to do, observation reports `elapsed_ms`, the git head and a check summary, and `--skip-tests` skips pytest for a faster cycle.
- **Tests** — `tests/test_round1115.py` (20 tests); 1144 tests across seventy-three files. Research note: [docs/research/round-1.115.0.md](docs/research/round-1.115.0.md).

## What 1.114.0 changes

- **Repo agent** — one small autonomous agent with no LLM runs OBSERVE, DECIDE, ACT and LEARN on real repo checks (`crkwraith/agent.py`, `python -m crkwraith.agent run [--dry-run] [--json] [--tests]`, `status`, `reset-memory`; `python agent.py` is the same CLI). It saves every result in `.agent/memory.json`: the rate for each action kind is `(wins + 1) / (wins + losses + 2)`, so wins climb and failures fall; two failures in a row for the same action and scope block it and a success clears the block.
- **Agent checks and actions** — checks cover version pins, `pyproject.toml`, README and AGENTS test counts and test rows, the docs index, the smoke test run, the English check, `presets/SHA256SUMS.txt`, memory validity, CI workflows, dependencies, the release workflow and the agent docs. Actions fix real drift: sync the pyproject version, fix README version lines, sync `BUNDLED[0]` from `CHANGELOG.md`, fix README and AGENTS test counts and rows, add missing research note links, refresh `presets/SHA256SUMS.txt` and repair bad memory. Dry-run computes the change without writing.
- **Dashboard agent line** — the sidebar footer shows the agent line from the saved memory: `agent: <last decision> · hit rate NN% (wins/tries) · N blocked`; `GET /api/agent` returns the summary with no-store and the line refreshes on boot, on wake and every 30 seconds.
- **Tests** — `tests/test_round1114.py` (20 tests); 1124 tests across seventy-two files. Research note: [docs/research/round-1.114.0.md](docs/research/round-1.114.0.md).

## What 1.113.0 changes

- **Preview a saved backup** — every saved backup row has a `preview` button that opens a panel under the row with what the zip holds before restore: the config summary, templates, macros and profiles with `new` / `replace` counts against this home, app settings, history runs and the schedule counter (`GET /api/backups/{name}/preview`, `AppState.preview_backup(name)`, `AppState.preview_backup_zip(raw)`); `preview` turns into `hide` and a second click closes it.
- **Safe reads** — preview runs the same zip and config checks as restore and reads `config/app.json`, `reports/runs.jsonl` and `reports/schedule.json` with the 1 MB `BACKUP_CONFIG_MAX` cap; bad or oversized extras are skipped, and preview never changes the home, config, templates, backups or log.
- **Tests** — `tests/test_round1113.py` (11 tests); 1104 tests across seventy-one files. Research note: [docs/research/round-1.113.0.md](docs/research/round-1.113.0.md).

## What 1.112.0 changes

- **Download a saved backup** — every saved backup row has a `download` button (`GET /api/backups/{name}/download`, `AppState.read_backup(name)`) that saves the zip to this PC; a missing or bad name answers 404 with `backup not found: <name>`.
- **Import a backup zip** — `import backup` (`#btnImportBackup`, `POST /api/backups/import`) loads a zip from a file into `<home>/backups/` and adds it to the list; `AppState.import_backup(raw)` runs the restore checks plus a 64 MB size cap and a 1 MB config read cap, ignores the uploaded name, prunes to `backup_keep` and logs `backup imported: backups/<name> (N KB)`.
- **Tests** — `tests/test_round1112.py` (10 tests); 1093 tests across seventy files. Research note: [docs/research/round-1.112.0.md](docs/research/round-1.112.0.md).

## What 1.111.0 changes

- **Backup keep** — the App card has a `keep 5` button next to `save backup` that cycles how many backup zips to keep: 3, 5, 10 or 20. The choice is saved as `backup_keep` in `config/app.json`; `auto backup` and `save backup` both prune to the chosen count (`app_settings.clean_keep`, `AppState.write_backup`, `app_info()["desktop"]["backup_keep"]`).
- **Dashboard** — `#appBackupKeep` shows `keep N` with the choices in the title; a click posts `backup_keep` to `/api/app/settings` and toasts `backup keep N`.
- **Tests** — `tests/test_round1111.py` (8 tests); 1083 tests across sixty-nine files. Research note: [docs/research/round-1.111.0.md](docs/research/round-1.111.0.md).

## What 1.110.0 changes

- **Saved backups list** — the App card lists every backup zip in `<home>/backups/` under `save backup` with its date, size and `restore` / `delete` buttons (`#backupList`, `GET /api/backups`, `backup_info()["items"]`); with no backups it says `no saved backups yet — save backup writes one in the backups folder`.
- **Restore a saved backup** — `restore` asks `restore <name>? this replaces the config, templates, macros and profiles in this home`, then `POST /api/backups/{name}/restore` applies the zip through `AppState.restore_backup(name)` and `AppState.restore_zip(raw)`; the toast lists what came back and the page refreshes.
- **Delete a saved backup** — `delete` asks `delete backup <name>?`, then `DELETE /api/backups/{name}` removes the zip (`AppState.delete_backup(name)`); missing or bad names answer 404 with `backup not found: <name>`.
- **Restore logic in `AppState`** — the zip checks and apply steps moved from `POST /api/restore` into `AppState.restore_zip(raw)`; the route keeps the same 400 messages.
- **Tests** — `tests/test_round1110.py` (12 tests); 1075 tests across sixty-eight files. Research note: [docs/research/round-1.110.0.md](docs/research/round-1.110.0.md).

## What 1.109.0 changes

- **Simple and Advanced modes, cleaner screens** — Simple now shows only the essentials (live screen, engine numbers, device connect, routine steps and the last run summary, the daily checklist, the app basics); Advanced adds the engine detail rows, the MuMu tools row and tips, the timing bars, the stop frame, the run list, the theme buttons and the fine app toggles. The sidebar hint `#navSimpleHint` with `#btnMoreMode` opens Advanced, dim text is `#7c8ba1` (4.95:1 on cards), small labels are 11–13 px, the What's new card shows the first plain sentence of each note, and empty states say what to do next.
- **Run the routine on all running instances** — `run on all` (`POST /api/routine/all`, `POST /api/routine/all/stop`) connects to each running MuMu port, runs the routine and waits until the engine stops, then moves to the next one; `#routineAll` shows the progress.
- **Auto backup** — `auto backup` in the App card saves a backup zip in `<home>/backups/` on close and once a day, keeps the newest 5; `save backup` (`POST /api/backup/save`) writes one now and `#appBackup` shows the last one.
- **Home, back and rotate window tools** — the `⋯` window tools row adds `home`, `back` and `rotate` (`control -v N tool func -n go_home` / `go_back` / `rotate`).
- **Window size warning when tiling** — `tile windows` reads `window_size_fixed` on each tiled window and warns when resizing can change the game resolution and break templates.
- **Tests** — `tests/test_round1109.py` (29 tests); 1063 tests across sixty-seven files. Research note: [docs/research/round-1.109.0.md](docs/research/round-1.109.0.md).

## What 1.108.0 changes

- **Find newer MuMu installs** — `mumu.find_manager()` finds `mumu-cli.exe` and `MuMuManager.exe` in `MuMu Player 12`, `MuMuPlayer-12.0` and `MuMu` on C:, D: and E:, plus the registry `UninstallString` folder; `adb.detect_adb()` checks `nx_main\adb.exe` and the folder of the MuMu CLI.
- **Settings only save while the instance is stopped** — `key not writable` becomes `MuMu only saves settings while the instance is stopped — close it first`; the low CPU panel explains the rule and lists stopped instances in `#mumuCpuStopped` so their tips can be turned on.
- **Backup with macros, profiles and app settings** — the backup zip adds `macros/`, `profiles/` and `config/app.json`; restore brings them back and skips bad files.
- **Start all MuMu instances** — `start all` (`POST /api/mumu/start-all`, `control -v all launch`) starts every MuMu instance in one click.
- **Tests** — `tests/test_round1108.py` (18 tests); 1034 tests across sixty-six files. Research note: [docs/research/round-1.108.0.md](docs/research/round-1.108.0.md).

## What 1.107.0 changes

- **Tile MuMu windows** — `tile windows` (`POST /api/mumu/tile`, `control -v N layout_window`) moves every running MuMu window into a centred 16:9 grid on the screen and toasts `tiled N window(s)`.
- **Hide or show all MuMu windows** — `hide all` / `show all` (`POST /api/mumu/windows`, `control -v all hide_window` / `show_window`) hides or shows every MuMu window in one click.
- **Start or close the game on one instance** — a `game stopped` pill gets `▶` and `game running` gets `■` (`POST /api/mumu/app`, `control -v N app launch` / `app close -pkg PKG`).
- **Webhook for Slack, ntfy and Discord embeds** — the payload adds `text`, `title`, `message` and `embeds`; ntfy URLs get a plain text body with a `Title` header.
- **Wake the screen mid-run** — when the screen sleeps during a run, the engine wakes it (`screen was off — waking it`) instead of tapping a black screen.
- **Tests** — `tests/test_round1107.py` (18 tests); 1016 tests across sixty-five files. Research note: [docs/research/round-1.107.0.md](docs/research/round-1.107.0.md).

## What 1.106.0 changes

- **Game update notice** — the last game version is saved in `reports/game_version.txt`; when it changes, the log says `game updated: 7.12.0 → 7.13.0 — check your templates`, the Device card shows `game updated to 7.13.0 — check your templates` and the connect toast warns about it.
- **MuMu instance rename** — every MuMu row has a `✎` button (`POST /api/mumu/rename`, `rename -v N -n NAME`) that asks for the new name, logs `mumu: renamed instance N to NAME` and toasts `renamed to NAME`.
- **Game state on each MuMu row** — a `check game` button (`GET /api/mumu/app?index=N`, `control -v N app info -pkg PKG`) puts a `game running`, `game stopped` or `no game` pill on each row.
- **Keep PC awake** — every low CPU row has a `keep PC awake` toggle (`POST /api/mumu/setting`, `prevent_sleep`) that stops the PC from sleeping while the instance runs.
- **Background keep-alive warning** — a low CPU row with `app_keptlive` on warns `background keep-alive is on — screenshot scripts can fail` and offers a `turn off` button.
- **Tests** — `tests/test_round1106.py` (16 tests); 998 tests across sixty-four files. Research note: [docs/research/round-1.106.0.md](docs/research/round-1.106.0.md).

## What 1.105.0 changes

- **Wake screen** — **wake screen** in the Device card (`POST /api/device/wake`) sends `input keyevent 224` (KEYCODE_WAKEUP) and `wm dismiss-keyguard`, logs `screen woken` and toasts `screen woken`; the Device card shows a `power` row (`on` / `off` / `—`) from `dumpsys power`.
- **Keep screen on** — the **keep screen on** toggle in the Device card (`POST /api/device/stayon`) runs `svc power stayon true` or `false`, logs `keep screen on: on` / `keep screen on: off` and toasts `keep screen on` / `keep screen off`.
- **Wake screen on start** — `wake_on_start` (default on): before the engine starts it reads `mWakefulness` and wakes an asleep screen with KEYCODE_WAKEUP + `wm dismiss-keyguard`, logging `woke the screen before start`.
- **MuMu window tools** — every running MuMu row has a `⋯` button that opens `on top`, `fullscreen` and `mute` (`POST /api/mumu/tool`, `control -v N tool func -n NAME`), logging `mumu: tool <name> on instance N`.
- **Doctor** — new `screen` row (`on · stay on` / `off · stay off`, warn when off) and `game` row (`com.devsisters.ck 7.12.0`, or warn `not installed`).
- **Tests** — `tests/test_round1105.py` (20 tests); 982 tests across sixty-three files. Research note: [docs/research/round-1.105.0.md](docs/research/round-1.105.0.md).

## What 1.104.0 changes

- **Show and hide MuMu window** — every running row in the Device card's MuMu list has a **hide** / **show** button (`POST /api/mumu/window`): `MuMuManager.exe control -v N show_window` or `hide_window` runs hidden, logs `mumu: hiding instance N` / `mumu: showing instance N` and toasts `hiding MuMu 12` or `showing MuMu 12`.
- **Game version** — the Device card shows the installed Cookie Run: Kingdom version (`game version 7.12.0`) from `dumpsys package com.devsisters.ck` (`versionName=...`), read on connect and again after **restart game**.
- **Cookie Alliance daily** — the daily checklist has eighteen items: `cookie alliance tickets` sits right after `guild battle` (tickets recharge every 12 hours, up to 2 more a day for 400 Crystals).
- **CPU cap memory** — the cpu cap select keeps the stored cap after a new low CPU check; a restart or close clears it.
- **Tests** — `tests/test_round1104.py` (14 tests); 962 tests across sixty-two files. Research note: [docs/research/round-1.104.0.md](docs/research/round-1.104.0.md).

## What 1.103.0 changes

- **Turn on low CPU tips** — every missing tip in the low CPU panel has a **turn on** button and the row has **turn on all** (`POST /api/mumu/cpu`): `MuMuManager.exe setting -v N -k KEY -val true` turns the tip on, the panel re-reads the settings and the hint updates (`low CPU tips: 6/6 on`).
- **CPU cap** — each low CPU row has a **cpu cap** select (`no cap`, `75%`, `50%`, `25%`): `POST /api/mumu/cap` runs `MuMuManager.exe control -v N tool downcpu -c N` until the instance restarts.
- **Restart game** — **restart game** next to **open game** closes Cookie Run: Kingdom and opens it again (`POST /api/device/restart`), logs `game restarted (com.devsisters.ck)` and has a palette command.
- **Tests** — `tests/test_round1103.py` (17 tests); 948 tests across sixty-one files. Research note: [docs/research/round-1.103.0.md](docs/research/round-1.103.0.md).

## What 1.102.0 changes

- **Low CPU check** — **low CPU check** next to **find MuMu** reads `MuMuManager.exe setting -v N -a` for every running instance and shows a row per instance: a `N/3 tips` pill, the info line (`performance middle · cpu 4 · mem 6 GB · fps 60 · 1600x900`) and `✓` / `✕` for read-only system disk, dynamic frame rate and system sound off; a missing tip says where to turn it on.
- **Back and home keys** — **back** and **home** in the Live screen card send `input keyevent 4` / `3` to the emulator (`POST /api/device/key`), log `manual key back` / `manual key home` and toast `back key sent` / `home key sent`; the command palette has both commands.
- **Kingdom Pass daily** — the daily checklist has seventeen items: `kingdom pass missions` sits right after `daily quests` (6 missions worth 400 Mission Points a day, reset at midnight GMT+9).
- **Tests** — `tests/test_round1102.py` (16 tests); 931 tests across sixty files. Research note: [docs/research/round-1.102.0.md](docs/research/round-1.102.0.md).

## What 1.101.0 changes

- **MuMu instance restart and close** — every running row in the Device card's MuMu list has `↻` restart and `✕` close buttons. `POST /api/mumu/restart` and `POST /api/mumu/shutdown` run `MuMuManager.exe control -v N restart` / `control -v N shutdown` hidden; after a restart the row waits for its ADB port again, after a close it turns into `name · start` and can be opened again.
- **Weekly checklist** — the Daily card has a Weekly checklist block with four weeklies: weekly quests, guild battle weekly rewards, arena season rewards and weekly shop stock. It follows the game week (Monday 00:00 KST / Sunday 15:00 UTC), shows `reset in 3d 4h`, saves in `localStorage` `crk-weekly-v1` with the week start day and has its own reset button.
- **Doctor checks MuMuManager** — `--doctor` and the dashboard doctor card show a `mumu` row: the MuMuManager path, or a warning with the hint to install MuMu Player 12 (4.0.0+) or set `CRK_WRAITH_MUMU_MANAGER`.
- **Tests** — `tests/test_round1101.py` (13 tests); 915 tests across fifty-nine files. Research note: [docs/research/round-1.101.0.md](docs/research/round-1.101.0.md).

## What 1.100.0 changes

- **Command palette** — Ctrl+K / Cmd+K opens a search box over the dashboard: every command and the four views, filtered as you type, arrow keys move, Enter runs, Esc closes. The `?` shortcut list names it.
- **Window title and tray icon state** — the window title reads `CRK Wraith — running`, `CRK Wraith — paused` or `CRK Wraith — finishing`; the tray icon shows a green dot while running and an amber dot while paused (`assets/icon-running.ico`, `assets/icon-paused.ico`).
- **Fixed: the real window, not the hidden tray window** — `desktop.find_window` enumerates top-level windows with `EnumWindows`, skips the `CRKWraithTray` class and matches the base title or the base title plus ` — state`, so the taskbar progress and `wake_window` land on the app window.
- **MuMu tips for low CPU** — a collapsible block in the Device card: batch settings, read-only system disk, lower resolution and dynamic frame rate, turn off system sound.
- **Daily checklist** — adds `wafflephone daily gifts` and `gift workshop crafts` from the December 16 update (sixteen items).
- **Tests** — `tests/test_round1100.py` (18 tests); 902 tests across fifty-eight files. Research note: [docs/research/round-1.100.0.md](docs/research/round-1.100.0.md).

## What 1.99.0 changes

- **MuMu instances** — the Device card has a **find MuMu** button that asks `MuMuManager.exe info -v all` for every instance: a running one shows `name · port · connect` and connects to that port; a stopped one shows `name · start`, starts with the game package and polls until its ADB port shows up. `GET /api/mumu/instances` and `POST /api/mumu/launch`; demo mode returns three fake rows.
- **Connect on start retries** — the background connect asks MuMuManager for a running instance port first (last used port, else the main instance), falls back to the last port / 16384, and tries 6 times, 5 s apart, while the emulator boots.
- **Taskbar progress** — while the engine runs the taskbar button shows progress toward the daily tap goal (or the max runtime), paused runs show the paused state, and an idle engine clears the bar (`crkwraith/taskbar.py`, Windows `ITaskbarList3`).
- **Next run in the tray tooltip** — an idle armed schedule reads `CRK Wraith — idle · next run in 12m · today 120/400`.
- **Ctrl+S saves the config** — works while the cursor is in a field; the `?` shortcut list names it.
- **Daily checklist** — adds `super bounties` from the December 16 update (fourteen items).
- **Tests** — `tests/test_round199.py` (18 tests); 884 tests across fifty-seven files. Research note: [docs/research/round-1.99.0.md](docs/research/round-1.99.0.md).

## What 1.98.0 changes

- **Tray and hotkey finish** — the tray menu has `finish run` (becomes `cancel finish` while armed, gray while idle) and the new global hotkey `Ctrl+Alt+F` toggles it; the tray tooltip shows `finishing · N taps` and the App card hint lists the hotkey.
- **Schedule profile** — `schedule_profile` (blank = current config): pick a saved profile in the schedule section (`#cfgScheduleProfile`); before each automatic run the app loads that profile and keeps the live schedule settings. A missing profile logs `schedule: profile <name> not loaded — …` and the run goes on with the current config.
- **Connect on start** — App card toggle `connect on start` (`connect_on_start`, default on): when the app opens it tries the last MuMu port (or 16384) in a background thread, so the window opens already connected; a failure logs `auto connect failed: …` and never blocks the start.
- **Dashboard keys** — `p` pauses or resumes the engine and `f` toggles finish this run; the `?` shortcut list names both.
- **What's new card** — the page stays at the top when the card shows after open (`#view-control { overflow-anchor: none; }`).
- **Tests** — `tests/test_round198.py` (14 tests); 866 tests across fifty-six files. Research note: [docs/research/round-1.98.0.md](docs/research/round-1.98.0.md).

## What 1.97.0 changes

- **Hidden preview sleep** — when the window is hidden (tray or minimized) the dashboard closes the MJPEG preview (`#stream` loses `src`), so the server stops capturing frames and encoding JPEGs, and the state poll, event poll and update check pause (`document.hidden` + `visibilitychange`). Coming back refreshes state and events at once and restarts the stream.
- **Finish this run** — new **Finish** button in the transport bar (`POST /api/engine/finish` with `{"on": true|false}`): the current run ends on its own, then stays stopped instead of auto-restarting; press again (`Cancel finish`) to keep auto-restart. In full auto the pass finishes, then the plan stops with `finish after this pass`.
- **Recapture template** — the `↻` button on each Templates card fills the template name, jumps to Control and opens the crop overlay; the saved crop overwrites the same PNG, so actions keep working.
- **Tests** — `tests/test_round197.py` (15 tests); 852 tests across fifty-five files. Research note: [docs/research/round-1.97.0.md](docs/research/round-1.97.0.md).

## What 1.96.0 changes

- **Start delay** — `start_delay_s` (0–30 s, default 0): after any engine start the loop waits that long before the first tick, so you can bring the game to the front. Logs `starting in N s — get the game in front` and `start delay over — first tick now`; `/api/state` reports `starting_in`. The transport bar, Engine card and engine pill show the countdown; **Stop** cancels it.
- **Launch game on start** — `launch_on_start` (default off): before the engine starts (Start, run routine once, tray, hotkey, schedule) the app runs the open game command, logs `game launched (<package>)`, and on failure logs `could not open the game before start: …` without blocking the start.
- **Sound when a run ends** — new App card toggle (`notify_sound`, default off): when a run ends on its own while the window is hidden or minimized, Windows plays a short chime next to the tray balloon. Demo mode never beeps.
- **Skip this version** — `skipped_version` in `config/app.json`; the update panel has a `skip` button next to `update now` (becomes `unskip`). A skipped version stays listed (`vX is out on github (skipped)`, `you skipped vX — auto update stays off for this version`) but the background updater logs `update: vX skipped` and does not install it; a newer release is offered as usual, and **update now** still installs on demand. `GET /api/update` returns `skipped` and `skipped_version`.
- **Ctrl+Alt+R** — new global hotkey that runs the routine once; the App card hint lists it.
- **Today in the tray tooltip** — the tooltip adds today's taps and the daily goal (`CRK Wraith — idle · today 120/400`).
- **Tests** — `tests/test_round196.py` (20 tests); 837 tests across fifty-four files. Research note: [docs/research/round-1.96.0.md](docs/research/round-1.96.0.md).

## What 1.95.0 changes

- **What's new after an update** — the Control view shows a `What's new in v1.95.0` card with up to three bullets from the bundled changelog after an update. It only shows when a previous version was already seen (`localStorage` `crk-seen-version` differs from the running version) and the version was not dismissed (`crk-whatsnew`); a fresh install just remembers the version. **got it** hides the card until the next update.
- **Get started card** — a three-step checklist at the top of Control with live state: connect MuMu (**auto connect**), capture a template (**capture** focuses the template name and scrolls to the live screen) and start the engine. Done connect and run steps get a check mark and a disabled button (capture stays ready for another template); the card hides itself when all three are done or after **dismiss** (`localStorage` `crk-start-dismissed`).
- **Open game** — `POST /api/device/launch` runs `adb shell monkey -p <require_package> -c android.intent.category.LAUNCHER 1` through the new `Device.launch_game` (the demo device records the launch and focuses the game). The Device card has an `open game` button that toasts `game launched (com.devsisters.ck)` and logs it; 400 with no device, 502 on adb failure.
- **Tray: run routine once** — the tray menu gains `run routine once` (gray while the engine is running) wired to `state.engine_run_routine()`; a failed start logs `tray run routine failed`.
- **Start with Windows opens in the tray** — when `--background` starts with the tray icon up, the window hides itself on `shown` instead of leaving a minimized taskbar button; without the tray it still starts minimized.
- **Tests** — `tests/test_round195.py` (14 tests); 817 tests across fifty-three files. Research note: [docs/research/round-1.95.0.md](docs/research/round-1.95.0.md).

## What 1.94.0 changes

- **Tray icon** — `crkwraith/tray.py` adds a native Windows tray icon (a hidden Win32 window with `Shell_NotifyIconW`, no pystray and no new package). Left click opens the window; right click shows the menu: open CRK Wraith, start or stop engine, pause or resume, quit. The tooltip follows the engine state and the icon comes back after Explorer restarts. `--no-tray` starts the desktop window without it.
- **Close to tray** — clicking the X hides the window and the bot keeps running; the tray menu **quit** and the updater exit hook really close the app. A second launch wakes the hidden window. The App card has a `close to tray` toggle (on by default).
- **Global hotkeys** — `Ctrl+Alt+S` start or stop, `Ctrl+Alt+P` pause or resume and `Ctrl+Alt+O` show the window, registered with `RegisterHotKey` on the tray window. The App card has a `global hotkeys` toggle and shows `in use by another app: …` when Windows refuses a key.
- **Run end notify** — a tray balloon when a run ends on its own (`stopped`, `failure_limit`, `daily_goal`) while the window is hidden or minimized. The App card has a `notify when a run ends` toggle.
- **Always on top** — the App card `always on top` toggle keeps the window above other windows (`window.on_top`).
- **Open data folder** — a button in the App card opens the data folder in File Explorer (`POST /api/app/open-folder`; refused in demo mode).
- **App settings** — `config/app.json` (`crkwraith/app_settings.py`) keeps `close_to_tray`, `notify_run_end`, `notify_sound`, `hotkeys`, `on_top`, `connect_on_start` and `skipped_version`, saved atomically through `POST /api/app/settings`. `GET /api/app` returns a `desktop` block with the tray state, the toggles, the hotkey line and the keys another app owns.
- **Arena and guild presets** — `presets/crk-arena.json` (8 actions: claim, confirm, ok, arena, refresh, fight, skip, next; stop template `tickets-empty`, quiet template `battle`) and `presets/crk-guild.json` (9 actions: claim, confirm, ok, guild, checkin, battle, start, skip, done; stop template `guild-done`, quiet template `battle`).
- **Tests** — `tests/test_round194.py` (20 tests); 803 tests across fifty-two files. Research note: [docs/research/round-1.94.0.md](docs/research/round-1.94.0.md).

## What 1.93.1 changes

- **Today goal bar for small progress** — `_today_summary` rounded `taps * 100 / goal` with Python's banker's rounding, so 2 taps of a 400 tap goal showed `0%` and a zero-width bar. Any taps above zero now show at least `1%` (`min(100, max(1, round(...)))`), and zero taps still show `0%`.
- **Tests** — `tests/test_round193.py` adds `test_today_goal_pct_keeps_small_progress_visible` (20 tests in the file); 783 tests across fifty-one files.

## What 1.93.0 changes

- **Desktop app by default** — `python -m crkwraith` opens the native desktop window when pywebview is installed; `--web` serves the browser dashboard, `--no-browser` stays server-only and `--background` starts the window minimized. The packaged `CRK Wraith.exe` honors `--web` and `--no-browser` too. `requirements.txt` and the new `desktop` extra install `pywebview>=5` on Windows only.
- **App icon** — `scripts/make_icon.py` draws a warm cookie on a dark rounded square and writes `assets/icon.ico` (16 to 256 px), `assets/icon.png` and the tray state icons `assets/icon-running.ico` (green dot) and `assets/icon-paused.ico` (amber dot). PyInstaller embeds the icon in the exe and the installer uses `SetupIconFile`.
- **Single instance** — a Windows mutex per data folder (pid lock file elsewhere); a second launch wakes the open window and exits, and `--background` exits quietly. A crashed process never locks the app out.
- **Window memory** — `config/window.json` keeps width, height, x, y and maximized (clamped, atomic write) on resize, move, maximize, restore and close, and restores them next time.
- **Start with Windows** — `crkwraith/autostart.py` writes one HKCU Run value (`"<exe>" --background`, or `pythonw run.py --background` from source), reads it back and fails closed. `GET /api/app` returns version, mode, data folder, saved window size and autostart state; `POST /api/app/autostart` with `{enabled}` turns it on or off. Demo mode keeps the value in memory so tests never touch the registry.
- **App card** — the Control view has a new App card with the version, mode pill, data folder, saved window size and a `start with Windows` toggle, visible in Simple and Advanced mode.
- **Startup error box** — a frozen windowed build writes `startup-error.log` in the data folder and shows a native message box with the last error line and the log path when the window cannot open.
- **Daily bounties and wish tree** — the checklist has thirteen items now: login reward + mail, spend energy below cap, daily quests, free shop pulls, friend gifts, guild check-in, arena tickets, guild battle, event dailies, fountain reward, balloon expedition, daily bounties and wish tree. The pill starts at `0/13`.
- **Collect preset** — `presets/crk-collect.json` is a one-click collect loop with 8 actions (`claim`, `confirm`, `ok`, `mail`, `fountain`, `balloon`, `wishes`, `trains`), a 180 s runtime cap and an 8-tick idle stop.
- **Tests** — `tests/test_round193.py` (19 tests; the Windows mutex test skips on Linux); 782 tests across fifty-one files. Research note: [docs/research/round-1.93.0.md](docs/research/round-1.93.0.md).

## What 1.92.0 changes

- **Stop at daily goal** — new config field `stop_at_daily_goal` (default off) and a `stop at goal` toggle under the daily tap goal field in the Actions view. `Engine` takes an optional `taps_today` callable and `AppState` passes `_taps_today()` (today's finished runs plus the live run). When the toggle is on, `daily_tap_goal > 0` and today's taps reach the goal, `Engine._stop_reason` ends the run with `daily tap goal reached (N/M taps)`; `stop_kind` maps it to `daily_goal`, the stop frame is saved and the `stopped` webhook fires like any natural stop.
- **Delete one run** — `Engine.delete_run(started_at, ended_at)` removes one finished run from memory and rewrites `reports/runs.jsonl` without it, keeping the other rows and older file-only rows. `AppState.delete_run` logs `run deleted — N taps`; `POST /api/history/delete` with `{started_at, ended_at}` returns `{"deleted": row}`, 404 when no run matches and 422 for a bad body. The run detail panel has a `delete run` button; deleting also unpins the run and closes the panel.
- **Live reset countdown** — `dailyResetIn()` / `dailyResetInText()` print `reset in 2h 10m`, `reset in 45m` or `reset in <1m` in `#dailyReset` in the daily card head, with a title explaining the 00:00 KST / 15:00 UTC reset. `refreshDaily()` updates the countdown every minute and repaints the list when the game day flips.
- **Fountain and balloon** — the checklist has eleven items now: login reward + mail, spend energy below cap, daily quests, free shop pulls, friend gifts, guild check-in, arena tickets, guild battle, event dailies, fountain reward and balloon expedition. The pill starts at `0/11`.
- **`/` focuses the log search** — pressing `/` focuses and selects `#logSearch` when the Log card is visible; Esc clears the search, a second Esc leaves the box. The shortcut list shows `/ search the log`.
- **Dashboard keys** — `p` pauses or resumes the engine and `f` toggles finish this run (same as the buttons); the `?` shortcut list names both.
- **Daily goal webhook without the dashboard** — `AppState._scheduler_loop` now calls `_goal_tick()` every tick; when a webhook URL is set, `daily_goal` is subscribed and `daily_tap_goal > 0`, it calls `_maybe_goal_webhook` with today's summary. The `daily_goal` ping now fires even when no browser is polling `/api/state`, and both paths share the once-per-day marker in `reports/goal_day.json`.
- **Tests** — `tests/test_round192.py` (16 tests); 763 tests across fifty files. Research note: [docs/research/round-1.92.0.md](docs/research/round-1.92.0.md).

## What 1.91.0 changes

- **Daily checklist reset time** — Cookie Run: Kingdom resets at 00:00 KST (15:00 UTC), not at the PC's midnight. The checklist now saves the game day (`dailyDay` adds 9 hours and reads the UTC date), so the list starts fresh at the real reset even when the PC is in another timezone. The all-done line reads `all done today · next reset at HH:MM` in local time (`dailyResetAt` / `dailyResetText`), and the line title explains `Cookie Run: Kingdom resets at 00:00 KST (15:00 UTC)`.
- **Friend gifts** — the checklist has nine items now: login reward + mail, spend energy below cap, daily quests, free shop pulls, friend gifts, guild check-in, arena tickets, guild battle and event dailies. The pill starts at `0/9`.
- **Log search** — the Log card has a search box (`#logSearch`, placeholder `search log`) next to the filter buttons. Type a word to keep only the lines that contain it; it works together with the level filter (for example `tap` + `mail`). When nothing matches, the log shows `no log lines match`. New lines are filtered as they arrive, clearing the box shows every line again, and on phones the search box takes its own full row.
- **Webhook `daily_goal` event** — `WEBHOOK_EVENTS` now includes `daily_goal` (opt-in, off by default; the default events stay `stopped`, `failure_limit`, `auto_restart`). The Actions view webhook events row has a `daily goal` toggle. When today's taps reach `daily_tap_goal`, `AppState.snapshot()` sends one `daily_goal` webhook (`daily tap goal reached (N/M taps)`) and remembers the day in `reports/goal_day.json`, so it fires once per day and does not repeat after a restart. If no webhook URL is set or `daily_goal` is not ticked, nothing is sent and the day is not marked.
- **Daily goal toast** — when the today goal bar crosses 100% while the dashboard is open, a toast says `daily tap goal reached`. Opening the page after the goal is already done does not toast, and a new day starts clean.
- **Tests** — `tests/test_round191.py` (13 tests); 747 tests across forty-nine files. Research note: [docs/research/round-1.91.0.md](docs/research/round-1.91.0.md).

## What 1.90.0 changes

- **Dashboard polish** — the 1.90.0 CSS layer at the end of `web/style.css` gives the page a 26 px title, 15 px card titles, 12 px section titles with a small amber marker, lighter dim text for AA contrast, and four clear surface steps. The Routine card sub-sections are hairline-separated blocks instead of nested boxes. The Auto card border turns amber only when full auto is on. Buttons show a busy pulse while `data-busy="1"`, the primary button lifts 1 px on hover, the transport bar tints its border and background for running, paused/dry and offline, and selects get a small chevron.
- **Simple and advanced mode** — the header toggle is a clear pill with a state dot (`simple` neutral, `advanced` amber) and saves the choice in `localStorage` `crk-mode`. Simple mode hides the deep routine history (compare, event, streak, bests, watch, hours, breakdown, search tools, journal), the Auto fine settings and decision history, the export/copy day buttons, the reset counters button and the hotkey hint. 1.109.0 also hides the engine detail rows, the MuMu tools row and tips, the timing bars, the stop frame, the run list, the theme buttons and the fine app toggles, and shows a sidebar hint (`#navSimpleHint`) with a `show advanced` button (`#btnMoreMode`). Advanced mode shows every control and stat.
- **Laptop and phone layouts** — at 1500 px and below the history summary, compare grid and Auto grid switch to two columns so numbers are not cut with `...` and words do not break in the middle. At 860 px and below the shell is one column again. At 560 px and below the today strip fills the row, the transport buttons share the width, the sidebar status hides and the preview is shorter.
- **Fixed missing CSS variables** — `--accent`, `--border`, `--surface-2`, `--fg` and `--danger` are now aliases of the theme tokens, so day chips, the full auto state, auto history rows, frame chips, action thumbs and shortcut keys show their color again.
- **Renders** — `tools/render_dashboard.py` restores the top bar and scrolls to the top before the Control shot, and hides the sticky top bar for the Auto card shot so it does not cover the card.
- **Tests** — `tests/test_round190.py` (11 tests); 734 tests across forty-eight files. Research note: [docs/research/round-1.90.0.md](docs/research/round-1.90.0.md).

## What 1.89.0 changes

- **Swipe** — `Device.swipe(x1, y1, x2, y2, ms)` sends `input swipe` clamped to the screen. `POST /api/device/swipe` sends one manual swipe from the dashboard (refused while the engine is running; a manual pause lets it through) and logs `manual swipe (x1, y1) -> (x2, y2) · N ms` at tap level.
- **Swipe screen** — `swipe screen` in the Live screen card: drag on the frame to send one swipe; the duration follows the drag length (150–1200 ms), a line with an arrow marks it, `Esc` leaves the mode.
- **Swipe actions** — an action can carry `swipe: [x1, y1, x2, y2, ms]`; when it matches, the engine swipes instead of tapping (one swipe per fire, `tap_all` and `tap` ignored). The Actions table gets a `swipe` column and probe rows show the swipe path.
- **Macros** — `crkwraith/macros.py` saves short tap/swipe sequences in `<home>/macros/<name>.json` (max 100 steps, delays 0–60 s, atomic writes). The Macros card records taps and swipes from the live screen, saves them under a name and plays them back with loops and speed; playback refuses while the engine is running and stops on a device error. Routes: `GET/POST /api/macros`, `POST /api/macros/{name}/play`, `POST /api/macros/stop`, `DELETE /api/macros/{name}`.
- **Scan picker** — after **scan ports**, each emulator that answered shows as a button under the hint; one click connects to that port.
- **Fixed** — the duplicate lost-window check in `FullAutoDriver.tick` is gone.
- **Tests** — `tests/test_round189.py` (16 tests); 723 tests across forty-seven files. Research note: [docs/research/round-1.89.0.md](docs/research/round-1.89.0.md).

## What 1.88.0 changes

- **Parallel port scan** — `scan_ports` in `crkwraith/adb.py` probes the 35 MuMu ports with a bounded thread pool (`SCAN_WORKERS = 8`) instead of one by one. A hung port costs one 4 s timeout instead of blocking the rest of the list, so `GET /api/devices` and the **scan ports** / **auto** buttons finish in a few seconds instead of up to 35 × 4 s. Rows still come back in port order and a timed-out port is skipped. Researched against the Python `ThreadPoolExecutor` docs, the MaaAssistantArknights adb wait fix and the AOSP adb connect thread: see [docs/research/round-1.88.0.md](docs/research/round-1.88.0.md).
- **Scan hint shows the time** — the Device card hint reads `found 1 emulator(s) in 0.2s: 16384 (device)` (or `no emulator answered in 4.1s — …`), so the scan speed is visible.
- **Dead update code removed** — `swap_program` in `crkwraith/changelog.py` and `POST /api/update/download` in `crkwraith/server.py` are gone. The auto-update in `crkwraith/updater.py` replaced both in 1.86.0 and nothing in the dashboard called them. `POST /api/update/apply` and `GET /api/update` stay.
- **Tests** — `tests/test_round188.py` (9 tests); 707 tests across forty-six files.

## What 1.87.0 changes

- **Tap the live screen** — `tap screen` in the Live screen card arms a click-to-tap mode on the preview. A click sends `POST /api/device/tap` with the device point under the pointer; the server clamps it to the screen, refuses while the engine is running (a manual pause lets it through), taps or holds (`hold_ms` 0–3000 through `Device.press`) and logs `manual tap (x, y)` / `manual hold (x, y, N ms)` at tap level. The frame draws a short marker and the preview foot shows the live coordinates; `Esc` or **cancel tap** leaves the mode.
- **Pick points on the frame** — the `◎` button in the tap override cell and beside the recovery tap fields jumps to Control, loads one frame and writes the clicked point into the draft (`action.tap`, `recover_tap`, or the next `recover_taps` point, max 4). Save config to keep it.
- **Crop a template from a stop frame** — `crop template` in the last stop frame block loads the saved stop frame into the crop overlay; type a template name, drag a box and the crop is saved through `POST /api/templates` like a live capture.
- **Use a probe score as threshold** — probe rows carry `suggested` from `suggest_threshold()` and a `use 0.XX` button that writes it into the action threshold in the draft.
- **Tests** — `tests/test_round187.py` (9 tests); 698 tests across forty-five files.
- **Research note** — [docs/research/round-1.87.0.md](docs/research/round-1.87.0.md).

## What 1.86.0 changes

- **Auto-update installs by itself** — the server checks GitHub on boot and every 10 minutes (`crkwraith/updater.py`; off in `--demo` and `--routine`). When a newer release exists it picks the Setup exe for the installed desktop app (frozen) or the source zip for a source run, downloads it to `updates/<ver>/`, checks the SHA-256 against `SHA256SUMS.txt` / `SHA256SUMS-crk.txt` and against the GitHub API asset `digest` and `size`, checks the file (the zip must hold the expected `__version__` and safe paths; the installer must be a Windows `MZ` program), then installs and restarts. No manual steps.
- **Installed app runs the Setup exe hidden** — a hidden PowerShell helper waits for the app to exit, copies the app folder to `CRK Wraith.update-old`, runs `CRK-Wraith-Setup-<ver>.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /RESTARTAPPLICATIONS=no /SP-`, restores the backup and starts the old app when the installer fails, and starts the new app when it works.
- **Source runs swap their own files** — `crkwraith/updater_helper.py` waits for the app to exit, moves the old app files to `<folder>.old`, moves the new files in, starts the new app and rolls back when it exits with an error. User data (`config/`, `templates/`, `reports/`, `profiles/`), `.venv/` and `.git/` are never touched.
- **Fail closed** — only https links on GitHub hosts (loopback http for local checks), the checksum file and the GitHub digest must agree, the size must match, downloads have a size cap, and a bad file is deleted and never installed. While the bot is running the update waits; a manual `update now` says `the bot is running - stop it first`.
- **Update panel** — new `update now` button and live status (`checking`, `downloading vX.Y.Z…`, `checking the SHA-256 of vX.Y.Z…`, `installing vX.Y.Z — the app restarts by itself`, errors). `POST /api/update/apply` starts it; `GET /api/update` and `GET /api/state` carry the `updater` block.
- **Pending marker** — `updates/pending.json` is written before the install; the next boot cleans the backup and old update files after a good update, or logs that the update did not finish and rolled back.
- **Every tag gets both files** — `windows-release.yml` now also runs on `v*.*.*` tags, and both release workflows wait up to two minutes for the release created by ezurinho.
- **Fixed** — `swap_program` replaced the whole program folder (it would delete user data on a source run); the new source swap only touches app files. The download had no size cap, no URL check, no GitHub digest cross-check and no version check inside the zip.

## What 1.85.0 changes

- **Rounds this session in the Auto card** — new field (`#autoRounds`, 0–1000; 0 = until you turn it off) next to *Rounds per day*. It saves as `full_auto_rounds` and the top bot stops by itself after that many rounds in one session (`finished N rounds`); the `round` cell shows `2 / 5` while a limit is set. Researched against Cookie Funbot, CookieRunBot, XRobotmon and MuMu's built-in recorder (which has the same "execute xx times" stop condition): see [docs/research/round-1.85.0.md](docs/research/round-1.85.0.md).
- **Fixed: Auto card settings apply live** — saving through `PUT /api/config` now syncs the running top bot at once: daily budget, `open the game if closed` and the session round limit (only when its value changed, so an explicit `/api/fullauto/start` `rounds` override still wins when other settings change). The copy buttons refresh right after a save.
- **Fixed: full auto toggle honours the saved session limit** — the page posted a hardcoded `{rounds: 0}` on start, overriding the config; it now posts without a body and the server uses `full_auto_rounds`.
- **Copy settings includes the session limit** — `settings_text()` adds `rounds this session unlimited|N` (helper `session_label()`) and `settings_report` carries it.
- **Bundled changelog cap** — 1.85.0 replaced 1.80.0 inside the 12-entry cap; 1.79.0, 1.78.0, 1.75.0, 1.74.0 and 1.72.0 stay.

## What 1.84.2 changes

- **Bundled changelog trim** — the 12-entry cap keeps 1.75.0, 1.74.0 and 1.72.0, so the round 175 test passes in CI again.

## What 1.84.1 changes

- **Test pin for the update hook** — round 174 now checks the guarded `const info = await api('/api/update?check=1');` line introduced in 1.84.0; no behaviour change beyond 1.84.0.

## What 1.84.0 changes

- **Fixed: the automatic update check could end up saying `latest changes`** — the cached changelog read and the automatic GitHub check start together on boot; if the cached reply arrived last it overwrote the checked result. A sequence number now drops any reply older than the newest request.
- **This week in the Auto card** — the new `this week` cell shows the week's activity since Monday: `12 rounds · 34 passes · 2h 10m`, or `no rounds this week` when the week is empty. Built by `week_text()` in `crkwraith/fullauto.py` and carried in `GET /api/fullauto/state` as `week_report`; the day file keeps the week counters across restarts on the same ISO week.

## What 1.83.0 changes

- **Copy settings in the Auto card** — the new `copy settings` button copies a plain-text summary of the auto settings: `crk wraith auto settings`, `rounds per day 10 · open the game if closed yes`, and the day so far with the same left-today text the cell shows (`today 2 / 10 · 8 left · ~40m`). Built by `settings_text()` in `crkwraith/fullauto.py` and carried in `GET /api/fullauto/state` as `settings_report`.

## What 1.82.0 changes

- **Left today in the Auto card** — the new `left today` cell shows how many rounds are left in the daily budget and an estimate of the time to finish: `6 left · ~14m`, `6 left` with no pace yet, `done today` when the budget is spent, `unlimited` with no daily cap. Built by `budget_text()` in `crkwraith/fullauto.py` and carried in `GET /api/fullauto/state` as `budget_left`.

## What 1.81.0 changes

- **Export day in the Auto card** — the new `export day` button next to `copy day` downloads `crk-wraith-auto-<day>.csv` with one row per auto decision (`day,time,state,detail`) from the plan history. The CSV is built by `day_csv()` and travels in the full auto status as `day_csv` with the file name in `day_export`; an empty day shows `no auto decisions to export yet` and downloads nothing.

## What 1.80.0 changes

- **Copy day in the Auto card** — the new `copy day` button in the card header copies a plain-text summary of today: `crk wraith auto day 2026-12-21`, `rounds 2 / 10 · passes 14 · time today 1h 05m · sessions 3`, `last stop game window lost` (or `nothing stopped yet`). The text is built by `day_report()` and travels in the full auto status as `day_report`; no clipboard support shows a toast.

## What 1.79.0 changes

- **Day stats in the Auto card** — `time today` (`1h 05m`), `sessions` and a `last stop` line (`game window lost`, `stopped by hand`, `daily budget reached …`). The plan counts active time (a gap over 30 s between ticks is not counted), passes of the day, sessions started and the last stop reason; helpers `span_text(seconds)` and `FullAutoPlan.credit_time(now)`.
- **Day file holds the whole day** — `reports/fullauto_day.json` stores `rounds`, `passes`, `seconds`, `sessions`, `last_stop`; a restart resumes them, midnight resets them, every stop saves at once.

## What 1.78.0 changes

- **Update panel links the real installer** — an installed desktop app updates with `CRK-Wraith-Setup-<ver>.exe` (per-user, keeps user data in `%LOCALAPPDATA%\crk-wraith`), not the source zip. The update panel now points at the installer asset and its `SHA256SUMS.txt`; the source `crk-wraith-<ver>.zip` and `SHA256SUMS-crk.txt` stay available for source installs.
- **Deterministic checksum pick** — the checksum file is chosen by name (`SHA256SUMS-crk.txt` for the source zip, `SHA256SUMS.txt` for the installer), so the order in which the GitHub API returns the release assets no longer matters. `GET /api/update?check=true` adds `installer_url`, `installer_asset` and `installer_checksum_url`.

## What 1.77.0 changes

- **Autonomous top bot** — full auto now checks the device and the game before every pass. If Cookie Run: Kingdom is already in front it attaches and plays without ever relaunching it; if another app is in front it sends one `monkey` open over adb and waits (10 → 60 s backoff). A routine that cannot start retries after 2 s, 5 s and 15 s. When the game stays away, the stop reason is `game window lost`.
- **Daily round budget** — the **Auto** card has **Rounds per day** (0 = unlimited); the top bot stops by itself at the budget (`daily budget reached (N rounds today)`). The count is saved per day in `reports/fullauto_day.json` and survives a restart. `open the game if closed` turns the adb open on or off.
- **Auto card** (Simple and Advanced) — state pill, rounds today, round, passes, chore, next action, last decision and a 12-row decision history with times (160 ms slide-in, off under reduced motion).
- **Update end to end** — the app downloads the release zip and `SHA256SUMS.txt`, verifies the SHA-256 before keeping the file, and swaps the extracted program folder; user data in `%LOCALAPPDATA%\crk-wraith` is never touched. `POST /api/update/download` returns the verified archive path.

## What 1.76.0 changes

- **Full auto** — the Routine card has a **full auto** toggle. It drives everything by itself: kingdom rewards, missions, gifts, arena, stages, collect rewards, level up, then the next round, with no manual input. One pass at a time, waits for a device, retries after an error, and resumes on its own when the app starts again if it was on. The line under it shows the current chore, round and reason.
- API: `GET /api/fullauto/state`, `POST /api/fullauto/start`, `POST /api/fullauto/stop`.

