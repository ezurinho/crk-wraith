"""Autonomous top bot for Cookie Run: Kingdom.

The top bot drives the whole session with no input:

  check device -> check game in front (launch it when closed) -> play a routine
  pass -> next chore -> next round -> repeat

``FullAutoPlan`` is the pure, bounded state machine (chores in order, rounds,
daily round budget, a short history of decisions). ``FullAutoDriver`` connects it
to the real ``AppState``/engine:

* never relaunches the game while it is already in front (the package is read
  from the device before every pass; the launch is sent only when another
  package is focused);
* waits for the device and for the game with a backoff instead of hammering
  the emulator, and stops with ``game window lost`` when the game stays away
  past the limit;
* stops at the daily round budget (saved per local day in
  ``reports/fullauto_day.json`` so a restart keeps the count) or when the user
  turns it off;
* never starts a second pass while one is running;
* keeps a short decision history (state, detail, time) for the Auto card.

Everything is pure enough to test with a fake clock and a fake device.
"""
from __future__ import annotations

import datetime
import json
import threading
import time
from pathlib import Path

APP_PACKAGE = "com.devsisters.ck"
PHASES: tuple[str, ...] = ("kingdom", "missions", "gifts", "arena", "stages", "collect", "level_up")
PHASE_LABEL: dict[str, str] = {
    "kingdom": "kingdom — collect kingdom rewards",
    "missions": "missions — claim finished missions",
    "gifts": "gifts — open mail and gifts",
    "arena": "arena — run arena tickets",
    "stages": "stages — farm stages",
    "collect": "collect — pick up rewards",
    "level_up": "level up — spend earned levels",
}
MAX_ROUNDS_DEFAULT = 0          # 0 = keep repeating forever
PAUSE_AFTER_PASS_S = 5.0        # small gap between two routine passes
GAME_WAIT_S = 10.0              # wait after asking the device to open the game
GAME_WAIT_MAX_S = 60.0
LOST_WINDOW_LIMIT_S = 180.0     # game not in front this long -> stop ("game window lost")
RETRY_BACKOFF_S: tuple[float, ...] = (2.0, 5.0, 15.0)
HISTORY_MAX = 12


def _today(moment: float) -> str:
    return datetime.date.fromtimestamp(moment).isoformat()


def _week(moment: float) -> str:
    """ISO week key for the weekly counters: 2026-W52."""
    day = datetime.date.fromtimestamp(moment)
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def week_text(rounds, passes, seconds: float) -> str:
    """Text for the this-week cell: '12 rounds · 34 passes · 2h 10m'."""

    def _count(value) -> int:
        try:
            return max(0, int(float(value or 0)))
        except (TypeError, ValueError):
            return 0

    r = _count(rounds)
    p = _count(passes)
    try:
        secs = max(0.0, float(seconds or 0))
    except (TypeError, ValueError):
        secs = 0.0
    if r == 0 and p == 0 and secs <= 0:
        return "no rounds this week"
    parts = []
    if r > 0:
        parts.append(f"{r} round{'s' if r != 1 else ''}")
    if p > 0:
        parts.append(f"{p} pass{'es' if p != 1 else ''}")
    if secs > 0:
        parts.append(span_text(secs))
    return " · ".join(parts) if parts else "no rounds this week"


def span_text(seconds: float) -> str:
    """Human span for the day counter: 45s, 12m, 1h 05m, 2h."""
    total = max(0, round(float(seconds or 0)))
    if total < 60:
        return f"{total}s"
    minutes = total // 60
    if minutes < 60:
        return f"{minutes}m"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h" if minutes == 0 else f"{hours}h {minutes:02d}m"


def day_report(day: str, rounds_today: int, daily_rounds: int, passes_today: int,
               seconds: float, sessions_today: int, last_stop: str) -> str:
    """Plain-text summary of the auto day, for the copy day button."""

    def _count(value) -> int:
        try:
            return max(0, int(float(value or 0)))
        except (TypeError, ValueError):
            return 0

    rounds = _count(rounds_today)
    daily = _count(daily_rounds)
    budget = f"{rounds} / {daily}" if daily else f"{rounds} / unlimited"
    lines = [
        f"crk wraith auto day {str(day or '').strip() or '-'}",
        f"rounds {budget} · passes {_count(passes_today)} · "
        f"time today {span_text(seconds)} · sessions {_count(sessions_today)}",
        f"last stop {str(last_stop or '').strip() or 'nothing stopped yet'}",
    ]
    return "\n".join(lines) + "\n"


def day_csv(day: str, history) -> str:
    """CSV of today's auto decisions (time, state, detail), for the export day button."""

    def _clean(value) -> str:
        text = str(value or "").replace('"', "'")
        return " ".join(text.split())

    rows = ["day,time,state,detail"]
    label = str(day or "").strip() or "-"
    for item in history if isinstance(history, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            at = float(item.get("at") or 0)
            stamp = datetime.datetime.fromtimestamp(at).strftime("%H:%M:%S")
        except (TypeError, ValueError, OSError, OverflowError):
            stamp = "-"
        state = " ".join(_clean(item.get("state")).replace(",", " ").split()) or "-"
        detail = " ".join(_clean(item.get("detail")).replace(",", " ").split())
        rows.append(f'{label},{stamp},{state},"{detail}"')
    return "\n".join(rows) + "\n"


def budget_text(rounds_today, daily_rounds, seconds: float) -> str:
    """Text for the left-today cell: '6 left · ~14m', '6 left', 'done today', 'unlimited'."""

    def _count(value) -> int:
        try:
            return max(0, int(float(value or 0)))
        except (TypeError, ValueError):
            return 0

    daily = _count(daily_rounds)
    if daily <= 0:
        return "unlimited"
    rounds = _count(rounds_today)
    left = max(0, daily - rounds)
    if left == 0:
        return "done today"
    try:
        secs = max(0.0, float(seconds or 0))
    except (TypeError, ValueError):
        secs = 0.0
    if rounds > 0 and secs > 0:
        return f"{left} left · ~{span_text(secs / rounds * left)}"
    return f"{left} left"


def session_label(rounds) -> str:
    """Label for the session round limit: 'unlimited' or '5' (clamped 0..1000)."""
    try:
        value = max(0, min(1000, int(float(rounds or 0))))
    except (TypeError, ValueError):
        value = 0
    return str(value) if value else "unlimited"


def settings_text(daily_rounds, rounds_today, seconds: float, launch_enabled: bool = True,
                  session_rounds=0) -> str:
    """Plain-text summary of the auto settings, for the copy settings button.

    Line one names the summary, line two carries the two Auto card switches
    (rounds per day and open the game if closed), line three the session
    round limit and line four the day so far with the same budget text the
    left today cell shows.
    """

    def _count(value) -> int:
        try:
            return max(0, int(float(value or 0)))
        except (TypeError, ValueError):
            return 0

    daily = _count(daily_rounds)
    today = _count(rounds_today)
    per_day = f"{daily}" if daily else "unlimited"
    launch = "yes" if launch_enabled else "no"
    spent = f"{today} / {daily}" if daily else f"{today} / unlimited"
    left = budget_text(today, daily, seconds)
    return "\n".join([
        "crk wraith auto settings",
        f"rounds per day {per_day} · open the game if closed {launch}",
        f"rounds this session {session_label(session_rounds)}",
        f"today {spent} · {left}",
    ]) + "\n"


class FullAutoPlan:
    """Pure, bounded state machine for the full-auto loop."""

    def __init__(self, rounds: int = MAX_ROUNDS_DEFAULT, wait_s: float = PAUSE_AFTER_PASS_S) -> None:
        self.rounds = max(0, int(rounds))
        self.wait_s = max(0.0, float(wait_s))
        self.daily_rounds = 0               # 0 = no daily cap
        self.rounds_today = 0
        self.day = ""
        self.active = False
        self.index = 0
        self.round = 0
        self.passes = 0
        self.reason = "idle"
        self.state = "idle"
        self.next_action = "turn full auto on"
        self.last_decision = "idle — nothing started yet"
        self.started_at = 0.0
        self.next_at = 0.0
        self.history: list[dict] = []
        # 1.79: the day's activity survives restarts (time in auto, sessions,
        # passes and why the last session stopped).
        self.passes_today = 0
        self.seconds_today = 0.0
        self.sessions_today = 0
        self.last_stop = ""
        self._last_tick = 0.0
        # 1.84: the week's activity (ISO week) so the Auto card can show it.
        self.week = ""
        self.week_rounds = 0
        self.week_passes = 0
        self.week_seconds = 0.0

    # -- control ---------------------------------------------------------
    def start(self, now: float) -> None:
        moment = float(now)
        self.active = True
        self.index = 0
        self.round = 1
        self.passes = 0
        self.reason = "running"
        self.state = "starting"
        self.next_action = "check the device and the game"
        self.started_at = moment
        self.next_at = moment
        self._roll_day(moment)
        self.sessions_today += 1
        self._last_tick = moment

    def stop(self, reason: str = "stopped by hand") -> None:
        self.active = False
        self.state = "stopped"
        self.reason = reason
        self.last_stop = str(reason or "")
        self.next_action = "turn full auto on"

    def credit_time(self, now: float) -> None:
        """Add the time since the last tick to today's auto time while active."""
        moment = float(now)
        if self.active and self._last_tick > 0 and moment > self._last_tick:
            step = moment - self._last_tick
            if step <= 30.0:
                self.seconds_today += step
                self.week_seconds += step
        self._last_tick = moment

    def note(self, state: str, detail: str, now: float | None = None) -> None:
        """Record a decision: state, human detail and time; logged once per change."""
        moment = float(now) if now is not None else self.started_at
        changed = state != self.state or detail != self.last_decision
        self.state = state
        self.last_decision = detail
        if changed:
            self.history.append({"at": round(moment, 3), "state": state, "detail": detail})
            if len(self.history) > HISTORY_MAX:
                del self.history[:-HISTORY_MAX]

    # -- daily budget ----------------------------------------------------
    def _roll_week(self, now: float) -> None:
        week = _week(float(now))
        if week != self.week:
            self.week = week
            self.week_rounds = 0
            self.week_passes = 0
            self.week_seconds = 0.0

    def _roll_day(self, now: float) -> None:
        self._roll_week(now)
        today = _today(float(now))
        if today != self.day:
            self.day = today
            self.rounds_today = 0
            self.passes_today = 0
            self.seconds_today = 0.0
            self.sessions_today = 0
            self.last_stop = ""

    def count_round(self, now: float) -> None:
        self._roll_day(now)
        self.rounds_today += 1
        self.week_rounds += 1

    def budget_left(self) -> int | None:
        if not self.daily_rounds:
            return None
        return max(0, self.daily_rounds - self.rounds_today)

    # -- steps -----------------------------------------------------------
    def phase(self) -> str | None:
        if not self.active:
            return None
        return PHASES[self.index]

    def due(self, now: float) -> bool:
        return self.active and float(now) >= self.next_at

    def done_pass(self, now: float) -> bool:
        """A routine pass ended: move to the next chore, or the next round.

        Returns True when a full round of chores just finished.
        """
        if not self.active:
            return False
        self.passes += 1
        self.passes_today += 1
        self.week_passes += 1
        self.index += 1
        wrapped = False
        if self.index >= len(PHASES):
            wrapped = True
            self.index = 0
            if self.rounds and self.round >= self.rounds:
                self.active = False
                self.state = "stopped"
                self.reason = f"finished {self.rounds} round{'s' if self.rounds != 1 else ''}"
                self.next_action = "turn full auto on"
                return True
            self.round += 1
        self.next_at = float(now) + self.wait_s
        return wrapped

    def status(self) -> dict:
        return {
            "active": self.active,
            "state": self.state,
            "phase": self.phase(),
            "phase_label": PHASE_LABEL.get(self.phase() or "", ""),
            "round": self.round,
            "rounds": self.rounds,
            "passes": self.passes,
            "phases": list(PHASES),
            "reason": self.reason,
            "next_action": self.next_action,
            "last_decision": self.last_decision,
            "history": list(self.history),
            "rounds_today": self.rounds_today,
            "daily_rounds": self.daily_rounds,
            "day": self.day,
            "passes_today": self.passes_today,
            "seconds_today": round(self.seconds_today, 1),
            "time_today": span_text(self.seconds_today),
            "sessions_today": self.sessions_today,
            "last_stop": self.last_stop,
            "day_report": day_report(self.day, self.rounds_today, self.daily_rounds,
                                     self.passes_today, self.seconds_today,
                                     self.sessions_today, self.last_stop),
            "day_csv": day_csv(self.day, self.history),
            "day_export": f"crk-wraith-auto-{self.day or 'today'}.csv",
            "budget_left": budget_text(self.rounds_today, self.daily_rounds, self.seconds_today),
            "week": self.week,
            "week_rounds": self.week_rounds,
            "week_passes": self.week_passes,
            "week_seconds": round(self.week_seconds, 1),
            "week_report": week_text(self.week_rounds, self.week_passes, self.week_seconds),
        }


class FullAutoDriver:
    """Connects the plan to the real AppState/engine. Never starts two passes at once."""

    def __init__(self, state, wait_s: float = PAUSE_AFTER_PASS_S, clock=time.time,
                 day_path: Path | None = None, game_package: str = APP_PACKAGE) -> None:
        self._state = state
        self._clock = clock
        self._lock = threading.RLock()
        self._awaiting = False
        self._day_path = Path(day_path) if day_path is not None else None
        self._game_package = game_package
        self._game_wait = GAME_WAIT_S
        self._lost_since: float | None = None
        self._launch_tried_at = 0.0
        self._launch_attempts = 0
        self._errors = 0
        self._launch_enabled = True
        self.plan = FullAutoPlan(wait_s=wait_s)

    # -- daily count on disk ----------------------------------------------
    def _load_day(self, now: float) -> None:
        plan = self.plan
        today = _today(now)
        plan._roll_week(now)
        plan.day = today
        plan.rounds_today = 0
        plan.passes_today = 0
        plan.seconds_today = 0.0
        plan.sessions_today = 0
        plan.last_stop = ""
        if self._day_path is None:
            return
        try:
            raw = json.loads(self._day_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return

        def _num(key: str) -> float:
            try:
                return max(0.0, float(raw.get(key) or 0))
            except (TypeError, ValueError):
                return 0.0

        # The week counters survive across days of the same week.
        if str(raw.get("week") or "") == plan.week:
            plan.week_rounds = int(_num("week_rounds"))
            plan.week_passes = int(_num("week_passes"))
            plan.week_seconds = _num("week_seconds")
        if str(raw.get("day") or "") == today:
            plan.rounds_today = int(_num("rounds"))
            plan.passes_today = int(_num("passes"))
            plan.seconds_today = _num("seconds")
            plan.sessions_today = int(_num("sessions"))
            plan.last_stop = str(raw.get("last_stop") or "")

    def _save_day(self) -> None:
        if self._day_path is None:
            return
        try:
            self._day_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._day_path.with_suffix(".tmp")
            payload = {
                "day": self.plan.day,
                "rounds": self.plan.rounds_today,
                "passes": self.plan.passes_today,
                "seconds": round(self.plan.seconds_today, 1),
                "sessions": self.plan.sessions_today,
                "last_stop": self.plan.last_stop,
                "week": self.plan.week,
                "week_rounds": self.plan.week_rounds,
                "week_passes": self.plan.week_passes,
                "week_seconds": round(self.plan.week_seconds, 1),
            }
            tmp.write_text(json.dumps(payload), encoding="utf-8")
            tmp.replace(self._day_path)
        except OSError:
            pass

    # -- control ---------------------------------------------------------
    def start(self, rounds: int = MAX_ROUNDS_DEFAULT, daily_rounds: int | None = None) -> dict:
        with self._lock:
            self._awaiting = False
            self._lost_since = None
            self._errors = 0
            now = self._clock()
            self._load_day(now)
            self.plan.rounds = max(0, int(rounds))
            if daily_rounds is not None:
                self.plan.daily_rounds = max(0, int(daily_rounds))
            self.plan.start(now)
            self._save_day()
            self.plan.note("starting", "full auto on — top bot checks the device and the game", now)
            self._say("full auto on — top bot: check device, check game, play, repeat")
            return self._status()
    def stop(self) -> dict:
        with self._lock:
            self._awaiting = False
            self._lost_since = None
            if self.plan.active:
                now = self._clock()
                self.plan.credit_time(now)
                self.plan.stop()
                self._save_day()
                self.plan.note("stopped", "stopped by hand", now)
                self._say("full auto off")
                self._say("full auto off — stopped by hand")
            return self._status()

    def status(self) -> dict:
        with self._lock:
            return self._status()

    def _status(self) -> dict:
        plan = self.plan
        return dict(self.plan.status(), awaiting=self._awaiting, game_wait_s=self._game_wait,
                    settings_report=settings_text(plan.daily_rounds, plan.rounds_today,
                                                  plan.seconds_today, self._launch_enabled,
                                                  plan.rounds))

    def _say(self, line: str) -> None:
        log = getattr(self._state, "log", None)
        if log is not None:
            try:
                log.info(line)
            except Exception:
                pass

    def _log_warn(self, line: str) -> None:
        log = getattr(self._state, "log", None)
        if log is not None:
            try:
                log.warn(line)
            except Exception:
                pass

    # -- game presence ---------------------------------------------------
    def _foreground(self, device) -> str | None:
        reader = getattr(device, "foreground_package", None)
        if not callable(reader):
            return None
        try:
            return reader()
        except Exception:
            return None

    def _open_game(self, device) -> str:
        """Ask the device to bring the game to the front; returns what was tried."""
        launcher = getattr(device, "launch_game", None)
        try:
            if callable(launcher):
                launcher()
                return "launch_game"
            if hasattr(device, "shell"):
                device.shell("monkey", "-p", self._game_package, "-c", "android.intent.category.LAUNCHER", "1")
                return "monkey"
        except Exception as exc:
            return f"launch failed: {exc}"
        return "no launch path"

    # -- one tick ----------------------------------------------------------
    def tick(self, now: float | None = None) -> dict:
        """One pass of the driver; safe with a fake clock. Never raises."""
        moment = self._clock() if now is None else float(now)
        with self._lock:
            plan = self.plan
            if not plan.active:
                return self._status()
            # 1.79: time in auto counts toward today's total (capped 30 s gap).
            plan.credit_time(moment)
            state = self._state
            engine = getattr(state, "engine", None)
            device = getattr(state, "device", None)
            running = bool(engine is not None and engine.running)

            # 1. a pass is on the device: wait for it to end, then move on
            if self._awaiting:
                if running:
                    return self._status()
                self._awaiting = False
                ended = getattr(getattr(engine, "stats", None), "stop_reason", "") or "done"
                wrapped = plan.done_pass(moment)
                if wrapped:
                    plan.count_round(moment)
                    self._save_day()
                self._say(f"full auto: pass {plan.passes} done ({ended})")
                if not plan.active:
                    self._save_day()
                    plan.note("stopped", plan.reason, moment)
                    self._say(f"full auto: {plan.reason}")
                    return self._status()
                left = plan.budget_left()
                budget = f" · {plan.rounds_today}/{plan.daily_rounds} rounds today" if left is not None else ""
                plan.note("waiting", f"pass {plan.passes} done ({ended}) — next {PHASES[plan.index]}{budget}", moment)
                self._save_day()
                return self._status()

            if running:
                return self._status()

            # 2. new local day -> the round count starts again
            plan._roll_day(moment)
            if plan.day != _today(moment):
                self._load_day(moment)

            # 3. daily budget: stop when a new round would start past the cap
            if plan.index == 0 and plan.daily_rounds and plan.rounds_today >= plan.daily_rounds:
                many = "s" if plan.daily_rounds != 1 else ""
                plan.stop(f"daily budget reached ({plan.daily_rounds} round{many} today)")
                self._save_day()
                plan.note("stopped", plan.reason, moment)
                self._say(f"full auto: {plan.reason}")
                return self._status()

            # 4. device
            if device is None or not getattr(device, "connected", False):
                plan.reason = "waiting for a device"
                plan.next_action = "connect to MuMu over adb (port 16384)"
                if plan.state != "waiting_device" or plan.last_decision != "no device connected — waiting":
                    plan.note("waiting_device", "no device connected — waiting", moment)
                    self._say("full auto: waiting for a device")
                return self._status()

            # 5. game in front (never relaunch when it is already there)
            fg = self._foreground(device)
            if fg is not None and fg != self._game_package:
                if self._lost_since is None:
                    self._lost_since = moment
                    self._launch_attempts = 0
                waited = moment - self._lost_since
                if waited > LOST_WINDOW_LIMIT_S or (self._launch_enabled and self._launch_attempts >= 6):
                    plan.stop("game window lost")
                    self._save_day()
                    plan.note("stopped", f"game window lost — {fg} stayed in front for {int(waited)} s", moment)
                    self._log_warn(f"full auto: {plan.reason}")
                    return self._status()
                if not self._launch_enabled:
                    plan.next_action = "bring CookieRun Kingdom to the front (auto open is off)"
                    if plan.state != "waiting_game":
                        plan.note("waiting_game", f"game not in front ({fg}) — waiting for the game", moment)
                    plan.reason = "waiting for the game"
                    return self._status()
                if waited > LOST_WINDOW_LIMIT_S or self._launch_attempts >= 6:
                    plan.stop("game window lost")
                    self._save_day()
                    plan.note("stopped", f"game window lost — {fg} stayed in front for {int(waited)} s", moment)
                    self._log_warn(f"full auto: {plan.reason}")
                    return self._status()
                if (now is None or moment >= self._launch_tried_at) and self._launch_enabled:
                    what = self._open_game(device)
                    self._launch_attempts += 1
                    wait = min(GAME_WAIT_MAX_S, self._game_wait * max(1, self._launch_attempts))
                    self._launch_tried_at = moment + wait
                    detail = f"game not in front ({fg}) — open sent ({what}), waiting {int(wait)} s"
                    plan.note("waiting_game", detail, moment)
                    plan.next_action = "bring CookieRun Kingdom to the front"
                    self._say(f"full auto: {detail}")
                plan.reason = "waiting for the game"
                return self._status()
            if fg == self._game_package:
                if self._lost_since is not None:
                    plan.note("running", "game in front — attaching", moment)
                self._lost_since = None
                self._launch_attempts = 0

            if not plan.due(moment):
                return self._status()

            # 6. start one routine pass (same engine as Run routine once)
            try:
                state.engine_run_routine()
            except Exception as exc:                # StateError or a device error: back off and retry
                wait = max(plan.wait_s, RETRY_BACKOFF_S[min(self._errors, len(RETRY_BACKOFF_S) - 1)])
                self._errors += 1
                plan.reason = f"waiting: {exc}"
                plan.next_at = moment + wait
                plan.next_action = f"retry {PHASES[plan.index]} in {int(wait)} s"
                detail = f"routine did not start ({exc}) — retry in {int(wait)} s"
                if detail != plan.last_decision:
                    self._say(f"full auto: {detail}")
                plan.note("retrying", detail, moment)
                return self._status()
            self._errors = 0
            self._awaiting = True
            plan.reason = "running"
            plan.next_action = f"wait for {PHASES[plan.index]} pass to end"
            left = plan.budget_left()
            budget = f" · {plan.rounds_today}/{plan.daily_rounds} rounds today" if left is not None else ""
            detail = f"pass {plan.passes + 1} started — {PHASES[plan.index]} (round {plan.round}){budget}"
            plan.note("playing", detail, moment)
            return self._status()
