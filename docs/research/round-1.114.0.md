# Round 1.114.0 research — repo agent (observe, decide, act, learn)

What I looked at before building this round, and what came out of it.

## 1. Why a repo agent

- Esteban (2026-12-29): every ezurinho repo gets one small autonomous
  agent, no LLM and not a chatbot. It follows the same pattern as the
  ezur-bot research agent: OBSERVE the repo, DECIDE with simple rules,
  ACT on safe fixes, LEARN from the outcome. Every decision is saved with
  its result so the agent picks better actions over time and its hit rate
  goes up.
- The interface is shared by all repos: an `agent` module with `observe`,
  `decide`, `act`, `learn`, `run_cycle` and `status`, a small CLI, a memory
  file in `.agent/memory.json`, one README section and one line in the UI.
- crk-wraith is a Python package with real drift checks already written in
  its tests: version pins in `pyproject.toml`, `crkwraith/__init__.py`,
  `crkwraith/changelog.py`, `CHANGELOG.md`, `README.md` and `AGENTS.md`, a
  README test table, research notes under `docs/research/`, preset files and
  the release workflows. The agent uses those same files as its signals.

## 2. Learning rule

- The score of an action is `base * (0.25 + 0.75 * rate)`, where `base` is
  the rule priority (0..1) and `rate` is the learned success rate of that
  action kind: `(wins + 1) / (wins + losses + 2)`.
- This is Laplace smoothing (add-one prior) for a Bernoulli arm, the same
  idea as the exploration term in a multi-armed bandit (Sutton and Barto,
  "Reinforcement Learning: An Introduction", chapter 2). A new kind starts
  at 0.5, so two new actions rank by `base` alone. Wins move the rate toward
  1 and losses move it toward 0; an action that keeps working climbs above a
  new one, and an action that keeps failing drops below other choices.
- Failure streak and block: a failure counts as a loss for the kind, and two
  failures in a row for the same kind and context add that pair to `blocked`.
  `run_cycle` skips blocked candidates and picks the next one. A success for
  that kind and context clears the block and resets the streak.
- History keeps the newest 200 results (`ts`, `kind`, `context`, `score`,
  `ok`, `detail`), so `status` and the sidebar line can show the last
  decision. `hit_rate` is total wins / total tries (0 when there are no
  tries yet).

## 3. Real checks and actions in this repo

Observe reads real files and light commands only:

- `version_sync`: the version in `crkwraith/__init__.py` against
  `pyproject.toml`, the README badge, download badge, installer name and
  render line, the first `BUNDLED` entry and the `CHANGELOG.md` heading.
- `pyproject`: `tomllib` parses `pyproject.toml`; name, version, description,
  readme, the `crk-wraith` script and dependencies are checked.
- `readme_truth`: test count in the README badge, pytest line, summary line
  and `AGENTS.md`, plus every row of the README test table. Counts come from
  an AST walk over `tests/test_*.py` with literal `pytest.mark.parametrize`
  lists expanded, which matches pytest's 1104 collected tests before this
  round. On the 1.113.0 tree it found real drift: 7 test files missing from
  the table, `test_report.py` listed as 31 instead of 32, and `AGENTS.md`
  still saying 1093 tests.
- `docs_index`: the current research note exists, README links it and has a
  `What <version> changes` section, and every `docs/research/round-*.md` is
  linked from README. It found `round-1.87.0.md` missing from README.
- `tests`: a saved full pytest result (`.agent/last-tests.json`, written by
  `run --tests`) when it matches the test inventory, else a fast smoke run
  of `tests/test_release.py`, `tests/test_changelog.py` and
  `tests/test_launchers.py`. `--tests` runs the full suite once and saves
  the result.
- `english`: a scan for Spanish characters and common Spanish words across
  README, CHANGELOG, AGENTS, docs, `crkwraith/`, `tools/`, `scripts/`, `web/`
  and the launchers (the scanner skips its own file and the tests).
- `checksums`: `presets/SHA256SUMS.txt` against SHA-256 of every
  `presets/*.json` file.
- `memory_valid`: strict schema check of `.agent/memory.json` (version 1,
  `stats`, `blocked`, `history`).
- `ci_workflows`, `deps`, `release_workflow` and `agent_docs`: workflow
  files and their pytest, UI check, checksum and zip member steps; runtime
  imports and pinned dependency count; README section and dashboard line.
- CI state comes from `gh run list --repo ezurinho/crk-wraith --limit 1`
  when `gh` is available (5 s timeout, hidden, no window); otherwise
  `unknown`. Every subprocess runs with `CREATE_NO_WINDOW` on Windows.

Actions only touch repo files, are idempotent and never publish or delete:

- `repair_memory`: archive a bad memory file and write fresh memory.
- `sync_pyproject_version`: set the project version to `__version__`.
- `fix_readme_version`: update the README version pins.
- `sync_bundled_version`: rewrite `BUNDLED[0]` from the newest
  `CHANGELOG.md` section (same parser as `crkwraith/changelog.py`).
- `fix_readme_truth`: update counts in README and AGENTS, fix table counts
  and add missing rows using each test file's docstring.
- `fix_docs_index`: add the missing research note link to its
  `What <version> changes` section (or add the section when missing).
- `refresh_checksums`: rewrite `presets/SHA256SUMS.txt` from the preset
  files.

Python standard library sources used while building this:
`argparse` (https://docs.python.org/3/library/argparse.html), `subprocess`
(https://docs.python.org/3/library/subprocess.html), `ast`
(https://docs.python.org/3/library/ast.html), `tomllib`
(https://docs.python.org/3/library/tomllib.html), `hashlib`
(https://docs.python.org/3/library/hashlib.html) and `json`
(https://docs.python.org/3/library/json.html). The `subprocess` docs list
`CREATE_NO_WINDOW` and `STARTUPINFO` for hidden child processes on Windows.

## 4. Dashboard line

- The sidebar footer adds `#agentLine` with a small ledger style: a 3 px
  accent bar, a status dot and monospace numbers, matching the dark
  crk-wraith look and all accent themes. It reads `GET /api/agent`, which
  returns `agent.status()` with no-store, and paints one line:
  `agent: <last decision> · hit rate NN% (wins/tries) · N blocked`.
- The line refreshes on boot, when the window wakes and every 30 seconds;
  it sends no other request and never starts a cycle. A full cycle is run
  from the CLI (`python -m crkwraith.agent run`).

## 5. What is left out

- No automatic edit or translation for the English check; it only reports
  the file and line. A broken test suite is also reported, not patched.
- No automatic release, commit, push or tag: actions stay in the checkout.
- The dashboard line reads the saved memory; it does not run the agent in
  the browser.
- `outdated` in `deps` stays 0 because checking PyPI would need the network;
  only missing runtime imports and pinned lines are counted.
