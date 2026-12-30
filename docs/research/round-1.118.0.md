# Round 1.118.0 research — UCB exploration and the AGENTS layout check

What changed in the repo agent this round, and why.

## 1. Why improve the agent

- The repo agent must keep getting better every round: sharper checks,
  safe actions, faster observe and better learning.
- The 1.117.0 agent learned rates from wins, losses, context and streaks,
  but it could keep picking a heavily tried action while a rarely tried
  action was never explored. That is the classic explore versus exploit
  trade-off.
- The `AGENTS.md` layout table listed 27 modules while the package had 34
  modules (excluding `__init__.py` and `__main__.py`). Seven modules had
  no row, so a reader or an AI assistant could miss real parts of the app.
- This round keeps the same public interface (`observe`, `decide`, `act`,
  `learn`, `run_cycle`, `status`, the CLI and the one-line report) and
  adds a UCB-style exploration bonus plus a real docs check and safe fix.

## 2. UCB-style exploration bonus

- `exploration_bonus(kind, memory)` computes an upper confidence bound
  style optimism term: `sqrt(2 * log(total_tries + 1) / (kind_tries + 1)) / 2`,
  clamped to `0..1` and rounded to four decimals.
- With no history the bonus is `0.0`, so the first decision and the score
  formula `base * (0.25 + 0.75 * rate)` stay exactly as the shared spec
  defines them.
- Each candidate gains two fields: `explore` (the bonus) and `priority`
  (`score + 0.08 * explore`, rounded to four decimals). The candidate list
  is still sorted by `score`, `base`, `kind` and `context`, so the public
  ranking contract does not change.
- `run_cycle` picks the allowed candidate with the highest `priority`.
  When the top candidate is allowed but a rarely tried action is close in
  score, the exploration bonus can pick the rarely tried action instead;
  `explored` is true when the chosen id differs from the top candidate id.
- The weight `EXPLORE_WEIGHT = 0.08` is small enough to keep strong rules
  on top and large enough to try an untried action when two scores are
  close. A blocked candidate is still skipped first.

## 3. AGENTS layout check and action

- The new `agents_layout` check lists every `crkwraith/*.py` module except
  `__init__.py` and `__main__.py`, then verifies that `AGENTS.md` contains
  a row with the backticked module path.
- When a module has no row, the check fails with the missing file names.
  When `AGENTS.md` is missing or the package has no modules, it fails
  honestly.
- `fix_agents_layout` is a safe, idempotent action. It adds one row per
  missing module after the last `crkwraith/` row in the layout table. The
  description comes from the module docstring through `_docstring_summary`
  with pipes replaced, and a module without a docstring gets a plain
  fallback. Dry-run reports what would be added without writing.
- The current repo now lists all 34 package modules; the seven new rows
  cover `doctor.py`, `fullauto.py`, `humanize.py`, `quality.py`,
  `report.py`, `report_html.py` and `routine.py`.

## 4. New rules and cycles

- `fix_agents_layout` has base 0.63 and context `AGENTS.md`.
- Observe now runs 19 checks. A quiet cycle records 19/19 checks in
  `memory["cycles"]` and keeps the shared report line format.
- Memory schema version 1 is unchanged: old files without new fields
  still load and pass the memory checks.

## 5. Sources

Python standard library sources used while building this:
`math` (https://docs.python.org/3/library/math.html),
`ast` (https://docs.python.org/3/library/ast.html),
`pathlib` (https://docs.python.org/3/library/pathlib.html),
`subprocess` (https://docs.python.org/3/library/subprocess.html),
`datetime` (https://docs.python.org/3/library/datetime.html),
`json` (https://docs.python.org/3/library/json.html) and
`tomllib` (https://docs.python.org/3/library/tomllib.html). The subprocess
docs list `CREATE_NO_WINDOW` and `STARTUPINFO` for hidden child processes on
Windows; every child process runs hidden with `CREATE_NO_WINDOW`. The
exploration bonus follows the UCB idea in Sutton and Barto,
"Reinforcement Learning: An Introduction", chapter 2.

## 6. Tests

- `tests/test_round1118.py` adds 20 tests: exploration bonus zero on empty
  memory, untried higher than tried, bounded value, priority fields, decide
  order, cycle exploration choice, dry-run exploration, agents layout check
  pass, missing module, fix action adds rows, honest failure, idempotency,
  dry-run, new candidate, real cycle fixing new drift, quiet cycle with 19
  checks, committed memory, short what's new bullets, research note and
  docs.
- Every subprocess in tests and the agent runs hidden with
  `CREATE_NO_WINDOW` on Windows.

## 7. What is left out

- No automatic commit, push, tag or release: actions stay in the checkout.
- `fix_agents_layout` only adds missing rows; it never removes or rewrites
  existing rows.
- The exploration bonus uses tries per kind only; context-level optimism
  is left for a later round.
