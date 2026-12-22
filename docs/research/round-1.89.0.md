# Research note - round 1.89.0 (2026-12-22)

Scope: what a Cookie Run: Kingdom autoplay user still does by hand after 1.88.0,
and which gaps Crk Wraith can close next. Sources were read on 2026-12-22.

## Sources

- ADB Handbook, "adb shell input: tap, swipe, type text and send keyevents":
  <https://adbhandbook.com/blog/adb-shell-input-tap-swipe-text-keyevent> -
  `input swipe x1 y1 x2 y2 [duration_ms]` is the only drag gesture; `input tap`
  has no duration, so a long press is a zero-distance swipe. Coordinates are
  physical pixels from `wm size`.
- Android testing skills, "injecting input and state":
  <https://github.com/skydoves/android-testing-skills/blob/main/adb/control/injecting-input-and-state/SKILL.md> -
  `input swipe` defaults to about 300 ms when the duration is omitted;
  `draganddrop` is a different event stream and is not needed for lists.
- Ghost in the Droid, "Record Macros":
  <https://ghostinthedroid.com/guides/macros/> - a macro is a list of taps,
  swipes and waits. Macros are coordinate based, so they break when the layout
  changes, and they have no conditional logic. That is why image matching stays
  the main engine and a macro is only for short fixed sequences.
- MTAutoClicker, "Macro Recorder and Playback":
  <https://community.mtautoclicker.net/guide/android/macro-recorder-and-playback/> -
  a recorder captures taps, long presses, swipes, drag paths and the delays
  between them, then plays them back in order.
- Cookie Run: Kingdom Daily Checklist (gamertagmythras, 2026-06-17):
  <https://gamertagmythras.com/blog/cookie-run-kingdom/crk-daily-checklist> -
  the daily loop: login reward and mail, spend energy, daily quests, free shop
  pulls, friend gifts, guild check-in, arena tickets, guild battle.
- Cookie Run: Kingdom Wiki, "Friends":
  <https://cookierunkingdom.fandom.com/wiki/Friends> - the friends list holds
  up to 50 players and is sorted by messages, name, last login, kingdom level
  or affinity; sending gifts walks a long list.
- XRobotmon Cookie Run: Kingdom page: <https://web.robotmon.app/en/cookie-kingdom>
  and Cookie Funbot: <https://cookiefunbot.com/> - the paid tools sell daily
  chores, gifts, mail, arena and a macro recorder. The 1.85.0 note in this
  folder covers the rest of the paid tools.
- PyImageSearch, "Multi-scale Template Matching using Python and OpenCV":
  <https://pyimagesearch.com/2015/01/26/multi-scale-template-matching-using-python-opencv/> -
  template matching is translation invariant only; a resolution change needs a
  new scale. Crk Wraith already handles that with `template_width`.

## What was still manual in 1.88.0

1. **No swipe at all.** The engine could tap and long-press in place, and the
   live screen could send one tap. Lists that need a drag (mail, friends, shop,
   guild, event pages) still had to be scrolled by hand in MuMu.
2. **No macro recorder.** MuMu's built-in recorder and the paid bots can record
   a short tap/swipe sequence and replay it. Crk Wraith had tap screen and
   swipe screen (new) but no way to save a sequence and play it back.
3. **Port scan only filled the first port.** When several MuMu instances
   answered, the hint listed them as text and the user had to type the port by
   hand.

## Gap chosen for this round

- **Swipe** - `Device.swipe(x1, y1, x2, y2, ms)` sends `input swipe` clamped to
  the screen. The live screen gets a `swipe screen` mode: drag on the frame to
  send one swipe, with a line marker and a duration that follows the drag
  length (150-1200 ms). `POST /api/device/swipe` is the route; it refuses while
  the engine is running (a manual pause lets it through), like the manual tap.
  Each action can also carry `swipe: [x1, y1, x2, y2, ms]`: when it matches,
  the engine swipes instead of tapping. That is how a bot scrolls a list.
- **Macros** - `crkwraith/macros.py` stores short tap/swipe sequences in
  `<home>/macros/<name>.json` (max 100 steps, delays 0-60 s, atomic writes).
  The Macros card records the taps and swipes sent from the live screen, saves
  them under a name, and plays them back with `POST /api/macros/{name}/play`
  (loops 1-50, speed 0.25-4x, stop button). Playback refuses while the engine
  is running and stops on a device error.
- **Scan picker** - after **scan ports**, every emulator that answered shows as
  a button; one click connects to that port.
- **Cleanup** - the duplicate lost-window check in `FullAutoDriver.tick` is
  gone (the first check already covers it).

Skipped this round: multi-instance at the same time, cloud phone, captcha
solving and multi-scale matching (needs a real resolution change to verify).
