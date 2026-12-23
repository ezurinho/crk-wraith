# Research note - round 1.92.0 (2026-12-22)

Scope: what a daily Cookie Run: Kingdom helper still misses after 1.91.0.
Sources were read on 2026-12-22.

## Sources

- CookieRun Wiki, "Kingdom Pass":
  <https://cookierun.wiki/w/Kingdom_Pass> - the daily missions reset at
  midnight GMT+9 and list: play in the Kingdom Arena, complete 2 bounties,
  use 40 stamina jellies, use 20 juicy stamina jellies, claim a Fountain
  reward, produce something 20 times, send a Balloon Expedition and use a
  Time Jumper. Seasonal missions add wishes from the Tree, loading the
  Train and gacha pulls.
- Cookie Run: Kingdom Wiki (Fandom), "Beast Raid":
  <https://cookierunkingdom.fandom.com/wiki/Beast_Raid> - multi-team boss
  mode with action buttons and phases; a bot has to tap the right button
  at the right time, so a short routine with a stop template fits better
  than one long script.
- Reddit r/CookieRunKingdoms, "Is there bots or automation tools for this
  game?":
  <https://www.reddit.com/r/CookieRunKingdoms/comments/1uw2xr4/is_there_bots_or_automation_tools_for_this_game/> -
  players ask what is safe to use and worry about detection; they want
  small, controlled runs, not a 24/7 loop.
- Reddit r/CookieRunKingdoms, "VV Auto clicker for Cookie Run Kingdom,
  has anyone tried it?":
  <https://www.reddit.com/r/CookieRunKingdoms/comments/1k9qqcc/vv_auto_clicker_for_cookie_run_kingdom_has_anyone/> -
  same question: people want a simple helper with clear limits.
- Reddit r/Robotmon, "Cookie run: Kingdom AUTO production, star jelly,
  train, ballon, fountain, wishing tree so that you can enjoy the game!":
  <https://www.reddit.com/r/Robotmon/comments/oyyuoj/cookie_run_kingdom_auto_production_star_jelly/> -
  the paid bot feature list: monitor and restart the emulator, guild
  check-in, dragon and alliance battle, auto bounty, production, lab
  research, trade ships, wishes, fountain, balloon and trains.
- Reddit r/CookieRunKingdoms, "Auto production":
  <https://www.reddit.com/r/CookieRunKingdoms/comments/1l94y78/auto_production/> -
  players point at the sugar gnome lab production dashboard for automatic
  production.
- Reddit r/CookieRunKingdoms, "Does anyone else think 2 hr cooldown for
  arcade arena tickets is CRAZY":
  <https://www.reddit.com/r/CookieRunKingdoms/comments/1mir5ea/does_anyone_else_think_2_hr_cooldown_for_arcade/> -
  arena tickets refill on a timer; players run arena in short bursts.
- Reddit r/CookieRunKingdoms, "Quick Rant About Arena":
  <https://www.reddit.com/r/CookieRunKingdoms/comments/1lqou7r/quick_rant_about_arena_sorry_for_flair/> -
  arena is a daily chore players want to finish and leave.
- XRobotmon, "CookieRunKingdom XRobotmon":
  <https://www.cookierunkingdom.app/en> - paid bot sells daily rewards,
  fountain, hot air balloon, trains, tropical islands, guild check-in,
  research, PvP, safety stock and auto wishes.
- GitHub CRK bots:
  - <https://github.com/hajin-park/cookie-run-kingdom-bot> - production
    farming bot with a YOLOv10 model.
  - <https://github.com/Thiti-Dev/ckdom-bot> - daily task bot with a task
    list and a reset clock.
- Earlier notes: `docs/research/round-1.91.0.md` (game reset at 00:00 KST
  / 15:00 UTC, friend gifts) and `docs/research/round-1.85.0.md` (paid bot
  feature matrix).

## What was missing in 1.91.0

1. **The daily goal did not stop anything.** `daily_tap_goal` drew a bar
   and sent a webhook, but the engine kept running past the goal. A player
   who wants "play until the daily goal, then stop" had to watch the bar
   or guess a `max_runtime_s`.
2. **The daily goal webhook needed the dashboard open.** `_maybe_goal_webhook`
   ran from `snapshot()`, which the browser polls. With the tab closed the
   server never called it, so the `daily_goal` ping could be missed.
3. **No way to delete one run.** The history had "clear history" (wipes
   every run) and the run journal, but a single bad or test run could not
   be removed without losing the rest.
4. **No live reset countdown.** The daily card only showed the reset time
   after every item was ticked; while working through the list there was
   no "reset in 2h 10m" hint.
5. **Two free daily chores were missing.** The Kingdom Pass daily missions
   include "Claim a Fountain reward" and "Send a Balloon Expedition"; the
   checklist had nine items and skipped both.
6. **No keyboard shortcut for the log search.** The search box from 1.91.0
   needed a mouse click; `/` is the usual search key.

## What 1.92.0 does

- **Stop at daily goal.** New config field `stop_at_daily_goal` (default
  off). `Engine` takes an optional `taps_today` callable; `AppState`
  passes `_taps_today()` (today's finished runs plus the live run).
  `Engine._stop_reason` returns `daily tap goal reached (N/M taps)` when
  `stop_at_daily_goal` is on, `daily_tap_goal > 0` and today's taps reach
  the goal. `stop_kind` maps it to `daily_goal`. The run ends like any
  natural stop: stop frame saved, `stopped` webhook sent. The Actions view
  has a `stop at goal` toggle under the daily tap goal field.
- **Daily goal webhook without the dashboard.** `AppState._scheduler_loop`
  calls `_goal_tick()` every tick; when a webhook URL is set, `daily_goal`
  is subscribed and `daily_tap_goal > 0`, it calls `_maybe_goal_webhook`
  with today's summary. `snapshot()` still calls it too, so both paths
  share the once-per-day marker in `reports/goal_day.json`.
- **Delete one run.** `Engine.delete_run(started_at, ended_at)` removes one
  row from memory and rewrites `reports/runs.jsonl` without it (other rows
  and older file-only rows stay). `AppState.delete_run` logs
  `run deleted — N taps`; `POST /api/history/delete` with
  `{started_at, ended_at}` returns `{"deleted": row}`, 404 when no run
  matches and 422 for a bad body. The run detail panel has a `delete run`
  button; deleting also unpins the run and closes the panel.
- **Live reset countdown.** `dailyResetIn()` / `dailyResetInText()` print
  `reset in 2h 10m`, `reset in 45m` or `reset in <1m` in `#dailyReset` in
  the daily card head, with a title explaining the 00:00 KST / 15:00 UTC
  reset. `refreshDaily()` updates the countdown every minute and repaints
  the list when the game day flips.
- **Fountain and balloon.** The checklist has eleven items now: login
  reward + mail, spend energy below cap, daily quests, free shop pulls,
  friend gifts, guild check-in, arena tickets, guild battle, event
  dailies, fountain reward and balloon expedition. The pill starts at
  `0/11`.
- **`/` focuses the log search.** Pressing `/` focuses and selects the
  search box when the Log card is visible; Esc clears the search, a second
  Esc leaves the box. The shortcut list shows `/ search the log`.
