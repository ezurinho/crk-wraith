# Round 1.104.0 research — show or hide a MuMu window, game version, cookie alliance daily

What I looked at on the web before building this round, and what came out of it.

## 1. MuMuManager can show and hide one instance window

- MuMu Player 12 help, MuMuManager command guide —
  https://mumu.163.com/help/20240726/35047_1170006.html
  `MuMuManager.exe control -v N show_window` shows the window of instance N
  and `control -v N hide_window` hides it (the guide lists both under
  `control` next to `launch`, `shutdown`, `restart` and `layout_window`).
  The same guide shows `-v all` and `-v 2,4,6` for batch calls.
- MuMuManager CLI skill notes (AutoScriptor) —
  https://github.com/kksp993/AutoScriptor/blob/main/.agents/skills/mumu-control/SKILL.md
  `hide_window` is the background mode: run automation without a visible
  window to save screen space and resources; `show_window` brings it back.
- The Device card could start, restart and close an instance but not hide
  its window. Now every running row has a **hide** / **show** button:
  `mumu.WINDOW_ACTIONS = ("show", "hide")`; `mumu.window_action(index,
  action)` runs `control -v N show_window` or `hide_window` hidden
  (`CREATE_NO_WINDOW`) and returns `(ok, detail)`; `AppState.mumu_window(
  index, action)` validates the action (`StateError("action must be show or
  hide")`), logs `mumu: hiding instance N` / `mumu: showing instance N` and
  raises `StateError` with the detail on failure. `POST /api/mumu/window`
  with `{index, action}` (400 on a bad index or action, 422 on a bad body).
  The dashboard keeps a `mumuHidden` set so the button flips between `hide`
  and `show`; a restart, close or start clears the flag.

## 2. Game version from `dumpsys package`

- Android developer docs, dumpsys —
  https://developer.android.com/tools/dumpsys
  `adb shell dumpsys [service] [arguments]` dumps a system service; the
  `package` service prints the installed packages with their `versionName`.
- Android developer docs, adb —
  https://developer.android.com/tools/adb
  `adb shell` runs the command on the device; the app already uses it for
  `wm size`, `input` and `dumpsys window`.
- When Cookie Run: Kingdom updates, templates can stop matching. The Device
  card now shows the installed version (`game version 7.12.0`):
  `Device.package_version(package)` runs `dumpsys package <package>` and
  reads `versionName=...` (`VERSION_RE`), returning `""` when the package is
  missing or adb fails. `AppState._read_game_version(device, package)` stores
  it on the device as `game_version`; `connect()` reads it after connecting
  and `device_restart_game()` reads it again after a restart. `snapshot()`
  adds `device.game_version`; the demo device reports `7.12.0`.

## 3. Cookie Alliance tickets in the daily checklist

- Cookie Run Wiki, Cookie Alliance —
  https://cookierun.wiki/w/Cookie_Alliance
  Cookie Alliance is a seasonal mode with up to five teams. Battling consumes
  an Alliance Ticket; tickets take 12 hours to recharge and can be bought up
  to 2 times daily for 400 Crystals. Spending the free tickets every day is
  part of the daily loop.
- Cookie Run Wiki, patch notes index —
  https://cookierun.wiki/w/Patch_Notes_(Kingdom)
  The latest update is still 7.12 (Castle of the Waiting Dawn, December 16,
  2026), so the daily list did not change otherwise.
- The daily checklist had seventeen items and no Cookie Alliance row. It now
  has eighteen: `['alliance', 'cookie alliance tickets']` sits right after
  `guild battle`; `#dailyPill` starts at `0/18`.

## 4. The cpu cap select remembers the cap

- The 1.103.0 cpu cap is a runtime `control -v N tool downcpu -c N` call.
  The dashboard used to reset the select to `no cap` after every new low CPU
  check. `AppState._mumu_caps` now keeps the last cap per instance for the
  session, `mumu_settings` and `mumu_fix_cpu` return it as `cap`, and a
  restart or close clears it (the cap does not survive a restart). The select
  renders the stored value as selected.
