# Round 1.116.0 research — faster learning and two real checks

What changed in the repo agent this round, and why.

## 1. Why improve the agent

- The repo agent must keep getting better every round: sharper checks,
  safe actions, faster observe and better learning.
- The 1.115.0 agent blended a context rate, a flat recency rate and a
  failure streak. The recency weight was fixed at 0.35, so a new win or
  loss streak moved the rate slowly.
- The agent checked dependencies only by import, not against
  `requirements.txt`, and the `agent_docs` check existed but had no fix.
- Observe ran the smoke tests on every cycle even when the test files had
  not changed since the last passing smoke run.
- This round keeps the same public interface (`observe`, `decide`, `act`,
  `learn`, `run_cycle`, `status`, the CLI and the one-line report) and
  makes learning sharper, adds a real requirements check and action,
  adds an agent docs fix action and makes observe faster.

## 2. Adaptive recency

- `recency_weight(history, kind, context)` picks the weight for the recent
  rate. The base weight stays 0.35 (`RECENCY_WEIGHT`).
- `_recent_rows` takes the last five rows for the kind and context, or the
  last five rows for the kind when the context has fewer than three rows.
- When the newest two or more rows in that window share the same result
  (two wins or two losses in a row), the weight rises to 0.55
  (`RECENCY_STREAK_WEIGHT`, `RECENCY_STREAK_MIN = 2`).
- Mixed results keep the flat 0.35 weight, so old tests and cold kinds
  stay stable. The score formula is unchanged:
  `base * (0.25 + 0.75 * rate)` with the Laplace prior
  `(wins + 1) / (wins + losses + 2)`.

## 3. Requirements check and action

- The new `requirements` check compares `requirements.txt` with the
  runtime and optional dependencies in `pyproject.toml`.
- `_split_dep` reads a name and a version spec, ignoring comments and
  environment markers after a semicolon. `_normalize_dep_name` maps names
  to the PyPI form (lowercase, `_` and `.` to `-`).
- The check fails when a runtime dependency is missing, when a runtime
  spec does not match, or when an optional dependency that is present in
  `requirements.txt` has a different spec. It is honest about the exact
  names and specs it finds.
- `fix_requirements` is a safe, idempotent action. It updates existing
  lines in place, keeps comments and markers, adds missing runtime
  dependencies and writes a new file when `requirements.txt` is missing.
  Dry-run reports the change without writing.

## 4. Agent docs check and action

- The existing `agent_docs` check now has a fix action. It verifies the
  README Repo agent section, the CLI command, the memory path, the report
  line and the dashboard agent line.
- `fix_agent_docs` appends the Repo agent section when it is missing, or
  appends the missing README lines when the section is present.
- When the dashboard line is missing, it inserts the line after
  `id="verLine"` in `web/index.html`. When that anchor is missing, the
  action fails honestly and writes nothing.

## 5. Faster observe with a saved smoke result

- A passing smoke run is saved in `.agent/last-tests.json` with `source:
  "smoke"`, the test inventory, `inventory_total`, a timestamp and a
  fingerprint of the test files.
- `_tests_fingerprint` hashes the name, size and mtime of every
  `tests/test_*.py` file with SHA-256 and keeps 16 hex characters.
- `_saved_tests` reuses a saved smoke result when the inventory and
  fingerprint match, `failed` is 0, the file has at least one pass and
  the timestamp is at most six hours old (`SMOKE_MAX_AGE_S = 6 * 3600`).
  The reused result is reported with `source: "saved-smoke"`.
- A changed test file, an old timestamp or a failed run invalidates the
  saved result and runs the smoke tests again. Dry-run never writes the
  file. A full run with `--tests` is saved with `source: "full"` as before.

## 6. New rules and cycles

- `fix_requirements` has base 0.72 and context `requirements.txt`.
- `fix_agent_docs` has base 0.65 and context `agent_docs`.
- Observe now runs 16 checks. A quiet cycle records 16/16 checks in
  `memory["cycles"]` and keeps the shared report line format.
- Memory schema version 1 is unchanged: old files without new fields
  still load and pass the memory checks.

## 7. Sources

Python standard library sources used while building this:
`subprocess` (https://docs.python.org/3/library/subprocess.html),
`hashlib` (https://docs.python.org/3/library/hashlib.html),
`datetime` (https://docs.python.org/3/library/datetime.html),
`pathlib` (https://docs.python.org/3/library/pathlib.html),
`json` (https://docs.python.org/3/library/json.html) and
`tomllib` (https://docs.python.org/3/library/tomllib.html). The subprocess
docs list `CREATE_NO_WINDOW` and `STARTUPINFO` for hidden child processes on
Windows; every child process runs hidden with `CREATE_NO_WINDOW`. The
Laplace prior, recency weighting and exploration idea come from Sutton and
Barto, "Reinforcement Learning: An Introduction", chapter 2.

## 8. Tests

- `tests/test_round1116.py` adds 20 tests: adaptive recency weight,
  dependency parsing, requirements clean, missing, mismatch and optional
  mismatch, fix_requirements idempotency, agent docs README section,
  missing CLI needle, dashboard line and honest failure, saved smoke
  reuse and invalidation, observe saving smoke, decide new candidates,
  real cycle fixing new drift, quiet cycle with 16 checks, agent route
  fields, committed memory, short what's new bullets, research note and
  docs.
- Every subprocess in tests and the agent runs hidden with
  `CREATE_NO_WINDOW` on Windows.

## 9. What is left out

- No automatic commit, push, tag or release: actions stay in the checkout.
- The requirements check compares names and exact specs; it does not
  resolve version ranges or query PyPI.
- The saved smoke cache stores only the smoke files, not the full suite;
  a full run still happens with `--tests`.
- `outdated` in `deps` stays 0 because checking PyPI would need the network.
