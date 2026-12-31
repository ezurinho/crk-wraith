# Round 1.122.0 research — decayed exploration, workflow job timeouts and inline code links

What changed in the repo agent this round, and why.

## 1. Why improve the agent again

- The repo agent must keep getting better every round: sharper checks,
  safer actions, faster observation and better learning.
- The 1.121.0 agent decayed old context evidence in the success rate,
  but the UCB exploration bonus still used the raw context tries. A
  context tried long ago kept a small exploration bonus forever, even
  when the code or docs it watches had changed.
- The 1.121.0 `workflow_hardening` check only asked whether the text of a
  workflow file contained `timeout-minutes:` anywhere. One job with a
  timeout made the whole file pass while another job could run without a
  timeout.
- The `docs_links` check and `fix_docs_links` action did not skip inline
  code spans. A link shown as an example inside backticks was treated as
  a real local link, which caused false broken-link reports.
- This round keeps the same public interface (`observe`, `decide`, `act`,
  `learn`, `run_cycle`, `status`, the CLI and the one-line report) and
  adds one new check, one new safe action, a learning improvement and a
  link parsing fix.

## 2. Decayed exploration bonus

- `exploration_bonus(kind, memory, context)` now uses the same
  `_context_decay(memory["history"], ctx)` weight as the context rate.
  The context tries become `ctx["tries"] * decay` before the UCB formula
  `sqrt(2 * log(total + 1) / (tries + 1)) / 2`, clamped to `0..1` and
  rounded to four decimals.
- Recent context evidence keeps weight `1.0`, so its bonus is unchanged.
  Old context evidence gets a smaller effective tries value and a larger
  bonus, so the agent tries that context again. Missing timestamps, bad
  timestamps, empty history and future timestamps keep the flat weight.
- The score formula `base * (0.25 + 0.75 * rate)` and the exploration
  weight `0.08` stay the same. Only the UCB bonus uses the decayed tries.

## 3. New workflow_timeouts check and fix_workflow_timeouts action

- `_workflow_job_timeouts(text)` reads each job under `jobs:` and reports
  whether that job has a four-space `timeout-minutes:` line with a number.
- The new `workflow_timeouts` check fails when there are no workflow
  files, no jobs, or any job without `timeout-minutes:`. Its detail lists
  missing jobs such as `ci.yml:test`.
- The safe `fix_workflow_timeouts` action adds `timeout-minutes: 20`
  right after each missing job header, reports the changed jobs and is
  dry-run safe and idempotent. It fails honestly when there are no
  workflow files.
- `decide` adds a `fix_workflow_timeouts` candidate (base 0.6, context
  `.github/workflows`, title `fix workflow timeouts`) only when the
  `workflow_timeouts` check fails. Other hardening issues such as an
  unpinned action still have no automatic fix.
- Observe now runs 23 checks and quiet cycles record 23/23.

## 4. Inline code links

- `_mask_inline_code(line)` replaces backtick code spans with spaces of
  the same length before the markdown link pattern runs. `docs_links` and
  `fix_docs_links` both use it, so example links inside inline code are
  ignored while real links on the same line are still checked and fixed.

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
security guidance recommends least-privilege permissions and pinned
actions: https://docs.github.com/en/actions/security-guides/security-hardening-for-github-actions
Workflow syntax with `timeout-minutes`:
https://docs.github.com/en/actions/writing-workflows/workflow-syntax-for-github-actions
Inline code spans in Markdown: https://spec.commonmark.org/0.31.2/#code-spans

## 6. Tests

- `tests/test_round1122.py` adds 20 tests: workflow timeouts check pass,
  one missing job timeout, all missing timeouts, missing workflows and no
  jobs, fix adds timeout and is dry-run safe and idempotent, fix multiple
  jobs and workflows, honest failure without workflows, decide candidate
  and skip, real cycle fixes missing timeout, exploration bonus grows for
  old context, flat for bad or missing timestamps, very old context
  reaches max, decide uses decayed exploration, docs links ignore inline
  code, fix docs links skips inline code and fixes a real link, real
  cycle quiet, quiet cycle with 23 checks, committed memory, short what's
  new bullets, research note and docs.
- Every subprocess in tests and the agent runs hidden with
  `CREATE_NO_WINDOW` on Windows.

## 7. What is left out

- No automatic commit, push, tag or release: actions stay in the checkout.
- `fix_workflow_timeouts` only adds timeouts. It does not change action
  pins, permissions or `pull_request_target`.
- The decayed exploration applies to the context tries only; the kind
  tries and the score formula keep their existing rules.
