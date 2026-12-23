# Round 1.95.0 research — what's new after an update, get started card, open game, tray run routine once

Date: 2026-12-23

## What I looked at

- **Cookie Run: Kingdom update hub** — https://hub.cookierun-kingdom.com/news-hub/updates-hub/december-16-update-notice
  (Decadent Choco Cake Tower: Challenge Mode, Bake My Heart mini-game) and
  https://hub.cookierun-kingdom.com/news-hub/updates-hub/december-2-update-notice
  (Arcade Arena: Super Mayhem, Dec 2–15). The game keeps adding time-limited modes and events,
  so the daily loop changes every few weeks and the app has to tell the user what changed after
  an update instead of leaving the changelog hidden in the update panel.
- **Cookie Run: Kingdom Wiki — List of Updates** — https://cookierunkingdom.fandom.com/wiki/List_of_Updates.
  Confirms the cadence: a new update every two weeks with new events, passes and daily gifts.
- **Onboarding and first launch (Lisa docs)** — https://docs.lisaos.dev/ui/27-onboarding. Two rules
  that fit a desktop bot: a first-run checklist that tells the person the next step, and a
  **What's New** sheet "once per version, at most: a sheet the person dismisses, with what changed
  for them and nothing else. Never at every launch."
- **Microsoft PowerToys SCOOBE spec** — https://github.com/microsoft/PowerToys/blob/main/doc/specs/SCOOBE.md.
  The "Settings / What's new after an update" dialog: shown once after the installed version
  changes, with the highlights of that version and a single dismiss action.
- **Microsoft Learn — First Experience (Win32 UX guide)** — https://learn.microsoft.com/en-us/windows/win32/uxguide/exper-first-exper
  and **Fluent 2 onboarding** — https://fluent2.microsoft.design/onboarding/. Offer information when
  people are ready for it: a short checklist with one action per step beats a wall of settings.
- **ADB launch** — https://stackoverflow.com/questions/4567904/how-to-start-an-application-using-android-adb-tools.
  `adb shell monkey -p <package> -c android.intent.category.LAUNCHER 1` (or `am start`) opens an
  app without knowing its activity name. crk-wraith's full auto already used this command to bring
  the game back to the front, but the Device card had no button for it.
- **Cookie Run Kingdom bot thread (epicnpc)** — https://www.epicnpc.com/threads/cookie-run-kingdom-bot.1856870/.
  The paid bot advertises "collects, produces, tree of wishes, balloon dock, train station" as one
  loop; crk-wraith covers those with the collect preset and the daily checklist.

## What was missing in crk-wraith

1. After an auto-update the app never said what changed. The changelog only lived inside the
   update panel, and a fresh install had no way to tell "first run" from "updated from 1.94.0".
2. A fresh install dropped the user on the dense Control view with no guide: connect MuMu, capture
   a template, start the engine were three things to discover on their own.
3. The Device card had connect, scan ports and auto, but no way to open Cookie Run: Kingdom on
   the emulator (full auto did it internally only).
4. The tray menu had open, start or stop, pause and quit, but no "run routine once".
5. Start with Windows opened a minimized taskbar button even when the tray icon was up; it should
   live in the tray only.

## What 1.95.0 ships

- **What's new after an update** — `#whatsNew` at the top of Control shows the new version and up
  to three bullets from the bundled changelog. It only shows when a previous version was already
  seen (`localStorage` `crk-seen-version` differs from the running version) and the version was
  not dismissed (`crk-whatsnew`); a fresh install just remembers the version. **got it** stores
  the version and hides the card until the next update.
- **Get started card** — `#startCard` at the top of Control lists three steps with live state:
  connect MuMu (`auto connect`), capture a template (focuses the template name and scrolls to the
  live screen) and start the engine. Done steps get a check mark and a disabled button; the card
  hides itself when all three are done or after **dismiss** (`localStorage` `crk-start-dismissed`).
- **Open game** — `POST /api/device/launch` runs `adb shell monkey -p <require_package> -c
  android.intent.category.LAUNCHER 1` through the new `Device.launch_game` (the demo device records
  the launch and focuses the game). The Device card has an `open game` button that toasts
  `game launched (com.devsisters.ck)` and logs it; 400 with no device, 502 on adb failure.
- **Tray: run routine once** — the tray menu gains `run routine once` (gray while the engine is
  running) wired to `state.engine_run_routine()`; a failed start logs `tray run routine failed`.
- **Start with Windows opens in the tray** — when `--background` starts with the tray icon up, the
  window hides itself on `shown` instead of leaving a minimized taskbar button; without the tray
  it still starts minimized.
