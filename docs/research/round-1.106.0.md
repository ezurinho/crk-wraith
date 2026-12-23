# Round 1.106.0 research — game update notice, MuMu instance tools, keep PC awake

What I looked at on the web before building this round, and what came out of it.

## 1. Background keep-alive breaks screenshot scripts

- MuMu Player help, MuMu emulator app background running tutorial —
  https://mumu.163.com/help/20230802/35047_1102450.html
  `后台挂机时保活运行` (settings center → other, the `app_keptlive`
  setting) keeps apps running after you switch tabs, but it also uses more
  CPU, and with it on "会用到截图功能的脚本（如ALAS、按键精灵等辅助软件）
  目前版本均会失效，需要关闭该功能才能正常运行" — scripts that take
  screenshots fail until the setting is turned off. crk-wraith reads the
  screen over adb, so it wants `app_keptlive` off.
- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  The writable settings list has `"app_keptlive": "false"` (设置中心-其他-
  应用运行-是否后台挂机保活) and `"prevent_sleep": "true"` (设置中心-其他-
  电脑休眠-是否开启); both are written with `MuMuManager.exe setting -v N
  -k KEY -val VALUE`.
- What shipped: `mumu.keptlive_on(settings)` and
  `mumu.prevent_sleep_on(settings)` read the two flags;
  `mumu.low_cpu_report(settings)` adds `keptlive` and `prevent_sleep` to
  its result (the three tips, `score` and `total` stay the same);
  `AppState.mumu_settings` and `mumu_fix_cpu` return both flags;
  `mumu.SAFE_SETTINGS = ("app_keptlive", "prevent_sleep")`;
  `AppState.mumu_setting(index, key, value)` accepts only those keys and
  `true` / `false`, logs `mumu: set <key> to <value> for instance N`,
  raises `StateError` on failure and returns `{ok, index, key, value}`;
  `POST /api/mumu/setting` with `{index, key, value}` (400 on a bad index,
  key or value, 422 on a bad body). Dashboard: a low CPU row with
  `keptlive` on shows `.mumu-cpu-warn` (`background keep-alive is on —
  screenshot scripts can fail`) with a `turn off` button
  (`.mumu-keptlive-off`) that writes `app_keptlive=false`, re-renders and
  toasts `background keep-alive off for NAME`; every low CPU row has a
  `keep PC awake` toggle (`.mumu-sleep` / `.mumu-prevent-sleep`) that
  writes `prevent_sleep` and toasts `keep PC awake: on for NAME` /
  `keep PC awake: off for NAME`; the MuMu tips list adds `other: turn off
  background keep-alive — it can break screenshot scripts`. Demo: the
  main instance has `app_keptlive` on, the alt has `prevent_sleep` on.

## 2. Rename a MuMu instance

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe rename -v N -n NAME` renames one instance (`-v 2,4,6`
  or `-v all` for several).
- What shipped: `mumu.NAME_MAX = 32`; `mumu.clean_name(name)` trims,
  collapses spaces and rejects empty, long or control-character names;
  `mumu.rename_instance(index, name, manager=None, timeout=8.0)` runs
  `[path, "rename", "-v", str(index), "-n", clean]` hidden and returns
  `(ok, detail)`; `AppState.mumu_rename(index, name)` validates the name
  (`StateError`), logs `mumu: renamed instance N to NAME` and raises
  `StateError` on failure; demo keeps `_demo_mumu_names` and updates
  `player_name`; `mumu.demo_instances(started, closed, names)` applies the
  names; `POST /api/mumu/rename` with `{index, name}` (400 on a bad index
  or name, 422 on a bad body). Dashboard: every MuMu row has a `✎` button
  (`.mumu-rename`, title `rename NAME with MuMuManager`) that asks for the
  new name with `window.prompt`, posts it, toasts `renamed to NAME` and
  reloads the list; the low CPU panel rows pick up the new name.

## 3. Game state on each MuMu row

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe control -v N app info -pkg PKG` prints
  `{"state": "running" | "stopped" | "not_installed"}`: running, installed
  but not started, or not installed.
- What shipped: `mumu.APP_STATES = ("running", "stopped", "not_installed")`;
  `mumu.parse_app_state(text)` reads the JSON (or a `"state": "..."`
  line); `mumu.app_state(index, package, manager=None, timeout=8.0)` runs
  `[path, "control", "-v", str(index), "app", "info", "-pkg", pkg]` hidden
  and returns `{state, error}`; `AppState.mumu_app_state(index)` uses
  `require_package` or `com.devsisters.ck`, logs `mumu: app state for
  instance N — …` on error and returns `{ok, index, package, state,
  error}`; `GET /api/mumu/app?index=N` (400 on a bad index, 422 on a bad
  query). Dashboard: a `check game` button (`#btnMumuGame`) in the MuMu
  row checks every instance and puts a `.mumu-game` pill on each row:
  `game running` (ok), `game stopped` (warn), `no game`, or `game ?` with
  the error as title; the hint and toast read `game running on 1 of 3
  instance(s)`; the palette has `check the game on MuMu`. Demo: instance 0
  running, 1 stopped, 2 not installed.

## 4. Game update notice

- Cookie Run: Kingdom patch notes — https://cookierun.wiki/w/Patch_Notes_(Kingdom)
  The game updates often; after a version change the templates may stop
  matching and the run needs new crops.
- What shipped: `AppState._read_game_version` calls
  `_note_game_version(device, version)`: it compares the version with
  `reports/game_version.txt`, saves a new version, and when there was a
  previous version it sets `device.game_updated = True` and logs `game
  updated: 7.12.0 → 7.13.0 — check your templates`; an empty version is
  ignored. `connect()` (including demo) and `device_restart_game()` call
  `_read_game_version`; `snapshot()` adds `device.game_updated`.
  Dashboard: `#devGameHint` shows `game updated to 7.13.0 — check your
  templates` while `dev.game_updated` is true; `notifyGameUpdate(dev)`
  toasts the same line as a warning after connect.
