# Round 1.96.0 research — start delay, launch on start, run end sound, skip this version, Ctrl+Alt+R, today in the tray

Date: 2026-12-23

## What I looked at

- **Cookie Run: Kingdom Daily Checklist (Mythras, updated Oct 17, 2026)** —
  https://gamertagmythras.com/blog/cookie-run-kingdom/crk-daily-checklist. The core loop is still
  the same: claim login and mail, spend energy below the cap, daily quests, free shop pulls,
  Guild check-in, Arena tickets, Guild Battle and event dailies. The guide repeats one thing: the
  daily caps reset on a timer (00:00 KST / 15:00 UTC), so the app should show how much was done
  today at a glance. That is why 1.96.0 puts today's taps in the tray tooltip.
- **Cookie Run Wiki — Kingdom Pass** — https://cookierun.wiki/w/Kingdom_Pass. Daily missions reset
  at midnight GMT+9, which matches the reset the daily card already counts down to.
- **MuMu Player help — multiple instances** —
  https://www.mumuplayer.com/help/win/improve-multi-instance-performance.html. Lower resolution
  and one instance at a time keeps the CPU low; an emulator can take a few seconds to paint the
  game after the launch command, which is what the new start delay is for.
- **Microsoft Support — Notifications and Do Not Disturb in Windows** —
  https://support.microsoft.com/en-us/windows/experience/notifications-and-do-not-disturb-in-windows
  and **Thurrott — Do Not Disturb and Focus** —
  https://www.thurrott.com/books/windows-11-field-guide/archived-22h2/275280/do-not-disturb-and-focus.
  When Do Not Disturb is on, installed apps cannot show notification banners or play sounds. A
  tray balloon can be swallowed by Focus Assist, so an optional sound when a run ends gives the
  person a second signal that they can turn on or off.
- **Microsoft Learn — How to Implement Tooltips for Status Bar Icons** —
  https://learn.microsoft.com/en-us/windows/win32/controls/implement-tooltips-for-status-bar-icons.
  The tray tooltip is the place for a short status line; crk-wraith already shows the engine state
  there, and 1.96.0 adds today's taps and the daily goal.
- **OP Auto-Clicker and other clickers** — https://sourceforge.net/directory/auto-clickers/?page=4
  and https://steamcommunity.com/sharedfiles/filedetails/?id=3290415860. Clickers and macro tools
  offer a start delay so the person can switch to the right window before the first click lands.
  crk-wraith now has `start_delay_s` (0–30 s) with a visible countdown.
- **ADB launch command** —
  https://stackoverflow.com/questions/4567904/how-to-start-an-application-using-android-adb-tools.
  `adb shell monkey -p <package> -c android.intent.category.LAUNCHER 1` brings the game to the
  front; 1.96.0 runs it before the start when `launch_on_start` is on, so pressing Start opens the
  game for you.
- **Desktop update patterns: skip a version** — Google Chrome's update flow
  (https://support.google.com/chrome/answer/95414) always updates without a choice, which is the
  opposite problem for a self-updating bot: if a new release breaks a template or a routine, the
  user needs a way to stay on the current version until a newer one is out. 1.96.0 adds a
  **skip** button in the update panel that stops the background updater from installing that one
  version, while **update now** still works on demand.

## What was missing in crk-wraith

1. Pressing Start tapped the game straight away. With the focus gate off, or when the emulator was
   still painting the game after the launch command, the first taps could land on a loading screen.
2. Starting the engine did not open the game; the user had to press **open game** first or switch
   to MuMu by hand.
3. The tray balloon can be hidden by Windows Do Not Disturb, and there was no sound option.
4. The updater always installed the newest release. There was no way to skip a version that broke
   something and wait for the next one.
5. The tray menu had **run routine once**, but no global hotkey for it; `Ctrl+Alt+S/P/O` existed.
6. The tray tooltip showed the engine state and taps of the run, not how many taps were done today
   toward the daily goal.

## What 1.96.0 ships

- **Start delay** — `start_delay_s` (0–30 s, default 0). After any engine start the loop waits
  that long before the first tick, logs `starting in N s — get the game in front` and
  `start delay over — first tick now`, and reports `starting_in` seconds in `/api/state`. The
  transport bar says `starting in N s — bring the game to the front`, the Engine card says
  `starting in N s — the first tick is on its way`, and the engine pill shows `starting Ns`.
  **Stop** cancels the wait. The setting sits in the timing section of the Actions view.
- **Launch game on start** — `launch_on_start` (default off, matching and focus section). Before
  the engine starts (Start, run routine once, tray, hotkey, schedule) `_launch_for_start()` runs
  the open game command and logs `game launched (<package>)`; a failure logs `could not open the
  game before start: …` and the start goes on.
- **Sound when a run ends** — `notify_sound` in `config/app.json` (default off) with a new App
  card toggle `sound when a run ends`. A run that ends on its own while the window is hidden or
  minimized plays a short Windows chime (`winsound.MessageBeep`) next to the tray balloon; demo
  mode never beeps.
- **Skip this version** — `skipped_version` in `config/app.json`. The update panel has a **skip**
  button next to **update now** (it becomes **unskip**), the status line reads
  `vX is out on github (skipped)` and the row says `you skipped vX — auto update stays off for
  this version`. The background updater logs `update: vX skipped` and does not install that
  version; a newer release is offered normally, and **update now** still installs on demand.
  `GET /api/update` returns `skipped` and `skipped_version`; **unskip** shows the release again.
- **Ctrl+Alt+R** — new global hotkey that runs the routine once (same handler as the tray item);
  the App card hint lists it.
- **Today in the tray tooltip** — `tooltip_text` takes today's taps and the daily goal
  (`CRK Wraith — idle · today 120/400`, `CRK Wraith — running · 12 taps · today 40`), fed by the
  today summary and `daily_tap_goal` from `desktop.engine_state()`.
