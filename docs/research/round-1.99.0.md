# Round 1.99.0 research — MuMu instances, taskbar progress, tray next run, Ctrl+S

What I looked at on the web before building this round, and what came out of it.

## 1. MuMuManager: the emulator's own instance list

- MuMuManager command line guide (official) —
  https://mumu.163.com/help/20240807/40912_1170006.html
  `MuMuManager.exe` ships with MuMu Player 12 (V4.0.0.3179 and up) in
  `X:\Program Files\Netease\MuMuPlayer-12.0\shell\`. `info -v all` prints JSON
  with one object per instance: `index`, `name`, `is_main`, `is_process_started`,
  `is_android_started`, `player_state`, `adb_host_ip`, `adb_port` (the adb fields
  only exist while the instance runs). `control -v N launch` starts an instance
  and `-pkg <package>` opens an app with it. `adb -v N` prints the ADB port.
- MuMu developer notes on ADB ports —
  https://mumu.163.com/help/20240807/40912_1086360.html
  MuMu 12: instance 0 is 16384 and each extra instance adds 32 (16384, 16416,
  16448…); if a port is taken it moves up by 1. MuMu 5.0 starts at 5555 and adds
  2. The port is dynamic, so reading `adb_port` from `info` is safer than
  guessing from the index.
- Community notes on the same tool (fields and ready state) —
  https://github.com/jasoft/ursoft-skills/blob/main/skills/mumu-manager-cli/SKILL.md
  https://github.com/kksp993/AutoScriptor/blob/main/.agents/skills/mumu-control/SKILL.md
  A ready instance has `player_state == "start_finished"` and
  `is_android_started == true`; `adb_port` is absent while stopped.

What 1.99.0 does with it:

- New module `crkwraith/mumu.py`: `find_manager()` (env `CRK_WRAITH_MUMU_MANAGER`,
  then the usual `Program Files\Netease\MuMuPlayer-12.0\shell` and
  `Program Files\Netease\MuMu\nx_main` folders on C:, D: and E:),
  `parse_info()` (JSON list, dict keyed by index, or a single object; a log line
  before the JSON is skipped; UTF-8, GBK and Latin-1 decoding), `list_instances()`
  and `launch_instance()`. Every call runs with `CREATE_NO_WINDOW` so no console
  window flashes on the PC, and errors come back as text, never as an exception.
- Device card gets a **find MuMu** button and a row per instance: a running
  instance shows `name · port · connect` and connects to that port; a stopped
  one shows `name · start`, starts it with the game package (`require_package`)
  and polls `info -v all` until its `adb_port` shows up, then says
  `name is up on port N — click connect`. Demo mode returns three fake instances
  (two running, one stopped) so the checks work with no emulator.
- `connect on start` (1.98.0) now asks MuMuManager for a running instance port
  first (the last used port when it is one of them, else the main instance),
  falls back to the last port / 16384, and retries 6 times, 5 s apart, while the
  emulator boots.

## 2. Taskbar progress (Windows ITaskbarList3)

- Microsoft Learn, `ITaskbarList3` —
  https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nn-shobjidl_core-itaskbarlist3
  `SetProgressValue(hwnd, completed, total)` and `SetProgressState(hwnd, flags)`
  draw a progress bar on the taskbar button. Flags: `TBPF_NOPROGRESS` (0),
  `TBPF_INDETERMINATE` (1), `TBPF_NORMAL` (2), `TBPF_ERROR` (4), `TBPF_PAUSED` (8).
  The taskbar sends `TaskbarButtonCreated` once the button exists; calling
  before that just fails, so the loop retries every second.
- Sunshine2k, ITaskbarList3 from plain Win32 —
  http://sunshine2k.blogspot.com/2016/08/itaskbarlist3-interface-using-plain.html
  `CoInitializeEx` → `CoCreateInstance(CLSID_TaskbarList, IID_ITaskbarList3)` →
  call through the vtable → `Release` and `CoUninitialize`.

What 1.99.0 does with it:

- New module `crkwraith/taskbar.py`: `progress_state(running, paused, today, goal,
  elapsed_s, max_runtime_s)` picks the daily tap goal first, else the max runtime,
  and returns `(flag, value, total)` or `None`; `TaskbarProgress` is a small COM
  wrapper (vtable slots: `HrInit` 3, `Release` 2, `SetProgressValue` 9,
  `SetProgressState` 10) where every failure is swallowed.
- `desktop.py` runs a 1 s `crk-taskbar` thread while the window is open (Windows,
  not demo): it finds the window by title, applies the spec only when it changes,
  and clears the bar when the run ends or the window closes. Paused runs show the
  paused state; no goal and no max runtime means no bar.

## 3. Tray tooltip: next run

- Microsoft Learn, `NOTIFYICONDATAW` —
  https://learn.microsoft.com/en-us/windows/win32/api/shellapi/ns-shellapi-notifyicondataw
  `szTip` holds at most 128 characters including the null (64 on old systems), so
  the tooltip has to stay short. The tray already cuts at 127.

What 1.99.0 does with it:

- `tray.next_run_text(seconds)` gives `45s`, `12m`, `1h`, `1h 5m`; when the engine
  is idle and the schedule is armed the tooltip reads
  `CRK Wraith — idle · next run in 12m · today 120/400`. Running and paused
  states keep their own text. `desktop.engine_state()` reads
  `state._schedule_json()` for `next_run_in_s`.

## 4. Ctrl+S saves the config

- Every desktop editor saves with Ctrl+S; the dashboard had no save key. The
  keydown handler now catches Ctrl+S / Cmd+S before the typing guard, so it
  works while the cursor is in a field, and clicks **save config** only when the
  draft is dirty. The `?` shortcut list names it.

## 5. CookieRun: Kingdom December 16 update

- December 16 update notice —
  https://hub.cookierun-kingdom.com/news-hub/updates-hub/december-16-update-notice
  The WafflePhone (affinity revamp) adds a new icon on the right side of the
  Kingdom screen, Super Bounties add two bosses (Royal Gardener, Shrimp Dumpling
  King) with up to 3 clears per boss per day, and the Gift Workshop daily craft
  limit goes from 10 to 13. New buttons are why 1.97.0 added the `↻` recapture
  button on each template card; no engine change is needed.
- The daily checklist gains **super bounties** (14 items now), so the new daily
  boss clears are on the list next to the normal bounties.

## Sources

- https://mumu.163.com/help/20240807/40912_1170006.html
- https://mumu.163.com/help/20240807/40912_1086360.html
- https://github.com/jasoft/ursoft-skills/blob/main/skills/mumu-manager-cli/SKILL.md
- https://github.com/kksp993/AutoScriptor/blob/main/.agents/skills/mumu-control/SKILL.md
- https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nn-shobjidl_core-itaskbarlist3
- http://sunshine2k.blogspot.com/2016/08/itaskbarlist3-interface-using-plain.html
- https://learn.microsoft.com/en-us/windows/win32/api/shellapi/ns-shellapi-notifyicondataw
- https://hub.cookierun-kingdom.com/news-hub/updates-hub/december-16-update-notice
