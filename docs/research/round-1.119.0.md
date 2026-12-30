# Round 1.119.0 research — time-aware recency and stale test rows

What changed in the repo agent this round, and why.

## 1. Why improve the agent

- The repo agent must keep getting better every round: sharper checks,
  safe actions, faster observe and better learning.
- The 1.118.0 agent gave the last five results equal weight inside the
  recency rate, even when some of those results were days old. A recent
  win streak should matter more than an old loss from last week.
- The README test table was checked for missing rows and wrong counts,
  but not for extra rows left behind when a test file is deleted or
  renamed. `readme_truth` ignored rows whose file was gone.
- This round keeps the same public interface (`observe`, `decide`, `act`,
  `learn`, `run_cycle`, `status`, the CLI and the one-line report) and
  adds a time-aware recency half-life plus a real check and safe fix for
  stale test rows.

## 2. Time-aware recency with a half-life

- `RECENCY_HALF_LIFE_S = 24 * 3600` (one day) and
  `RECENCY_TIME_MIN_SPAN_S = 3600` (one hour).
- `_recency_weights(rows)` reads the timestamp of each row in the recent
  window. When every timestamp parses and the span from the oldest to the
  newest row is more than one hour, each row gets weight
  `0.5 ** (age_seconds / RECENCY_HALF_LIFE_S)`, where the age is measured
  from the newest row. Older rows count less.
- `_recent_rate` sums weighted wins and weighted losses and runs them
  through the same Laplace prior `(wins + 1) / (wins + losses + 2)`. When
  all rows are within an hour, or a timestamp is missing or invalid, every
  weight is `1.0`, so the old flat recent rate is unchanged and old tests
  keep passing.
- The recency weight (0.35 flat, 0.55 on a two-result streak), the context
  blend, the UCB exploration bonus, the score formula
  `base * (0.25 + 0.75 * rate)` and the blocked-pair rules stay the same.
- Example: two old losses and one new win over two days get weights
  0.25, 0.5 and 1.0. The recent rate is `2 / 3.75 = 0.5333` instead of
  the flat `2 / 5 = 0.4`, so the learned rate moves toward the new win.

## 3. Stale test rows check and action

- The new `stale_test_rows` check compares the file names in README test
  table rows with the real `tests/test_*.py` inventory. Missing rows are
  already covered by `readme_truth`; this check catches the opposite case:
  rows for files that no longer exist.
- `fix_stale_test_rows` is a safe, idempotent action. It removes only the
  README table lines whose test file is not in the inventory, keeps every
  other line, reports the removed names and writes nothing in dry-run.
- When `README.md` is missing or there are no test files, the action fails
  honestly with `ok: false`.
- `fix_stale_test_rows` has base 0.58 and context `README.md`.

## 4. New rules and cycles

- Observe now runs 20 checks. A quiet cycle records 20/20 checks in
  `memory["cycles"]` and keeps the shared report line format.
- Memory schema version 1 is unchanged: old files without new fields
  still load and pass the memory checks.

## 5. Sources

Python standard library sources used while building this:
`math` (https://docs.python.org/3/library/math.html),
`datetime` (https://docs.python.org/3/library/datetime.html),
`pathlib` (https://docs.python.org/3/library/pathlib.html),
`subprocess` (https://docs.python.org/3/library/subprocess.html),
`json` (https://docs.python.org/3/library/json.html) and
`tomllib` (https://docs.python.org/3/library/tomllib.html). The subprocess
docs list `CREATE_NO_WINDOW` and `STARTUPINFO` for hidden child processes on
Windows; every child process runs hidden with `CREATE_NO_WINDOW`. The
half-life weighting and UCB exploration follow Sutton and Barto,
"Reinforcement Learning: An Introduction", chapter 2.

## 6. Tests

- `tests/test_round1119.py` adds 20 tests: recency weights flat for short
  span, half-life decay for old rows, bad timestamps fall back flat,
  recent rate uses half-life decay, rate rises with new wins, recency
  weight boosts streak with time decay, recent rate uses last five rows,
  stale rows check pass, stale rows check catches extra rows, fix removes
  only stale rows, dry-run safe, honest failure without README,
  idempotency, multiple stale rows, decide candidate, real cycle fixes
  stale row, quiet cycle with 20 checks, committed memory, short what's
  new bullets, research note and docs.
- Every subprocess in tests and the agent runs hidden with
  `CREATE_NO_WINDOW` on Windows.

## 7. What is left out

- No automatic commit, push, tag or release: actions stay in the checkout.
- `fix_stale_test_rows` only removes rows; it never creates or renames
  test files.
- The half-life applies to the recent window only; the lifetime kind and
  context stats keep their Laplace prior.
