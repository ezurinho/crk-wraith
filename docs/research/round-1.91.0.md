# Research note - round 1.91.0 (2026-12-22)

Scope: what a Cookie Run: Kingdom daily helper still gets wrong or misses.
Sources were read on 2026-12-22.

## Sources

- Gamertag Mythras, "Cookie Run Kingdom Daily Checklist":
  <https://gamertagmythras.com/blog/cookie-run-kingdom/crk-daily-checklist> -
  the game day resets at 00:00 GMT+9 (15:00 UTC), not at the player's local
  midnight. The five-minute core routine is: claim the login reward and mail,
  spend energy below the cap, finish daily quests, do the free shop pulls,
  send and accept Cookie House / friend gifts, and tap the guild check-in.
  Arena tickets, guild battle and event dailies come after that.
- Gamertag Mythras, "Cookie Run Kingdom Kingdom Pass Guide":
  <https://gamertagmythras.com/blog/cookie-run-kingdom/crk-kingdom-pass-guide> -
  the Kingdom Pass day also flips at midnight GMT+9.
- Gaming Tools Hub, "CRK Event Timers":
  <https://gamingtoolshub.com/tools/crk-event-timers> - daily reset is 00:00
  KST, which is 15:00 UTC.
- Trendsmask, "When does Cookie Run Kingdom daily reset":
  <https://trendsmask.com/when-does-cookie-run-kingdom-daily-reset-9001471.html> -
  same reset time; players in the US see it in the morning (09:00 CST in
  winter), not at midnight.
- CookieRun Wiki, "Kingdom Pass":
  <https://cookierun.wiki/w/Kingdom_Pass> - pass missions and daily rewards
  follow the 00:00 KST reset.
- Reddit r/Cookierun, "What is the daily reset time?":
  <https://www.reddit.com/r/Cookierun/comments/lss070/what_is_the_daily_reset_time/> -
  players confirm the reset is midnight KST and ask why their checklist
  flips at a different hour.
- Reddit r/CookierunKingdom, "Daily chores taking WAAY to much time":
  <https://www.reddit.com/r/CookierunKingdom/comments/1kuxa02/daily_chores_taking_waay_to_much_time/> -
  players list the daily chores (world exploration, arena, beast raid, boss
  rush, card minigame, mines, friend gifts) and want a simple reminder so
  they do not forget the small ones.
- Pro Game Guides, "Where to claim all free daily rewards in Cookie Run
  Kingdom":
  <https://progameguides.com/cookie-run-kingdom/where-to-claim-all-free-daily-rewards-in-cookie-run-kingdom/> -
  free daily rewards include mail, shop pulls, friend gifts and guild
  check-in.
- GitHub bots for Cookie Run: Kingdom:
  - <https://github.com/Thiti-Dev/ckdom-bot> - daily task bot with a task
    list and a daily reset clock.
  - <https://github.com/hajin-park/cookie-run-kingdom-bot> - YOLOv10
    production farming bot; logs every step so the user can see what ran.
  - <https://github.com/JueXiuHuang/CookieRun-Kingdom-Auto-Farm> - farm
    loop with a daily routine.
  - <https://github.com/b2501608-blip/cookie-run-autopilot> - autopilot
    with a daily goal and a status log.
  - <https://github.com/max180643/cookierun-classic-bot> - older bot with
    a daily checklist and a reset timer.
- Earlier round note: `docs/research/round-1.85.0.md` - paid bots sell
  friend hearts, gift boxes, guild check-in and daily goal pings.

## What was missing in 1.90.0

1. **The daily checklist reset at the wrong time.** `dailyDay()` used the
   PC's local date and the all-done line said `next reset at midnight`. The
   game resets at 00:00 KST (15:00 UTC), so a player in the US saw the list
   flip at local midnight, hours after the game had already reset. A
   checklist ticked after 15:00 UTC was saved under the old day and could
   vanish or stay on the wrong day.
2. **Friend gifts were not on the list.** The community five-minute routine
   puts friend gifts next to the shop pulls and guild check-in. The 1.74.0
   list had eight items and skipped friend gifts, so the free daily hearts
   and coins were easy to forget.
3. **No way to find a line in the log.** The Log card had level filters
   (all / info / tap / warn / error) and live counts, but a long run log
   could not be searched for an action name, a template or an error word.
4. **No daily goal ping.** The today strip showed the tap goal bar, but
   nothing told the user when the goal was reached. Paid bots send a daily
   goal message; crk-wraith had webhooks for run events only.
5. **No toast when the goal is reached.** The goal cell turned green, but a
   user looking at another card could miss it.

## What 1.91.0 does

- **Game reset day and time.** `CRK_RESET_UTC_HOUR = 15`, `dailyResetAt()`
  returns the next 15:00 UTC, `dailyResetText()` prints it in local HH:MM,
  and `dailyDay()` adds 9 hours and reads the UTC date, so the saved day is
  the KST game day. The all-done line reads
  `all done today · next reset at HH:MM` and the line title explains
  `Cookie Run: Kingdom resets at 00:00 KST (15:00 UTC)`.
- **Friend gifts.** The checklist has nine items now: login reward + mail,
  spend energy below cap, daily quests, free shop pulls, friend gifts,
  guild check-in, arena tickets, guild battle and event dailies. The pill
  starts at `0/9`.
- **Log search.** `#logSearch` sits at the end of the filter row. Typing a
  word keeps only the lines that contain it (case-insensitive) and works
  with the level filter. When nothing matches, the log shows
  `no log lines match`. New lines are filtered as they arrive and clearing
  the box shows every line again. On phones the search box takes its own
  full row.
- **Webhook `daily_goal`.** `WEBHOOK_EVENTS` adds `daily_goal` as an opt-in
  event (defaults stay `stopped`, `failure_limit`, `auto_restart`). The
  Actions view has a `daily goal` toggle. `AppState.snapshot()` calls
  `_maybe_goal_webhook(today)`: when `tap_goal > 0` and `taps >= tap_goal`,
  it sends one `daily_goal` webhook with reason
  `daily tap goal reached (N/M taps)` and saves the day in
  `reports/goal_day.json`, so it fires once per day and not again after a
  restart. If no URL is set or the event is not ticked, nothing is sent and
  the day is not marked.
- **Daily goal toast.** `renderToday()` remembers the last goal percent for
  the day and shows `daily tap goal reached` when it crosses 100% while the
  page is open. Opening the page after the goal is already done does not
  toast, and a new day starts clean.
