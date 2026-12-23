# Round 1.98.0 research — control from anywhere, scheduled profiles and a faster start

Date: 2026-12-23 · Version: 1.98.0

## What I looked at

### 1. Finish from the tray and from the keyboard

- Microsoft Learn, Notifications and the Notification Area —
  https://learn.microsoft.com/en-us/windows/win32/shell/notification-area
  and Notification Area guidelines —
  https://learn.microsoft.com/en-us/windows/win32/uxguide/winenv-notification
  the tray icon is the quick access point when the window is hidden: left click opens the app,
  right click shows the context menu with the common commands, and the tooltip says what the icon
  is doing. The menu should carry the commands a user needs while the window is away.
- Fluffer/AutoClicker — https://github.com/Fluffer/AutoClicker
  global start/stop hotkey (rebindable F1–F12), profiles with their own hotkeys, and a warning
  when another app already owns the key. CRK Wraith already has `Ctrl+Alt+S` start/stop,
  `Ctrl+Alt+P` pause, `Ctrl+Alt+R` run routine and `Ctrl+Alt+O` show; 1.97.0 added the **Finish**
  button in the transport bar, so the missing pieces were the tray row and a hotkey for it.
- Multi Auto Clicker — https://store.steampowered.com/app/4775730/Multi_Auto_Clicker/
  lists hotkeys, scheduler triggers, profiles and safety controls as the expected controls of a
  desktop automation app.

What 1.98.0 adds: tray menu `finish run` / `cancel finish` (gray while idle), tooltip
`finishing · N taps`, global hotkey `Ctrl+Alt+F`, and the App card hint lists it.

### 2. Schedule profile

- Fluffer/AutoClicker — https://github.com/Fluffer/AutoClicker
  "Schedules — run a profile or sequence on a schedule; the app fires them while it's open" and
  "Profiles — several named sequences". CRK Wraith has one schedule (every N minutes, fixed times,
  window, days, max runs) and saved profiles, but a scheduled run always used whatever config was
  live. A morning daily profile and an evening farm profile could not share one schedule.
- 1.98.0 adds `schedule_profile` (blank = current config). Before each automatic run the app loads
  that profile and keeps the live schedule settings (enabled, every, times, max runs, window, days,
  profile), so the schedule itself never changes when a profile is loaded. A missing or unreadable
  profile logs `schedule: profile <name> not loaded — …` and the run goes on with the current config.

### 3. Dashboard keys

- The `?` shortcut list already had `ctrl + enter` start/stop, `r` run routine, `s` stop all,
  `u` update, `/` log search and `esc`. With Finish and Pause in the transport bar, `p` and `f`
  follow the same one-key pattern and are listed in the shortcut panel.

### 4. Connect on start

- BlueCaster usage guide — https://seiyafunaokajp.github.io/BlueCaster/usage.html
  "Connect to the last used device at startup" is a standard option for desktop tools that talk
  to one device.
- OpenVPN Connect launch options —
  https://openvpn.net/connect-docs/tutorials/tutorial--set-launch-options-windows-and-macos/
  "automatically connecting to your most recent profile" at launch.
- CRK Wraith already remembers the last MuMu port (`reports/last_port.txt`) and has `--autoconnect`,
  but the installed app starts without that flag, so every launch needed a click on **auto connect**.
  1.98.0 adds `connect_on_start` (default on) in `config/app.json`: the app tries the last port
  (or 16384) in a background thread while the window opens; a failure logs `auto connect failed: …`
  and never blocks the start. `--autoconnect` still connects before the window opens.

### 5. Game update check

- CookieRun: Kingdom December 16 update notice —
  https://hub.cookierun-kingdom.com/news-hub/updates-hub/december-16-update-notice
  the WafflePhone (affinity revamp) adds a new icon on the right side of the Kingdom screen,
  Super Bounties add new bosses, and the Gift Workshop daily craft limit goes from 10 to 13.
  New buttons on the home screen are exactly why 1.97.0 added the `↻` recapture button on each
  template card; no engine change is needed for the new content.

### 6. What's new card and scroll anchoring

- MDN `overflow-anchor` — https://developer.mozilla.org/en-US/docs/Web/CSS/overflow-anchor
  browsers adjust the scroll position to keep content stable when something above the viewport
  changes. The what's new card is shown after the first paint (it waits for `/api/update`), so
  the browser scrolled the page down by the card height and the banner opened out of view.
  `#view-control { overflow-anchor: none; }` turns that off for the control view; the page stays
  at the top when the card appears.

## Sources

- https://hub.cookierun-kingdom.com/news-hub/updates-hub/december-16-update-notice
- https://developer.mozilla.org/en-US/docs/Web/CSS/overflow-anchor
- https://github.com/Fluffer/AutoClicker
- https://store.steampowered.com/app/4775730/Multi_Auto_Clicker/
- https://learn.microsoft.com/en-us/windows/win32/shell/notification-area
- https://learn.microsoft.com/en-us/windows/win32/uxguide/winenv-notification
- https://seiyafunaokajp.github.io/BlueCaster/usage.html
- https://openvpn.net/connect-docs/tutorials/tutorial--set-launch-options-windows-and-macos/
