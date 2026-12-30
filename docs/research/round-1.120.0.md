# Round 1.120.0 research — context-aware exploration and changelog note links

What changed in the repo agent this round, and why.

## 1. Why improve the agent again

- The repo agent must keep getting better every round: sharper checks,
  safe actions, faster observe and better learning.
- The 1.119.0 agent already gave a UCB-style exploration bonus to rarely
  tried action kinds, but it only looked at the kind total. If one context
  of a kind was tried many times and another context was tried once, both
  got the same exploration bonus.
- The README docs index checked that every research note is linked from
  README, but the CHANGELOG did not have the same check. Eight old
  CHANGELOG sections had a research note on disk with no link from their
  own version section.
- This round keeps the same public interface (`observe`, `decide`, `act`,
  `learn`, `run_cycle`, `status`, the CLI and the one-line report) and adds
  context-aware exploration plus a real check and safe fix for CHANGELOG
  research note links.

## 2. Context-aware UCB exploration

- `exploration_bonus(kind, memory, context=None)` still returns the same
  bounded UCB term `sqrt(2 * log(total_tries + 1) / (tries + 1)) / 2`,
  clamped to `0..1` and rounded to four decimals.
- When `context` is given and the `(kind, context)` pair already has tries
  in `memory["contexts"]`, the bonus uses that context tries count. When
  the context has no data yet, it falls back to the kind tries count, so
  old calls and early memory keep the same behavior.
- `decide` passes each candidate context to `exploration_bonus`, so a
  rarely tried kind and context pair gets a larger `explore` value and a
  higher `priority` than a well-tried context of the same kind. The score
  formula `base * (0.25 + 0.75 * rate)` and the sort order stay exact.
- The recency-weighted rate, context blend, failure streak, proven-pair
  block threshold, cooldown and adaptive recency weight stay the same.

## 3. CHANGELOG research note check and action

- The new `changelog_notes` check reads every `docs/research/round-*.md`
  file and checks that its matching `CHANGELOG.md` version section links
  `docs/research/round-<version>.md`.
- `fix_changelog_notes` is a safe, idempotent action. It adds only the
  missing `- **Research note** — [docs/research/round-X.md](...).` line
  inside the matching section, keeps every other line, reports the
  versions it fixed and writes nothing in dry-run.
- When `CHANGELOG.md` is missing, there are no research notes, or a note
  has no matching CHANGELOG section, the action fails honestly with
  `ok: false` and writes nothing.
- `fix_changelog_notes` has base 0.64 and context `CHANGELOG.md`.

## 4. New rules and cycles

- Observe now runs 21 checks. A quiet cycle records 21/21 checks in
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
Windows; every child process runs hidden with `CREATE_NO_WINDOW`. The UCB
exploration bonus follows Sutton and Barto, "Reinforcement Learning: An
Introduction", chapter 2.

## 6. Tests

- `tests/test_round1120.py` adds 20 tests: context-aware exploration uses
  context tries, fallback to kind tries, rare context beats tried context,
  decide uses context explore, changelog notes check pass, catches missing
  link, catches missing section, fix inserts link and keeps other lines,
  dry-run safe, honest failure without changelog, honest failure without
  notes, honest failure when section missing, idempotency, multiple
  sections, decide candidate, real cycle fixes drift, quiet cycle with 21
  checks, committed memory, short what's new bullets, research note and
  docs.
- Every subprocess in tests and the agent runs hidden with
  `CREATE_NO_WINDOW` on Windows.

## 7. What is left out

- No automatic commit, push, tag or release: actions stay in the checkout.
- `fix_changelog_notes` only adds missing links; it never creates or
  deletes research notes.
- The context-aware exploration bonus only changes priority, not the score
  formula or the block rules.
