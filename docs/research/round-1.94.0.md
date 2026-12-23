# Round 1.94.0 research — tray icon, global hotkeys, run end notify, always on top, arena and guild presets

Date: 2026-12-23

## What I looked at

- **XRobotmon / Robotmon CRK bot** — https://www.cookierunkingdom.app/en and
  https://web.robotmon.app/en/cookie-kingdom. The paid bot list: 24x7 auto production manager,
  wishing tree with safety stock, auto collect fountain, trains, hot air balloon and tropical
  island ship, auto receive mail, daily gifts and finished constructions, auto refresh PvP and
  fight the opponents below a power limit, guild check-in, alliance battle, guild relics, gnome
  lab research, trade ships and the seaside market. The two loops that are pure tap loops and
  were still missing as presets in crk-wraith: **arena** (refresh, fight, skip, next) and
  **guild** (check-in, battle, start, skip, done).
- **Reddit r/CookieRunKingdoms** — https://www.reddit.com/r/CookieRunKingdoms/comments/1uw2xr4/
  ("Is there bots or automation tools for this game?") and the autoclicker threads
  (https://www.reddit.com/r/CookieRunKingdoms/comments/1k9qqcc/, /comments/zf3g6b/). Players
  report the phone game refuses to open when it sees an on-device autoclicker, so the safe
  setup is the one crk-wraith already uses: a PC driving MuMu Player over ADB, no app installed
  on the phone. The threads also repeat the daily loop: mail, energy, dailies, arena tickets,
  guild, fountain, balloon, wishes.
- **pywebview docs and source** — https://pywebview.flowrl.com/ and
  https://github.com/r0x0r/pywebview (`webview/window.py`, `webview/event.py`,
  `webview/platforms/winforms.py`). `Window` has `hide()`, `show()`, `restore()`, `destroy()`,
  `minimize()`, `on_top` (setter calls `TopMost`), and the events `closing`, `closed`,
  `minimized`, `maximized`, `restored`, `resized`, `moved`. `closing` is a blocking event:
  a handler that returns `False` cancels the close, which is how close-to-tray works. The
  pystray example runs the tray in a separate process because pystray and webview in one
  process can crash on Windows (pywebview issue #720), so this round uses a native Win32 tray
  instead of adding pystray.
- **Microsoft Learn Win32 API** — https://learn.microsoft.com/windows/win32/api/shellapi/nf-shellapi-shell_notifyiconw
  (`Shell_NotifyIcon`: `NIM_ADD`, `NIM_MODIFY`, `NIM_DELETE`; `NIF_ICON`, `NIF_MESSAGE`,
  `NIF_TIP`, `NIF_INFO` for the balloon), https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-registerhotkey
  (`RegisterHotKey` with `MOD_CONTROL | MOD_ALT | MOD_NOREPEAT`, `WM_HOTKEY`),
  https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-trackpopupmenu
  (`TPM_RETURNCMD` returns the picked row) and the `TaskbarCreated` message that puts the icon
  back after Explorer restarts.
- **Vanta (same author, desktop app reference)** — https://github.com/ezurinho/vanta:
  `vanta/core/autostart.py` (one HKCU Run value, `--background` opens minimized),
  `vanta/core/launcher.py` (one launcher owns one install), `run_gui.py` (windowed build
  writes `startup-error.log` and shows a message box), `installer/VANTA.iss` (per-user install,
  shortcuts, icon, data outside the program folder). 1.93.0 already copied those; 1.94.0 adds
  the desktop habits a bot app needs: keep running in the tray, start and stop from anywhere,
  tell the user when a run ends, stay on top and open the data folder.

## What was missing in crk-wraith

1. Clicking the X quit the app. There was no tray icon and no way to keep a routine running
   while the window is hidden.
2. No global hotkeys: to start, stop or pause while playing in MuMu you had to switch to the
   CRK Wraith window.
3. No message when a run ended while the window was hidden or minimized.
4. No always-on-top option to keep the small window over the emulator.
5. No button to open the data folder (`%LOCALAPPDATA%\crk-wraith`) from the App card.
6. No arena or guild presets, even though the paid bots advertise PvP refresh and fight and
   guild check-in and battle.

## What 1.94.0 ships

- **Tray icon** — `crkwraith/tray.py`: a hidden Win32 window on its own thread with
  `Shell_NotifyIconW`. Left click opens the window; right click shows the menu (open CRK Wraith,
  start or stop engine, pause or resume, quit). The tooltip follows the engine state
  (`idle`, `running · N taps`, `paused`). The icon comes back after Explorer restarts
  (`TaskbarCreated`). No pystray, no new package.
- **Close to tray** — clicking the X hides the window and the bot keeps running; the tray menu
  has **quit** and the updater exit hook really closes the app. A toggle in the App card turns
  it off. A second launch wakes the hidden window (`SW_SHOW` + `SW_RESTORE`).
- **Global hotkeys** — `Ctrl+Alt+S` start or stop, `Ctrl+Alt+P` pause or resume, `Ctrl+Alt+O`
  show the window, registered with `RegisterHotKey` on the tray window. A toggle in the App
  card turns them off; a key another app already owns shows `in use by another app: …` in the
  App card instead of failing silently.
- **Run end notify** — a tray balloon when a run ends on its own (`stopped`, `failure_limit`,
  `daily_goal`) while the window is hidden or minimized. A toggle in the App card turns it off.
- **Always on top** — the App card toggle sets `window.on_top` (WinForms `TopMost`).
- **Open data folder** — a button in the App card opens the data folder in File Explorer
  (`POST /api/app/open-folder`; refused in demo mode so tests never open a window).
- **App settings** — `config/app.json` (`crkwraith/app_settings.py`): `close_to_tray`,
  `notify_run_end`, `hotkeys`, `on_top`, all bools with safe defaults, saved atomically through
  `POST /api/app/settings`. `GET /api/app` now returns a `desktop` block with the tray state,
  the toggles, the hotkey line and the keys another app owns.
- **`--no-tray`** — start the desktop window without the tray icon.
- **Arena and guild presets** — `presets/crk-arena.json` (8 actions: claim, confirm, ok, arena,
  refresh, fight, skip, next; stop template `tickets-empty`, quiet template `battle`) and
  `presets/crk-guild.json` (9 actions: claim, confirm, ok, guild, checkin, battle, start, skip,
  done; stop template `guild-done`, quiet template `battle`).
