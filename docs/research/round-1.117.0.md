# Round 1.117.0 research — proven pairs, docs checks and faster observe

What changed in the repo agent this round, and why.

## 1. Why improve the agent

- The repo agent must keep getting better every round: sharper checks,
  safe actions, faster observe and better learning.
- The 1.116.0 agent blocked a kind and context pair after two failures in
  a row, even when that pair had already won many times before. One bad
  run on a proven action could stop it for a cooldown.
- The README "What <version> changes" section and `CHANGELOG.md` were
  updated by hand and could drift. The agent checked the heading but not
  the bullets.
- Local markdown links in the README, AGENTS, CHANGELOG and research notes
  were not checked at all.
- Observe parsed every test file on every cycle, about half a second of
  work, even when the saved test result already carried the same test
  inventory and a matching fingerprint.
- This round keeps the same public interface (`observe`, `decide`, `act`,
  `learn`, `run_cycle`, `status`, the CLI and the one-line report) and
  adds proven-pair protection, two real checks with safe fix actions and
  a saved test inventory cache.

## 2. Sharper learning for proven pairs

- A fresh kind and context pair still blocks after two failures in a row
  (`BLOCK_AFTER = 2`).
- A pair that has won at least once before now needs three failures in a
  row to block (`PROVEN_BLOCK_AFTER = 3`). The count of prior context wins
  decides the threshold, so a proven action gets one extra chance before a
  cooldown starts.
- A win still resets the failure streak to zero and clears a block. The
  cooldown math and the score formula `base * (0.25 + 0.75 * rate)` do not
  change, so old scores stay stable.
- Memory health still accepts blocked entries with at least two failures;
  a proven pair simply reaches its block on the third failure.

## 3. What's new check and action

- The new `whats_new` check compares the bullets in the README
  `## What <version> changes` section with the first three bullets in the
  top `CHANGELOG.md` section for the current version.
- The comparison strips markdown markup and collapses whitespace, so
  bold text and inline code do not cause false mismatches. Missing
  sections, missing bullets and changed text fail with a clear detail.
- `sync_whats_new` is a safe, idempotent action. It replaces the bullets
  in the current README section with the CHANGELOG bullets, or adds the
  missing section before the older `## What` sections. Dry-run reports
  the change without writing.

## 4. Docs links check and action

- The new `docs_links` check scans local markdown links in `README.md`,
  `AGENTS.md`, `CHANGELOG.md`, `docs/*.md` and `docs/research/round-*.md`.
  It skips code fences, external URLs, anchors, mailto and data links.
- A local link fails when the resolved path relative to the markdown file
  does not exist.
- `fix_docs_links` is a safe, idempotent action. For a broken link it
  looks for a single file in the repo with the same base name, rewrites
  the link to the relative path and keeps any query, fragment or title.
  When no match or more than one match exists, it fails honestly and
  writes nothing. Dry-run reports the change without writing.

## 5. Faster observe with a saved test inventory

- `_save_tests_result` already saved the test file counts, total and a
  fingerprint of the test files in `.agent/last-tests.json`.
- `_saved_inventory` reads that file before `count_tests` runs. When the
  fingerprint matches the current `tests/test_*.py` files, the file map
  and total are valid and sum correctly, observe reuses them with
  `inventory.source` set to `saved`.
- Otherwise observe scans the test files and reports `inventory.source` as
  `scan`. A changed test file, a new test file or an old file without a
  fingerprint falls back to the scan.
- The saved smoke result reuse from 1.116.0 stays: a passing smoke run is
  reused for six hours while the test files stay the same. Together these
  caches cut the repeated test parsing and pytest work from a quiet cycle.
- Dry-run never writes `.agent/last-tests.json`.

## 6. New rules and cycles

- `sync_whats_new` has base 0.68 and context `README.md`.
- `fix_docs_links` has base 0.62 and context `docs_links`.
- Observe now runs 18 checks. A quiet cycle records 18/18 checks in
  `memory["cycles"]` and keeps the shared report line format.
- Memory schema version 1 is unchanged: old files without new fields
  still load and pass the memory checks.

## 7. Sources

Python standard library sources used while building this:
`subprocess` (https://docs.python.org/3/library/subprocess.html),
`hashlib` (https://docs.python.org/3/library/hashlib.html),
`pathlib` (https://docs.python.org/3/library/pathlib.html),
`datetime` (https://docs.python.org/3/library/datetime.html),
`json` (https://docs.python.org/3/library/json.html) and
`tomllib` (https://docs.python.org/3/library/tomllib.html). The subprocess
docs list `CREATE_NO_WINDOW` and `STARTUPINFO` for hidden child processes on
Windows; every child process runs hidden with `CREATE_NO_WINDOW`. The
Laplace prior, recency weighting and exploration idea come from Sutton and
Barto, "Reinforcement Learning: An Introduction", chapter 2. Markdown link
syntax follows the CommonMark spec (https://spec.commonmark.org/).

## 8. Tests

- `tests/test_round1117.py` adds 20 tests: proven pair block threshold,
  fresh pair threshold, what's new check pass, mismatch and missing
  section, sync_whats_new repair and idempotency, docs links check and
  repair, honest failure, saved inventory reuse and invalidation, new
  candidates, real cycle fixing new drift, quiet cycle with 18 checks,
  committed memory, short what's new bullets, research note and docs,
  external link skipping.
- Every subprocess in tests and the agent runs hidden with
  `CREATE_NO_WINDOW` on Windows.

## 9. What is left out

- No automatic commit, push, tag or release: actions stay in the checkout.
- `fix_docs_links` only repairs a broken link when one file in the repo
  has the same base name; it never invents a missing target.
- `whats_new` compares the first three bullets only, matching the what's
  new card limit.
- `outdated` in `deps` stays 0 because checking PyPI would need the network.
