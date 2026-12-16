# MuMu Player — what still needs the real emulator

Everything in the repo is proven against the synthetic 1280×720 device
(`crkwraith/demo.py`, `RoutineDevice` and `tools/stuck_check.py`). The
following items cannot be verified without MuMu Player 12 running Cookie Run
Kingdom on Ezur's PC. Do not launch MuMu or send real input without `--arm`
per the project rules.

| Area | Done on synthetic device | Still needed on real MuMu |
| --- | --- | --- |
| ADB connection | `AdbError` paths, reconnect after 3 failures, focus gate, raw/PNG capture fallback, one capture at a time (`FrameHub`) | Enable ADB inside MuMu (Settings → Other → ADB debugging), confirm the port (MuMu 12 often 16384 or 7555; run `adb devices`), start with `python -m crkwraith --autoconnect` or `--adb-port <port>`. A MuMu restart can change the port. |
| Device templates | Crops of `play`, `claim`, `confirm`, `ok`, `update`, `login`, `skip`, `replay`, `ready`, rewards, `battle`, `retry`, `close`, mail buttons and `tickets-empty` from the synthetic art | Capture each real button in CRK at the MuMu resolution (1280×720 recommended). The first capture pins `template_width`; use Control → Probe to confirm hit scores and tap points. Synthetic art does not prove real UI matches. |
| Blocker scenes | `maintenance` (ok), `update`, `login`, `tutorial` (skip), `popup` (close), `disconnect` (retry), `mail` (claim all/close) and `battle` (quiet) | Capture the real maintenance/update/login/tutorial/error dialogs and add or rename actions (`ok`, `update`, `login`, `skip`, `close`, `retry`, `mail-claim`, `mail-close`). Confirm `battle` or another expected-idle crop actually matches mid-run; if not, `quiet_template` must be recaptured or blank. |
| Blind recovery | Sequence rotation, exponential backoff, cap, exhaustion stop, `recovery_log`, `stuck recovery worked` resolution | Set `recover_taps` to real safe dismiss points at the MuMu resolution (a neutral back/close area, never a purchase button). Confirm each point on screen; the synthetic points `(1120, 640)`, `(1090, 620)` and `(640, 472)` are placeholders. Raise `recover_max` only after watching the log. |
| Stop template | `tickets-empty` ends the routine and saves the stop frame | Capture the real out-of-tickets/refill dialog and point `stop_template` at it. Confirm the engine stops instead of spending premium currency or refilling. |
| Full loop | `tools/routine_check.py`: 19 taps through battle, ready, result, reward, confirm lag, require_gone, out-of-tickets | Run one dry run first (top bar `dry run`), watch ticks/taps/last action in the dashboard, then a live routine with `run routine once`. Confirm game transitions, coordinates and timing on the real client. |
| Emulator quirks | Not applicable (no subprocess) | Multi-instance ADB serials, emulator window minimized or background capture, screen lock or sleep, rotation, resolution changes after a MuMu update, ADB auth prompt, slow `screencap` (>900 ms doctor warning). Verify each on this PC. |

**Never verified without real MuMu:** real CRK UI template scores, real tap
coordinates, real game timing and lag, anti-cheat or account behaviour, and
actual routine completion. The synthetic device proves the engine state machine,
matching, recovery, backoff and diagnostics only.
