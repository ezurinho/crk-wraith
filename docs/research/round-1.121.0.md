# Round 1.121.0 research — time-aware context decay and workflow hardening

What changed in the repo agent this round, and why.

## 1. Why improve the agent again

- The repo agent must keep getting better every round: sharper checks,
  safer actions, faster observe and better learning.
- The 1.120.0 agent already blended the kind rate, the context rate and
  the recent rate, and it used a one-day half-life for the recent rows.
  The context rate itself still counted every old context result the same
  as a fresh one: a context with five wins from last week pulled the rate
  just as hard as five wins from today.
- The CI workflow check only verified that the three workflow files exist
  and contain key steps. It did not check that GitHub Actions are pinned
  to a full commit SHA, that workflows set `permissions:` and
  `timeout-minutes:`, or that they avoid `pull_request_target`.
- This round keeps the same public interface (`observe`, `decide`, `act`,
  `learn`, `run_cycle`, `status`, the CLI and the one-line report) and adds
  time-aware context decay plus a real workflow hardening check.

## 2. Time-aware context decay

- `CONTEXT_HALF_LIFE_S = 24 * 3600` (one day) and
  `CONTEXT_MIN_AGE_S = 3600` (one hour).
- `_context_decay(history, ctx)` reads `ctx["last"]` and the newest
  timestamp in `memory["history"]`. When both parse and the age is more
  than one hour, the context gets weight
  `0.5 ** (age_seconds / CONTEXT_HALF_LIFE_S)`. Missing timestamps, empty
  history, recent context or a future timestamp keep weight `1.0`.
- `rate` scales context tries by that weight before the context blend:
  `effective_tries = ctx["tries"] * _context_decay(...)`, then
  `weight = effective_tries / (effective_tries + CONTEXT_PRIOR)`. Recent
  context moves the rate more; very old context falls back toward the kind
  rate. The score formula `base * (0.25 + 0.75 * rate)` stays exact.
- The recent window half-life, adaptive recency weight, failure streak,
  proven-pair block threshold, cooldown and context-aware UCB exploration
  stay the same.

## 3. Workflow hardening check

- The new `workflow_hardening` check reads every
  `.github/workflows/*.yml` and `.yaml` file and fails when:
  - there are no workflow files;
  - a workflow has no top-level `permissions:` block;
  - a workflow has no `timeout-minutes:` entry;
  - a workflow mentions `pull_request_target`;
  - a `uses:` action is not pinned to a 40-character lowercase commit SHA.
- Local actions that start with `./` are allowed. Commented `uses:` lines
  do not match because the pattern only accepts lines whose first token is
  `uses:` or `- uses:`.
- This check is report-only: there is no safe offline action that can pick
  a new commit SHA or change write permissions, so `decide` does not add a
  candidate for it. It is shown in observe and in the check list.

## 4. New rules and cycles

- Observe now runs 22 checks. A quiet cycle records 22/22 checks in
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
"Reinforcement Learning: An Introduction", chapter 2. GitHub Actions
security guidance recommends pinning third-party actions to a full commit
SHA and using least-privilege permissions:
https://docs.github.com/en/actions/security-guides/security-hardening-for-github-actions

## 6. Tests

- `tests/test_round1121.py` adds 20 tests: context decay flat for recent
  or missing, context decay uses half-life, context decay bad timestamps
  flat, old context gets less weight in rate, very old context falls back
  toward kind rate, decide uses time-aware context rate, workflow
  hardening check pass, catches unpinned action, catches missing
  permissions, catches pull_request_target, catches missing timeout,
  catches missing workflows, allows local actions, ignores commented uses,
  check only, real cycle quiet on clean copy, quiet cycle with 22 checks,
  committed memory, short what's new bullets, research note and docs.
- Every subprocess in tests and the agent runs hidden with
  `CREATE_NO_WINDOW` on Windows.

## 7. What is left out

- No automatic commit, push, tag or release: actions stay in the checkout.
- `workflow_hardening` is report-only; it does not rewrite workflow files
  or resolve new action SHAs.
- The context decay applies to the context blend only; the recent window
  and the lifetime kind stats keep their existing rules.
