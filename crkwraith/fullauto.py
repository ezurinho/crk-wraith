"""Full self-driving Cookie Run Kingdom loop.

One ``FullAutoPlan`` walks the daily chores in order and repeats:

  kingdom -> missions -> gifts -> arena -> stages -> collect -> level_up -> kingdom

Each phase is a short routine pass (the same engine that ``run routine once``
drives). ``FullAutoDriver`` owns the timing: it starts a pass when the engine
is idle and the device is connected, never starts a second pass while one is
running, waits ``wait_s`` after a pass ends, and stops cleanly when the plan is
finished or the user turns it off. The plan is pure and takes an explicit
clock, so tests drive it without an emulator.
"""
from __future__ import annotations

import threading
import time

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


class FullAutoPlan:
    """Pure, bounded state machine for the full-auto loop."""

    def __init__(self, rounds: int = MAX_ROUNDS_DEFAULT, wait_s: float = PAUSE_AFTER_PASS_S) -> None:
        self.rounds = max(0, int(rounds))
        self.wait_s = max(0.0, float(wait_s))
        self.active = False
        self.index = 0
        self.round = 0
        self.passes = 0
        self.reason = "idle"
        self.started_at = 0.0
        self.next_at = 0.0

    # -- control ---------------------------------------------------------
    def start(self, now: float) -> None:
        self.active = True
        self.index = 0
        self.round = 1
        self.passes = 0
        self.reason = "running"
        self.started_at = float(now)
        self.next_at = float(now)

    def stop(self, reason: str = "stopped by hand") -> None:
        self.active = False
        self.reason = reason

    # -- steps -----------------------------------------------------------
    def phase(self) -> str | None:
        if not self.active:
            return None
        return PHASES[self.index]

    def due(self, now: float) -> bool:
        return self.active and float(now) >= self.next_at

    def done_pass(self, now: float) -> None:
        """A routine pass ended: move to the next chore, or the next round."""
        if not self.active:
            return
        self.passes += 1
        self.index += 1
        if self.index >= len(PHASES):
            self.index = 0
            if self.rounds and self.round >= self.rounds:
                self.active = False
                self.reason = f"finished {self.rounds} round{'s' if self.rounds != 1 else ''}"
                return
            self.round += 1
        self.next_at = float(now) + self.wait_s

    def status(self) -> dict:
        return {
            "active": self.active,
            "phase": self.phase(),
            "phase_label": PHASE_LABEL.get(self.phase() or "", ""),
            "round": self.round,
            "rounds": self.rounds,
            "passes": self.passes,
            "phases": list(PHASES),
            "reason": self.reason,
        }


class FullAutoDriver:
    """Connects the plan to the real AppState/engine. Never starts two passes at once."""

    def __init__(self, state, wait_s: float = PAUSE_AFTER_PASS_S, clock=time.time) -> None:
        self._state = state
        self._clock = clock
        self._lock = threading.RLock()
        self._awaiting = False
        self.plan = FullAutoPlan(wait_s=wait_s)

    def start(self, rounds: int = MAX_ROUNDS_DEFAULT) -> dict:
        with self._lock:
            self._awaiting = False
            self.plan.rounds = max(0, int(rounds))
            self.plan.start(self._clock())
            self._state.log.info("full auto on — kingdom, missions, gifts, arena, stages, collect, level up")
            return dict(self.plan.status(), awaiting=self._awaiting)

    def stop(self) -> dict:
        with self._lock:
            self._awaiting = False
            if self.plan.active:
                self.plan.stop()
                self._state.log.info("full auto off")
            return dict(self.plan.status(), awaiting=self._awaiting)

    def status(self) -> dict:
        with self._lock:
            return dict(self.plan.status(), awaiting=self._awaiting)

    def tick(self, now: float | None = None) -> dict:
        """One pass of the driver; safe with a fake clock. Never raises."""
        moment = self._clock() if now is None else float(now)
        with self._lock:
            plan = self.plan
            if not plan.active:
                return dict(plan.status(), awaiting=self._awaiting)
            state = self._state
            engine = getattr(state, "engine", None)
            device = getattr(state, "device", None)
            running = bool(engine is not None and engine.running)
            if self._awaiting:
                if running:
                    return dict(plan.status(), awaiting=True)
                self._awaiting = False
                ended = getattr(getattr(engine, "stats", None), "stop_reason", "") or "done"
                plan.done_pass(moment)
                state.log.info(f"full auto: pass {plan.passes} done ({ended})")
                if not plan.active:
                    state.log.info(f"full auto: {plan.reason}")
                    return dict(plan.status(), awaiting=False)
            if running or not plan.due(moment):
                return dict(plan.status(), awaiting=self._awaiting)
            if device is None or not getattr(device, "connected", False):
                plan.reason = "waiting for a device"
                return dict(plan.status(), awaiting=False)
            try:
                state.engine_run_routine()
            except Exception as exc:                # StateError or a device error: wait and retry
                plan.reason = f"waiting: {exc}"
                plan.next_at = moment + max(1.0, plan.wait_s)
                return dict(plan.status(), awaiting=False)
            self._awaiting = True
            plan.reason = "running"
            return dict(plan.status(), awaiting=True)
