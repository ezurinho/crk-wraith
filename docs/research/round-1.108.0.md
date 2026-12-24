# Round 1.108.0 research — find newer MuMu installs, settings only save while stopped, backup macros and profiles, start all

What I looked at on the web before building this round, and what came out of it.

## 1. Find newer MuMu installs (mumu-cli.exe, MuMu Player 12, registry)

- MuMu control skill, official (skills.mumu.163.com/mumu-control) —
  https://skillbundle.dev/site/skills.mumu.163.com/mumu-control
  `mumu-cli.exe` is the new CLI name and replaces the legacy
  `MuMuManager.exe`; it lives at `<MuMuInstallPath>\nx_main\mumu-cli.exe`
  and, when it is not there, `MuMuManager.exe` in `nx_main\` is the same
  tool. The default install folder is `C:\Program Files\Netease\MuMu Player
  12` (also `D:\` and `C:\Program Files (x86)\`). Detection chain: cached
  path, then the registry value
  `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\MuMuPlayer` ->
  `UninstallString` with `\uninstall.exe` stripped, then the default
  folders. The bundled ADB is `<MuMuInstallPath>\nx_main\adb.exe`.
- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  and https://mumu.163.com/help/20240807/40912_1170006.html
  `control -v all launch` starts every instance, `-v all` works for
  shutdown, restart, hide_window, show_window and app launch too.
- What shipped: `mumu.CLI_NAMES = ("mumu-cli.exe", "MuMuManager.exe")`,
  `mumu.INSTALL_DIRS = ("MuMu Player 12", "MuMuPlayer-12.0", "MuMu")`,
  `mumu.SUB_DIRS = ("nx_main", "shell")`, `mumu.REG_UNINSTALL_KEYS` (the
  normal key and the WOW6432Node one); `mumu.uninstall_dir(raw)` strips
  quotes, arguments and `\uninstall.exe`; `mumu.registry_dirs()` reads
  `UninstallString` with `winreg` (Windows only, never raises);
  `mumu.manager_in(folder)` returns the first existing file, `mumu-cli.exe`
  before `MuMuManager.exe`, `nx_main` before `shell`; `mumu.find_manager()`
  checks the env override, then the registry folders, then the usual
  Netease folders on C:, D: and E:. `adb.ADB_CANDIDATES` adds the
  `nx_main\adb.exe` paths and D:/E: drives, and `adb.detect_adb()` also
  looks for `adb.exe` next to the MuMu CLI it found. The doctor row reads
  `MuMu CLI at <path>`.

## 2. Settings only save while the instance is stopped

- MuMu control skill, official (skills.mumu.163.com/mumu-control) —
  "Settings can only be written when the instance is STOPPED. Writing while
  running returns `key not writable`. Always shutdown first, then modify
  settings, then launch again." The same answer shows up in other MuMu
  tools: MuMuManager-CLI-Menu checks the output for `key not writable` or
  `"errcode": -101` (commit 8f2365f), and mumu-mcp raises `key_not_writable`
  for keys MuMu will not write.
- What shipped: `mumu.SETTING_LOCKED = "MuMu only saves settings while the
  instance is stopped — close it first"`; `mumu.setting_error(detail)` maps
  `key not writable` and `"errcode": -101` to that line and leaves other
  errors alone; `mumu.set_setting` returns it when MuMu refuses the write
  (also when the exit code is 0 but the output says `key not writable`);
  `AppState.mumu_fix_cpu` and `AppState.mumu_setting` map the detail too,
  so the toast and the log say what to do. Dashboard: the low CPU panel
  shows `.mumu-cpu-note` (`MuMu only saves settings while the instance is
  stopped — close it, turn on the tips, then start it again.`), the MuMu
  tips list adds the same rule, and the low CPU check now also reads the
  stopped instances into `#mumuCpuStopped` (`stopped instances — settings
  can be changed now`) with their tips and `turn on` buttons, so the tips
  can be turned on while the instance is stopped; stopped rows have no cpu
  cap select (downcpu only works on a running instance). `renderMumuCpu`
  keeps its signature and clears the stopped box when the running list is
  empty; `mumuCpuRowHtml(row, stopped)` builds both kinds of row;
  `updateMumuCpuRow(index, patch)` updates both lists.

## 3. Backup with macros, profiles and app settings

- The backup zip only carried `config/crk_config.json`, `templates/*.png`,
  `reports/runs.jsonl` and `reports/schedule.json`, so a restore lost the
  saved macros (`<home>/macros/*.json`), the saved profiles
  (`<home>/profiles/*.json`) and the desktop app settings
  (`config/app.json`: close to tray, run end notify, sound, hotkeys, on
  top, connect on start, skipped update).
- What shipped: `GET /api/backup` adds `macros/<name>.json`,
  `profiles/<name>.json` and `config/app.json` when they exist;
  `POST /api/restore` accepts the `macros` and `profiles` top-level folders
  and returns `{config, templates, macros, profiles, app_settings,
  history_added, schedule}`. Macros go through `state.macros.save` (name
  and steps are checked), profiles through `AppState.restore_profile`
  (`Config.from_json` first, atomic write), app settings through
  `AppState.restore_app_settings` (`app_settings.normalise`, save, apply to
  the window and the tray, log `app settings restored`). Bad macros,
  profiles or `app.json` in a zip are skipped, never a 400. The restore log
  line reads `backup restored — N templates, N macros, N profiles, N new
  runs`; the toast adds `N macros`, `N profiles` and `app settings`.

## 4. Start all MuMu instances

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe control -v all launch` starts every instance; the
  official skill shows the same command with `mumu-cli.exe`.
- What shipped: `mumu.launch_all(manager=None, timeout=30.0)` runs
  `[path, "control", "-v", "all", "launch"]` hidden; `AppState.mumu_start_all()`
  logs `mumu: starting all instances` and raises `StateError` with
  `could not start all MuMu instances: ...` (log `mumu: could not start all
  instances — ...`); demo marks every fake instance started;
  `POST /api/mumu/start-all`; `#btnMumuStartAll` (`start all`, title `start
  every MuMu instance with MuMuManager`) toasts `starting all MuMu
  instances`, reloads the instance list and clears the game pills.
