#!/usr/bin/env python3
"""Headless proof of a complete Cookie Run Kingdom farm routine.

Runs the real engine loop against RoutineDevice (no emulator, no window,
no browser) and checks, from the device's own timestamps and the event log:

  - tap order per round: rewards x3 (one tap_all tick) -> play -> ready -> claim -> confirm
  - ready fires only after two matching captures (confirm_ticks = 2)
  - after the confirm tap one lagged capture still shows the reward screen and
    no second tap lands (require_gone stops it with cooldown 0)
  - every capture after a tap waits at least post_tap_ms
  - an unknown event popup (no template) is closed by one bounded stuck-recovery
    tap, and the battle screen (quiet_template) never triggers recovery
  - the mail popup is claimed once and closed once per round
  - after N rounds the out-of-tickets dialog ends the run via stop_template,
    with no tap on that frame

Usage: python tools/routine_check.py [--loops 2] [--json]
Exit code 0 when every check passes, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from crkwraith.routine import run_routine  # noqa: E402


def summary_lines(report: dict) -> list[str]:
    cfg = report["config"]
    t0 = min((c["t"] for c in report["captures"]), default=0.0)
    lines = [f"routine: {report['max_loops']} round(s), tick {cfg['tick_ms']} ms, "
             f"post_tap {cfg['post_tap_ms']} ms, {report['elapsed_s']} s wall"]
    for tap in report["taps"]:
        lines.append(f"  +{(tap['t'] - t0) * 1000:6.0f} ms  tap {tap['button']:<8} "
                     f"({tap['x']}, {tap['y']})  scene {tap['scene']} loop {tap['loop'] + 1}")
    scenes: dict[str, int] = {}
    for cap in report["captures"]:
        scenes[cap["scene"]] = scenes.get(cap["scene"], 0) + 1
    lines.append("  captures: " + ", ".join(f"{k} x{v}" for k, v in scenes.items()))
    lines.append("  transitions: " + " -> ".join(["home"] + [tr["to"] for tr in report["transitions"]]))
    stats = report["stats"]
    lines.append(f"  fires: {stats['action_counts']}  taps {stats['taps']}  failures {stats['failures']}")
    lines.append(f"  recoveries: {stats.get('recoveries', 0)} on popup round(s) {report.get('popup_rounds')}"
                 f" · quiet template {cfg.get('quiet_template') or '-'}")
    lines.append(f"  stop: {stats['stop_reason']} · kind {stats.get('stop_kind') or '-'}")
    # per-scene timing: how long each scene lasted between transitions (ms from its first capture)
    t_of = lambda tr: tr["t"]  # noqa: E731
    scene_ms: dict[str, list[float]] = {}
    prev_scene = "home"
    prev_t = t0
    for tr in report["transitions"]:
        scene_ms.setdefault(prev_scene, []).append((t_of(tr) - prev_t) * 1000)
        prev_scene = tr["to"]
        prev_t = t_of(tr)
    if report["captures"]:
        scene_ms.setdefault(prev_scene, []).append((report["captures"][-1]["t"] - prev_t) * 1000)
    timing = " · ".join(f"{name} {sum(vals) / len(vals):.0f} ms" for name, vals in scene_ms.items())
    lines.append(f"  scene timing: {timing}")
    lines.append(f"  limits: max_failures {cfg.get('max_failures', 0)} · settle {cfg['post_tap_ms']} ms"
                 f" · recover points {len(cfg.get('recover_taps') or []) or (1 if cfg.get('recover_tap') else 0)}")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description="Prove the full CRK routine headlessly")
    parser.add_argument("--loops", type=int, default=2, help="rounds before the out-of-tickets dialog (default 2)")
    parser.add_argument("--json", action="store_true", help="print the raw report as JSON")
    args = parser.parse_args()
    report = run_routine(max_loops=max(1, args.loops))
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        for line in summary_lines(report):
            print(line)
        if report["failures"]:
            print("FAIL:")
            for item in report["failures"]:
                print(f"  - {item}")
        else:
            print(f"PASS: {len(summary_lines(report))} proof points, routine ran start to finish and stopped on "
                  "the out-of-tickets dialog")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
