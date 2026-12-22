# Research note - round 1.87.0 (2026-12-22)

Scope: what a daily Cookie Run: Kingdom autoplay user still does by hand, and
which small gaps Crk Wraith can close next. Sources were read on 2026-12-22.

## Sources

- ADB Handbook, "adb shell input: tap, swipe, type text and send keyevents":
  <https://adbhandbook.com/blog/adb-shell-input-tap-swipe-text-keyevent> -
  `input tap` has no duration; a long press is `input swipe x y x y <ms>` in
  place; tap and swipe coordinates are physical pixels from `wm size`; a
  script needs a pause between taps because `input` cannot see the screen.
- Cookie Run: Kingdom Daily Checklist (gamertagmythras, 2026-06-17):
  <https://gamertagmythras.com/blog/cookie-run-kingdom/crk-daily-checklist> -
  the daily loop: login reward and mail, spend energy below the cap, daily
  quests, free shop pulls, friend gifts, guild check-in, arena tickets, guild
  battle. Mail and event currency expire, so a missed claim is lost.
- Cookie Run: Kingdom update and maintenance notes (CookieRun: Kingdom Wiki,
  2026-10-19): <https://www.cookierunkingdom.wiki/updates/cookie-run-kingdom-update-today> -
  servers go offline for maintenance; compensation lands in the mailbox.
- XRobotmon Cookie Run: Kingdom page: <https://web.robotmon.app/en/cookie-kingdom> -
  the paid cloud bot sells production, arena, guild, research and daily gift
  automation, plus a live stream of the robot.
- The 1.85.0 note in this folder covers Cookie Funbot, CookieRunBot, MuMu's
  operation recorder, play-bot-adb and Kaidum. The recorder and the macro apps
  are linear replay: no image detection, no branching.

## What was still manual in 1.86.0

1. **The live screen was watch-only.** The preview showed the emulator and
   accepted a drag for a crop or an ROI, but a click did nothing. Fixing a
   popup, testing a coordinate or walking a menu meant touching MuMu itself.
2. **Coordinates were typed by hand.** `tap` overrides and `recover_tap` /
   `recover_taps` are device points, and the only way to fill them was to read
   numbers off a screenshot and type `x,y`.
3. **A stop frame could not become a template.** When a new popup stopped a
   run, the engine saved the frame, but making a template for that popup meant
   waiting for it to show up live again and cropping there.
4. **Probe showed the score but not the next step.** Probe printed
   `score / threshold`; lowering the threshold to match the observed score was
   a manual edit in the Actions table.

## Gap chosen for this round

The tuning loop is: see the screen, point at the button, capture it, check the
score, set the threshold. This round closes the four manual steps in that
loop:

- **Tap the live screen** - a `tap screen` mode on the preview sends one
  `POST /api/device/tap` per click, clamps to the screen, logs
  `manual tap (x, y)` at tap level, draws a short marker and shows the device
  coordinates under the pointer. Refused while the engine is tapping; a manual
  pause lets it through. `hold_ms` uses the long-press swipe from the ADB
  Handbook.
- **Pick points on the frame** - the `◎` buttons write the clicked point into
  `action.tap`, `recover_tap` or the next `recover_taps` point (max 4) in the
  draft.
- **Crop a template from a stop frame** - `crop template` loads the saved stop
  frame into the same crop overlay and saves through `POST /api/templates`.
- **Use a probe score as threshold** - probe rows carry `suggested` (score
  minus 0.05, only when the score is at least 0.5) and a `use 0.XX` button
  writes it into the draft threshold.

Nothing here talks to the game or the network: every path is local, and the
tests use the synthetic demo device.
