# Research note - round 1.85.0 (2026-12-22)

Scope: what the free and paid Cookie Run: Kingdom automation tools ship today,
and which gap Crk Wraith closes next. Sources were read on 2026-12-22.

## Sources

- Cookie Funbot (paid, Thai, from 19 THB): <https://cookiefunbot.com/> -
  LDPlayer + MuMu Player 12, six farm modes, macro recorder, multi-instance,
  scheduled play, human-like timing jitter, friend hearts, treasure/powder
  automation, gift boxes.
- CookieRunBot (paid, 29 THB for 1 day / 99 THB for 7 days):
  <https://cookieafk.com/en/features> and <https://cookieafk.com/en/pricing> -
  ADB control (keeps working covered), auto-restart after every run, simple
  panel with Start / timing sliders / live log and counters (runs, run time,
  uptime), captcha solving for Cookie Run: Classic.
- CookieRunBot Thai (paid, 20-25 THB/day, 450 THB/30 days):
  <https://www.cookierunbot.com/> - web control, auto restart, daily tasks,
  treasure upgrades, Line notifications, multi-instance on higher tiers.
- XRobotmon (paid cloud, listing at about USD 0.73/day for Cookie Run:
  Kingdom; USD 21.99/30 days on the pricing page):
  <https://web.robotmon.app/en/cookie-kingdom>,
  <https://robotmon.app/en/pricing> and
  <https://www.reddit.com/r/Robotmon/comments/oyyuoj/cookie_run_kingdom_auto_production_star_jelly> -
  24/7 cloud phone, production/trade manager, guild check-in, PvP, research,
  free trial, no local emulator.
- MuMu Player Operation Recorder (free, built in):
  <https://www.mumuplayer.com/help/win/operation-recording-guide.html> - record
  taps/swipes; stop conditions: execute xx times, by execution time, or
  infinitely; loop interval; simulated real click.
- Best MuMu macros (2026 comparison): <https://automationmacro.com/blog/best-mumu-macros> -
  built-in recorders (MuMu, LDPlayer, BlueStacks) are linear replay only: no
  image detection, no OCR, no conditional branching, no multi-emulator portability.
- play-bot-adb (free, MIT): <https://github.com/tkdn-tk/play-bot-adb> - Python
  ADB + OpenCV for MuMu, endless autoplay, gifts on a configurable schedule,
  Fast Start / buff purchasing, instance auto-detection, capture tool.
- Kaidum (free): <https://github.com/jmorajame/cookie-run-kingdom-helper> -
  standalone ADB + OpenCV bot with stage, dungeon and event modes.
- Community threads: <https://www.reddit.com/r/CookierunKingdom/comments/1k6asef/why_cant_i_use_a_auto_clicker_to_make_my_life>
  and <https://www.ldplayer.net/games/cookie-run-kingdom-on-pc.html> -
  players use emulator recorders for repeated tapping and rerolls; linear
  macros are the common free baseline.

## Comparison

| Feature | Cookie Funbot | CookieRunBot | XRobotmon | MuMu recorder | play-bot-adb / Kaidum | CRK Wraith 1.85.0 |
|---|---|---|---|---|---|---|
| Price | from 19 THB | 29 THB/day, 99 THB/week | ~USD 0.73/day cloud | free | free (MIT) | free, MIT, local |
| Runs where | local emulator | local emulator (ADB) | cloud phone | local emulator | local MuMu (ADB) | local MuMu (ADB) |
| Image detection / smart taps | yes | yes | cloud AI | no (linear replay) | yes (OpenCV) | yes (template match + ROI + gates) |
| Full auto loop, no Start button | farm modes | yes | yes | no | endless autoplay | yes (top bot, resumes at boot) |
| Stop after N executions | scheduled play | no explicit session cap | plan-based | yes (execute xx times) | rounds optional | **rounds this session (new)** |
| Daily round budget + left today | no | no | plan-based | no | no | yes |
| Week/day stats, history, reports, export | counters | counters (runs, uptime) | cloud dashboard | no | log window | yes (cells, CSV, HTML/MD reports, stop frames) |
| Schedule, night/quiet window | scheduled play | no | 24/7 cloud | loop interval | gift interval | routine schedule + auto restart |
| Multi-instance | yes | 1 PC key | cloud multi | per instance | no | no (listed limitation) |

## Gap chosen for this round

Both paid web-panel tools show counters but no "stop after N runs in this
session" control; MuMu's free recorder has exactly that stop condition ("Execute
xx times") and XRobotmon plans runs around a session. CRK Wraith already had
`full_auto_rounds` in the config (0 = keep repeating) but the Auto card only
exposed rounds per day, the toggle sent a hardcoded `{rounds: 0}` so the saved
value was ignored, and saving Auto card settings (daily rounds, open the game
if closed) was not applied to the running top bot until it restarted.

Changes adopted:

- **Rounds this session** field (`#autoRounds`, 0-1000, 0 = until you turn it
  off) in the Auto card, saved as `full_auto_rounds` and honoured by the full
  auto toggle (it now posts without a body, so the server reads the config).
- **Live settings** - `set_config()` calls `_sync_fullauto_config()` and
  updates the running plan's daily budget, launch switch and session limit (the
  limit only when the config value changed, so an explicit API `rounds` override
  is kept when other settings are saved). The copy buttons refresh right after
  a save.
- **Copy settings** adds `rounds this session unlimited|N` (`session_label()`).
- The `round` cell already renders `2 / 5` when a session limit is set.

Skipped this round: cloud phone, captcha solving, multi-instance, macro
recorder and gift/heart automation (out of scope for the local MuMu ADB
dashboard; several need account credentials or extra screens to verify live).
