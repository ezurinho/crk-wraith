# Round 1.93.0 research — desktop app first, 13 dailies, collect preset

Date: 2026-12-23

## What I looked at

- **Cookie Run: Kingdom daily checklist** — https://gamertagmythras.com/blog/cookie-run-kingdom/crk-daily-checklist
  (updated 2026-10-17). The five-minute core: login reward + mail, spend energy below the cap, daily quests,
  free shop pulls, Arena tickets, Guild check-in, daily bounties (skill powders), Tree of Wishes, fountain,
  balloon, event dailies. The guide says the daily caps are the real progress, not long grinding sessions.
- **XRobotmon / Robotmon CRK bot** — https://www.cookierunkingdom.app/en. Feature list: 24x7 auto production
  manager, wishing tree with safety stock, auto collect fountain, trains, hot air balloon and tropical island
  ship, auto receive mail, daily gifts and finished constructions, auto refresh PvP and fight opponents below
  a power limit. The paid bot is a desktop/phone service; the free tools are mostly auto clickers.
- **Reddit r/CookierunKingdom** — daily routine, arena, guild and beast raid threads
  (https://www.reddit.com/r/CookierunKingdom/comments/1inxfdw/, 1ofsdog, 1p13z9z, 1l9hfsn, 1j0w4lp).
  Players repeat the same loop: claim mail, spend energy, dailies, arena tickets, guild, fountain, balloon,
  wishes, bounties. Beast raid and hard stages are manual team fights, not a tap loop.
- **GitHub CRK bots** — https://github.com/Thiti-Dev/ckdom-bot, https://github.com/hajin-park/cookie-run-kingdom-bot,
  https://github.com/imsobluu/runner, https://github.com/b2501608-blip/cookie-run-autopilot. Most are scripts
  with a console or a bare window; none ship a per-user installer, a single-instance lock, window memory or a
  start-with-Windows toggle.
- **Vanta (same author, desktop app reference)** — https://github.com/ezurinho/vanta:
  - `vanta/core/autostart.py`: one HKCU Run value, no admin rights, `--background` opens minimized, read-back
    check so a refused write never leaves the toggle lying.
  - `vanta/core/launcher.py`: one launcher owns one install; a second start exits without a window.
  - `run_gui.py`: a windowed build with no console writes `startup-error.log` and shows a native message box
    when the window cannot open.
  - `installer/VANTA.iss`: per-user install, Start menu and desktop shortcuts, `SetupIconFile`, data kept
    outside the program folder.
- **pywebview docs** — https://pywebview.flowrl.com/guide/usage and
  https://pywebview.flowrl.com/examples/pystray_icon. `create_window` takes `width`, `height`, `x`, `y`,
  `minimized`, `maximized`; `Window` has `width`, `height`, `x`, `y`, `show`, `restore`, `destroy` and
  events `resized`, `moved`, `closed`, `maximized`, `restored`. The pystray example runs webview in a
  separate process because pystray + webview in one process can crash on Windows (issue #720), so a tray
  icon was left for a later round.

## What was missing in crk-wraith

1. From source, `python -m crkwraith` opened a browser tab; the native window only opened with `--desktop`
   or the installed exe. Esteban wants the desktop app, not a web dashboard.
2. The installed app had no icon (exe, window, shortcuts, installer all used the default), no single-instance
   lock (two windows could drive the same emulator), no window size/position memory, no start-with-Windows
   toggle and no visible error when the windowed build failed to start.
3. The daily checklist had 11 items; the guides put daily bounties and the Tree of Wishes in the same core
   routine.
4. There was no one-click preset for the collect loop (mail, fountain, balloon, wishes, trains) that the
   paid bots advertise.

## What 1.93.0 ships

- **Desktop app by default**: `python -m crkwraith` opens the native window when pywebview is installed;
  `--web` serves the browser dashboard; `--no-browser` stays server-only; `--background` starts minimized.
  `requirements.txt` and the `desktop` extra install pywebview on Windows only.
- **App icon**: `scripts/make_icon.py` draws `assets/icon.ico` (16–256 px) and `assets/icon.png`; PyInstaller
  embeds it and the installer uses `SetupIconFile`.
- **Single instance**: a Windows mutex per data folder (pid lock file elsewhere); a second launch wakes the
  open window and exits, and `--background` exits quietly.
- **Window memory**: `config/window.json` keeps width, height, x, y and maximized, clamped and saved
  atomically on resize, move, maximize, restore and close.
- **Start with Windows**: `crkwraith/autostart.py` writes one HKCU Run value (`"<exe>" --background`), reads
  it back and fails closed; the new App card has the toggle, version, mode, data folder and saved window size.
- **Startup error box**: a frozen build writes `startup-error.log` and shows a native message box with the
  last error line and the log path.
- **Thirteen dailies**: adds daily bounties and the wish tree.
- **Collect preset**: `presets/crk-collect.json` with 8 actions (claim, confirm, ok, mail, fountain, balloon,
  wishes, trains), 180 s runtime cap and an 8-tick idle stop.
