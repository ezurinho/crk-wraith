# Round 1.115.0 research — repo agent learns faster

What changed in the repo agent this round, and what came out of it.

## 1. Why improve the agent

- Esteban (2026-12-29 20:28Z): the repo agents must work really well, and
  each round the thread keeps improving them. They learn better and better
  and they never sit idle.
- The first agent (1.114.0) learned one Laplace rate per action kind and
  blocked a kind and context pair after two failures. That was a good base,
  but it ignored the scope of a failure, reacted slowly to a new streak,
  kept a failed action blocked forever and did nothing on a quiet cycle.
- This round keeps the same public interface (`observe`, `decide`, `act`,
  `learn`, `run_cycle`, `status`, the CLI and the one-line report) and makes
  the learning, the checks and the observation stronger.

## 2. Learning changes

- **Context-aware rate.** Each outcome is saved for its kind and context in
  `contexts` (key `kind::context`) with wins, losses, tries, last time and a
  failure streak. `rate(kind, memory, context)` blends the context Laplace
  rate with the kind Laplace rate using weight `tries / (tries + 2)`, so a
  scope that keeps working climbs while the same kind in another scope falls.
- **Recency-weighted rate.** The rate also blends a Laplace rate over the
  last five history results for that kind (or kind and context when there
  are enough rows) with weight 0.35. It only kicks in after three recent
  rows, so a new kind still starts at 0.5 and old tests stay stable.
- **Failure streak that resets on success.** `contexts[key]["streak"]` counts
  failures in a row and goes back to zero on a win. Two failures in a row
  still block the pair, and `streak()` falls back to the history scan when
  an older memory file has no `contexts` yet.
- **Cooldown before a retry.** A blocked entry now carries `until` (one hour
  after the second failure, doubling on each new failure, capped at one
  day, set by `cooldown_for`). `is_blocked` takes an optional `now`: before
  `until` the pair is blocked, after it the agent may retry it. A legacy
  entry without `until` stays blocked until a success clears it.
- **Explore a lower-ranked action.** `run_cycle` filters blocked candidates
  into `skipped`, chooses the best allowed candidate and reports `explored`
  when that is not the top ranked one. A retry that succeeds clears the
  block; a retry that fails again doubles the cooldown.
- **Confidence in status.** `confidence_for(tries) = tries / (tries + 4)` is
  shown per kind and per context in `status()`, in the JSON and in the CLI
  text, together with the streak. The report line keeps the shared format:
  `agent: <last decision> · hit rate NN% (wins/tries) · N blocked`.
- **Never idle.** Every real cycle saves a small observation summary in
  `memory["cycles"]` (max 50): time, version, checks ok, tests passed,
  chosen action, result and skipped count. A quiet cycle still records the
  observation and reports `nothing to do` honestly.

## 3. New checks and actions

- **`gitignore` check and `fix_gitignore` action.** The check verifies that
  `.gitignore` lists the build, cache, venv, dist, build, test result and
  memory archive patterns. The action appends missing patterns under a
  `# repo agent` comment (or writes the file when missing). It is
  idempotent and dry-run safe.
- **`memory_health` check and `compact_memory` action.** `memory_valid` still
  checks the schema. `memory_health` also flags stats or context entries
  where tries does not match wins plus losses, history over 200 entries,
  duplicate blocked entries, blocked entries with fewer than two failures
  and cycles over 50 entries. `compact_memory` rewrites the sanitized
  memory and is idempotent.
- **`changelog_style` check.** The newest `CHANGELOG.md` section must have at
  most three bullets in its first block, each first sentence at most 160
  characters, and a Tests bullet. This mirrors the what's new card rule
  without rewriting prose.
- **Faster and more useful observation.** `observe` now reports `elapsed_ms`,
  the git branch and short head read from `.git` without a child process,
  and a `summary` with checks ok, checks total and failing check names.
  Failing checks also add a line to `errors`. `--skip-tests` skips pytest
  for a fast cycle.

## 4. Sources

Python standard library sources used while building this:
`subprocess` (https://docs.python.org/3/library/subprocess.html),
`datetime` (https://docs.python.org/3/library/datetime.html),
`ast` (https://docs.python.org/3/library/ast.html),
`hashlib` (https://docs.python.org/3/library/hashlib.html),
`json` (https://docs.python.org/3/library/json.html) and
`tomllib` (https://docs.python.org/3/library/tomllib.html). The subprocess
docs list `CREATE_NO_WINDOW` and `STARTUPINFO` for hidden child processes on
Windows. The Laplace prior and the exploration idea come from Sutton and
Barto, "Reinforcement Learning: An Introduction", chapter 2.

## 5. Tests

- `tests/test_round1115.py` adds 20 tests: context-aware rates, failure
  streak reset, recency weighting, cooldown before retry, exploration of a
  lower-ranked action, cycles on quiet runs, gitignore check and action,
  memory health and compact action, changelog style check, observation
  timing, head and summary, memory schema fields, status confidence,
  CLI skip-tests, real cycle with new drift, agent route fields, committed
  memory and the 1.115.0 docs pins.
- Every subprocess in tests and the agent runs hidden with
  `CREATE_NO_WINDOW` on Windows.

## 6. What is left out

- No automatic release, commit, push or tag: actions stay in the checkout.
- No automatic prose rewrite for the changelog style check.
- `outdated` in `deps` stays 0 because checking PyPI would need the network.
- The dashboard line keeps the shared one-line format; confidence and
  contexts are in the status JSON and CLI output.
