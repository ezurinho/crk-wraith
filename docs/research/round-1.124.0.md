# Round 1.124.0 research — decayed kind exploration and gitattributes check

What changed in the repo agent this round, and why.

## 1. Why improve the agent again

- The repo agent must keep getting better every round: sharper checks,
  safer actions, faster observation and better learning.
- The 1.122.0 agent decayed old context tries in the UCB exploration
  bonus, and the 1.123.0 agent decayed old kind evidence in the success
  rate. The exploration bonus still used raw kind tries, so a kind tried
  long ago kept a small bonus even when newer kinds had run since.
- The repo has a `.gitattributes` file that keeps LF line endings and
  marks images as binary, but nothing checked that the rules stayed
  complete. A missing rule can let line endings or binary files drift.
- This round keeps the same public interface (`observe`, `decide`, `act`,
  `learn`, `run_cycle`, `status`, the CLI and the one-line report) and
  adds one new check, one new safe action and a learning improvement.

## 2. Decayed kind exploration bonus

- `exploration_bonus(kind, memory, context)` now scales the kind tries by
  `_kind_decay(memory["history"], stat)` before the UCB formula
  `sqrt(2 * log(total + 1) / (tries + 1)) / 2`, clamped to `0..1` and
  rounded to four decimals.
- Recent kind evidence keeps weight `1.0`, so its bonus is unchanged.
  Old kind evidence gets a smaller effective tries value and a larger
  bonus, so the agent tries that kind again. Missing timestamps, bad
  timestamps, empty history and future timestamps keep the flat weight.
- When the requested context has data, the context tries still use
  `_context_decay`, so context evidence and kind evidence each follow
  their own one-day half-life.
- The score formula `base * (0.25 + 0.75 * rate)` and the exploration
  weight `0.08` stay the same. Only the UCB bonus uses the decayed tries.

## 3. New gitattributes check and fix_gitattributes action

- `_gitattributes_check(root)` requires the line-ending and binary rules
  in `.gitattributes`: `* text=auto eol=lf`, `*.py`, `*.js`, `*.css` and
  `*.html` with `text eol=lf`, and `*.png`, `*.jpg` and `*.ico` as
  binary. Comment lines and blank lines are ignored.
- The new `gitattributes` check fails when `.gitattributes` is missing
  or any required rule is missing. Its detail lists the missing rules.
- The safe `fix_gitattributes` action appends only the missing rules,
  reports the added rules and is dry-run safe and idempotent. It creates
  the file when it is missing and keeps existing lines and comments.
- `decide` adds a `fix_gitattributes` candidate (base 0.59, context
  `.gitattributes`, title `fix gitattributes`) only when the
  `gitattributes` check fails.
- Observe now runs 25 checks and quiet cycles record 25/25.

## 4. Sources

Python standard library sources used while building this:
`math` (https://docs.python.org/3/library/math.html),
`datetime` (https://docs.python.org/3/library/datetime.html),
`pathlib` (https://docs.python.org/3/library/pathlib.html),
`subprocess` (https://docs.python.org/3/library/subprocess.html) and
`re` (https://docs.python.org/3/library/re.html). The subprocess docs list
`CREATE_NO_WINDOW` and `STARTUPINFO` for hidden child processes on Windows;
every child process runs hidden with `CREATE_NO_WINDOW`. The half-life
weighting and UCB exploration follow Sutton and Barto, "Reinforcement
Learning: An Introduction", chapter 2. Git attributes documentation:
https://git-scm.com/docs/gitattributes

## 5. Tests

- `tests/test_round1124.py` adds 20 tests: gitattributes check pass,
  catches missing rule, catches missing file, ignores comment lines, fix
  adds rule and is dry-run safe and idempotent, fix creates missing file,
  fix multiple rules and keeps other lines, decide candidate and skip,
  real cycle fixes missing rule, exploration bonus grows for old kind
  evidence, flat for recent or missing kind evidence, flat for bad or
  missing timestamps, very old kind reaches max, context still uses
  context decay, decide uses decayed kind exploration, quiet cycle with
  25 checks, real cycle quiet, committed memory, short what's new
  bullets, research note and docs.
- Every subprocess in tests and the agent runs hidden with
  `CREATE_NO_WINDOW` on Windows.

## 6. What is left out

- No automatic commit, push, tag or release: actions stay in the checkout.
- `fix_gitattributes` only appends missing rules. It does not rewrite
  existing rules or convert file line endings.
- The kind exploration decay uses the newest history row as the clock. A
  repo with no history keeps the flat bonus.
