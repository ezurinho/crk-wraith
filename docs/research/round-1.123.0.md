# Round 1.123.0 research — kind evidence decay and CI dependency check

What changed in the repo agent this round, and why.

## 1. Why improve the agent again

- The repo agent must keep getting better every round: sharper checks,
  safer actions, faster observation and better learning.
- The 1.121.0 and 1.122.0 agent decayed old context evidence in the rate
  and in the UCB exploration bonus, but the base kind rate still used the
  lifetime Laplace counts forever. A kind with many old wins kept a high
  rate long after newer results from other kinds had arrived.
- The CI workflow installed dependencies by hand in each job. The
  `requirements` check compared `requirements.txt` with `pyproject.toml`,
  but nothing checked that every CI job installed the runtime and dev
  packages from `pyproject.toml`.
- This round keeps the same public interface (`observe`, `decide`, `act`,
  `learn`, `run_cycle`, `status`, the CLI and the one-line report) and
  adds one new check, one new safe action and a learning improvement.

## 2. Kind evidence decay

- `_evidence_decay(history, last, min_age_s, half_life_s)` is the shared
  time decay helper. `_context_decay` and the new
  `_kind_decay(history, stat)` both use it, so context and kind evidence
  follow the same rule.
- `KIND_HALF_LIFE_S = 24 * 3600` and `KIND_MIN_AGE_S = 3600`. Kind
  evidence keeps weight `1.0` when its last result is within an hour of
  the newest history row. When it is older, its weight is
  `0.5 ** (age_seconds / KIND_HALF_LIFE_S)`.
- `rate` scales the kind tries by that weight and blends the Laplace kind
  rate toward the neutral 0.5 prior with
  `weight = effective_tries / (effective_tries + KIND_PRIOR)`. Fresh
  kind evidence keeps its full weight, old wins and losses fade toward
  0.5, and missing or bad timestamps stay flat.
- The score formula `base * (0.25 + 0.75 * rate)`, the context blend and
  the recency blend stay the same. Only the base kind rate uses the
  decayed kind evidence.

## 3. New ci_deps check and fix_ci_deps action

- `_ci_required_deps(root)` reads runtime dependencies and the `dev`
  optional group from `pyproject.toml`. Dependencies with environment
  markers such as `pywebview` on Windows are skipped because CI runs on
  Linux.
- `_ci_pip_jobs(text)` reads each job under `jobs:` in `ci.yml` and
  collects the packages from every `pip install` line, ignoring the
  `--upgrade pip` line.
- The new `ci_deps` check fails when `ci.yml` is missing, has no jobs, has
  no pip install lines, or a job misses a required package. Its detail
  lists missing pairs such as `test:numpy`.
- The safe `fix_ci_deps` action appends the missing requirement tokens to
  the last `pip install` line of each job that needs them. It reports the
  added pairs, is dry-run safe and idempotent, and fails honestly when
  there is no `ci.yml`, no jobs or no pip install lines.
- `decide` adds a `fix_ci_deps` candidate (base 0.61, context
  `.github/workflows/ci.yml`, title `fix CI dependencies`) only when the
  `ci_deps` check fails.
- Observe now runs 24 checks and quiet cycles record 24/24.

## 4. Sources

Python standard library sources used while building this:
`re` (https://docs.python.org/3/library/re.html),
`datetime` (https://docs.python.org/3/library/datetime.html),
`pathlib` (https://docs.python.org/3/library/pathlib.html),
`subprocess` (https://docs.python.org/3/library/subprocess.html) and
`tomllib` (https://docs.python.org/3/library/tomllib.html). The subprocess
docs list `CREATE_NO_WINDOW` and `STARTUPINFO` for hidden child processes on
Windows; every child process runs hidden with `CREATE_NO_WINDOW`. The
half-life weighting and UCB exploration follow Sutton and Barto,
"Reinforcement Learning: An Introduction", chapter 2. GitHub Actions
workflow syntax with jobs and `pip install`:
https://docs.github.com/en/actions/using-workflows/workflow-syntax-for-github-actions
GitHub Actions security guidance:
https://docs.github.com/en/actions/security-guides/security-hardening-for-github-actions

## 5. Tests

- `tests/test_round1123.py` adds 20 tests: CI deps check pass, catches
  missing runtime dep, catches missing dev dep in both jobs, catches
  missing ci and no jobs and no pip lines, ignores env-marked optional
  deps, fix adds missing dep and is dry-run safe and idempotent, fix
  multiple jobs, honest failure without ci or jobs or pip, pyproject
  errors, decide candidate and skip, real cycle fixes missing CI dep,
  kind decay flat for recent or missing, half-life decay, bad timestamps
  flat, old kind evidence moves rate toward prior, very old kind evidence
  falls back to prior, flat without history or bad history, decide uses
  decayed kind rate, real cycle quiet with 24 checks, committed memory
  and docs.
- Every subprocess in tests and the agent runs hidden with
  `CREATE_NO_WINDOW` on Windows.

## 6. What is left out

- No automatic commit, push, tag or release: actions stay in the checkout.
- `fix_ci_deps` only edits `ci.yml` pip install lines. It does not pin
  versions, change the Python matrix or edit the release workflows.
- The kind decay uses the newest history row as the clock. A repo with no
  history keeps the flat rate.
