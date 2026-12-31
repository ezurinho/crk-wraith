# Changelog

## 1.124.0 — 2026-12-31

### Added

- **Agent learning** — exploration now discounts old kind tries with the same one-day half-life as the kind rate. Stale kind evidence gets a fresh UCB boost, fresh kind tries keep full weight, and the score formula stays exact.
- **Agent checks and actions** — new `gitattributes` check verifies `.gitattributes` keeps the line-ending and binary rules. The safe `fix_gitattributes` action adds missing rules, reports the change and is dry-run safe.
- **Tests** — `tests/test_round1124.py` (20 tests); 1324 tests across eighty-two files. Research note: [docs/research/round-1.124.0.md](docs/research/round-1.124.0.md).

### Tests

- `tests/test_round1124.py` adds 20 tests (1324 tests across eighty-two files): gitattributes check pass, catches missing rule, catches missing file, ignores comment lines, fix adds rule and is dry-run safe and idempotent, fix creates missing file, fix multiple rules and keeps other lines, decide candidate and skip, real cycle fixes missing rule, exploration bonus grows for old kind evidence, flat for recent or missing kind evidence, flat for bad or missing timestamps, very old kind reaches max, context still uses context decay, decide uses decayed kind exploration, quiet cycle with 25 checks, real cycle quiet, committed memory, short what's new bullets, research note and docs.
- Version pins move to 1.124.0; the bundled changelog adds 1.124.0 and drops 1.117.0 to stay at 12 entries (1.109.0 stays at index 7; 1.74.0 to 1.77.0 stay pinned).

## 1.123.0 — 2026-12-31

### Added

- **Agent learning** — kind evidence now decays with a one-day half-life when newer results exist. Old kind wins and losses move back toward the neutral 0.5 prior, fresh kind evidence keeps its full weight, and the score formula stays exact.
- **Agent checks and actions** — new `ci_deps` check verifies every CI job installs the runtime and dev packages from `pyproject.toml`. The safe `fix_ci_deps` action adds missing packages to each job's `pip install` line, reports the change and is dry-run safe.
- **Tests** — `tests/test_round1123.py` (20 tests); 1304 tests across eighty-one files. Research note: [docs/research/round-1.123.0.md](docs/research/round-1.123.0.md).

### Tests

- `tests/test_round1123.py` adds 20 tests (1304 tests across eighty-one files): CI deps check pass, catches missing runtime dep, catches missing dev dep in both jobs, catches missing ci and no jobs and no pip lines, ignores env-marked optional deps, fix adds missing dep and is dry-run safe and idempotent, fix multiple jobs, honest failure without ci or jobs or pip, pyproject errors, decide candidate and skip, real cycle fixes missing CI dep, kind decay flat for recent or missing, half-life decay, bad timestamps flat, old kind evidence moves rate toward prior, very old kind evidence falls back to prior, flat without history or bad history, decide uses decayed kind rate, real cycle quiet with 24 checks, committed memory and docs.
- Version pins move to 1.123.0; the bundled changelog adds 1.123.0 and drops 1.116.0 to stay at 12 entries (1.109.0 stays at index 7; 1.74.0 to 1.77.0 stay pinned).

## 1.122.0 — 2026-12-31

### Added

- **Agent learning** — exploration now discounts old context tries with the same one-day half-life as the context rate. Stale context evidence gets a fresh UCB boost, recent context keeps its normal tries, and the score formula stays exact.
- **Agent checks and actions** — new `workflow_timeouts` check verifies every workflow job sets `timeout-minutes:`. The safe `fix_workflow_timeouts` action adds `timeout-minutes: 20` to each job that misses it, and `docs_links` now ignores links inside inline code spans.
- **Tests** — `tests/test_round1122.py` (20 tests); 1284 tests across eighty files. Research note: [docs/research/round-1.122.0.md](docs/research/round-1.122.0.md).

### Tests

- `tests/test_round1122.py` adds 20 tests (1284 tests across eighty files): workflow timeouts check pass, one missing job timeout, all missing timeouts, missing workflows and no jobs, fix adds timeout and is dry-run safe and idempotent, fix multiple jobs and workflows, honest failure without workflows, decide candidate and skip, real cycle fixes missing timeout, exploration bonus grows for old context, flat for bad or missing timestamps, very old context reaches max, decide uses decayed exploration, docs links ignore inline code, fix docs links skips inline code and fixes a real link, real cycle quiet, quiet cycle with 23 checks, committed memory, short what's new bullets, research note and docs.
- Version pins move to 1.122.0; the bundled changelog adds 1.122.0 and drops 1.115.0 to stay at 12 entries (1.109.0 stays at index 7; 1.74.0 to 1.77.0 stay pinned).

## 1.121.0 — 2026-12-31

### Added

- **Agent learning** — context evidence now decays with a one-day half-life when its last result is older than the newest history row. Recent context moves the rate more, old context falls back toward the kind rate, and the score formula stays exact.
- **Agent checks** — new `workflow_hardening` check verifies action pins, permissions and no `pull_request_target` in every workflow. It checks that each `uses:` action is pinned to a full commit SHA, that workflows set `permissions:` and `timeout-minutes:`, and that local actions are allowed.
- **Tests** — `tests/test_round1121.py` (20 tests); 1264 tests across seventy-nine files. Research note: [docs/research/round-1.121.0.md](docs/research/round-1.121.0.md).

### Tests

- `tests/test_round1121.py` adds 20 tests (1264 tests across seventy-nine files): context decay flat for recent or missing, context decay uses half-life, context decay bad timestamps flat, old context gets less weight in rate, very old context falls back toward kind rate, decide uses time-aware context rate, workflow hardening check pass, catches unpinned action, catches missing permissions, catches pull_request_target, catches missing timeout, catches missing workflows, allows local actions, ignores commented uses, check only, real cycle quiet on clean copy, quiet cycle with 22 checks, committed memory, short what's new bullets, research note and docs.
- Version pins move to 1.121.0; the bundled changelog adds 1.121.0 and drops 1.114.0 to stay at 12 entries (1.109.0 stays at index 7; 1.74.0 to 1.77.0 stay pinned).

## 1.120.0 — 2026-12-30

### Added

- **Agent learning** — UCB exploration now uses per-context tries when the context has data, so a rarely tried pair gets a bigger boost; the score stays exact.
- **Agent checks and actions** — new `changelog_notes` check verifies every research note is linked from its `CHANGELOG.md` section. The safe `fix_changelog_notes` action adds only missing links, reports the change and is dry-run safe.
- **Tests** — `tests/test_round1120.py` (20 tests); 1244 tests across seventy-eight files. Research note: [docs/research/round-1.120.0.md](docs/research/round-1.120.0.md).

### Tests

- `tests/test_round1120.py` adds 20 tests (1244 tests across seventy-eight files): context-aware exploration uses context tries, fallback to kind tries, rare context beats tried context, decide uses context explore, changelog notes check pass, catches missing link, catches missing section, fix inserts link, fix keeps other lines, dry-run safe, honest failure without changelog, honest failure without notes, missing section failure, idempotency, multiple sections, decide candidate, real cycle fixes drift, quiet cycle with 21 checks, committed memory, short what's new bullets, research note and docs.
- Version pins move to 1.120.0; the bundled changelog adds 1.120.0 and drops 1.113.0 to stay at 12 entries (1.109.0 stays at index 7; 1.74.0 to 1.77.0 stay pinned).

## 1.119.0 — 2026-12-30

### Added

- **Agent learning** — recency weighting now decays older results with a one-day half-life when the last five results span more than an hour. Old wins and losses count less, so a new streak moves the learned rate faster; short windows keep the flat rate.
- **Agent checks and actions** — new `stale_test_rows` check catches README test table rows for tests that no longer exist. The safe `fix_stale_test_rows` action removes only those rows, reports the change and does nothing in dry-run.
- **Tests** — `tests/test_round1119.py` (20 tests); 1224 tests across seventy-seven files. Research note: [docs/research/round-1.119.0.md](docs/research/round-1.119.0.md).

### Tests

- `tests/test_round1119.py` adds 20 tests (1224 tests across seventy-seven files): recency weights flat for short span, half-life decay for old rows, bad timestamps fall back flat, recent rate uses half-life decay, rate rises with new wins, recency weight boosts streak with time decay, recent rate uses last five rows, stale rows check pass, stale rows check catches extra rows, fix removes only stale rows, dry-run safe, honest failure without README, idempotency, multiple stale rows, decide candidate, real cycle fixes stale row, quiet cycle with 20 checks, committed memory, short what's new bullets, research note and docs.
- Version pins move to 1.119.0; the bundled changelog adds 1.119.0 and drops 1.112.0 to stay at 12 entries (1.109.0 stays at index 7; 1.74.0 to 1.77.0 stay pinned).

## 1.118.0 — 2026-12-30

### Added

- **Agent learning** — a UCB-style exploration bonus gives rarely tried actions a small priority boost, so the agent tries new fixes. The score formula stays `base * (0.25 + 0.75 * rate)`; only the cycle choice uses the priority field.
- **Agent checks and actions** — new `agents_layout` check and safe `fix_agents_layout` action keep the `AGENTS.md` layout table complete. Every `crkwraith` module needs a row, and the fix adds missing rows from module docstrings.
- **Tests** — `tests/test_round1118.py` (20 tests); 1204 tests across seventy-six files. Research note: [docs/research/round-1.118.0.md](docs/research/round-1.118.0.md).

### Tests

- `tests/test_round1118.py` adds 20 tests (1204 tests across seventy-six files): exploration bonus zero on empty memory, untried higher than tried, bounded value, priority fields, decide order, cycle exploration choice, dry-run exploration, agents layout check pass, missing module, fix action adds rows, honest failure, idempotency, dry-run, new candidate, real cycle fixing new drift, quiet cycle with 19 checks, committed memory, short what's new bullets, research note and docs.
- Version pins move to 1.118.0; the bundled changelog adds 1.118.0 and drops 1.111.0 to stay at 12 entries (1.109.0 stays at index 7; 1.74.0 to 1.77.0 stay pinned).

## 1.117.0 — 2026-12-30

### Added

- **Agent learning** — a pair that has won before now needs three failures in a row to block, while a fresh pair still blocks after two. The score formula and cooldown stay the same, so a proven action gets one extra chance and a win still resets the streak.
- **Agent checks, actions and speed** — new `whats_new` and `docs_links` checks with safe `sync_whats_new` and `fix_docs_links` actions. Observe now reuses the saved test inventory when the test files did not change, so a cycle skips the test scan.
- **Tests** — `tests/test_round1117.py` (20 tests); 1184 tests across seventy-five files. Research note: [docs/research/round-1.117.0.md](docs/research/round-1.117.0.md).

### Tests

- `tests/test_round1117.py` adds 20 tests (1184 tests across seventy-five files): proven pair block threshold, fresh pair threshold, what's new check pass, mismatch and missing section, sync_whats_new repair and idempotency, docs links check and repair, honest failure, saved inventory reuse and invalidation, new candidates, real cycle fixing new drift, quiet cycle with 18 checks, committed memory, short what's new bullets, research note and docs, external link skipping.
- Version pins move to 1.117.0; the bundled changelog adds 1.117.0 and drops 1.110.0 to stay at 12 entries (1.109.0 stays at index 7; 1.74.0 to 1.77.0 stay pinned).

## 1.116.0 — 2026-12-30

### Added

- **Agent learning** — the recency weight rises from 0.35 to 0.55 after two same results, so streaks move the rate faster while mixed results keep the flat weight. The score stays `base * (0.25 + 0.75 * rate)` with the Laplace prior `(wins + 1) / (wins + losses + 2)`.
- **Agent checks, actions and speed** — new requirements and agent docs checks plus safe fix actions. The requirements check compares `requirements.txt` with `pyproject.toml`, the agent docs check verifies the README Repo agent section and dashboard line, `fix_requirements` and `fix_agent_docs` repair the drift, and observe reuses a passing smoke result for six hours when the test files did not change.
- **Tests** — `tests/test_round1116.py` (20 tests); 1164 tests across seventy-four files. Research note: [docs/research/round-1.116.0.md](docs/research/round-1.116.0.md).

### Tests

- `tests/test_round1116.py` adds 20 tests (1164 tests across seventy-four files): adaptive recency weight, dependency parsing, requirements clean, missing, mismatch and optional mismatch, fix_requirements idempotency, agent docs README section, missing CLI needle, dashboard line and honest failure, saved smoke reuse and invalidation, observe saving smoke, decide new candidates, real cycle fixing new drift, quiet cycle with 16 checks, agent route fields, committed memory, short what's new bullets, research note and docs.
- Version pins move to 1.116.0; the bundled changelog adds 1.116.0 and drops 1.108.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.115.0 — 2026-12-30

### Added

- **Agent learning** — the repo agent now blends a context-aware rate, a recency-weighted rate over the last five results and a failure streak that resets on a win. The score is still `base * (0.25 + 0.75 * rate)` with the Laplace prior `(wins + 1) / (wins + losses + 2)`, and status shows per-kind and per-context confidence (`tries / (tries + 4)`).
- **Agent checks and actions** — new checks for `.gitignore`, memory health and changelog style, plus safe `fix_gitignore` and `compact_memory` actions. A blocked action now waits for a cooldown (one hour, doubling on each new failure, capped at one day), `run_cycle` tries the next ranked action when the top one is blocked, every cycle saves an observation summary in memory even when there is nothing to do, observation reports `elapsed_ms`, the git head and a check summary, and `--skip-tests` skips pytest for a faster cycle.
- **Tests** — `tests/test_round1115.py` (20 tests); 1144 tests across seventy-three files. Research note: [docs/research/round-1.115.0.md](docs/research/round-1.115.0.md).

### Tests

- `tests/test_round1115.py` adds 20 tests (1144 tests across seventy-three files): context-aware rates, failure streak reset, recency weighting, cooldown before retry, lower-ranked exploration, status confidence, gitignore check and action, memory health and compact action, changelog style check, observation timing and summary, optional memory fields, cycles on quiet runs, CLI skip-tests, real cycle with new drift, agent route fields, committed memory, short what's new bullets, research note and docs.
- Version pins move to 1.115.0; the bundled changelog adds 1.115.0 and drops 1.93.1 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.114.0 — 2026-12-29

### Added

- **Repo agent** — one small autonomous agent with no LLM runs OBSERVE, DECIDE, ACT and LEARN on real repo checks. `crkwraith/agent.py` exposes `observe`, `decide`, `act`, `learn`, `run_cycle` and `status`; the CLI is `python -m crkwraith.agent run [--dry-run] [--json] [--tests]`, `status [--json]` and `reset-memory`, and root `agent.py` is a shim for the same commands. Every result is saved in `.agent/memory.json` (schema version 1: `stats`, `blocked`, `history` capped at 200). The rate for each action kind is `(wins + 1) / (wins + losses + 2)`, so a new kind starts at 0.5 and the score is `base * (0.25 + 0.75 * rate)`. Two failures in a row for the same kind and context block it; a success clears the block. `run_cycle` skips blocked candidates, acts the best one and learns; `status` returns hit rate, per-kind stats, blocked list, last entry and the report line `agent: <last decision> · hit rate NN% (wins/tries) · N blocked`.
- **Agent checks** — the agent reads real repo signals: version pins, `pyproject.toml`, README truth, docs index, tests, English, checksums, memory, CI and deps. `version_sync` compares the package version with `pyproject.toml`, the README badge, download badge, installer name and render line, `BUNDLED[0]` and the `CHANGELOG.md` heading; `pyproject` checks the project table, script and dependencies; `readme_truth` counts test functions with an AST walk over `tests/test_*.py` (literal `pytest.mark.parametrize` lists expanded) and compares every README and AGENTS count and test table row; `docs_index` checks the current research note, its README link, the `What <version> changes` section and every `docs/research/round-*.md` link; `tests` uses the saved full pytest result in `.agent/last-tests.json` from `run --tests` when it matches the inventory, else a smoke run of `tests/test_release.py`, `tests/test_changelog.py` and `tests/test_launchers.py`; `english` scans for Spanish characters and words; `checksums` compares `presets/SHA256SUMS.txt` with SHA-256 of every `presets/*.json`; `memory_valid` checks the memory schema; `ci_workflows`, `deps`, `release_workflow` and `agent_docs` cover the workflows, runtime imports, release zip members and the README and dashboard hooks. CI state comes from `gh run list --repo ezurinho/crk-wraith --limit 1` when `gh` is available, else `unknown`; every child process runs hidden with `CREATE_NO_WINDOW` on Windows.
- **Agent actions** — the agent fixes real repo drift with safe, idempotent actions. `repair_memory` archives a bad file to `.agent/memory.archive-<ts>.json` and starts fresh; `sync_pyproject_version` writes the package version into `pyproject.toml`; `fix_readme_version` updates the README version pins; `sync_bundled_version` rewrites `BUNDLED[0]` from the newest `CHANGELOG.md` section; `fix_readme_truth` updates counts in README and AGENTS, fixes table counts and adds missing rows from each test file's docstring; `fix_docs_index` adds missing research note links to the matching `What <version> changes` section; `refresh_checksums` rewrites `presets/SHA256SUMS.txt`. Dry-run computes what would change without writing. Actions never delete user data, never publish and never touch secrets.
- **Dashboard agent line** — the sidebar footer shows the agent line from saved memory: `agent: <last decision> · hit rate NN% (wins/tries) · N blocked`. `GET /api/agent` returns `agent.status()` with no-store; `#agentLine` (`#agentText`, `.agent-line`, `.agent-dot`, `.agent-text`) uses a 3 px accent bar, a status dot and monospace numbers that follow every accent theme; `refreshAgent()` paints it on boot, on wake and every 30 seconds and shows the last detail in the title. `release.yml` adds `.agent` to the source zip; `.agent/last-tests.json` is gitignored.
- **Docs** — `docs/research/round-1.114.0.md` covers the learning rule, the real checks and actions, the dashboard line and what is left out. README adds the `Repo agent` section and the 1.114.0 notes; AGENTS lists the agent module, commands and the new CSS layer.

### Tests

- `tests/test_round1114.py` adds 20 tests (1124 tests across seventy-two files): the initial rate 0.5 and the score formula, real decision rules, learning changes the choice, block after two failures, success clears a block, blocked candidates skipped, memory persistence, dry-run writes nothing, bad memory repair with archive, every real action idempotent, a real cycle on a clean repo copy, a real cycle that fixes a broken copy, real repo signals, the English check, the CLI commands, status and report line formats, the committed memory, the `/api/agent` route and UI hooks, ui_check coverage, short what's new bullets, research note and docs.
- Version pins move to 1.114.0; the bundled changelog adds 1.114.0 and drops 1.107.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.113.0 — 2026-12-29

### Added

- **Preview a saved backup** — every saved backup row in the App card has a `preview` button that opens a panel with what the zip holds before restore. `AppState.preview_backup_zip(raw)` reads the zip through the same checks as restore (`_open_backup_zip`, `_read_backup_config`), summarizes the config (`actions`, `enabled`, `tick_ms`, `stop_template`, `quiet_template`, `daily_tap_goal`, `schedule_enabled`), lists templates, macros and profiles, normalizes `config/app.json`, counts history rows and reads the schedule counter, then compares templates, macros and profiles with the current home (`new` and `replaces` lists plus `changes{new, replaces}`). `AppState.preview_backup(name)` adds `name`, `bytes` and `mtime` after the `backup_path` name check; a missing or bad name raises `backup not found: <name>` and a broken zip raises its restore error.
- **Preview panel** — the panel lists the config, templates, macros, profiles, app settings, history and schedule lines plus the restore counts. Lines read `config: N actions (M on) · tick X ms · stop NAME`, `templates: N — X new, Y replace: …` and `restore would add N files and replace M files`. `preview` turns into `hide` while open and a second click closes it; an open preview toasts `backup preview: <name>`, a failed one toasts `preview failed: …`, restore clears the open panels and delete drops that row's panel. Extra members (`config/app.json`, `reports/runs.jsonl`, `reports/schedule.json`) are read with the 1 MB `BACKUP_CONFIG_MAX` cap and bad or oversized ones are skipped instead of failing the preview. Preview never changes the home, the config, the templates, the backups or the log.
- **Docs** — `docs/research/round-1.113.0.md` lists the zip, confirmation dialog and file upload sources. README, AGENTS and the bundled changelog describe the preview button.

### Tests

- `tests/test_round1113.py` adds 11 tests (1104 tests across seventy-one files): the full summary, new vs replace against the current home, a partial zip with history and schedule, bad names and bad zips, the member read caps and bad extras, the home left untouched, the preview route with 404 and 400, UI hooks, ui_check coverage, the short what's new sentences, research note and docs.
- The headless ui check now waits for the config poll before it clicks the probe use button, so the probe rows no longer reset mid-click on a slow PC. Version pins move to 1.113.0; the bundled changelog adds 1.113.0 and drops 1.106.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.112.0 — 2026-12-29

### Added

- **Download a saved backup** — every row in the App card's saved backups list has a `download` button that saves that zip to this PC. `AppState.read_backup(name)` reads one saved zip after the `backup_path` name check, and `GET /api/backups/{name}/download` sends it as `application/zip` with `Content-Disposition: attachment; filename="<name>"`; a missing or bad name answers 404 with `backup not found: <name>`. The dashboard calls `downloadSavedBackup(name)` and toasts `backup downloading: <name>`.
- **Import a backup zip** — `import backup` (`#btnImportBackup`) in the App card loads a zip from a file into `<home>/backups/` and adds it to the saved backups list. `AppState.import_backup(raw)` runs the same checks as `restore_zip` (`empty body`, `body is not a zip archive`, `not a CRK Wraith backup zip`, `config in the backup is invalid: …`) plus a 64 MB size cap (`BACKUP_MAX_BYTES`) and a 1 MB bounded read of `config/crk_config.json` (`BACKUP_CONFIG_MAX`). It ignores the uploaded name, writes a fresh `crk-wraith-backup-YYYYMMDD-HHMMSS.zip` with tmp + replace, prunes to `backup_keep`, logs `backup imported: backups/<name> (N KB)` and returns `{ok, name, bytes, removed, backup}`. `POST /api/backups/import` takes the raw zip body; `importBackupFile(file)` posts it, repaints the list and toasts `backup imported: <name>` or `import failed: …`. The App card actions row wraps on narrow screens (`.app-actions { flex-wrap: wrap; }`).
- **Docs** — `docs/research/round-1.112.0.md` lists the backup and upload sources. README, AGENTS and the bundled changelog describe the download and import buttons.

### Tests

- `tests/test_round1112.py` adds 10 tests (1093 tests across seventy files): reading a saved zip, importing and restoring it, bad payloads, the size cap, the config read cap, pruning on import, the download and import routes, UI hooks, ui_check coverage, the short what's new sentences, research note and docs.
- Version pins move to 1.112.0; the bundled changelog adds 1.112.0 and drops 1.105.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.111.0 — 2026-12-29

### Added

- **Backup keep** — the App card has a `keep 5` button next to `save backup` that cycles how many backup zips to keep: 3, 5, 10 or 20. The choice is saved as `backup_keep` in `config/app.json`; `auto backup` and `save backup` both prune to the chosen count. `app_settings.clean_keep(raw)` accepts only 3, 5, 10 or 20 and falls back to 5; `AppState.set_app_settings` cleans the value and `app_info()["desktop"]["backup_keep"]` reports it.
- **Dashboard** — `#appBackupKeep` in the App card actions row shows `keep N`. `paintAppInfo` writes the label and the title with the four choices; a click cycles 3 -> 5 -> 10 -> 20 -> 3, posts `backup_keep` to `/api/app/settings`, repaints the card and toasts `backup keep N`.
- **Docs** — `docs/research/round-1.111.0.md` lists the backup rotation sources. README, AGENTS and the bundled changelog describe the new button.

### Tests

- `tests/test_round1111.py` adds 8 tests (1083 tests across sixty-nine files): the keep choices, normalise, save and load, pruning to 3 and 10, the settings clean, the API round trip, the App card wiring and the docs.
- Version pins move to 1.111.0; the bundled changelog adds 1.111.0 and drops 1.104.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.110.0 — 2026-12-28

### Added

- **Saved backups list** — the App card lists every backup zip with its date, size and restore / delete buttons. The list sits under `save backup` in `<home>/backups/`, newest first. `AppState.backup_info()` adds `items` (the same rows as `list_backups()`), `GET /api/backups` returns `{backups, info}`, and `paintBackup(bk)` redraws the list (`#backupList`, `.backup-row`, `.backup-name`, `.backup-size`, `.backup-empty`) after every save, restore and delete. With no backups the list shows `no saved backups yet — save backup writes one in the backups folder`.
- **Restore a saved backup** — one click restores a saved zip after a clear confirm. `restore` on a row asks `restore <name>? this replaces the config, templates, macros and profiles in this home`, then calls `POST /api/backups/{name}/restore`. `AppState.restore_backup(name)` checks the name with `backup_path(name)` (only `crk-wraith-backup-*.zip` files inside the backups folder; `backup not found: <name>` otherwise), logs `restoring saved backup: backups/<name>`, applies the zip through `AppState.restore_zip(raw)` and returns the restore counts plus `name` and the fresh `backup` info. The toast reads `restored N templates, config, N macros, N profiles, app settings` and the page refreshes.
- **Delete a saved backup** — one click removes a saved zip after a confirm. `delete` on a row asks `delete backup <name>?`, then calls `DELETE /api/backups/{name}`. `AppState.delete_backup(name)` removes the zip, logs `backup deleted: backups/<name>` and returns `{ok, name, backup, backups}`; the toast reads `backup deleted: <name>` and the list redraws. Missing or bad names answer 404 with `backup not found: <name>`.

### Changed

- **Restore logic moved into `AppState`** — the zip checks and apply steps that lived in `POST /api/restore` are now `AppState.restore_zip(raw)`; the route calls it and maps `StateError` to 400 with the same messages (`empty body`, `body is not a zip archive`, `not a CRK Wraith backup zip`, `config in the backup is invalid: …`). `server.py` drops the unused `io`, `json` and `zipfile` imports.
- **Dashboard** — `#backupList` in the App card; `.backup-list`, `.backup-row`, `.backup-name`, `.backup-size`, `.backup-empty` and a 560 px wrap rule; `backupWhen(ms)`, `backupSize(bytes)`, `renderBackupList(items)`, `restoreSavedBackup(name, btn)` and `deleteSavedBackup(name, btn)`.
- **Docs** — `docs/research/round-1.110.0.md` (zipfile path rules, OpenSSF zip slip guide, NN/g confirmation dialogs, Microsoft Windows confirmation guidance), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round1110.py` adds 12 tests (1075 tests across sixty-eight files): backup info items, backup path name checks, restore of config, macros, profiles and app settings, missing and bad names, bad zip payloads, delete, the `/api/backups` routes, the `/api/restore` errors, UI hooks, ui_check coverage, research note and docs.
- Version pins move to 1.110.0; the bundled changelog adds 1.110.0 and drops 1.103.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.109.0 — 2026-12-24

### Added

- **Simple and Advanced modes, cleaner screens** — Simple now shows only the essentials; Advanced shows every control and stat. Simple hides the engine detail rows, the MuMu tools row and tips, the timing bars, the stop frame, the run list, the theme buttons and the fine app toggles; Advanced shows them all. `data-adv` marks the extra controls, the sidebar hint `#navSimpleHint` with `#btnMoreMode` opens Advanced, `--dim` is `#7c8ba1` (4.95:1 on cards), small labels are 11–13 px, the What's new card shows the first plain sentence of each note, and empty states say what to do next.
- **Run the routine on all running instances** — one click runs the routine on every running MuMu instance, one by one. `run on all` (`#btnRunAllRoutine`) in the Routine card lists the running instances with an ADB port (`AppState._routine_all_rows`, demo uses the fake rows), checks the routine setup with the same `_routine_problem()` as `engine_run_routine()` and starts a background thread (`crk-routine-all`). For each instance it connects to that port when the bot is not already on it, runs `engine_run_routine()` and waits until the engine stops (`ROUTINE_ALL_POLL_S = 0.5`), then moves to the next one; a failed instance is recorded and the batch keeps going. `routine_all_status()` (also in `snapshot()["routine_all"]`) returns `{running, total, done, current, current_name, current_port, results, error, started_at, finished_at}`; `routine_all_stop()` (`POST /api/routine/all/stop`) sets the stop event, stops the engine and joins the thread. Log lines: `routine all: starting N instance(s)`, `routine all: NAME (1/2)`, `routine all: NAME failed — ...`, `routine all: finished — N of M instance(s) done`, `routine all: stopped — N of M instance(s) done`, `routine all: stop asked`. The button turns into `stop all` while the batch runs and `#routineAll` shows `all instances: 1 of 2 done — farm alt`, `all instances: 2 of 2 done`, `all instances: 2 of 2 done — 1 failed` or `all instances: stopped — 1 of 2 done`.
- **Auto backup** — the app saves a backup zip by itself on close and once a day, and keeps the last 5. `AppState.build_backup_zip()` builds the zip the `GET /api/backup` route sends (the route now calls it) and `AppState.write_backup()` saves it in `<home>/backups/` as `crk-wraith-backup-YYYYMMDD-HHMMSS.zip`, keeps the newest `BACKUP_KEEP = 5` zips and logs `backup saved: backups/<name> (N KB)`. The new app setting `auto_backup` (`auto backup` toggle in the App card, default off) saves a backup when the last one is older than `AUTO_BACKUP_EVERY_S = 20 h` (`_auto_backup_tick()` in the scheduler loop, checked every `AUTO_BACKUP_CHECK_S = 300 s`) and when the app closes (`_auto_backup_close()` in `shutdown()`, skipped when the last backup is newer than `AUTO_BACKUP_CLOSE_S = 30 min`). `save backup` (`#btnSaveBackup`) and `POST /api/backup/save` (`AppState.save_backup()`) write one now; `app_info()["backup"]` returns `{auto, count, last, last_at, folder}` and the App card row `#appBackup` reads `auto on · last 2 h ago` or `auto on · no backup yet`.
- **Home, back and rotate window tools** — each MuMu window row has three more tools: home, back and rotate. `mumu.TOOL_FUNCS` adds `go_home`, `go_back` and `rotate`; the `⋯` window tools row on each running MuMu row adds `home`, `back` and `rotate` buttons (`data-tool="go_home"`, `"go_back"`, `"rotate"`), `AppState.mumu_tool` accepts the new names and the error reads `tool must be top_most, fullscreen, volume_mute, go_home, go_back or rotate`.
- **Window size warning when tiling** — tiling warns you when the MuMu window size is not fixed, because the game resolution can change. `mumu.window_fixed(settings)` reads MuMu's `window_size_fixed` setting (`True`, `False` or `None` when missing) and `mumu.TILE_STRETCH_WARN` is `window size is not fixed — tiling can change the game resolution and break templates`. `AppState.mumu_tile()` reads the settings of each tiled window (with the manager path from `list_instances`, errors are skipped) and returns `warnings: [{index, name, text}]`; it logs `mumu: window size is not fixed on NAME — tiling can change the game resolution`. The hint reads `tiled N window(s) on 1920×1080 — window size is not fixed on NAME` with the fix as its title (`turn on fixed window size in MuMu settings: display → window position and size`) and the toast is a warning. Demo: the main instance has `window_size_fixed` off, the alt has it on.

### Changed

- **Dashboard** — `.routine-all` and `.routine-all.running`; `#btnRunAllRoutine`, `#routineAll`, `#appAutoBackup`, `#appBackup`, `#btnSaveBackup`; the window tools row adds `home`, `back` and `rotate`; the tile hint and toast warn when the window size is not fixed. UI pass: `.nav-simple-hint`, `#navSimpleHint`, `#btnMoreMode`, `data-adv` on the engine detail rows, the MuMu tools row and tips, the timing bars, the stop frame, the run list, the theme buttons and the fine app toggles; `--dim: #7c8ba1`; bigger small labels; `shortBullet` keeps the first plain sentence; `aria-label` on the icon-only MuMu buttons.
- **Docs** — `docs/research/round-1.109.0.md` (MuMuManager `tool func` names, `window_size_fixed`, multi-instance guide, CRK daily reset time), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round1109.py` adds 24 tests (1058 tests across sixty-seven files): tool_func with go_home / go_back / rotate, window_fixed, demo settings window size, mumu_tool new names, tile warnings (real and demo), routine_all rows, setup and instance checks, the demo batch, the real batch with connect / run / wait, skipping connect on the same port, a failed instance, stop, the routes, write_backup keeping five, the daily tick, close backup, app info backup fields, the auto_backup setting and route, save backup route, backup zip files, UI hooks, ui_check coverage, research note and docs.
- Version pins move to 1.109.0; the bundled changelog adds 1.109.0 and drops 1.102.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.108.0 — 2026-12-23

### Added

- **Find newer MuMu installs** — `mumu.find_manager()` now finds `mumu-cli.exe` (the new MuMu CLI name) and `MuMuManager.exe` in `MuMu Player 12`, `MuMuPlayer-12.0` and `MuMu` folders under the Netease roots on C:, D: and E:, and reads the install folder from the registry `UninstallString` (`HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\MuMuPlayer`, also WOW6432Node) with `mumu.uninstall_dir(raw)` and `mumu.registry_dirs()`; `mumu.manager_in(folder)` prefers `mumu-cli.exe` in `nx_main`, then `MuMuManager.exe` in `nx_main`, then `shell`. `adb.ADB_CANDIDATES` adds the `nx_main\adb.exe` paths and D:/E: drives, and `adb.detect_adb()` looks for `adb.exe` next to the MuMu CLI it found. The doctor row reads `MuMu CLI at <path>`.
- **Settings only save while the instance is stopped** — MuMu answers `key not writable` when a setting is written while the instance runs. `mumu.SETTING_LOCKED` is `MuMu only saves settings while the instance is stopped — close it first`; `mumu.setting_error(detail)` maps `key not writable` and `"errcode": -101` to it; `mumu.set_setting` returns it (also when the exit code is 0 but the output says `key not writable`); `AppState.mumu_fix_cpu` and `AppState.mumu_setting` map the detail too. The low CPU panel shows `.mumu-cpu-note` (`MuMu only saves settings while the instance is stopped — close it, turn on the tips, then start it again.`), the MuMu tips list adds the same rule, and the low CPU check reads stopped instances into `#mumuCpuStopped` (`stopped instances — settings can be changed now`) with their tips and `turn on` buttons (no cpu cap select); `mumuCpuRowHtml(row, stopped)` builds both rows and `updateMumuCpuRow(index, patch)` updates both lists.
- **Backup with macros, profiles and app settings** — `GET /api/backup` adds `macros/<name>.json`, `profiles/<name>.json` and `config/app.json` when they exist; `POST /api/restore` accepts the `macros` and `profiles` top-level folders, restores macros through `state.macros.save`, profiles through `AppState.restore_profile` (`Config.from_json` first, atomic write) and app settings through `AppState.restore_app_settings` (`app_settings.normalise`, save, apply to the window and the tray, log `app settings restored`), skips bad files and returns `{config, templates, macros, profiles, app_settings, history_added, schedule}`; the restore log line reads `backup restored — N templates, N macros, N profiles, N new runs` and the toast adds `N macros`, `N profiles` and `app settings`.
- **Start all MuMu instances** — `start all` (`#btnMumuStartAll`) in the Device card runs `MuMuManager.exe control -v all launch` hidden: `mumu.launch_all(manager=None, timeout=30.0)`, `AppState.mumu_start_all()` logs `mumu: starting all instances` and raises `StateError` with `could not start all MuMu instances: ...` (log `mumu: could not start all instances — ...`), demo marks every fake instance started, `POST /api/mumu/start-all`; the toast and hint read `starting all MuMu instances` and the instance list reloads.

### Changed

- **Dashboard** — `.mumu-cpu-note`, `#mumuCpuStopped`; `#btnMumuStartAll`; the backup button title; the restore toast.
- **Docs** — `docs/research/round-1.108.0.md` (official MuMu control skill: mumu-cli.exe, MuMu Player 12 path, registry detection, settings only save while stopped, `control -v all launch`), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round1108.py` adds 18 tests (1034 tests across sixty-six files): uninstall_dir, manager_in, find_manager with registry and default folders, registry_dirs with a fake winreg, adb candidates and adb beside the manager, the doctor row, setting_error, set_setting and launch_all, demo and real mumu_start_all, the locked setting message in mumu_fix_cpu and mumu_setting, the backup zip with macros, profiles and app.json, restore of macros, profiles and app settings, restore skipping bad files, the start-all route, UI hooks, ui_check coverage, research note and docs.
- Version pins move to 1.108.0; the bundled changelog adds 1.108.0 and drops 1.101.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.107.0 — 2026-12-23

### Added

- **Tile MuMu windows** — `tile windows` (`#btnMumuTile`) in the Device card moves every running MuMu window into a grid on the screen: `POST /api/mumu/tile` lists the running instances, asks `desktop.screen_size()` for the screen and runs `MuMuManager.exe control -v N layout_window -px X -py Y -sw W -sh H` hidden for each one. `mumu.tile_rects(count, screen_w=1920, screen_h=1080)` builds the grid: `cols = ceil(sqrt(count))`, `rows = ceil(count / cols)`, 16:9 tiles with room for a title bar per row (`TILE_TITLE_BAR = 32`), each row and the grid centred, tiles capped at 1280x720 (`TILE_MAX_W`); `mumu.layout_window(index, x, y, w, h, manager=None, timeout=8.0)` returns `(ok, detail)`; `desktop.screen_size()` reads the primary screen with `GetSystemMetrics(0/1)` (scaled by `GetDpiForSystem()` when the process is DPI-unaware) and falls back to 1920x1080; `AppState.mumu_tile()` returns `{ok, tiled, screen, windows, failed}`, logs `mumu: tiled N window(s)` and raises `StateError` when no instance is running or every layout fails; demo uses 1920x1080 and the fake rows. The hint reads `tiled N window(s) on 1920×1080` and the toast says `tiled N window(s)`.
- **Hide or show all MuMu windows** — `hide all` (`#btnMumuWindows`) hides every MuMu window at once and turns into `show all`: `POST /api/mumu/windows` with `{action}` runs `MuMuManager.exe control -v all hide_window` or `show_window` hidden (`mumu.window_all(action, manager=None, timeout=8.0)`), logs `mumu: hiding all instances` / `mumu: showing all instances`, toasts `hiding all MuMu windows` / `showing all MuMu windows` and marks every running row hidden or clears the set; 400 on a bad action, 422 on a bad body.
- **Start or close the game on one instance** — a `game stopped` pill gets a `▶` button (`.mumu-game-start`) and `game running` gets `■` (`.mumu-game-close`): `POST /api/mumu/app` with `{index, action}` runs `MuMuManager.exe control -v N app launch -pkg PKG` or `app close -pkg PKG` hidden (`mumu.app_control(index, action, package, manager=None, timeout=15.0)`), logs `mumu: launched <pkg> on instance N` / `mumu: closed <pkg> on instance N`, re-reads the app state for the reply and toasts `game started on NAME` / `game closed on NAME`; demo keeps `_demo_app_states` (launch on `not_installed` fails, closing or restarting an instance stops the game); 400 on a bad index or action, 422 on a bad body.
- **Webhook for Slack, ntfy and Discord embeds** — `webhook_payload` keeps `content` (Discord) and adds `text` (Slack), `title` (`crk-wraith · <event>`, with `dry run · ` when dry), `message` and `embeds` (one Discord card with title, description, a colour per event and `taps` / `runtime` fields); `webhook.runtime_text(seconds)` formats `4.2s`, `1m 5s`, `1h 2m`; `webhook.is_ntfy_url(url)` matches `ntfy.sh`, `*.ntfy.sh` and `ntfy.*` hosts; `webhook.webhook_request(url, payload)` sends a plain text body with an RFC 2047 `Title` header to ntfy and JSON to everything else; `post_webhook` uses it. The settings hint reads `works with Discord, Slack and ntfy webhooks`.
- **Wake the screen mid-run** — when the screen sleeps during a run, the engine wakes it instead of tapping a black screen: `FrameHub.wake_if_asleep()` asks the device `screen_on()` and calls `wake()` (or `input keyevent 224` when the device has no `wake`), never raising; `Engine._wake_if_asleep(cfg, dry)` skips dry runs and `wake_on_start` off and logs `screen was off — waking it`; the idle branch checks every `WAKE_CHECK_TICKS = 5` idle ticks and right before a blind recovery tap, then resets the idle and stuck streaks.

### Changed

- **Dashboard** — `.mumu-item .mumu-game-start, .mumu-item .mumu-game-close`; `#btnMumuTile`, `#btnMumuWindows`; the webhook hint text.
- **Docs** — `docs/research/round-1.107.0.md` (MuMuManager layout_window / hide_window / app launch, Slack incoming webhooks, ntfy publish, Discord webhook embeds, KEYCODE_WAKEUP), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round1107.py` adds 18 tests (1016 tests across sixty-five files): tile_rects grids and centering, layout_window / window_all / app_control args and errors, screen_size fallback and DPI scaling, demo and real mumu_tile with logs and failures, demo and real mumu_window_all, demo and real mumu_app with logs and failures, the webhook payload fields and embed colours, runtime_text, is_ntfy_url and webhook_request, FrameHub.wake_if_asleep, the engine waking a sleeping screen, wake_on_start off and dry runs not waking, waking before a blind recovery tap, the tile / windows / app routes with 400 and 422, UI hooks, ui_check coverage, research note and docs.
- Version pins move to 1.107.0; the bundled changelog adds 1.107.0 and drops 1.100.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.106.0 — 2026-12-23

### Added

- **Game update notice** — crk-wraith remembers the last game version in `reports/game_version.txt`. `AppState._read_game_version` calls `_note_game_version(device, version)`: a new version is saved, and when there was a previous one it sets `device.game_updated = True` and logs `game updated: 7.12.0 → 7.13.0 — check your templates`; an empty version is ignored. `connect()` (including demo) and `device_restart_game()` call it; `snapshot()` adds `device.game_updated`. The Device card shows `#devGameHint` (`game updated to 7.13.0 — check your templates`) while `dev.game_updated` is true, and `notifyGameUpdate(dev)` toasts the same line as a warning after connect.
- **MuMu instance rename** — every MuMu row has a `✎` button (`.mumu-rename`, title `rename NAME with MuMuManager`) that asks for the new name with `window.prompt`, posts `POST /api/mumu/rename` with `{index, name}`, toasts `renamed to NAME` and reloads the list. `mumu.NAME_MAX = 32`; `mumu.clean_name(name)` trims, collapses spaces and rejects empty, long or control-character names; `mumu.rename_instance(index, name, manager=None, timeout=8.0)` runs `MuMuManager.exe rename -v N -n NAME` hidden and returns `(ok, detail)`; `AppState.mumu_rename(index, name)` logs `mumu: renamed instance N to NAME` and raises `StateError` on failure; demo keeps `_demo_mumu_names` and updates `player_name`; `mumu.demo_instances(started, closed, names)` applies the names.
- **Game state on each MuMu row** — a `check game` button (`#btnMumuGame`) checks every instance with `MuMuManager.exe control -v N app info -pkg PKG` and puts a `.mumu-game` pill on each row: `game running` (ok), `game stopped` (warn), `no game`, or `game ?` with the error as title; the hint and toast read `game running on 1 of 3 instance(s)`; the palette has `check the game on MuMu`. `mumu.APP_STATES = ("running", "stopped", "not_installed")`; `mumu.parse_app_state(text)`; `mumu.app_state(index, package, manager=None, timeout=8.0)` returns `{state, error}`; `AppState.mumu_app_state(index)` returns `{ok, index, package, state, error}` and logs `mumu: app state for instance N — …` on error; `GET /api/mumu/app?index=N`.
- **Keep PC awake** — every low CPU row has a `keep PC awake` toggle (`.mumu-sleep` / `.mumu-prevent-sleep`) that writes MuMu's `prevent_sleep` setting and toasts `keep PC awake: on for NAME` / `keep PC awake: off for NAME`. `mumu.SAFE_SETTINGS = ("app_keptlive", "prevent_sleep")`; `AppState.mumu_setting(index, key, value)` accepts only those keys and `true` / `false`, logs `mumu: set <key> to <value> for instance N` and raises `StateError` on failure; `POST /api/mumu/setting` with `{index, key, value}`. `mumu.prevent_sleep_on(settings)` and `low_cpu_report` add `prevent_sleep` (the three tips, `score` and `total` stay the same); `mumu_settings` and `mumu_fix_cpu` return it.
- **Background keep-alive warning** — MuMu's `app_keptlive` setting keeps apps running in the background, but with it on screenshot scripts can fail (MuMu help page). `mumu.keptlive_on(settings)` and `low_cpu_report` add `keptlive`; a low CPU row with it on shows `.mumu-cpu-warn` (`background keep-alive is on — screenshot scripts can fail`) with a `turn off` button (`.mumu-keptlive-off`) that writes `app_keptlive=false` and toasts `background keep-alive off for NAME`; the MuMu tips list adds `other: turn off background keep-alive — it can break screenshot scripts`. Demo: the main instance has `app_keptlive` on, the alt has `prevent_sleep` on.

### Changed

- **Dashboard** — `.game-hint`, `.mumu-item .mumu-rename`, `.mumu-item .mumu-game`, `.mumu-cpu-warn`, `.mumu-sleep`; `.mumu-item` wraps on small screens; `#devGameHint`, `#btnMumuGame`.
- **Docs** — `docs/research/round-1.106.0.md` (MuMu background keep-alive help page, MuMuManager rename / app info / settings, Cookie Run: Kingdom patch notes), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round1106.py` adds 16 tests (998 tests across sixty-four files): clean_name and rename_instance args and errors, demo and real mumu_rename with logs and failures, parse_app_state and app_state args and errors, demo and real mumu_app_state, keptlive and prevent_sleep helpers and low_cpu_report, demo settings and demo instance names, demo and real mumu_setting with logs and failures, the rename / setting / app routes with 400 and 422, the game update notice with snapshot and repeat reads, demo connect with and without a previous version, UI hooks, ui_check coverage, research note and docs.
- Version pins move to 1.106.0; the bundled changelog adds 1.106.0 and drops 1.99.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.105.0 — 2026-12-23

### Added

- **Wake screen** — the Device card has a **wake screen** button (`#btnWakeScreen`) that wakes the emulator screen and dismisses a lock screen with no PIN. `adb.WAKE_KEY = 224`; `Device.wake()` runs `input keyevent 224` (KEYCODE_WAKEUP, which never turns the screen off) and then `wm dismiss-keyguard` (a keyguard error is ignored); `Device.wakefulness()` reads `mWakefulness=...` from `dumpsys power` (`WAKE_RE`); `Device.screen_on()` returns True for `Awake`, False for `Asleep` / `Dozing` and None when unknown. `AppState.device_wake()` logs `screen woken`, re-reads the screen state and returns `{ok, awake}`; `POST /api/device/wake` (400 with no device, 502 on adb failure). The Device card shows a `power` row (`#devPower`: `on` / `off` / `—`); the palette has `wake the screen`; the toast reads `screen woken`.
- **Keep screen on** — a **keep screen on** toggle (`#devStayOn`) in the Device card keeps the emulator screen on while plugged in. `Device.stay_on()` reads `settings get global stay_on_while_plugged_in`; `Device.set_stay_on(on)` runs `svc power stayon true|false`; `AppState.device_stay_on(on)` logs `keep screen on: on` / `keep screen on: off`, re-reads the state and returns `{ok, stay_on}`; `POST /api/device/stayon` with `{on}` (400 with no device, 502 on adb failure). `snapshot()` adds `device.screen_awake` and `device.stay_on`; the palette has `toggle keep screen on`; the toasts read `keep screen on` / `keep screen off`.
- **Wake screen on start** — `Config.wake_on_start` (default on): `AppState._wake_for_start()` runs before `_launch_for_start()` in `engine_start` and `engine_run_routine`. It reads `wakefulness()`, returns when the screen is already `Awake`, else calls `wake()` and logs `woke the screen before start`; a failure logs `could not wake the screen before start: …` and never blocks the start. The Actions settings "On start" field has a `wake screen on start` toggle (`#cfgWakeOnStart`).
- **MuMu window tools** — every running MuMu row has a `⋯` button (`.mumu-tools-toggle`) that opens a `.mumu-tools` line with `on top`, `fullscreen` and `mute`. `mumu.TOOL_FUNCS = ("top_most", "fullscreen", "volume_mute")`; `mumu.tool_func(index, name, manager=None, timeout=8.0)` runs `MuMuManager.exe control -v N tool func -n NAME` hidden and returns `(ok, detail)`; `AppState.mumu_tool(index, name)` validates the tool (`StateError("tool must be top_most, fullscreen or volume_mute")`), logs `mumu: tool <name> on instance N`, and raises `StateError` with the detail on failure. `POST /api/mumu/tool` with `{index, name}` (400 on a bad index or tool, 422 on a bad body). The toasts read `on top: MuMu 12`, `fullscreen: MuMu 12` or `mute: MuMu 12`.
- **Doctor screen and game checks** — `doctor.check_device` adds a `screen` row (`on · stay on` / `off · stay off`; warn when off with the hint `press wake screen in the Device card`) and a `game` row (`com.devsisters.ck 7.12.0`, or warn `not installed`).

### Changed

- **Dashboard** — `.mumu-item .mumu-tools-toggle`, `.mumu-tools`, `.mumu-tools .mumu-tool`, `.connect-row .toggle`; `#devPower`, `#btnWakeScreen`, `#devStayOn`, `#cfgWakeOnStart`.
- **Docs** — `docs/research/round-1.105.0.md` (PhoneGrid wake and stay-on ADB commands, auto-mobile wakefulness check on emulator boot, Stack Overflow KEYCODE_WAKEUP and stay awake, MuMuManager `tool func`), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round1105.py` adds 20 tests (982 tests across sixty-three files): `wake` args and errors, `wakefulness` and `screen_on` parsing, `stay_on` read and write, the demo device screen methods, demo and real `device_wake` and `device_stay_on` with logs and failures, the wake and stayon routes with 400 and 422, the `wake_on_start` config round trip, engine start waking an asleep screen, skipping when awake or off, a wake failure not blocking the start, `tool_func` args and errors, demo and real `mumu_tool` with logs and failures, the tool route, the doctor screen and game rows, UI hooks, ui_check coverage, research note and docs.
- Version pins move to 1.105.0; the bundled changelog adds 1.105.0 and drops 1.98.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.104.0 — 2026-12-23

### Added

- **Show and hide MuMu window** — every running row in the Device card's MuMu list now has a **hide** / **show** button. `mumu.WINDOW_ACTIONS = ("show", "hide")`; `mumu.window_action(index, action, manager=None, timeout=8.0)` runs `MuMuManager.exe control -v N show_window` or `hide_window` hidden (`CREATE_NO_WINDOW`) and returns `(ok, detail)`; an unknown action returns `(False, "unknown action: …")`. `AppState.mumu_window(index, action)` checks the action (`StateError("action must be show or hide")`), logs `mumu: hiding instance N` / `mumu: showing instance N`, and raises `StateError` with the MuMuManager detail when the call fails. `POST /api/mumu/window` with `{index, action}` (400 on a bad index or action, 422 on a bad body). The button flips between `hide` and `show`; a restart, close or start clears the flag. The toast reads `hiding MuMu 12` or `showing MuMu 12`.
- **Game version** — the Device card shows the installed Cookie Run: Kingdom version (`game version 7.12.0`). `Device.package_version(package)` runs `dumpsys package <package>` and reads `versionName=...` (`VERSION_RE`), returning `""` when the package is missing or adb fails. `AppState._read_game_version(device, package)` stores it on the device as `game_version`; `connect()` reads it after connecting and `device_restart_game()` reads it again after a restart. `snapshot()` adds `device.game_version`; the demo device reports `7.12.0`.
- **Cookie Alliance daily** — the daily checklist has eighteen items: `['alliance', 'cookie alliance tickets']` sits right after `guild battle` (Alliance Tickets recharge every 12 hours and up to 2 more can be bought daily for 400 Crystals); `#dailyPill` starts at `0/18`.

### Changed

- **Dashboard** — `.mumu-item .mumu-window` (the hide/show button); `#devGame`; `#dailyPill` starts at `0/18`; the cpu cap select keeps the stored cap after a new low CPU check (`AppState._mumu_caps`, cleared on restart or close).
- **Docs** — `docs/research/round-1.104.0.md` (MuMuManager `show_window` / `hide_window`, Android `dumpsys package` and `versionName`, Cookie Run Wiki Cookie Alliance tickets and the 7.12 patch notes), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round1104.py` adds 14 tests (962 tests across sixty-two files): `window_action` args and errors, demo and real `mumu_window` with logs and failures, the window route with 400 and 422, `package_version` parsing and errors, the demo device version, `connect` reading the version, the snapshot field, the restart refresh, the cpu cap memory and clear, UI hooks, eighteen dailies with the Cookie Alliance row, ui_check coverage, research note and docs.
- Version pins move to 1.104.0; the bundled changelog adds 1.104.0 and drops 1.97.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned). The daily checklist pins move from 17 to 18 items.

## 1.103.0 — 2026-12-23

### Added

- **Turn on low CPU tips** — every missing tip in the low CPU panel (`#mumuCpu`) now has a **turn on** button and the row has **turn on all**. `mumu.set_setting(index, key, value)` runs `MuMuManager.exe setting -v N -k KEY -val VALUE` hidden (`CREATE_NO_WINDOW`) and returns `(ok, detail)`; `mumu.LOW_CPU_KEYS` lists the three tip keys. `AppState.mumu_fix_cpu(index, keys=None)` turns on the chosen keys (or all three when no key is given), logs `mumu: turned on <key> for instance N`, re-reads the settings and returns the fresh report with `applied` and `failed`; an unknown key raises `StateError("unknown low CPU key: …")`, and when every write fails it raises `StateError` with the MuMuManager detail. `POST /api/mumu/cpu` with `{index, keys?}` (400 on a bad index or key, 422 on a bad body). Demo mode keeps the fake settings in memory so the panel updates like the real one; the hint reads `low CPU tips: 5/6 on across 2 running instance(s)` and the toast says `turned on 1 tip(s) for MuMu 12` or `low CPU tips: 6/6 on`.
- **CPU cap** — each low CPU row has a **cpu cap** select (`no cap`, `75%`, `50%`, `25%`). `mumu.cap_cpu(index, percent)` clamps the value to 1–100 and runs `MuMuManager.exe control -v N tool downcpu -c N` hidden; `AppState.mumu_cap_cpu(index, percent)` logs `mumu: cpu cap N% for instance M` and raises `StateError` with the detail when the call fails. `POST /api/mumu/cap` with `{index, percent}` (400 on a bad index, 422 on a bad body). The cap lasts until the instance restarts, so the select title says so; the toast reads `cpu cap 50% for MuMu 12` or `cpu cap off for MuMu 12`.
- **Restart game** — **restart game** next to **open game** in the Device card closes Cookie Run: Kingdom and opens it again. `Device.restart_game(package)` runs `am force-stop <package>` and then `launch_game(package)`; `DemoDevice.restart_game` bumps `restarts` and `launched` and goes back to the home scene. `AppState.device_restart_game()` logs `game restarted (<package>)` and returns `{ok, package, detail}`; `POST /api/device/restart` maps `StateError` to 400 and `AdbError` to 502. The toast reads `game restarted (com.devsisters.ck)`; the command palette has `restart the game`.

### Changed

- **Dashboard** — `.mumu-cpu-actions`, `.mumu-tip .mumu-fix`, `.mumu-cpu-cap`, `.mumu-cap` (focus ring in the accent colour); `#btnRestartGame`; `mumuCpuRows` and `mumuCpuHint()` keep the low CPU panel and the hint line in sync after a fix.
- **Docs** — `docs/research/round-1.103.0.md` (MuMuManager `setting -k -val` and `control tool downcpu`, the MuMu multi-instance performance guide, pymumu wrappers, Android `am force-stop`), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round1103.py` adds 17 tests (948 tests across sixty-one files): `set_setting` args and errors, `cap_cpu` args, clamping and errors, the low CPU key list, demo and real `mumu_fix_cpu` with logs and failures, the cpu route with 400 and 422, demo and real `mumu_cap_cpu`, the cap route, `Device.restart_game` args and errors, the demo device restart, demo and real `device_restart_game` paths, the restart route with 400 and 502, UI hooks, ui_check coverage, research note and docs.
- Version pins move to 1.103.0; the bundled changelog adds 1.103.0 and drops 1.96.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.102.0 — 2026-12-23

### Added

- **Low CPU check** — **low CPU check** next to **find MuMu** in the Device card reads `MuMuManager.exe setting -v N -a` for every running instance and shows one row per instance (`#mumuCpu`): a `N/3 tips` pill, the info line (`performance middle · cpu 4 · mem 6 GB · fps 60 · 1600x900`) and `✓` / `✕` for the three low CPU tips (`read-only system disk`, `dynamic frame rate`, `system sound off`); a missing tip carries a title that says where to turn it on (`turn it on in MuMu settings → display → dynamic frame rate`). `mumu.LOW_CPU_TIPS`, `mumu.parse_settings(text)` (JSON with a log line before it, or `"key": "value"` lines), `mumu.read_settings(index)` → `{manager, index, settings, error}`, `mumu.low_cpu_report(settings)` → `{checks, score, total, info}`, `mumu.demo_settings(index)` (main instance misses two tips, alt has all three on). `AppState.mumu_settings(index)` and `GET /api/mumu/settings?index=N` → `{index, settings, checks, score, total, info, error, demo}`; 400 on a bad index, 422 on a bad query. The hint reads `low CPU tips: 4/6 on across 2 running instance(s)`; closing an instance clears the panel.
- **Back and home keys** — the live screen tools row has **back** and **home** buttons next to **tap screen** and **swipe screen**. `adb.KEY_CODES = {"back": 4, "home": 3}`; `Device.keyevent(key)` runs `input keyevent 4` / `3`; `DemoDevice.keyevent` records the key; `AppState.device_key(key)` refuses while the engine is running (a manual pause lets it through) and logs `manual key back` / `manual key home` at tap level; `POST /api/device/key` with `{key}` (400 on a bad key or no device, 502 on adb failure). Toasts `back key sent` / `home key sent`; the command palette has `press the back key` and `press the home key`.
- **Kingdom Pass daily** — the daily checklist has seventeen items: `['pass', 'kingdom pass missions']` sits right after `daily quests` (the Kingdom Pass daily board has 6 missions worth 400 Mission Points and resets at midnight GMT+9); `#dailyPill` starts at `0/17`.

### Changed

- **Dashboard** — `.mumu-cpu`, `.mumu-cpu-row`, `.mumu-cpu-head`, `.mumu-cpu-info`, `.mumu-cpu-tips`, `.mumu-tip` (`.on` in teal) and `.mumu-cpu-err`; `#btnMumuCpu`, `#mumuCpu`, `#btnBackKey`, `#btnHomeKey`; `#dailyPill` starts at `0/17`.
- **Docs** — `docs/research/round-1.102.0.md` (MuMuManager `setting` keys and real output shape, MuMuManager CLI Menu parser, Android `KeyEvent` codes, Kingdom Pass daily missions and 7.12 patch notes), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round1102.py` adds 16 tests (931 tests across sixty files): settings JSON and line parsing, `read_settings` args and errors, the low CPU report checks and info, demo settings, demo and real `mumu_settings` with logs, the settings route with 400 and 422, `Device.keyevent` args and errors, the demo device keys, `device_key` demo with logs and refusals, the key route, UI hooks, seventeen dailies with the Kingdom Pass row, ui_check coverage, the render script low CPU check, research note and docs.
- Version pins move to 1.102.0; the bundled changelog adds 1.102.0 and drops 1.95.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned). The daily checklist pins move from 16 to 17 items.

## 1.101.0 — 2026-12-23

### Added

- **MuMu instance restart and close** — every running row in the Device card's MuMu list now has two small buttons: `↻` restart and `✕` close (`title` names the instance). `mumu.control_instance(index, action, manager=None, timeout=15.0)` runs `MuMuManager.exe control -v N restart` or `control -v N shutdown` hidden (`CREATE_NO_WINDOW`) and returns `(ok, detail)`; `CONTROL_ACTIONS = ("restart", "shutdown")`. `AppState.mumu_restart(index)` and `AppState.mumu_shutdown(index)` share `_mumu_index` (bad index → `StateError("bad MuMu instance index")`), log `mumu: restarting instance N` / `mumu: closing instance N`, and raise `StateError` with the MuMuManager detail when the call fails. New routes `POST /api/mumu/restart` and `POST /api/mumu/shutdown` (`{index}`; 400 on `StateError`, 422 on a bad body). After a restart the dashboard waits for the ADB port again; after a close it reloads the list so the row turns into `name · start` and can be opened again. Demo mode keeps a closed set (`_demo_mumu_closed`): `mumu.demo_instances(started, closed)` turns closed rows into stopped and a demo launch or restart opens them again.
- **Weekly checklist** — the Daily card has a `Weekly checklist` block (`#weeklyBlock`, `#weeklyReset`, `#weeklyPill`, `#btnWeeklyReset`, `#weeklyLine`, `#weeklyBar`, `#weeklyList`) with four items: weekly quests, guild battle weekly rewards, arena season rewards and weekly shop stock. It follows the game week: Monday 00:00 KST (Sunday 15:00 UTC). `weeklyStartKst`, `weeklyResetAt`, `weeklyResetText`, `weeklyResetIn`, `weeklyResetInText` (`reset in Nd Nh` / `Nh Nm` / `Nm` / `<1m`), `weeklyDay`, `weeklyNormalize`, `loadWeekly`, `saveWeekly`, `weeklyLine`, `toggleWeekly`, `paintWeeklyReset`, `paintWeekly`, `refreshWeekly`; saved in `localStorage` `crk-weekly-v1` with the week start day, so a new week starts fresh. The countdown refreshes every minute.
- **Doctor checks MuMuManager** — `doctor.check_mumu()` adds a `mumu` row: `ok` with the path from `mumu.find_manager()`, or `warn` `MuMuManager not found` with the hint `find MuMu needs MuMu Player 12 (4.0.0+) or set CRK_WRAITH_MUMU_MANAGER`. `run_checks` adds it right after the adb row.

### Changed

- **Dashboard** — `.mumu-item` wraps each MuMu row (pick button plus `.mumu-restart` / `.mumu-close` on running rows); `.weekly-block`, `.weekly-head` and `.weekly-title` style the weekly block.
- **Docs** — `docs/research/round-1.101.0.md` (MuMuManager control commands, MuMu multi-instance performance guide, CRK weekly reset and weeklies, cookierun.wiki patch notes), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round1101.py` adds 13 tests (915 tests across fifty-nine files): `control_instance` args, timeout and errors, demo instances with started and closed sets, demo restart/shutdown/launch state and logs, real restart/shutdown calls and failures, the two routes with 400 and 422, `check_mumu` ok and warn, `run_checks` including the mumu row, UI hooks, the four weekly items and KST week math, ui_check coverage, the render script ticking weeklies, research note and docs.
- Version pins move to 1.101.0; the bundled changelog adds 1.101.0 and drops 1.94.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.100.0 — 2026-12-23

### Added

- **Command palette** — Ctrl+K / Cmd+K opens a search box over the dashboard (`#palette`, `#paletteInput`, `#paletteList`): it lists every command (start or stop the engine, pause, finish, run the routine once, connect, auto connect, scan ports, find MuMu, open game, probe, save the config, reset the draft, advanced mode, rgb theme, update panel, shortcut list, copy or download the report, backup zip, open the data folder, log copy / download / clear) and the four views. Type to filter, arrow keys move, Enter or a click runs, Esc or a click on the backdrop closes. The `?` shortcut list names it and the hotkey hint line shows `Ctrl+K commands`.
- **Window title shows the engine state** — `desktop.window_title(running, paused, finishing)` gives `CRK Wraith`, `CRK Wraith — running`, `CRK Wraith — paused` or `CRK Wraith — finishing`; a 1 s `crk-title` thread (`_title_loop`) calls `SetWindowTextW` only when the title changes, so the title bar and the taskbar hover show the state.
- **Tray icon shows the engine state** — `scripts/make_icon.py` now also draws `assets/icon-running.ico` (green dot) and `assets/icon-paused.ico` (amber dot) with the same seven sizes. `tray.state_icon_name(running, paused)` picks the icon; `TrayIcon._sync_icon` loads it, sends `NIM_MODIFY` with `NIF_ICON`, keeps the old icon when Windows refuses the change and destroys the old handle only when the app owns it. `refresh_tooltip` runs the sync on every timer tick, before the tooltip text check. The App card hint reads `tray icon: green dot running · amber dot paused · plain idle`.
- **MuMu tips for low CPU** — the Device card has a collapsible `MuMu tips for low CPU` block (`#mumuTips`): batch settings (fewer cores and less RAM per instance), read-only system disk, lower resolution and dynamic frame rate, turn off system sound.
- **WafflePhone daily gifts and Gift Workshop crafts** — the December 16 update added WafflePhone daily gifts (up to 3 Cookies at Affection 6+) and raised the Gift Workshop daily craft limit to 13; the daily checklist now has sixteen items with `wafflephone daily gifts` and `gift workshop crafts`.

### Fixed

- **The real window, not the hidden tray window** — the tray icon lives in a hidden window with the same title as the app window, so `FindWindowW(NULL, "CRK Wraith")` could return the tray window and the taskbar progress or `wake_window` landed on the wrong window. `desktop.find_window` now enumerates top-level windows with `EnumWindows`, skips the `CRKWraithTray` class and matches the base title or the base title plus ` — state` (`window_matches`); `wake_window` uses it.

### Changed

- **Dashboard** — `.palette` overlay with `.palette-box`, `.palette-row`, `.palette-hint` and a 160 ms `palette-in` animation (off under reduce-motion); `.mumu-tips` and `.mumu-tips-list`; `#appTrayHint`; `#dailyPill` starts at `0/16`.
- **Docs** — `docs/research/round-1.100.0.md` (Microsoft `EnumWindows`, `SetWindowTextW` and `NOTIFYICONDATAW`, VS Code command palette, MuMu multi-instance performance guide, CRK 7.12 patch notes and WafflePhone daily gifts, pywebview API), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round1100.py` adds 18 tests (902 tests across fifty-eight files): window title and match helpers, `find_window` skipping the tray class (fake rows and two hidden real windows on Windows), `wake_window` without a window, engine flags and the title loop, the title loop waiting for the window, tray state icon names and paths, valid ICO headers for the three icons, the icon script hooks, `_sync_icon` swapping and destroying icons, keeping the old icon on failure, `refresh_tooltip` syncing the icon, desktop title thread wiring, UI hooks, sixteen dailies, ui_check coverage, render script hooks, research note and docs.
- Version pins move to 1.100.0; the bundled changelog adds 1.100.0 and drops 1.93.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned). The daily checklist pins move from 14 to 16 items; the shortcut rows pin adds `ctrl + k`.

## 1.99.0 — 2026-12-23

### Added

- **MuMu instances** — new `crkwraith/mumu.py` finds `MuMuManager.exe` (env `CRK_WRAITH_MUMU_MANAGER`, then the usual `Program Files\Netease\MuMuPlayer-12.0\shell` and `Program Files\Netease\MuMu\nx_main` folders on C:, D: and E:) and reads `info -v all`: index, name, ADB port, main flag and state (running, starting, stopped). Every call runs hidden (`CREATE_NO_WINDOW`) and errors come back as text. The Device card has a **find MuMu** button and one row per instance: a running one reads `name · port · connect` and connects to that port; a stopped one reads `name · start`, starts with the game package (`require_package`) and polls until its `adb_port` shows up (`name is up on port N — click connect`). `GET /api/mumu/instances` and `POST /api/mumu/launch` (`{index}`; 400 on a bad index or a failed start). Demo mode returns three fake instances (two running, one stopped) so the checks work with no emulator.
- **Connect on start retries** — `AppState.auto_connect(tries=1, wait_s=0)` asks MuMuManager for a running instance port first (the last used port when it is one of them, else the main instance), falls back to the last port / 16384, and the CLI starts it with 6 tries, 5 s apart, so a booting emulator still connects. Logs `auto connect failed: …` once when every try fails.
- **Taskbar progress** — new `crkwraith/taskbar.py` wraps Windows `ITaskbarList3` (`SetProgressValue` / `SetProgressState`): while the engine runs the taskbar button shows progress toward the daily tap goal (or the max runtime when no goal is set), paused runs show the paused state, and an idle engine or a closed window clears the bar. A 1 s `crk-taskbar` thread in `desktop.py` applies it only when the value changes; every COM failure is swallowed.
- **Next run in the tray tooltip** — when the engine is idle and the schedule is armed the tooltip reads `CRK Wraith — idle · next run in 12m · today 120/400` (`tray.next_run_text`: `45s`, `12m`, `1h`, `1h 5m`); running and paused keep their own text.
- **Ctrl+S saves the config** — Ctrl+S / Cmd+S clicks **save config** when the draft is dirty, even while the cursor is in a field; the `?` shortcut list names it.
- **Super Bounties in the daily checklist** — the December 16 update added Super Bounties (up to 3 clears per boss per day); the checklist now has fourteen items with `super bounties` next to `daily bounties`.

### Changed

- **Device card** — `find MuMu` button, `#mumuHint` line and `#mumuList` rows (`.mumu-row`); the scan picker and the MuMu rows share one `connectPort(port)` helper.
- **Docs** — `docs/research/round-1.99.0.md` (MuMuManager CLI and ADB port rules, Microsoft `ITaskbarList3` and `NOTIFYICONDATAW`, CRK December 16 update notice), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round199.py` adds 18 tests (884 tests across fifty-seven files): MuMu info parsing, manager lookup, list/launch args and errors, demo and real state rows with logs, routes, port preference, auto connect retries, CLI retries, tray next run text, taskbar progress state, the COM object on Windows, the taskbar spec and loop, desktop next run and taskbar wiring, UI hooks, ui_check coverage, research note and docs.
- Version pins move to 1.99.0; the bundled changelog adds 1.99.0 and drops 1.92.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned). The daily checklist pins move from 13 to 14 items.

## 1.98.0 — 2026-12-23

### Added

- **Tray and hotkey finish** — the tray menu gains `finish run` (becomes `cancel finish` while armed, gray while idle) and the new global hotkey `Ctrl+Alt+F` toggles it; the tray tooltip shows `finishing · N taps` and the App card hint lists the hotkey. `desktop.engine_state()` reports `finishing` and `desktop.finish_run()` calls `state.engine_finish(...)` (logs `tray finish failed: …` on error).
- **Schedule profile** — `schedule_profile` (default blank): pick a saved profile in the schedule section (`#cfgScheduleProfile`); before each automatic run the app loads that profile and keeps the live schedule settings (enabled, every, times, max runs, window, days, profile), so a morning profile and an evening profile can share one schedule. Missing or unreadable profiles log `schedule: profile <name> not loaded — …` and the run goes on with the current config. Logs `schedule: profile <name> loaded — N actions, tick X ms`.
- **Connect on start** — new App card toggle (`connect_on_start` in `config/app.json`, default on): when the app opens (desktop or web) it tries the last MuMu port (or 16384) in a background thread, so the window opens already connected; a failure logs `auto connect failed: …` and never blocks the start. `--autoconnect` still connects before the window opens.
- **Dashboard keys** — `p` pauses or resumes the engine and `f` toggles finish this run (same as the buttons); the `?` shortcut list names both.

### Changed

- **App card** — seven toggles (adds `connect on start`) and the hotkey hint lists `Ctrl+Alt+F finish`.
- **Actions view** — `profile for scheduled runs` select in the schedule section.
- **What's new card** — `#view-control { overflow-anchor: none; }` stops the browser from scrolling the page down when the card shows after the first paint, so the banner stays in view on open.
- **Docs** — `docs/research/round-1.98.0.md` (CRK December 16 update notice, Fluffer AutoClicker schedules and profiles, Multi Auto Clicker, Microsoft notification area guidance, BlueCaster and OpenVPN connect-on-start patterns), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round198.py` adds 14 tests (866 tests across fifty-six files): tray finish menu/tooltip/hotkey/handlers, desktop finish toggle, schedule profile config round trip, schedule tick loads the profile and keeps schedule settings, missing and blank profile, connect on start setting/route/auto_connect/cli hook, UI hooks, ui_check coverage, research note and docs.
- Version pins move to 1.98.0; the bundled changelog adds 1.98.0 and drops 1.91.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.97.0 — 2026-12-23

### Added

- **Hidden preview sleep** — when the window is hidden (tray or minimized) the dashboard closes the MJPEG preview: `<img id="stream">` loses its `src`, so the server stops capturing frames and encoding JPEGs (`state.stream_frame()` stops within one in-flight frame; a local test measured 10 calls in 0.8 s while open and no more calls after the socket closed). The 600 ms state poll, the 800 ms event poll and the 10-minute update check skip while `document.hidden` (`visibilitychange`). Coming back refreshes state and events at once and restarts the stream on the next snapshot.
- **Finish this run** — new transport button `Finish` (`#btnFinish`, `POST /api/engine/finish` with `{"on": true|false}`): the current run ends on its own (stop template, idle limit, max runtime, daily goal) and no auto-restart starts after it. Press again (`Cancel finish`) to keep auto-restart. Pressing it during the auto-restart wait cuts the wait and ends the run within 1 s. In full auto the pass finishes, then the plan stops with `finish after this pass`. `/api/state` reports `engine.finishing`; the pill shows `finishing` and the transport note says `finishing after this run — it stops on its own`. Stop and Start clear the flag; the stop reason stays the natural one.
- **Recapture template** — each Templates card gets a `↻` recapture button: it fills the template name, jumps to Control, scrolls the preview into view and opens the crop overlay; the saved crop overwrites the same PNG, so actions, stop template and gates keep working after a game UI change.

### Changed

- **Transport bar** — `Stop`, `Pause`, `Finish`, `Start engine`; Finish turns amber while armed (`.fin`, `#btnFinish.fin`).
- **Docs** — `docs/research/round-1.97.0.md` (MDN Page Visibility API, Chrome timer throttling in hidden pages, Starlette StreamingResponse and the disconnect discussion, soft-stop pattern), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round197.py` adds 15 tests (852 tests across fifty-five files): finish toggle/cancel/wait/stop-after-run/start-clear, full auto finish after the pass, full auto keeps going after a hand stop, finish with no engine or an idle engine, state flag round trip, finish route, transport button hooks, hidden preview sleep hooks, recapture card hooks, ui_check coverage, research note and docs.
- Version pins move to 1.97.0; the bundled changelog adds 1.97.0 and drops 1.90.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.96.0 — 2026-12-23

### Added

- **Start delay** — `start_delay_s` (0–30 s, default 0): after any engine start the loop waits that long before the first tick, so you can bring the game to the front. Logs `starting in N s — get the game in front` and `start delay over — first tick now`; `/api/state` reports `starting_in` seconds. The transport bar says `starting in N s — bring the game to the front`, the Engine card says `starting in N s — the first tick is on its way` and the engine pill shows `starting Ns`. **Stop** cancels the wait. Setting in the timing section of the Actions view.
- **Launch game on start** — `launch_on_start` (default off): before the engine starts (Start, run routine once, tray, hotkey, schedule) the app runs the open game command (`monkey -p <require_package> …`), logs `game launched (<package>)`, and on failure logs `could not open the game before start: …` without blocking the start. Toggle in the matching and focus settings.
- **Sound when a run ends** — new App card toggle (`notify_sound` in `config/app.json`, default off): when a run ends on its own while the window is hidden or minimized, Windows plays a short chime (`winsound.MessageBeep`) next to the tray balloon, for when Do Not Disturb hides banners. Demo mode never beeps.
- **Skip this version** — `skipped_version` in `config/app.json`: the update panel has a `skip` button next to `update now` (it becomes `unskip`). A skipped version stays listed (`vX is out on github (skipped)`, `you skipped vX — auto update stays off for this version`) but the background updater logs `update: vX skipped` and does not install it; a newer release is offered as usual, and **update now** still installs on demand. `GET /api/update` returns `skipped` and `skipped_version`; the App card shows the skipped version too.
- **Ctrl+Alt+R** — new global hotkey that runs the routine once (same handler as the tray item); the App card hint lists it.
- **Today in the tray tooltip** — the tray tooltip adds today's taps and the daily goal (`CRK Wraith — idle · today 120/400`, `CRK Wraith — running · 12 taps · today 40`) from the today summary and `daily_tap_goal`.

### Changed

- **App card** — six toggles (adds `sound when a run ends`) and the hotkey hint lists `Ctrl+Alt+R run routine`.
- **Actions view** — `start delay (s)` in timing and `launch game on start` in matching and focus.
- **Update panel** — on phones (560 px and below) the panel hugs the screen with 10 px sides instead of hanging off the left edge, and the skip and update now buttons wrap under the status text (`.update-apply` flex-wrap).
- **Docs** — `docs/research/round-1.96.0.md` (CRK daily checklist 2026, Kingdom Pass reset, MuMu multi-instance help, Windows Do Not Disturb and notifications, Win32 status bar tooltips, auto clicker start delay, ADB launch, Chrome update flow), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round196.py` adds 20 tests (837 tests across fifty-four files): config round trip and clamp for `start_delay_s` / `launch_on_start`, engine start countdown and stop cancel, launch on start on/off/failure, routine launch, app settings sound and skipped version, `set_app_settings` skip/unskip/sound, `/api/update` skipped flags, updater auto loop skipping and installing, routine hotkey and tooltip today, hotkey dispatch, desktop sound beep and demo silence, desktop engine state today/goal, UI hooks, ui_check coverage, research note and docs.
- Version pins move to 1.96.0; the bundled changelog adds 1.96.0 and drops 1.89.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.95.0 — 2026-12-23

### Added

- **What's new after an update** — the Control view shows a `What's new in v1.95.0` card with up to three bullets from the bundled changelog after an update. It only shows when a previous version was already seen (`localStorage` `crk-seen-version` differs from the running version) and the version was not dismissed (`crk-whatsnew`); a fresh install just remembers the version. **got it** hides the card until the next update.
- **Get started card** — a three-step checklist at the top of Control with live state: connect MuMu (`auto connect`), capture a template (focuses the template name and scrolls to the live screen) and start the engine. Done connect and run steps get a check mark and a disabled button (capture stays ready for another template); the card hides itself when all three are done or after **dismiss** (`localStorage` `crk-start-dismissed`).
- **Open game** — `POST /api/device/launch` runs `adb shell monkey -p <require_package> -c android.intent.category.LAUNCHER 1` through the new `Device.launch_game` (the demo device records the launch and focuses the game). The Device card has an `open game` button that toasts `game launched (com.devsisters.ck)` and logs it; 400 with no device, 502 on adb failure.
- **Tray: run routine once** — the tray menu gains `run routine once` (gray while the engine is running) wired to `state.engine_run_routine()`; a failed start logs `tray run routine failed`.

### Changed

- **Start with Windows opens in the tray** — when `--background` starts with the tray icon up, the window hides itself on `shown` instead of leaving a minimized taskbar button; without the tray it still starts minimized.
- **Docs** — `docs/research/round-1.95.0.md` (Cookie Run: Kingdom update hub and wiki, Lisa onboarding and What's New rules, PowerToys SCOOBE, Fluent 2 onboarding, ADB launch command, CRK bot thread), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round195.py` adds 14 tests (817 tests across fifty-three files): `Device.launch_game` shell args, demo launch, `/api/device/launch` 200/400/502 and log line, `require_package` used, tray menu routine item, tray handlers, desktop tray run routine once and failure log, start with Windows hides on shown, what's new and get started UI hooks, ui_check coverage, render script, research note, version and docs.
- Version pins move to 1.95.0; the bundled changelog adds 1.95.0 and drops 1.88.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.94.0 — 2026-12-23

### Added

- **Tray icon** — `crkwraith/tray.py` adds a native Windows tray icon (a hidden Win32 window with `Shell_NotifyIconW`, no pystray and no new package). Left click opens the window; right click shows the menu: open CRK Wraith, start or stop engine, pause or resume, quit. The tooltip follows the engine state (`idle`, `running · N taps`, `paused`) and the icon comes back after Explorer restarts. `--no-tray` starts the desktop window without it.
- **Close to tray** — clicking the X hides the window and the bot keeps running; the tray menu **quit** and the updater exit hook really close the app. A second launch wakes the hidden window. The App card has a `close to tray` toggle (on by default).
- **Global hotkeys** — `Ctrl+Alt+S` start or stop, `Ctrl+Alt+P` pause or resume and `Ctrl+Alt+O` show the window, registered with `RegisterHotKey` on the tray window. The App card has a `global hotkeys` toggle and shows `in use by another app: …` when Windows refuses a key.
- **Run end notify** — a tray balloon when a run ends on its own (`stopped`, `failure_limit`, `daily_goal`) while the window is hidden or minimized. The App card has a `notify when a run ends` toggle.
- **Always on top** — the App card `always on top` toggle keeps the window above other windows (`window.on_top`).
- **Open data folder** — a button in the App card opens the data folder in File Explorer (`POST /api/app/open-folder`; refused in demo mode).
- **App settings** — `config/app.json` (`crkwraith/app_settings.py`) keeps `close_to_tray`, `notify_run_end`, `hotkeys` and `on_top`, saved atomically through `POST /api/app/settings`. `GET /api/app` returns a `desktop` block with the tray state, the toggles, the hotkey line and the keys another app owns.
- **Arena and guild presets** — `presets/crk-arena.json` (8 actions: claim, confirm, ok, arena, refresh, fight, skip, next; stop template `tickets-empty`, quiet template `battle`) and `presets/crk-guild.json` (9 actions: claim, confirm, ok, guild, checkin, battle, start, skip, done; stop template `guild-done`, quiet template `battle`).

### Changed

- **App card** — one grid of five toggles (start with Windows, close to tray, notify when a run ends, global hotkeys, always on top), a tray pill, the hotkey hint line and the open data folder button.
- **Docs** — `docs/research/round-1.94.0.md` (XRobotmon feature list, Reddit bot threads, pywebview window and closing events, Win32 Shell_NotifyIcon and RegisterHotKey, Vanta desktop modules), README, AGENTS and the bundled changelog.

### Tests

- `tests/test_round194.py` adds 20 tests (803 tests across fifty-two files): app settings round trip, tray helpers, Win32 structs, window control, app info and settings routes, open data folder, desktop tray wiring, close to tray, run end notify, `--no-tray`, arena and guild presets, UI hooks.
- Version pins move to 1.94.0; the bundled changelog adds 1.94.0 and drops 1.87.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.93.1 — 2026-12-23

### Fixed

- **Today goal bar for small progress** — `_today_summary` rounded `taps * 100 / goal` with Python's banker's rounding, so 2 taps of a 400 tap goal showed `0%` and a zero-width bar. Any taps above zero now show at least `1%` (`min(100, max(1, round(...)))`), and zero taps still show `0%`. The ui_check goal bar check is now deterministic.

### Tests

- `tests/test_round193.py` adds `test_today_goal_pct_keeps_small_progress_visible` (20 tests in the file; 783 tests across fifty-one files).
- Version pins move to 1.93.1; the bundled changelog drops 1.86.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).

## 1.93.0 — 2026-12-23

### Added

- **Desktop app by default** — `python -m crkwraith` now opens the native desktop window when pywebview is installed; `--web` serves the browser dashboard, `--no-browser` stays server-only and `--background` starts the window minimized (used by start with Windows). The packaged `CRK Wraith.exe` keeps opening the desktop window and now honors `--web` and `--no-browser` too. `requirements.txt` and the new `desktop` extra install `pywebview>=5` on Windows only.
- **App icon** — `scripts/make_icon.py` draws a warm cookie on a dark rounded square and writes `assets/icon.ico` (16, 24, 32, 48, 64, 128 and 256 px) and `assets/icon.png`. PyInstaller embeds the icon in `CRK Wraith.exe`, and the installer uses `SetupIconFile=..\assets\icon.ico`.
- **Single instance** — `crkwraith/single_instance.py` takes a Windows mutex per data folder (a pid lock file elsewhere). A second launch wakes the open window with `FindWindowW` + `ShowWindow` + `SetForegroundWindow` and exits; `--background` exits quietly without waking it. A crashed process never leaves the app locked out.
- **Window memory** — `crkwraith/window_state.py` saves width, height, x, y and maximized in `config/window.json` (atomic write, clamped to 960×640–10000×10000) on resize, move, maximize, restore and close, and restores them on the next launch.
- **Start with Windows** — `crkwraith/autostart.py` writes one HKCU Run value (`"<exe>" --background`, or `pythonw run.py --background` from source), reads it back and fails closed when Windows refuses it. `GET /api/app` returns version, mode, data folder, saved window size and autostart state; `POST /api/app/autostart` with `{enabled}` turns it on or off and logs `start with Windows on/off`. Demo mode keeps the value in memory so tests never touch the registry.
- **App card** — the Control view has a new App card with the version, mode pill, data folder, saved window size and a `start with Windows` toggle. It shows in Simple and Advanced mode.
- **Startup error box** — a frozen windowed build writes `startup-error.log` in the data folder and shows a native message box with the last error line and the log path when the window cannot open.
- **Daily bounties and wish tree** — the checklist has thirteen items now: login reward + mail, spend energy below cap, daily quests, free shop pulls, friend gifts, guild check-in, arena tickets, guild battle, event dailies, fountain reward, balloon expedition, daily bounties and wish tree. The pill starts at `0/13`.
- **Collect preset** — `presets/crk-collect.json` is a one-click collect loop with 8 actions (`claim`, `confirm`, `ok`, `mail`, `fountain`, `balloon`, `wishes`, `trains`), a 180 s runtime cap and an 8-tick idle stop. Capture templates with those names and load it from the preset picker.

### Fixed

- **Windowed startup errors were silent** — a windowed PyInstaller build has no console, so a failed start printed nothing. It now writes `startup-error.log` and shows the reason in a native box.
- **Two windows could drive the same emulator** — a second launch now wakes the first window instead of starting a second server and window.

### Tests

- `tests/test_round193.py` (19 tests; the Windows mutex test skips on Linux): autostart command for exe and source, memory backend, fail-closed writes, window state defaults/clamp/round-trip/corrupt file, single-instance file lock and Windows mutex, desktop restores and saves window state through events, second launch wakes the window, startup error log and box, desktop main reports errors and honors `--web`, CLI desktop default and flags, `/api/app` and `/api/app/autostart` 200/400/422 and log lines, App card UI hooks, thirteen dailies, collect preset, icon and build hooks, ui_check coverage, research note, version and docs.
- `tools/ui_check.py` adds checks for the App card (version, mode, data folder, saved window size) and the start with Windows toggle on/off, plus the collect preset in the picker; the daily checklist checks move to 13 items.
- Version pins move to 1.93.0; the bundled changelog drops 1.85.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).
- **Research note** — [docs/research/round-1.93.0.md](docs/research/round-1.93.0.md).

## 1.92.0 — 2026-12-23

### Added

- **Stop at daily goal** — new config field `stop_at_daily_goal` (default off) and a `stop at goal` toggle under the daily tap goal field in the Actions view. `Engine` takes an optional `taps_today` callable and `AppState` passes `_taps_today()` (today's finished runs plus the live run). When the toggle is on, `daily_tap_goal > 0` and today's taps reach the goal, `Engine._stop_reason` ends the run with `daily tap goal reached (N/M taps)`; `stop_kind` maps it to `daily_goal`, the stop frame is saved and the `stopped` webhook fires like any natural stop.
- **Delete one run** — `Engine.delete_run(started_at, ended_at)` removes one finished run from memory and rewrites `reports/runs.jsonl` without it, keeping the other rows and older file-only rows. `AppState.delete_run` logs `run deleted — N taps`; `POST /api/history/delete` with `{started_at, ended_at}` returns `{"deleted": row}`, 404 when no run matches and 422 for a bad body. The run detail panel has a `delete run` button; deleting also unpins the run and closes the panel.
- **Live reset countdown** — `dailyResetIn()` / `dailyResetInText()` print `reset in 2h 10m`, `reset in 45m` or `reset in <1m` in `#dailyReset` in the daily card head, with a title explaining the 00:00 KST / 15:00 UTC reset. `refreshDaily()` updates the countdown every minute and repaints the list when the game day flips.
- **Fountain and balloon on the daily checklist** — the checklist has eleven items now: login reward + mail, spend energy below cap, daily quests, free shop pulls, friend gifts, guild check-in, arena tickets, guild battle, event dailies, fountain reward and balloon expedition. The pill starts at `0/11`.
- **`/` focuses the log search** — pressing `/` focuses and selects `#logSearch` when the Log card is visible; Esc clears the search, a second Esc leaves the box. The shortcut list shows `/ search the log`.

### Fixed

- **Daily goal webhook without the dashboard** — `AppState._scheduler_loop` now calls `_goal_tick()` every tick; when a webhook URL is set, `daily_goal` is subscribed and `daily_tap_goal > 0`, it calls `_maybe_goal_webhook` with today's summary. The `daily_goal` ping now fires even when no browser is polling `/api/state`, and both paths share the once-per-day marker in `reports/goal_day.json`.

### Tests

- `tests/test_round192.py` (16 tests): `stop_at_daily_goal` config round-trip and defaults, `stop_kind` mapping, engine stops at the goal with the `stopped` event, toggle off / below goal / broken taps callable keep running, state wires `taps_today`, engine delete one run keeps the others and the journal, state delete route 200/404/422 and log line, delete UI hooks, reset countdown hooks, eleven items with fountain and balloon, `/` shortcut and Esc clear, `_goal_tick` sends once without the dashboard, stop at goal UI hooks, ui_check coverage, research note, version and docs.
- `tools/ui_check.py` adds checks for the reset countdown, the `stop at goal` toggle save/reset, deleting one run from the run detail (other runs and the journaled run stay), and `/` focusing the log search with Esc clearing it.
- Version pins move to 1.92.0; the bundled changelog drops 1.84.2 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).
- **Research note** — [docs/research/round-1.92.0.md](docs/research/round-1.92.0.md).

## 1.91.0 — 2026-12-22

### Added

- **Log search** — the Log card has a search box (`#logSearch`, placeholder `search log`, `aria-label="Search log"`) at the end of the filter row. Typing a word keeps only the lines that contain it (case-insensitive) and works together with the level filter (for example `tap` + `mail`). When nothing matches, the log shows `no log lines match`. New lines are filtered as they arrive, clearing the box shows every line again, and at 560 px and below the search box takes its own full row.
- **Webhook `daily_goal` event** — `WEBHOOK_EVENTS` in `crkwraith/config.py` now includes `daily_goal` (opt-in, off by default; `DEFAULT_WEBHOOK_EVENTS` stays `stopped`, `failure_limit`, `auto_restart`). The Actions view webhook events row has a `daily goal` toggle (`#cfgWebhookDailyGoal`). When today's taps reach `daily_tap_goal`, `AppState.snapshot()` calls `_maybe_goal_webhook(today)`, which sends one `daily_goal` webhook with reason `daily tap goal reached (N/M taps)` and saves the day in `reports/goal_day.json`, so it fires once per day and does not repeat after a restart. If no webhook URL is set or `daily_goal` is not ticked, nothing is sent and the day is not marked.
- **Daily goal toast** — `renderToday()` remembers the last goal percent for the day and shows `daily tap goal reached` when it crosses 100% while the dashboard is open. Opening the page after the goal is already done does not toast, and a new day starts clean.

### Fixed

- **Daily checklist reset time** — Cookie Run: Kingdom resets at 00:00 KST (15:00 UTC), not at the PC's midnight. `dailyDay()` now adds 9 hours and reads the UTC date, so the checklist saves the game day and starts fresh at the real reset even when the PC is in another timezone. `dailyResetAt()` returns the next 15:00 UTC and `dailyResetText()` prints it in local `HH:MM`; the all-done line reads `all done today · next reset at HH:MM` and the line title explains `Cookie Run: Kingdom resets at 00:00 KST (15:00 UTC)`.
- **Friend gifts on the daily checklist** — the checklist has nine items now: login reward + mail, spend energy below cap, daily quests, free shop pulls, friend gifts, guild check-in, arena tickets, guild battle and event dailies. The pill starts at `0/9`.

### Tests

- `tests/test_round191.py` (13 tests): game reset helpers and no PC local date, nine items with friend gifts, log search hooks and CSS layer, `daily_goal` config order and defaults, payload and opt-in notify, once-per-day state send with restart and new day, goal/subscription guards, today summary keys unchanged, daily goal UI hooks, ui_check coverage, research note, version and docs.
- `tools/ui_check.py` adds checks for the game day saved in localStorage, the local reset time in the all-done line, the reset title, log search matching lines, the empty state and clearing the search, and the opt-in `daily goal` webhook toggle.
- Version pins move to 1.91.0; the bundled changelog drops 1.83.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).
- **Research note** — [docs/research/round-1.91.0.md](docs/research/round-1.91.0.md).

## 1.90.0 — 2026-12-22

### Changed

- **Dashboard polish** — `web/style.css` gets a 1.90.0 layer at the end. The page title is 26 px, card titles are 15 px, section titles are 12 px with a small amber marker, and dim text is lighter for AA contrast. Surfaces use four clear steps (`#080a0e` page, `#0c0f15` soft, `#12151c` panel, `#181c25` raised, `#202531` hover). The Routine card sub-sections are hairline-separated blocks instead of nested boxes. The Auto card border turns amber only when full auto is on. Buttons get a busy pulse while `data-busy="1"`, the primary button lifts 1 px on hover, and the transport bar tints its border and background for running, paused/dry and offline. Selects get a small chevron.
- **Simple and advanced mode** — the header toggle is now a clear pill with a state dot (`simple` neutral, `advanced` amber) and still saves the choice in `localStorage` `crk-mode`. Simple mode hides the deep routine history (compare, event, streak, bests, watch, hours, breakdown, search tools, journal), the Auto fine settings and decision history, the export/copy day buttons, the reset counters button and the hotkey hint. Advanced mode shows every control and stat.
- **Laptop and phone layouts** — at 1500 px and below the history summary, compare grid and Auto grid switch to two columns so numbers are not cut with `...` and words do not break in the middle. At 860 px and below the shell is one column again. At 560 px and below the today strip fills the row, the transport buttons share the width, the sidebar status hides and the preview is shorter.
- **Fixed missing CSS variables** — `--accent`, `--border`, `--surface-2`, `--fg` and `--danger` are now defined as aliases of the theme tokens, so day chips, the full auto state, auto history rows, frame chips, action thumbs and shortcut keys show their color again.
- **Renders** — `tools/render_dashboard.py` restores the top bar and scrolls to the top before the Control shot, and hides the sticky top bar for the Auto card shot so it does not cover the card.

### Tests

- `tests/test_round190.py` (11 tests): the 1.90.0 CSS layer hooks, no banned effects, every `var()` defined, the old variable aliases, the laptop and phone rules, the state and motion rules, the render script fixes, the ui_check hooks, the research note and version pins.
- `tools/ui_check.py` adds checks for the type scale, the section marker, the variable aliases, the day chip accent, the select chevron, the offline transport border and the busy pulse.
- Version pins move to 1.90.0; the bundled changelog drops 1.82.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).
- **Research note** — [docs/research/round-1.90.0.md](docs/research/round-1.90.0.md).

## 1.89.0 — 2026-12-22

### Added

- **Swipe** — `Device.swipe(x1, y1, x2, y2, ms)` in `crkwraith/adb.py` sends `input swipe` with both points clamped to the screen. `POST /api/device/swipe` with `{x1, y1, x2, y2, ms?}` sends one manual swipe from the dashboard: it clamps to the screen, logs `manual swipe (x1, y1) -> (x2, y2) · N ms` at tap level, and is refused while the engine is running (`engine is running — stop or pause it first`); a manual pause lets it through. `ms` is clamped 1–5000 (default 300). A device without `swipe` falls back to a tap at the start point.
- **Swipe screen** — new `swipe screen` button in the Live screen card. Drag on the frame to send one swipe to the emulator; the duration follows the drag length (150–1200 ms), a line with an arrow marks the swipe, and `Esc` or `cancel swipe` leaves the mode. A drag shorter than 8 px says `drag further to swipe`.
- **Swipe actions** — every action can carry `swipe: [x1, y1, x2, y2]` or `[x1, y1, x2, y2, ms]` (also as a string `"x1,y1,x2,y2,ms"`). When the action matches, the engine swipes instead of tapping (one swipe per fire; `tap_all` and `tap` override are ignored), logs `name · score 0.93 · swipe (x1, y1) -> (x2, y2) · 300 ms` and counts it as one tap. The Actions table gets a `swipe (x1,y1,x2,y2,ms)` column (`.a-swipe`), and probe rows carry `swipe` with the start point as `point`.
- **Macros** — `crkwraith/macros.py` stores short tap/swipe sequences in `<home>/macros/<name>.json` (at most 100 steps, delays 0–60 s, atomic writes). The Macros card in Control (advanced mode) records the taps and swipes sent from the live screen, saves them under a name, and plays them back with `POST /api/macros/{name}/play` (`loops` 1–50, `speed` 0.25–4x), `POST /api/macros/stop`, `DELETE /api/macros/{name}` and `GET /api/macros`. Playback refuses while the engine is running, stops on a device error, and logs one `macro tap (x, y)` / `macro swipe (x1, y1) -> (x2, y2) · N ms` line per step. `/api/state` carries `macros` and `macro{playing, name, step, total, loop, loops, error, stopped, steps_done}`.
- **Scan picker** — after **scan ports**, every emulator that answered shows as a button under the hint (`#scanList .scan-pick`); one click connects to that port.

### Fixed

- **Dead full auto check** — `FullAutoDriver.tick` had the lost-window stop check twice; the second copy could never run and is gone.

### Tests

- `tests/test_round189.py` (16 tests): manual swipe clamp/log/refusals/route errors, `Device.swipe` shell args, `FrameHub.swipe` fallback, action swipe config round-trip and clamp, engine fires a swipe instead of a tap, probe swipe target, macro store round-trip and validation, `run_macro` taps/swipes/delays/loops/speed/stop/error, macro routes save/play/stop/delete, macro play refused while the engine runs, UI hooks, dead full auto check gone, version and docs.
- `tools/ui_check.py` adds checks for the swipe screen drag, macro record/save/play/delete, the scan picker buttons, the swipe column and the swipe input save.
- Version pins move to 1.89.0; the bundled changelog drops 1.79.0 to stay at 12 entries (1.74.0 to 1.77.0 stay pinned).
- **Research note** — [docs/research/round-1.89.0.md](docs/research/round-1.89.0.md).

## 1.88.0 — 2026-12-22

### Changed

- **Parallel port scan** — `scan_ports` in `crkwraith/adb.py` now probes the MuMu ports with a bounded thread pool (`SCAN_WORKERS = 8`) instead of one by one. A hung port costs one 4 s timeout instead of blocking the rest of the list, so `GET /api/devices` and the **scan ports** / **auto** buttons finish in a few seconds instead of up to 35 × 4 s. Rows still come back in port order and a timed-out port is skipped.
- **Scan hint shows the time** — the Device card hint now reads `found 1 emulator(s) in 0.2s: 16384 (device)` (or `no emulator answered in 4.1s — …`), so the scan speed is visible.

### Removed

- **Dead update code** — `swap_program` in `crkwraith/changelog.py` and `POST /api/update/download` in `crkwraith/server.py` are gone. The auto-update in `crkwraith/updater.py` replaced both in 1.86.0 and nothing in the dashboard called them. `POST /api/update/apply` and `GET /api/update` stay.

### Tests

- `tests/test_round188.py` (9 tests): parallel scan speed with a slow fake adb, port order when a later port answers first, a timed-out port skipped, empty port list, worker cap, dead helpers and route gone, scan hint time hooks, version and docs.
- `tests/test_adb.py` checks the connect calls without depending on thread order.
- `tests/test_round177.py` keeps the download + SHA-256 + user data check without the removed swap helper.
- `tests/test_round186.py` checks `POST /api/update/download` returns 404.
- Version pins move to 1.88.0; the bundled changelog drops 1.78.0 to stay at 12 entries.
- **Research note** — [docs/research/round-1.88.0.md](docs/research/round-1.88.0.md).

## 1.87.0 — 2026-12-22

### Added

- **Tap the live screen** — new `tap screen` button in the Live screen card. Click the frame to send one tap to the emulator (`POST /api/device/tap` with `{x, y, hold_ms?}`). The tap lands at the device point under the pointer, clamps to the screen, logs `manual tap (x, y)` at tap level and draws a short marker on the frame. The preview foot shows the device coordinates under the pointer. `Esc` or `cancel tap` leaves the mode. The server refuses a manual tap while the engine is running (`engine is running — stop or pause it first`); a manual pause lets it through. `hold_ms` (0–3000) uses `input swipe x y x y ms` when the device has `press`.
- **Pick points on the frame** — the tap override cell in the Actions table and the two recovery tap fields get a `◎` pick button. It jumps to Control, loads one frame and writes the clicked device point into the draft: `action.tap = [x, y]`, `recover_tap = [x, y]`, or appends to `recover_taps` (up to 4 points; a full sequence says so). Nothing is saved until **Save config**.
- **Crop a template from a stop frame** — the last stop frame block in the Routine card gets a `crop template` button. Type a template name, click it, drag a box on the saved stop frame and the crop is saved as `templates/<name>.png` through the same route as a live capture. A popup that stopped a run becomes a template without waiting for it to show up live again.
- **Use a probe score as threshold** — every probe row now carries `suggested` (the score minus 0.05, only when the score is at least 0.5) and a `use 0.XX` button that writes it into the action's threshold in the draft. The toast says to save the config to keep it.

### Changed

- `probe_actions` rows gain `suggested` (a float or `null`); `suggest_threshold(score, margin=0.05)` in `crkwraith/probe.py` builds it.
- `AppState.device_tap(x, y, hold_ms=0)` is the server side of the manual tap: clamp, engine check, `tap` or `press`, log line.
- The preview canvas now has one mode helper (`canvasMode()`): crop, ROI draw, point pick and tap screen share the overlay, the hint line and `Esc`; the old `exitCrop`/`setCropUi` helpers are gone.

### Tests

- `tests/test_round187.py` (9 tests): manual tap clamp/scene/log, engine-running and no-device refusals, hold press and tap fallback, route 200/400/422/502, threshold suggestions, probe `suggested`, crop from a stop frame saved and matched, UI hooks, version and docs.
- `tests/test_probe.py` adds `suggested` to the row keys and checks its value.
- Version pins move to 1.87.0; the bundled changelog drops 1.72.0 to stay at 12 entries.
- **Research note** — [docs/research/round-1.87.0.md](docs/research/round-1.87.0.md).

## 1.86.0 — 2026-12-22

### Added

- **Auto-update installs by itself** — the server checks GitHub on boot and every 10 minutes (`crkwraith/updater.py`). When a newer release exists it downloads the right file, checks the SHA-256 against `SHA256SUMS-crk.txt` (source zip) or `SHA256SUMS.txt` (Setup exe) and against the GitHub API asset `digest` and `size`, then installs and restarts the app. No manual steps.
- **Installed desktop app updates with the Setup exe** — the checked `CRK-Wraith-Setup-<ver>.exe` runs hidden with `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /RESTARTAPPLICATIONS=no /SP-` from a hidden PowerShell helper. The helper waits for the app to exit, backs up the app folder, rolls back when the installer fails, then starts the app again.
- **Source runs update their own files** — the checked `crk-wraith-<ver>.zip` is unpacked to `updates/`, the helper swaps the app files after the app exits, keeps `config/`, `templates/`, `reports/`, `profiles/`, `.venv/` and `.git/`, starts the new app and rolls back when it exits with an error.
- **Fail closed at every step** — only https links on GitHub hosts (loopback http for local checks); the release checksum file and the GitHub digest must agree; the size must match; the zip must hold the expected `__version__`; archive paths must stay inside the folder; downloads have a size cap. A bad file is deleted and never installed.
- **Update panel: update now + live status** — the panel shows `update now` and the live state (checking, downloading, checking the SHA-256, installing, errors). `POST /api/update/apply` starts it; `GET /api/update` and `/api/state` carry the `updater` block.
- **Pending marker and rollback note** — before installing, the updater writes `updates/pending.json`. On the next boot the app cleans the old backup and update files after a good update, or logs that the update did not finish and rolled back.
- **Every tag gets both files** — `windows-release.yml` now also runs on `v*.*.*` tags, and both release workflows wait up to two minutes for the release created by ezurinho.

### Changed

- `download_and_verify` now takes `expected_sha256`, `expected_size` and `max_bytes`, checks the URLs, and refuses an archive that is too big or disagrees with the GitHub digest.
- `crkwraith/changelog.py` `_release_assets` and `update_info` carry `size`, `digest`, `installer_size` and `installer_digest` from the GitHub API.
- `crkwraith/updater.py` and `crkwraith/updater_helper.py` are new; the old `swap_program` stays for existing tests and the source swap lives in `updater.py`.
- Auto-update is off in `--demo` and `--routine` runs so UI checks and renders never hit GitHub.

### Fixed

- `swap_program` replaced the whole program folder, which would delete user data on a source run; the new source swap only touches the app files and keeps user data, `.venv` and `.git`.
- The update download had no size cap, no URL check, no GitHub digest cross-check and no version check inside the zip.

### Tests

- `tests/test_round186.py` covers the release asset digest and size, download checks (URL, size cap, digest mismatch, wrong size), zip version and path checks, source swap and rollback, the helper flow with a fake app, the frozen PowerShell helper, the updater status and exit hook, the server endpoints, the UI hooks, and the release workflows.
- Version pins in `tests/test_round180.py` to `tests/test_round185.py` move to 1.86.0; the bundled changelog starts with 1.86.0, 1.85.0, 1.84.2 and 1.83.0.

## 1.85.0 — 2026-12-22

### Added

- **Rounds this session in the Auto card** — new field next to *Rounds per day* (`#autoRounds`, 0–1000; 0 = until you turn it off). Saved in the config as `full_auto_rounds` (the field already existed, now exposed), so the top bot stops by itself after that many rounds in one session (`finished N rounds`); the `round` cell shows `2 / 5` while a limit is set.
- **Copy settings carries the session limit** — `settings_text()` adds a line `rounds this session unlimited|N` (helper `session_label()`), and `GET /api/fullauto/state` `settings_report` includes it.

### Fixed

- **Auto card settings now apply live** — saving config through `PUT /api/config` calls `_sync_fullauto_config()` and updates the running plan's daily budget, launch switch and (only when the value changed) the session round limit. Before, changes only took effect after restarting full auto; an explicit `/api/fullauto/start` rounds override is still kept when other settings are saved.
- **Full auto toggle honours the saved session limit** — the page sent a hardcoded `{rounds: 0}` on start, overriding `full_auto_rounds`; it now posts without a body so the server uses the saved value. The copy buttons refresh their text right after an auto setting is saved.
- **Bundled changelog cap** — 1.85.0 replaced 1.80.0 inside the 12-entry cap; 1.79.0, 1.78.0, 1.75.0, 1.74.0 and 1.72.0 stay.

### Changed

- **Dashboard UI refresh** — the topbar is now two rows: title + today strip + utility buttons, then a sticky transport bar with the engine state pill, a plain state note, last match, fps and the Start / Stop / Pause controls. The Engine card repeats the state as a sentence and shows the four counters as larger tiles with a two-column detail grid. The Actions view groups the engine settings into six named sections (timing, matching and focus, failures and recovery, auto restart, schedule and daily goal, stop frame and webhook), keeps the table header and the save bar on screen, and shows how many actions are on. Template cards carry usage badges (`used by play`, `gate of claim`, `stop`, `quiet`, `unused`) and the header counts used and unused crops. The daily checklist and the today goal cell draw progress bars, the log filter chips count each level, run rows carry a clean / stopped / failed dot, and changed numbers bump once. The brand mark is a cookie ghost; the live preview has a `live` badge and an empty state with an auto-connect button. Accessibility: skip link, `:focus-visible` rings, `aria-current` on the active view, `aria-live` toasts and routine stop line, `aria-label` on icon buttons, `color-scheme: dark` and `theme-color` meta. No gradients or shadows; motion stays transform/opacity and stops under reduced motion.

### Tests

- `tests/test_round185.py` (8 tests): session label clamps, settings text session line, driver status carries the limit, plan stops after the session limit, config round-trip and clamp, live sync on `set_config` including the explicit start override, `/api/fullauto/start` without body uses the saved limit, Auto card field/toggle/template pins and version 1.85.0.
- `tests/test_ui_refresh.py` (11 tests): dark colour-scheme meta and skip link, transport bar ids and state helpers, cookie-ghost brand mark, nav badges and `aria-current`, focus rings and skip-link styles, no gradients or glows, six named settings sections with sticky table header and save bar, template usage badges, live log counts and progress bars, `aria-live` regions and icon labels, ui_check coverage.
- `tools/ui_check.py` adds 3 checks (field exists, 2 saves and reaches copy settings, 0 reads unlimited) plus 27 refresh checks (skip link, transport bar state and note while idle / running / paused / stopped, engine card sentence, nav counts and `aria-current`, template usage badges, daily and goal progress bars, log filter counts, actions summary, focus-ring rule, transport bar on screen at 1024-1920).
- **Research note** — [docs/research/round-1.85.0.md](docs/research/round-1.85.0.md).

## 1.84.2 — 2026-12-21

### Fixed

- The bundled changelog keeps the 12 newest entries with 1.75.0, 1.74.0 and 1.72.0 inside the cap (test round 175 was failing in CI); no other change beyond 1.84.1.

## 1.84.1 — 2026-12-21

### Fixed

- The round 174 test pins the automatic update hook to `const info = await api('/api/update?check=1');`, the line the sequence guard from 1.84.0 introduced, so CI is green again.

## 1.84.0 — 2026-12-21

### Added

- **This week in the Auto card** — new `this week` cell next to `left today` shows the week's activity since Monday: `12 rounds · 34 passes · 2h 10m` (only the parts above zero), `no rounds this week` when the week is empty. Counters follow the ISO week (Monday 00:00 local) and reset when the week changes.
- **`week_text()` on the server** — `crkwraith/fullauto.py` builds the text from the plan counters (`week_rounds`, `week_passes`, `week_seconds`) and `GET /api/fullauto/state` carries it as `week_report`, with the raw counters as `week_rounds`, `week_passes`, `week_seconds` and `week`. The day file also stores them, so a restart on another day of the same week keeps the week totals.

- **Fixed: the automatic update check could end up saying `latest changes`** — on boot the dashboard starts two update reads (cached changelog and the automatic GitHub check). If the cached reply arrived last, it overwrote the checked result and the `up to date` line disappeared until the next check. A sequence number (`updateSeq`) now drops any reply older than the newest request, so the checked answer always wins.

### Tests

- `tests/test_round184.py` (7 tests): week text with all parts, single round and singular pass, empty and junk, plan week rollover and persistence through the driver, Auto card cell and version pin 1.84.0, update reads keep the newest answer.

## 1.83.0 — 2026-12-21

### Added

- **Copy settings in the Auto card** — the new `copy settings` button next to `copy day` copies a plain-text summary of the auto settings: `crk wraith auto settings`, `rounds per day 10 · open the game if closed yes`, and the day so far with the same budget text the left today cell shows (`today 2 / 10 · 8 left · ~40m`, `today 3 / unlimited · unlimited`, `today 4 / 4 · done today`). A clipboard failure shows `clipboard blocked — settings summary not saved`.
- **`settings_text()` on the server** — `crkwraith/fullauto.py` builds the text from the plan counters and `budget_text()`; `GET /api/fullauto/state` carries it as `settings_report`. Junk counters clamp to zero.

### Tests

- `tests/test_round183.py` (5 tests): full day and switches, unlimited/launch off/done, junk clamping, driver status carries `settings_report`, the Auto card button and its handler, version pin 1.83.0.
- `tools/ui_check.py`: copy settings button copies the summary onto the clipboard and confirms with a toast.

## 1.82.0 — 2026-12-21

### Added

- **Left today in the Auto card** — the new `left today` cell shows the rounds left in the daily budget and, once there is a pace, an estimate of the time to finish it: `6 left · ~14m` (hours past 60 minutes, `6 left` with no pace yet, `done today` when the budget is spent, `unlimited` with no daily cap).
- **`budget_text()` on the server** — `crkwraith/fullauto.py` builds the text from the plan counters and `span_text()`; `GET /api/fullauto/state` carries it as `budget_left`. Junk counters clamp to zero.

### Tests

- `tests/test_round182.py` (5 tests): units and pace cases, unlimited/done/junk input, status carries `budget_left`, a restart keeps the value, the Auto card cell and its handler, version pin 1.82.0.
- `tools/ui_check.py`: left today cell present and equal to `budget_left` in the state.

## 1.81.0 — 2026-12-21

### Added

- **Export day in the Auto card** — new `export day` button next to `copy day` downloads `crk-wraith-auto-<day>.csv` with one row per auto decision (`day,time,state,detail`) from the plan history: time as `HH:MM:SS`, state, and a quoted detail with commas and quotes folded. An empty day shows `no auto decisions to export yet` and downloads nothing; a saved file shows `day csv saved (N decisions)`.
- **`day_csv()` on the server** — `crkwraith/fullauto.py` builds the CSV from the plan history; `GET /api/fullauto/state` carries it as `day_csv` and the file name as `day_export`. Bad entries are skipped; junk time becomes an empty stamp.

### Tests

- `tests/test_round181.py` (5 tests): CSV header and rows with quoting, empty and junk input, status carries `day_csv`/`day_export`, a restart keeps the export, the Auto card button and its handler, version pin 1.81.0.
- `tools/ui_check.py`: export day button present, state carries the CSV, download or empty-day toast.

## 1.80.0 — 2026-12-21

### Added

- **Copy day in the Auto card** — new `copy day` button in the card header puts a plain-text summary of today's auto day on the clipboard: `crk wraith auto day 2026-12-21`, `rounds 2 / 10 · passes 14 · time today 1h 05m · sessions 3`, `last stop game window lost`. Nothing to copy when the day is empty (`nothing stopped yet`, `0 / unlimited`); clipboard denial shows a toast instead of failing silently.
- **`day_report()` on the server** — `crkwraith/fullauto.py` builds the text from the plan counters (same formatting as `span_text`), and `GET /api/fullauto/state` carries it as `day_report`. The button never builds text from the DOM.

### Tests

- `tests/test_round180.py` (5 tests): `day_report` units, unlimited/empty/junk input, status carries `day_report`, a restart keeps the summary, the Auto card button and its handler, version pin 1.80.0.
- `tools/ui_check.py` (331 checks): `copy day` puts the summary on the clipboard and confirms with a toast.

## 1.79.0 — 2026-12-21

### Added

- **Day stats in the Auto card** — two new cells, `time today` and `sessions`, plus a `last stop` line: `time today 1h 05m`, `sessions 3`, `last stop game window lost`. The plan counts the time a session is active (a gap longer than 30 s between two ticks is not counted), the passes of the day, the sessions started and the reason the last session stopped. Pure helpers `span_text(seconds)` (`45s`, `12m`, `1h 05m`, `2h`) and `FullAutoPlan.credit_time(now)`.
- **The day file keeps the whole day** — `reports/fullauto_day.json` now stores `rounds`, `passes`, `seconds`, `sessions` and `last_stop`; a restart resumes all of them when the date matches, and midnight resets them. Every stop (by hand, budget, `game window lost`, finished rounds) writes the file at once.

### Tests

- **Fix from 1.78.0** — `tools/ui_check.py` still expected the update link to point at the source zip; it now checks the Setup installer link, its `SHA256SUMS.txt` link and the `asset …` note (329 checks pass). `span_text` drops a redundant `int(round(...))` so `ruff` is clean; README test badge set to 590.
- `tests/test_round179.py` (6 tests): `span_text` units, plan counts passes/sessions/last stop, `credit_time` adds seconds and ignores gaps over 30 s, a new day resets every counter, the driver writes the day file and a fresh driver resumes it after a restart, the Auto card carries the new cells and lines.

## 1.78.0 — 2026-12-20

### Changed

- **Update panel links the real installer** — an installed desktop app updates with `CRK-Wraith-Setup-<ver>.exe`, not the source zip. The panel renders the installer asset and its `SHA256SUMS.txt`; `crk-wraith-<ver>.zip` and `SHA256SUMS-crk.txt` stay for source installs.
- **Deterministic checksum pick** — `_release_assets()` picks the checksum file by name (the `-crk` file for the zip, `SHA256SUMS.txt` for the installer), so API asset order never matters, and adds `installer_url`, `installer_asset` and `installer_checksum_url` to `update_info`.

### Tests

- `tests/test_round178.py` (5 tests): installer and checksum pick with reversed asset order, installer checksum download verified against `SHA256SUMS.txt`, fallback names when the payload has no assets, update panel hooks, `update_info` installer keys.

## 1.77.0 — 2026-12-20

### Added

- **Autonomous top bot** — full auto is no longer just a routine pass repeated: `crkwraith/fullauto.py` is now a top-level state machine (`starting → playing → waiting → playing → stopped`). Before every pass it reads the foreground package: when Cookie Run: Kingdom is already in front it attaches immediately and **never relaunches the game**; when another app is in front it sends one open over adb (`monkey -p com.devsisters.ck`), waits with a growing backoff (10 s, 20 s, 30 s, 40 s, 50 s, 60 s) and stops with `game window lost` when the game stays away past the limit. A pass that cannot start backs off 2 s / 5 s / 15 s instead of hammering the emulator.
- **Daily round budget** — `full_auto_daily_rounds` (0 = unlimited) stops the top bot with `daily budget reached (N rounds today)`. The count is saved per local day in `reports/fullauto_day.json`, so a restart keeps the day's total. `full_auto_launch` (default on) allows the device open when the game is closed.
- **Auto card** — a new card in Simple and Advanced: state pill (idle / playing / waiting device / waiting game / retrying / stopped), rounds today against the budget, round, passes, chore, next action, last decision and the decision history (last 12, 160 ms slide-in, off under reduced motion). It holds the full auto toggle, the rounds-per-day field and the open-if-closed toggle.
- **Update end to end** — `changelog.download_and_verify()` downloads the newer release zip and its `SHA256SUMS.txt`, checks the SHA-256 while streaming and keeps the file only when it matches; `changelog.swap_program()` extracts to a staging folder and swaps it into the program folder while user data stays in `%LOCALAPPDATA%\crk-wraith`. New endpoint `POST /api/update/download`.

### Tests

- `tests/test_round177.py` (15 tests): attach without relaunch, full chore walk with round count and day file, open only when another app is in front, no repeated open during the wait, lost window stop, open game off, daily budget + remembered across a restart, retry backoff 2/5/15 s, status fields, config round trip, state start with the saved budget, Auto card in Simple and Advanced, version/changelog, update download + SHA-256 + swap + restart keeping data, tampered archive rejected, update payload URLs.

## 1.76.0 — 2026-12-20

### Added

- **Full auto** — one toggle in the Routine card starts the self-driving loop: kingdom rewards, missions, gifts, arena, stages, collect rewards and level up, then the next round, with no manual input. `crkwraith/fullauto.py` holds the bounded `FullAutoPlan` state machine and `FullAutoDriver`, which starts one routine pass at a time, waits for it to end, waits for a device if none is connected, retries after an error and stops after a configured number of rounds (0 = forever). The setting is saved in the config (`full_auto`, `full_auto_rounds`) and resumes by itself when the app starts again.
- **API** — `GET /api/fullauto/state`, `POST /api/fullauto/start` (`{rounds}`) and `POST /api/fullauto/stop`; the dashboard line shows the current chore, round, passes and reason.
- **Tests** — `tests/test_round176.py` (plan order and repeat, bounded rounds, driver start/wait/next, device wait and error retry, stop, state persistence and boot resume, API routes, web toggle).
- **Desktop app** — `crkwraith/desktop.py`: `--desktop` (the default in the packaged exe) opens the dashboard in a native WebView2 window owned by the process. The API listens on an ephemeral 127.0.0.1 port for the lifetime of the window; no browser tab and no fixed port. Frozen installs keep data in `%LOCALAPPDATA%\crk-wraith` and copy the bundled config and presets only when missing.
- **Installer** — `installer/CRK-Wraith.iss` (Inno Setup 6, English only, per-user, no administrator prompt): installs to `%LOCALAPPDATA%\Programs\CRK Wraith`, adds Start menu and desktop shortcuts, shows in Settings > Apps with Uninstall, and keeps user data on update or uninstall. `scripts/build_exe.py` and `scripts/build_installer.py` build `dist/CRK-Wraith-Setup-1.76.0.exe`; `.github/workflows/windows-release.yml` builds it on a runner and uploads it with `SHA256SUMS.txt`.
- **Tests** — `tests/test_round176b.py` (desktop defaults, ephemeral port, no browser in the desktop path, data home, seed rules, installer contract, build scripts, workflow).

## 1.75.0 — 2026-12-19

### Added

- **Run clock strip** (`#historyHours`) — under the watch time card the dashboard now groups every finished run by the local hour of day it ended: 24 bars scaled to the busiest hour, the peak hour in amber and the current hour outlined in teal. Header reads `run clock · 12 runs · peak 21:00 (4 runs)`; hovering a bar shows `21:00 · 4 runs`. Pure `runHours(runs)`, `hourLabel(h)`, `runHoursLine(runs)` and `paintHours(history)` in `web/app.js`; built from your own local history only (no request), hidden until a run exists, visible in Simple and Advanced. Entry animation 180 ms, 160 ms hover lift, all off under reduced motion.

### Tests

- 536 → 542 unit tests (+6 in `tests/test_round175.py`) and four new headless browser checks in `tools/ui_check.py` (strip mounted under the watch card, 24 bars, exactly one peak bar, header text).

## 1.74.0 — 2026-12-19

### Added

- **Automatic update check** — the dashboard now asks GitHub for the latest release by itself: when the page opens, every 10 minutes, and whenever the window regains focus or the tab becomes visible again (automatic checks are throttled to one per minute, manual **check github** always runs at once). When a newer release exists the update pill shows `update vX.Y.Z`, the tab title becomes `update vX.Y.Z · CRK Wraith`, and a toast says `update vX.Y.Z is out · open update` once per version. Current version or a failed check stays quiet: the pill is hidden and the title goes back to `CRK Wraith`. The server keeps the last good answer for 60 seconds (`update_info(..., use_cache=True)`, `CACHE_TTL_S`, `clear_update_cache()`) so focus bursts and second tabs never burn the anonymous GitHub rate limit; a failed check is never cached.
- **Daily checklist card** (`#dailyCard`, `#dailyList`, `#dailyPill`, `#dailyLine`, `#btnDailyReset`) — the eight Cookie Run: Kingdom dailies from the community morning routine: login reward + mail, spend energy below the cap, daily quests, free shop pulls, guild check-in, arena tickets, guild battle, event dailies. Click an item to tick it; the line reads `2 of 8 done · 6 left`, or `all done today · next reset at midnight`. Saved in `localStorage` (`crk-daily-v1`) with the local date, so a new day starts fresh; **reset** clears today. Local only (no request), visible in Simple and Advanced. Buttons carry `aria-pressed`; 160 ms hover transition and 2 px hover shift, both off under reduced motion.

### Tests

- 527 → 536 unit tests (+9 in `tests/test_round174.py`: automatic check hooks and order, focus throttle, cache reuse/TTL/failure paths, local-only checklist helpers, the eight items, date reset, accessibility and motion contract, bundled changelog) and five new headless browser checks in `tools/ui_check.py` (open check, focus-driven newer release without clicks, toast, tab title, throttled focus, daily checklist tick/reload/date rollover/complete/reset).

## 1.73.0 — 2026-12-20

### Added

- **Latest vs average card** — under the finished-run history the dashboard now shows the newest run against the average of every older run in the list: time, taps, failures and recoveries, each cell green when lower and red when higher, with old value → new value and the difference. Pure `compare_latest_vs_average()` in `report.py`, `GET /api/history/vs-average` (no-store), and `paintVsAvgAll()` in `web/app.js`; hidden until there are two runs and updates live with the history.

### Tests

- 524 → 527 unit tests (+3 in `tests/test_report.py`: the comparison arithmetic on better / worse / same / junk values, the endpoint response with no-store header, and the dashboard hooks for the new card); bundled changelog pins in the history test files now look up 1.72.0 instead of the dropped 1.69.0.

## 1.72.0 — 2026-12-16

### Added

- **Reports know the new schedule and goal settings** — the markdown report gains a `| times | 09:00,21:30 |` row when `schedule_times` is set and a `| tap goal | 75% (30 / 40) |` row when `daily_tap_goal` is above 0; the HTML report shows a `tap goal taps/goal` card, lists `schedule_times` and `daily_tap_goal` in the config table and prints `at 09:00,21:30 · days …` (no window) in its schedule line. Both fields joined `report.CONFIG_KEYS`.

### Tests

- 523 → 524 unit tests (+1 in `tests/test_report.py`: times row, goal row, HTML goal card and schedule line, and the same report without those settings); the BUNDLED changelog pins in eight test files now look the version up instead of assuming it sits at `BUNDLED[0]`.

## 1.71.0 — 2026-12-18

### Added

- **Current event card** (`#historyEvent`, `eventCard`, `eventLeft`, `paintEvent`): sits under the previous-run comparison and names the active in-game event, its time progress bar and time left (`event Winter Fest · 42% · 1d 6h left`). The event is set in the config with `event_name`, `event_from` and `event_to` (local `YYYY-MM-DD HH:MM`); the server snapshot sends `event: {name, active, state, progress, remaining_s}`. Upcoming and ended windows say so, and an empty name reads `no active event`. Rises with a 180 ms `step-in`, the bar moves in 180 ms and the dot pulses; the pulse and transitions stop under `prefers-reduced-motion`. Reads local config only: no request.
- **Last run against the average** (`#historyVsAvg`, `runVsAverage`, `runDur`, `paintVsAvg`): under the watch time card, compares the newest clean run with the average of the clean runs: `your last run 1m 20s · 18% faster than your average`, plus the average and the clean run count. Only clean runs with a positive duration count; fewer than two clean runs hides the line; under 1% reads `same pace as your average`. Local history only.
- **Update link and checksum** (`check_latest`): the reply now carries the real release assets (`crk-wraith-<ver>.zip` and `SHA256SUMS-crk.txt`); the panel links the asset download and the checksum file, and shows the asset name with a reminder to check the SHA-256. When the GitHub API is unreachable or rate limited, the releases page redirect supplies the latest tag instead of failing.

### Tests

- `tests/test_event_average.py`: event states (none, active, upcoming, ended), progress and remaining time, config round trip, the two lines mounted in the order of the card, the update reply carrying the zip and checksum assets, and the API-down page fallback.
- `tools/ui_check.py`: the event card and the run vs average line are mounted and show once two runs exist.

## 1.70.0 — 2026-12-18

### Added

- **Watch time card** (`#historyWatch`, `watchTime`, `watchTimeLine`, `watchFmt`, `paintWatch`): reads the clean runs (no stop reason, positive duration and end time) and sums the clean time today and over the last seven local days. The card reads `watch time today 2h 14m · week 9h 03m`, names the clean run count of the week, and draws a thin today-against-week bar. It sits under the personal bests strip, rises in with a 180 ms `step-in` on transform and opacity, and the bar width moves in 180 ms; all off under `prefers-reduced-motion`. Reads local history only: no request, no new storage key.

### Tests

- `tests/test_watchtime.py`: the helpers are local-only, only positive clean runs inside the seven-day window count, the line formats hours and minutes with an empty state, the element sits under the bests strip, and the CSS and reduced-motion hooks exist.
- `tools/ui_check.py`: checks the watch card is visible after a run, names today and week, and draws its bar.

## 1.69.0 — 2026-12-18

### Added

- **Personal bests strip** (`#historyBests`, `personalBests`, `paintBests`): reads the clean runs (no stop reason) and shows the fastest clean run with its taps, the fewest-taps clean run with its time, and the average clean time with the clean run count. Only clean runs count; ties break on the other number; a run with no stop reason beats a stopped one. It sits under the clean streak strip, rises in with a 180 ms `step-in` on transform and opacity, cells lift 160 ms on hover, all off under `prefers-reduced-motion`. Reads local history only: no request, no new storage key.

### Tests

- `tests/test_history_bests.py`: the helpers are local-only, clean runs only with tie breaks, the three cells render and hide when empty, the element sits under the streak strip, and the CSS hooks and reduced-motion rule exist.

## 1.68.0 — 2026-12-18

### Added

- **Clean streak strip** (`#historyStreak`, `runStreak`, `paintStreak`): the current run of clean runs (no stop reason), the best streak in the history, and one tick for each of the last 24 runs — teal clean, amber stopped, red failed — with a tooltip for each. It sits under the previous-run comparison, fades in with a 180 ms `step-in` and the ticks grow 180 ms, both off under `prefers-reduced-motion`.

### Tests

- `tests/test_history_streak.py`: the helpers are local-only, the streak reads clean / stopped / failed runs, the element sits under the comparison, and the CSS hooks and reduced-motion rule exist.

## 1.67.0 — 2026-12-18

### Added

- **Human tap timing** (`crkwraith/humanize.py`, `human_delay`): the settle wait after each tap uses the configured value as a floor plus up to +22% drift, and one tap in twelve gets a longer pause (+25% to +60%); the engine uses it for `post_tap`.
- **Simple / Advanced dashboard mode** (`#btnMode`, `crk-mode` in localStorage): Simple is the default and shows the live screen, device and engine; Advanced adds the Actions, Templates and Speed views and the Routine, Probe, Log and Doctor cards. 170 ms `mode-swap` on transform and opacity, off under `prefers-reduced-motion`.
- **Update pill only when a newer release exists**: the pill and its changelog stay hidden when the dashboard is up to date or the GitHub check fails; when a release is out it shows `update vX.Y.Z` with the short changelog and a direct zip link.

### Fixed

- The release workflow now writes `SHA256SUMS-crk.txt` from the zip it built and uploads it with the zip, so the checksum always matches; the v1.65.0 checksum asset was corrected.

### Tests

- `tests/test_humanize.py`: the delay never goes below the base, spreads and pauses, is seeded, the engine uses it, the mode toggle and the update pill rule are pinned.

## 1.66.0 — 2026-12-17

### Added

- **Shown stats strip** (`#historyShownStats`, `shownStats`, `paintShownStats`): one chip per number for the runs the search, filter, tag and sort leave visible — `shown`, `success` (share with no stop reason, amber when 100%), `avg time`, `avg taps`, `top tag` (or `none`) and `pinned`. It reads `shown`, `visibleHistory` and the local pins only: no request, no new storage key.
- The strip fades in with the same 160 ms `step-in` on transform and opacity and is off under `prefers-reduced-motion`; an empty list or an empty filter hides it.

### Tests

- `tests/test_history_shown_stats.py`: the helpers are local-only, the numbers come from the visible runs, the chips render with an empty state, the element sits in the history tools row and the CSS hooks and reduced-motion rule exist.


## 1.65.0 — 2026-12-17

### Added

- **Pin finished runs** (`PIN_KEY = 'crk-history-pins'`, `loadPins`, `isPinned`, `setPinned`, `togglePin`): every run row has a `pin` / `unpin` button with `aria-pressed`; the pinned runs get `run-row pinned` and a left accent bar, the count line adds `· N pinned`, and the sort select gets a `pinned first` order. Pins live in `localStorage` only (capped at 200 keys, never sent to the server) and clear history also clears them.
- **History tools menu** (`#btnHistoryTools`, `#historyToolsMenu`, `#btnHistoryCopyMd`, `#btnHistoryCopyPlain`, `historyCopyText`, `copyHistory`): a `tools` button next to the export buttons opens two copy actions for the runs shown by the current filter, tag, search and sort — a Markdown table with a `pinned` column or one plain line per run. Motion is a 160 ms `step-in` on transform and opacity, off under `prefers-reduced-motion`; the pin button uses the RGB accent (`--amber`).

### Tests

- `tests/test_history_pins.py`: pin helpers are local-only, the pin button carries `aria-pressed`, the sort option order, clear history wipes the pins, the copy menu hooks and CSS hooks exist, and the bundled changelog names 1.65.0.


## 1.64.0 — 2026-12-17

### Added

- **Tag filter for finished runs and filtered export** (`#historyTag`, `historyTags`, `syncHistoryTag`): a tag select built from the tags present in the history filters the run list, and the CSV, JSON and Markdown exports (`GET /api/history/export?tag=...&q=...`) now carry only the runs shown by the active tag and search.
- **`filter_history(runs, tag, q)`** in `crkwraith/report.py`: pure exact-tag match plus text search over stop reason, tag, note, phase and reason; the JSON export adds `filter` when a tag or query is active.

### Tests

- `tests/test_history_tag_filter.py`: exact tag match, text search, filtered CSV/JSON/Markdown parity, unknown tag gives an empty sheet and the select/CSS hooks exist.

## 1.63.0 — 2026-12-17

### Added

- **Update pill in the top bar** (`.upd-pill`, `#updDot` / `#updLabel`): visible outside every menu, it reads `updates`, `checking`, `up to date`, `update vX.Y.Z` or `update error`. Clicking it checks GitHub again; when a newer release exists it links to the release page.
- **Short changelog + download link** under the pill (`#updList`, `.update-list`): the first two release-note bullets (`.changelog-note`) and `download vX.Y.Z from github ->` (`.changelog-link`).
- **History export as Markdown**: `GET /api/history/export?format=md` (`render_history_markdown`, `_md_cell`) and the `export .md` button (`#btnHistoryMd`) next to CSV/JSON. The HTML report and history line now link the Markdown export too.

### Tests

- `tests/test_history_md.py`: Markdown history endpoint, CSV/JSON parity, report links and the pill/changelog CSS + button hooks.
- Full pytest suite green; `tools/ui_check.py` 256 checks passed.

## 1.62.0 — 2026-12-16

### Added

- **Run journal** — click a finished run to add a lowercase tag (`farm`, `arena`, `event`, `test`, `issue`) and a note up to 240 characters (`#runTag`, `#runNote`, `#btnSaveRunNote`; Enter saves, Esc closes). Saved to `reports/runs.jsonl` through `POST /api/history/annotate` (`{started_at, ended_at, tag, note}` → `{run}`, `no-store`; 400 for an unknown tag or long note, 404 when no run matches, empty tag/note clears it). Finished-run rows show the tag chip and a `note` mark; history search covers reason, tag and note; the filter gains `with tag or note`; the summary gains `tagged`; CSV/JSON exports, the markdown sheet, the HTML report and `/api/state` `engine.journal` carry the tag and note. `Engine.annotate_run()` updates the in-memory row and rewrites the matching JSONL line without dropping older file-only rows.

### Tests

- 464 unit tests (`tests/test_engine.py`: annotate tag/note persists across restart, rejects an unknown tag and a long note, missing run returns None, clearing removes both fields; `tests/test_server.py`: annotate route round-trip, 400/404 validation, journal summary and disk; `tests/test_report.py`: tag/note reach report, markdown, HTML and CSV quoting); `tools/ui_check.py` 248 → 256 checks (run journal form saves tag/note, row chip and note mark, tag/note search, tagged filter, CSV/JSON exports carry both). Renders add `journal-1920x1080.png`, `journal-1440x900.png` and `journal-390x844.png`.

## 1.61.0 — 2026-12-16

### Added

- **Run breakdown** — Routine card adds a `run breakdown` panel: flat bars for stop reasons (count and share, blank reads `stopped by hand`) and action fires (total fires, runs and share per action from each run's saved `action_counts`). New pure `breakdown_history()` in `crkwraith/report.py`, exposed as `GET /api/history/breakdown` and `engine.breakdown` in `/api/state`.
- **Run detail** — finished-run rows are keyboard buttons; click or Enter/Space opens `run detail` with started/ended clock time, duration, ticks, taps, failures, reconnects, recoveries, action fires and stop reason; `close` or Escape hides it.

### Tests

- 460 → 461 unit tests (+1 in `tests/test_report.py`: breakdown sums, shares, blank reason, junk/empty rows; +1 in `tests/test_server.py`: `/api/history/breakdown` shape and no-store; demo `/api/state` carries `breakdown`); `tools/ui_check.py` 241 → 248 (breakdown bars and endpoint, click detail, `aria-pressed`, Escape close, Enter open, close button).

## 1.60.0 — 2026-12-16

### Added

- **Remembered ADB port** — a successful `connect` writes `reports/last_port.txt`; `State.last_port()` reads it back (garbage or out-of-range ignored), `connect()` without a port reuses it instead of 16384 (so `--autoconnect` and the dashboard land on the right MuMu instance after a restart), and `/api/state` device carries `last_port` for the port placeholder.

### Tests

- 458 → 460 unit tests (+2 in `tests/test_adb.py`: remembered port reused on a port-less connect and exposed in the snapshot; garbage file ignored). No UI check change (241).

## 1.59.0 — 2026-12-16

### Added

- **Fixed schedule times** — new `schedule_times` config field (`"09:00,21:30"`, input `#cfgScheduleTimes` in the schedule card, normalised by `clean_times()` to a sorted deduped HH:MM list, max 24 entries, blank = old every-N-minutes cadence). When set, the scheduler arms the next clock time (`next_clock_at()`, honouring `schedule_days`) instead of `moment + every_min`, the daily window is ignored, and the Routine card line reads `auto at 09:00,21:30 · next …`; `_schedule_json()` reports `times`.
- **`crkwraith/scheduler.py`**: `parse_times()`, `clean_times()`, `next_clock_at()` — pure helpers, no clock side effects.

### Tests

- 453 → 458 unit tests (+3 in `tests/test_schedule.py`: parsing/cleaning, next clock minute incl. day masks, schedule json + tick waiting for the clock; +1 in `tests/test_config.py`: normalisation; `tests/test_frames.py` snapshot default now expects `times`); `tools/ui_check.py` 238 → 241 (times saved and normalised, cadence line switches to `auto at …` without window, clearing returns to every 15 min).

## 1.58.0 — 2026-12-16

### Added

- **Copy report** — Log card button `#btnCopyReport` next to run report: fetches `/api/report?format=md` and puts the same markdown on the clipboard (`navigator.clipboard` when secure, hidden-textarea fallback otherwise), toasting `report copied (N chars)` or `clipboard blocked — use run report to download`.

### Tests

- `tools/ui_check.py` 237 → 238 (copy report toasts the copied size ≥ the downloaded markdown; auto connect and scan port checks now wait for the button to re-enable). No backend change; 453 unit tests unchanged.

## 1.57.0 — 2026-12-16

### Added

- **Daily tap goal** — `daily_tap_goal` config field (0 = off, clamped 0‑1 000 000, input `#cfgDailyGoal` under Max restarts). `_today_summary()` now reports `tap_goal` and `goal_pct` (capped at 100), and the header today strip gains `#todayGoalCell` showing `NN%` + `taps / goal taps`, highlighted when the goal is reached; hidden while the goal is 0.

### Tests

- 450 → 453 unit tests (+2 in `tests/test_config.py`: clamp + json round trip, snapshot config/today goal; +1 in `tests/test_frames.py`: `goal_pct` at 75 % and capped at 100); `tools/ui_check.py` 232 → 237 (goal cell hidden at 0, appears with `/ 400 taps` and a percentage, hides again at 0).

## 1.56.0 — 2026-12-16

### Added

- **Auto connect** — device row button `#btnAutoConnect` ("auto"): reads `GET /api/devices`, skips the emulator already attached (`current`), posts `/api/device/connect` with that port, fills `#portInput`, reports port + resolution in `#scanHint` and toasts the connected serial; `no emulator found` when the scan is empty.

### Tests

- 449 → 450 unit tests (+1 in `tests/test_adb.py`: `scan_devices` flags the attached serial as `current`); `tools/ui_check.py` 230 → 232 (auto connect fills the port and toasts the device).

## 1.55.0 — 2026-12-16

### Added

- **History search, filter and sort** — the finished-runs header in the Routine card gains a search box (`#historySearch`), filter select (`#historyFilter`: all, clean, has stop reason, with failures, with recoveries) and sort select (`#historySort`: newest, slowest, fastest, most taps), plus a `shown of total runs` count. Filtering is client-side over the run history already in `/api/state` and keeps the summary/compare cards on all runs; no match shows `no runs match this filter`.
- **Template quality line** — under template health the preview card shows `template quality` with how many crops pass and which fail (`tiny`, `large`, `flat`, `blurry`, `empty`). New pure `crkwraith/quality.py` scores stored arrays by size, grayscale contrast and Laplacian sharpness without a device frame; `GET /api/templates/quality` returns per-crop width, height, contrast, sharpness, issues and totals.
- **Diagnostics bundle** — `GET /api/diagnostics` returns a downloadable `crk-diagnostics-<stamp>.json` (`schema: crk-diagnostics`) with version, device, engine numbers, schedule, today, template health and quality, history summary and the last 80 events — never the config or secrets. The Log card has a **diagnostics** button (`#btnDiagnostics`) that downloads it and toasts `diagnostics downloaded`.

### Tests

- 445 → 449 unit tests (+2 in `tests/test_health.py`: quality issue flags, clean/empty; +1 in `tests/test_server.py`: quality and diagnostics endpoints, secret-free bundle; +1 in `tests/test_report.py`: diagnostics bundle shape and event cap); `tools/ui_check.py` 221 → 230 (history filter/search/count, quality line and endpoint, diagnostics download).

## 1.54.0 — 2026-12-16

### Added

- **Keyboard shortcuts** — `?` or the header `?` button (`#btnShortcuts`) opens the shortcut list (`#shortcutList`, rows `ctrl + enter`, `r`, `s`, `u`, `?`, `esc` with what each does); `r` clicks Run routine when it is on screen, `s` stops the engine only while it runs, `u` toggles the update panel, `?` toggles the list. Esc and outside clicks close it, typing in any input/select skips them.

### Tests

- `tools/ui_check.py` 214 → 221 (shortcut rows in order, actions text, aria-expanded, Esc, the `?` key, outside click, the `u` key opens the update panel). No backend change; 445 unit tests unchanged.

## 1.53.0 — 2026-12-16

### Added

- **Scan ports** — `GET /api/devices` probes the usual MuMu ADB ports (`MUMU_PORTS`: 16384‑16415, 7555, 5555, 21503, 4 s per probe) with `adb connect` + `get-state` and returns `{port, serial, state, current}` for every emulator that answers; 400 `adb not found` when there is no adb. Dashboard button `#btnScanPorts` next to Connect fills `#portInput` with the first hit, lists every hit with its state in `#scanHint` and toasts the port.
- **`crkwraith/adb.py`: `scan_ports(adb_path, ports=None)`** — skips refused/error replies and timeouts, never raises for a dead port.

### Tests

- 441 → 445 unit tests (+4 in `tests/test_adb.py`: probes only answering ports and reads their state, survives missing adb, demo scan + `GET /api/devices`, 400 without adb); `tools/ui_check.py` 210 → 214 (scan fills the port, hint lists state, button re-enables, toast).

## 1.52.0 — 2026-12-16

### Added

- **Stop frame history chips** — when more than one stop frame is saved the Routine card shows a row of chips (`#stopFrameList .frame-chip`, up to five, newest first): the name links to `GET /api/report/frames/<name>` and the ✕ calls the new `DELETE /api/report/frames/<name>` (removes the PNG and its reason sidecar; 404 for an unknown or unsafe name) and toasts `frame deleted (N left)`.
- **`State.delete_stop_frame(name)`** — validates the name through `STOP_FRAME_RE` and deletes one frame plus its `.json` sidecar under the frame lock.

### Tests

- 440 → 441 unit tests (+1 in `tests/test_frames.py`: delete one frame over HTTP removes PNG and sidecar, leaves the other frame, 404 on a repeat and on a traversal name); `tools/ui_check.py` 206 → 210 (a second frame shows chips, its ✕ deletes only that one, the latest stays on screen).

## 1.51.0 — 2026-12-16

### Added

- **Recoveries section in the report** — the run report now lists the engine's `recovery_log` (at most `RECOVERY_ROWS = 8` rows): local time, tap coordinates, attempt number, backoff in ms, stuck ticks and whether the recovery worked, in both the markdown (`## Recoveries`) and the HTML report; with no recovery taps it says `No recovery taps this run.`

### Tests

- 439 → 440 unit tests (+1 in `tests/test_report.py`: markdown rows carry the values, HTML table present, empty state text); `tools/ui_check.py` 205 → 206 (the downloaded markdown carries `## Recoveries`).

## 1.50.0 — 2026-12-16

### Added

- **Preset picker** — the shipped preset configs (`presets/crk-farm.json`, `presets/crk-daily.json`) are now reachable from the dashboard: `GET /api/presets` lists them (`name`, `actions`, `tick_ms`, `source`) and `POST /api/presets/{name}/load` validates the file through `Config.from_json`, saves it as the active config (`_save_active`), applies the schedule sync and resets engine state exactly like loading a profile. A `<home>/presets/<name>.json` shadows the bundled file with the same name. Settings → Config has a preset select (`#presetSelect`) and a **load preset** button (`#btnPresetLoad`) that reloads the draft and toasts `preset loaded: <name>`.

### Tests

- 437 → 439 unit tests (+2 in `tests/test_profiles.py`: catalogue, farm preset load over HTTP, 404 for an unknown name and a traversal attempt; a home preset shadowing the bundled one with its tick and action count applied); `tools/ui_check.py` 203 → 205 (picker lists `crk-farm · 13 actions`, loading it swaps the live config and draws thirteen rows).

## 1.49.0 — 2026-12-16

### Added

- **`--report-html` CLI flag** — `python -m crkwraith --report-html --home <dir>` prints the standalone HTML report (same page as `GET /api/report?format=html` and the dashboard button) and exits 0, so a scheduled job can `> report.html` without starting the server. `--report` (markdown) and `--report-json` are unchanged.

### Tests

- 436 → 437 unit tests (+1 in `tests/test_report.py`: the flag prints a `<!doctype html>` page, dark data-theme and the report title); `tools/ui_check.py` stays at 203.

## 1.48.1 — 2026-12-16

### Added

- **Run comparison** — the Routine card shows `vs previous run` under the history summary with four flat cells (time, taps, failures, recoveries), each with the previous → latest value and a signed delta, toned good/bad/same (lower is better). Hidden with fewer than two runs. New pure `compare_latest_runs()` in `crkwraith/report.py` and `GET /api/history/compare`.
- **Template health line** — under the live preview the dashboard shows `template health` without capturing a frame: stored vs referenced templates, missing referenced names, unused stored names and duplicate PNG content grouped by SHA-256. Tone bad when something is missing or duplicated. New pure `crkwraith/health.py` and `GET /api/templates/health`.

### Tests

- 430 → 436 unit tests (+2 compare in `tests/test_report.py`, +3 in `tests/test_health.py`, +1 endpoint in `tests/test_server.py`); `tools/ui_check.py` 201 → 203 (compare endpoint/panel and template health line).

## 1.48.0 — 2026-12-16

### Added

- **HTML report** — `GET /api/report?format=html` (also `htm`, case-insensitive) returns a standalone `crk-report-<stamp>.html` (`text/html`, `no-store`) rendered by `crkwraith/report_html.py`: dark by default, a `theme: dark/light` button, an `accent` button cycling amber → teal → lime → sky → rose → **rgb** (a CSS `@keyframes accent` animation that `prefers-reduced-motion` freezes, choice kept in `localStorage`), a **what's new** button showing the bundled changelog bullets, five summary cards, then Engine / Actions / Schedule / Config / History tables with every value HTML-escaped. No remote assets and no network. The Log card has a **report html** button (`#btnReportHtml`) that downloads it.

### Tests

- 428 → 430 unit tests (+2 in `tests/test_report.py`: page shape, dark default, accent cycle, escaping, schedule line and no `http(s)://` anywhere; the endpoint's headers, filename and json default); `tools/ui_check.py` 195 → 198 (button present, stamped `.html` download, dark page with the accent switch).

## 1.47.0 — 2026-12-16

### Added

- **Release workflow** — `.github/workflows/release.yml` runs on `v*.*.*` tags: it refuses a tag that disagrees with `crkwraith/__init__.py`, builds `crk-wraith-<version>.zip` (`crkwraith/`, `web/`, `presets/`, `docs/`, `tools/`, `run.py`, the three launchers, `requirements.txt`, `pyproject.toml`, `README.md`, `CHANGELOG.md`, `LICENSE` — 71 files, ~1.2 MB), cuts the release notes from that version's CHANGELOG section, and publishes with `gh release create` + `gh release view` (permission `contents: write`). Because the dashboard update check reads `releases/latest`, tagging a new version now makes the update pill light up for older copies.

### Tests

- 425 → 428 unit tests (+3 in `tests/test_release.py`: tag trigger, write permission and the create/view calls; the zip member list covers the runnable app; the current version has a CHANGELOG section); `tools/ui_check.py` stays at 195.

## 1.46.0 — 2026-12-16

### Added

- **`auto_restart_max` cap** — new config key (`0` = unlimited, clamped 0–1000). When the automatic restarts already used up the cap, `Engine._restart_after` logs `stopping — auto-restart limit reached (N)`, sets `stop_reason = "auto-restart limit reached (N)"` and lets the run end, so a stop condition that keeps coming back cannot spin the loop forever; the stop frame and the `stopped` webhook still fire with that reason. Settings has a **Max restarts** field (`#cfgAutoRestartMax`, 0–1000) beside the restart wait.

### Tests

- 423 → 425 unit tests (+1 in `tests/test_engine.py`: a stop-template loop ends after exactly two restarts with the limit reason in the log and on the stats; +1 in `tests/test_config.py`: clamp, missing-key default and JSON round trip); `tools/ui_check.py` 193 → 195 (field starts at 0 in a 0–1000 input; saving 4 stores `auto_restart_max: 4`).

## 1.45.0 — 2026-12-16

### Added

- **`started` webhook event** — `WEBHOOK_EVENTS` is now `started, stopped, failure_limit, auto_restart`; the new `started` event is opt-in (`DEFAULT_WEBHOOK_EVENTS` keeps the three end-of-run events, so existing configs and fresh defaults behave exactly as before). `Engine.start` emits it once with reason `live run` / `dry run` before the loop thread spins up, so a subscribed hook hears about the run the moment it begins. Settings → Webhook events has a `started` toggle (`#cfgWebhookStarted`).

### Tests

- 422 → 423 unit tests (+1 in `tests/test_webhook.py`: `started` is opt-in, canonical order with the other events, fires once with the dry flag; the stopped/failure-limit/auto-restart tests now pin the leading `started` row); `tools/ui_check.py` stays at 193 checks (the three end-of-run events start checked and `started` stays off; saving with it on stores `["started", "stopped", "failure_limit"]`).

## 1.44.0 — 2026-12-16

### Added

- **Schedule days** — new config key `schedule_days` (ISO weekdays, default `1234567`, cleaned to sorted unique digits; blank or garbage means every day). The scheduler only fires on a picked weekday: `scheduler.day_allowed` gates `in_window`, `next_eligible_at` scans up to 8 days to the next allowed day, `GET /api/state` → `schedule` now reports `days` and `day_allowed`, and the Routine line says `days 123456 · off day · next in …`. Settings has a row of seven chips (`#scheduleDays .day-chip`, Mo…Su) that toggle the mask; the last picked day cannot be turned off (toast `keep at least one schedule day`).

### Tests

- 419 → 422 unit tests (+2 in `tests/test_schedule.py`: weekday mask on `day_allowed`/`in_window`, off-day tick never fires and re-arms, allowed day fires; +1 in `tests/test_config.py`: `schedule_days` normalization and round trip; the snapshot defaults test now pins `days` and `day_allowed`); `tools/ui_check.py` 191 → 193 (seven chips start on; turning Sunday off leaves six and saves `123456`).

## 1.43.0 — 2026-12-16

### Added

- **Template thumbnails in the actions editor** — each row now shows a 26 px crop of the action's template beside the picker (`.a-thumb` drawn from `GET /api/templates/<name>`), and a red **?** when the action points at a template that no longer exists; changing the picker rebuilds the cell so the thumb follows immediately (nothing saved until Save).

### Tests

- 419 unit tests unchanged; `tools/ui_check.py` 189 → 191 (every row has a thumb and none is flagged missing; the thumb draws a template URL).

## 1.42.0 — 2026-12-16

### Added

- **Restore zip** — `POST /api/restore` takes the raw backup bytes (`application/zip`) and applies them: the config goes through `set_config` (validated, 400 with the reason when bad, live config untouched), every `templates/*.png` is re-saved through `save_png` (unreadable images skipped), `reports/runs.jsonl` is merged by `Engine.merge_history` (same start/end never repeats, oldest-first, trimmed to `HISTORY_FILE_MAX`), and `reports/schedule.json` restores the max-runs counter through `set_scheduled_runs`. Any entry outside `config/`, `templates/`, `reports/` or a body that is not a zip is a 400 (`not a CRK Wraith backup zip`). The save bar has a **restore zip** button (`#btnRestore`) that uploads the picked file and toasts what landed.

### Tests

- 416 → 419 unit tests (+2 in `tests/test_server.py`: full restore, idempotent second restore, empty/garbage/foreign zips, bad config keeps the live one; +1 in `tests/test_engine.py`: `merge_history` dedupe, order, file rewrite and 200-row cap); `tools/ui_check.py` 187 → 189 (delete a template, restore the zip, template is back).

## 1.41.0 — 2026-12-16

### Added

- **Backup zip** — `GET /api/backup` streams `crk-wraith-backup-YYYYMMDD-HHMMSS.zip` (`Cache-Control: no-store`) holding `config/crk_config.json` (live config), every template PNG under `templates/`, and `reports/runs.jsonl` + `reports/schedule.json` when present. The config save bar has a **backup zip** button (`#btnBackup`) that triggers the download and toasts.

### Tests

- 415 → 416 unit tests (+1 in `tests/test_server.py`: zip headers, config, template, history and schedule entries); `tools/ui_check.py` 186 → 187 (the button downloads a zip that carries the config and at least one template).

## 1.40.0 — 2026-12-16

### Added

- **History summary** — the Routine card draws a flat summary grid above the finished-run rows: runs, clean percent, average time, average taps, total failures, total recoveries and the top stop reason. `GET /api/history/summary` returns the same aggregate.
- **History CSV/JSON export** — **export csv** and **export json** buttons on the finished-runs header download every finished run (newest first) with the stamped `crk-history-<stamp>.csv` / `.json` names; CSV quotes fields per RFC style, JSON carries `{runs, summary}`. Backed by `GET /api/history/export?format=csv|json`.

### Tests

- 415 unit tests (+2: summary/CSV aggregation and quoting; `/api/history/summary` and `/api/history/export` shape, headers and default format); `tools/ui_check.py` 186 checks include the grid and CSV/JSON downloads.

## 1.39.0 — 2026-12-16

### Added

- **Duplicate action** — every actions-editor row now has a **⧉** button that clones the action (all settings, gate, hold, roi, offset) right below the original with a unique name (`<name>-copy`, then `-copy-2`, …) and toasts `duplicated <name> → <copy>`; nothing is saved until Save like any other edit.

### Tests

- 413 unit tests unchanged; `tools/ui_check.py` 176 → 178 (duplicate appends a copy with the same template right beneath, deleting it leaves the original in place).

## 1.38.0 — 2026-12-16

### Added

- **Stop frame reason** — `save_stop_frame` writes a `<name>.json` sidecar next to the PNG with the stop reason (`{"reason": …}`, best effort); `GET /api/report/frames`, the report `stop_frames` array and the dashboard thumbnail now carry and show it (`stop reason: stop template matched (…)`). Pruning and clearing remove the sidecar with the PNG; frames saved without a reason simply have no sidecar.

### Tests

- 413 unit tests (+1 in `tests/test_frames.py`: sidecar writes, list carries the reason, pruning and clearing remove it); `tools/ui_check.py` 175 → 176 (the routine thumbnail shows the stop reason under the file name).

## 1.37.0 — 2026-12-16

### Added

- **Silent launcher** — `start-hidden.vbs`: double-click and nothing flashes on screen. It runs `.venv\Scripts\pythonw.exe -m crkwraith` with window style 0 (no console), sets the working folder to the repo and forwards any arguments (e.g. `--demo`); when the venv does not exist yet it runs `start.ps1` once in a hidden PowerShell window so the venv and dependencies are created headless. It never pauses.

### Tests

- 412 unit tests (+1 in `tests/test_launchers.py`: the three launchers exist, the silent one uses `pythonw`, `window style 0`, forwards arguments and never calls `pause`).

## 1.36.0 — 2026-12-16

### Added

- **Themes panel** — the topbar gains a **themes** button that opens a panel of six swatches: amber (the default dark shell), teal, lime, sky, rose and rgb. Named accents swap only the accent variables (`data-accent` on the root, same dark surfaces); rgb keeps the animated hue skin (`data-theme="rgb"`, reduced-motion leaves it still). The choice persists in `localStorage` (`crk-theme`), the rgb chip still toggles back to the last named accent, and the amber swatch restores the default.

### Tests

- 411 unit tests unchanged; `tools/ui_check.py` 167 → 175 (panel lists six swatches, teal swaps the accent colour and survives a reload, rgb swatch and rgb toggle hand over, amber restores dark).

## 1.35.0 — 2026-12-16

### Added

- **Per-action hold (`hold_ms`)** — every action now has its own `hold_ms` (0..3000, default 0 = use the global `tap_hold_ms`): at fire time the engine long-presses with `action.hold_ms or cfg.tap_hold_ms`, so one button can need a press-and-hold while the rest keep tapping. Actions editor gains a **hold ms** column (16 columns, 0-3000, new rows start at 0); `GET /api/report` action rows carry `hold_ms`.

### Tests

- 411 unit tests (+2: `hold_ms` clamps 0..3000 and round-trips, and an action hold overrides the global tap hold in the engine); `tools/ui_check.py` 165 → 167 (new row starts at hold 0 in a 0-3000 input, the hold column saves 600 to the config, header shows 16 columns with `hold ms`).

## 1.34.0 — 2026-12-16

### Fixed

- **Routine card overflow at 1280** — the **clear frames** button pushed the control view 30 px past the viewport at 1280x800; `.routine-frame` now wraps (`flex-wrap: wrap`), its middle block takes the free space with `min-width: 0`, and the button keeps its own box (`flex: none`), so the button drops to a second line instead of widening the page.

### Tests

- 409 unit tests unchanged; `tools/ui_check.py` 155 → 165 (no horizontal overflow and no card or button off screen at 1920x1080, 1366x768, 1280x800 and 1024x768; the routine dashboard at 1280x800 keeps `#btnClearFrames` on screen).

### Tooling

- `tools/render_dashboard.py` now renders three sizes (1920x1080, 1366x768, 1280x800) and fails on any horizontal overflow.

## 1.33.0 — 2026-12-16

### Added

- **Tap hold (`tap_hold_ms`)** — 0..3000 ms, default 0. Above 0 the engine taps through `AdbDevice.press(x, y, ms)`, which runs `input swipe x y x y ms` in place (a zero-distance swipe; `input tap` cannot hold), so buttons that want a press-and-hold work. Devices without `press` (demo, routine, test fakes) fall back to a plain tap. Coordinates clamp to the screen like `tap`; a failed hold raises `hold (x, y, N ms) failed: …`. Settings → **Tap hold (ms · 0 = tap, up to 3000)**.

### Tests

- 409 unit tests (+5: `press` builds the zero-distance swipe and clamps its coordinates, `press` error names the point and hold, the hub routes to `press` only with a hold and falls back otherwise, the engine fires holds at 250 ms with no plain taps, and `tap_hold_ms` clamps 0..3000); `tools/ui_check.py` 154 → 155 (the field saves 250 and comes back).

## 1.32.0 — 2026-12-15

### Added

- **Stop frame retention setting** — `stop_frame_keep` (1..50, default 10) decides how many `reports/stop-*.png` files are kept: saving a frame prunes to that count, `GET /api/report/frames` lists only that many, and `STOP_FRAMES_MAX` becomes the 50-frame ceiling. Settings → **Stop frames kept (1-50)** edits it; the field saves, reloads and clamps out-of-range values.

### Tests

- 404 unit tests (+2: `stop_frame_keep` clamps 1..50, and setting it to 3 prunes and lists three frames); `tools/ui_check.py` 153 → 154 (the field defaults to 10, saves 3 and comes back with 3).

## 1.31.0 — 2026-12-15

### Added

- **Max-runs counter on disk** — the automatic-run counter now lives in `reports/schedule.json` (`{"runs_done": N}`): it is written when the schedule arms, on every automatic start and when the schedule is switched off, and read back when `AppState` starts. A schedule capped at N runs therefore stays capped after a restart instead of starting a fresh batch. An unreadable counter file logs `schedule counter unreadable (…)` and falls back to zero; a failed write logs `schedule counter not saved (…)` and never blocks the run.

### Tests

- 402 unit tests (+2 in `tests/test_schedule.py`: the counter is read back and the cap holds across a restart; a corrupt counter file falls back to zero with a log line).

## 1.30.0 — 2026-12-16

### Added

- **Four new blocker scenes in the synthetic device** — `maintenance` (OK), `update` (UPDATE), `login` (LOG IN) and `tutorial` (SKIP) join `disconnect`, `popup`, `mail` and `battle`. Every trap button returns to `resume_scene`, and the demo renders a distinct banner for each.
- **State-detected blockers in presets** — `crk-farm.json` adds `update` and `login` actions (and `skip` now waits for the button to leave); `crk-daily.json` adds `update`, `login` and `skip`. Known blocker scenes are cleared by template detection before blind recovery is needed; a matching template stays in `require_gone` so the scene cannot double-tap.
- **Recovery diagnostics** — `EngineStats.recovery_log` keeps the last 8 blind recovery attempts with `at`, `x`, `y`, `attempt`, `backoff_ms`, `stuck_ticks` and `resolved`. When a real action fires after recovery taps, open rows flip to `resolved: true` and the log prints `stuck recovery worked after N tap(s)`. `GET /api/state` exposes the same `recovery_log`; the dashboard Engine card adds a `recoveries` row (`N · last (x, y) · worked / no change`, or `none`).
- **MuMu pending doc** — `docs/MUMU_PENDING.md` names exactly what synthetic tests cannot prove for real MuMu: ADB connection/port, captured templates at the emulator resolution, coordinates, foreground package and live game verification.

### Changed

- `tools/stuck_check.py` now runs a mixed sequence: popup (blind recovery), maintenance (`ok` action), disconnect (blind recovery) and login (`login` action), asserting the recovery log resolves and the round reaches confirm. CI still runs it under `Stuck recovery proof`.

### Tests

- 400 unit tests (+1 in `tests/test_recovery_scenes.py`: four state-detected scenes cleared by configured actions without blind recovery; recovery_log resolved/unresolved and `stuck recovery worked` assertions added). Preset tests updated for the new actions.

## 1.29.0 — 2026-12-15

### Added

- **Clear history** — `DELETE /api/history` forgets the finished-run history in memory and deletes `reports/runs.jsonl`, answering `{removed, count: 0}`; the Routine card's **finished runs** header gains a **clear history** button that calls it, toasts `run history cleared (N)` or `no finished runs to clear`, and repaints the list to `no finished runs yet`. The log prints `run history cleared (N)`. A failed unlink logs `run history not cleared (…)` and the in-memory list still clears.

### Tests

- 399 unit tests (+2 in `tests/test_engine.py`: engine `clear_history` deletes the file and a restart loads nothing, the DELETE endpoint clears memory and disk); `tools/ui_check.py` 150 → 152 (button empties the list, deletes the file, toasts the count).

## 1.28.0 — 2026-12-15

### Added

- **Clear stop frames** — `DELETE /api/report/frames` deletes every saved `reports/stop-*.png` and answers `{removed, count: 0}`; the Routine card gains a **clear frames** button next to the thumbnail that calls it, toasts `stop frames cleared (N)` or `no stop frames to clear` and hides the thumbnail once the list is empty. The log prints `stop frames cleared (N)`.

### Tests

- 397 unit tests (+1 in `tests/test_frames.py`: the DELETE endpoint clears every PNG, then latest is 404 and the log names the count); `tools/ui_check.py` 148 → 150 (button deletes the frames, toast and thumbnail follow).

## 1.27.0 — 2026-12-15

### Added

- **Report history table** — `/api/report` now carries `history`: the newest ten finished runs, each reduced to `duration_s`, `taps`, `ticks`, `failures`, `stop_reason` and `dry` (timestamps dropped). The markdown sheet renders a `## History` table (`stop reason`, `duration (s)`, `taps`, `ticks`, `failures`, `dry`) before `## Schedule`, or `No finished runs recorded yet.` when the history is empty. With the persisted `runs.jsonl` this makes `--report` show the last runs of a home folder.

### Tests

- 396 unit tests (+2 in `tests/test_report.py`: history table caps at ten newest with the row shape, empty history note and the `dry` column).

## 1.26.0 — 2026-12-15

### Added

- **Headless report from the CLI** — `python -m crkwraith --report --home <dir>` prints the run report markdown for that home folder (config, actions, schedule, today, the persisted `reports/runs.jsonl` history, templates, stop frames) and exits 0 without starting the dashboard or a run; `--report-json` prints the same report as JSON. The engine is built without a device so the history file loads; the scheduler thread is stopped before the snapshot.

### Tests

- 394 unit tests (+3 in `tests/test_report.py`: markdown report, JSON report, report reading a persisted `runs.jsonl` row into history and today).

## 1.25.0 — 2026-12-15

### Added

- **Run history on disk** — finished runs are appended to `reports/runs.jsonl` (one compact JSON line per run, same fields as the history card) and the newest 20 are loaded back when the engine starts, so the finished-run history, the routine card and the `today{runs, taps, failures}` strip now survive a restart. Malformed lines are skipped; the file is trimmed to the newest 200 lines when it grows past that; a file that cannot be written logs `run history not saved (…)` and never stops the run.

### Tests

- 391 unit tests (+3 in `tests/test_engine.py`: history survives an engine restart, bad lines are skipped and the file is capped, today's counters survive an AppState restart).

## 1.24.0 — 2026-12-15

### Added

- **Report scheduler and today blocks** — `GET /api/report` now carries `schedule{enabled, every_min, window_start, window_end, in_window, next_run_at, next_run_in_s, runs_done, max_runs, cap_reached}` and `today{date, runs, taps, failures}` from the dashboard snapshot, so the downloaded sheet answers what the scheduler did and what the day looks like. The markdown sheet gains `## Schedule` (`enabled`, `every`, `window` as `HH:MM-HH:MM` or `any time`, `runs done`, `max runs`, `cap reached`, `next run`) and `## Today` (`date`, `runs`, `taps`, `failures`) tables before `## Stop frames`.

### Tests

- 388 unit tests (+2 in `tests/test_report.py`: schedule/today carried and rendered, and the empty-snapshot defaults to `any time` / `-`).

## 1.23.0 — 2026-12-15

### Added

- **Max scheduled runs** — `schedule_max_runs` (0..10000, default 0 = unlimited): the auto routine scheduler counts the automatic runs it starts since the schedule was armed and stops arming once the count reaches the cap. `/api/state` `schedule` gains `runs_done`, `max_runs` and `cap_reached`; the Routine card row appends `· runs_done/max_runs` and reads `auto off · max runs reached · N/N` at the cap. The decoder log prints `schedule: max runs reached (N) — disarmed` once. Switching the schedule off resets the counter, so arming it again starts from zero. Settings → schedule has a **Max runs (0 = unlimited)** field.

### Tests

- 386 unit tests (new: `test_max_runs_disarms_the_schedule_after_the_cap`, `test_cap_resets_when_the_schedule_is_rearmed`); `tools/ui_check.py` 147 → 148 (the schedule row names the cap, the max-runs field saves and reloads).

## 1.22.0 — 2026-12-15

### Added

- **Delete warning in the dashboard** — deleting a template whose PNG an action, a gate or the stop template still points at now toasts `removed <name>.png — still used by action …; gate of …; stop template` as a warning instead of a silent success; an unreferenced delete keeps the plain `removed <name>.png` toast.

### Tests

- 384 unchanged; `tools/ui_check.py` 146 → 147 (deleting a referenced template raises a warn toast naming the reference).

## 1.21.0 — 2026-12-15

### Added

- **Template references on delete** — `AppState.template_references(name)` lists the actions whose `template`, the actions whose `gate_template` and the `stop_template` that point at a slug; `delete_template(name)` returns `{"deleted": name, "references": {actions, gates, stop}}` (the server's `DELETE /api/templates/{name}` now passes it through) and logs `template removed: <slug>.png — still referenced by ...` at warn level when anything dangles, or the plain info line when nothing does.

### Tests

- 382 → 384 (+2). Per file: adb 20, changelog 11, config 81, doctor 28, engine 85, frames 9, matcher 19, presets 6, probe 12, profiles 30 (+2), recovery_scenes 8, report 11, routine 14, schedule 11, server 19, templates 11, webhook 9 = 384. New coverage: delete reports actions/gates/stop references and logs the warn line naming them, and a delete with no references keeps the plain `template removed: <name>.png` line.

## 1.20.0 — 2026-12-15

### Added

- **Per-action cooldown jitter** — `ActionSpec.cooldown_jitter_pct` (`crkwraith/config.py`, int `0..100`, default `0`; `to_json`; `from_json` via `_as_int_default`). After each fire the engine picks the wait that fire will take as `cooldown_ms * (1 ± pct/100)` with the engine's own RNG (`Engine._next_cooldown`, stored in `_cooldown_for` and cleared with `_fired` on reset, epoch change and auto-restart), so repeated taps are not a fixed metronome. `0` keeps the exact `cooldown_ms`. Actions table gains a `±%` column (`.a-jit`, 0–100, `#btnAddAction` default `0`).

### Tests

- 379 → 382 (+3). Per file: adb 20, changelog 11, config 81 (+1), doctor 28, engine 85 (+2), frames 9, matcher 19, presets 6, probe 12, profiles 28, recovery_scenes 8, report 11, routine 14, schedule 11, server 19, templates 11, webhook 9 = 382. New coverage: `cooldown_jitter_pct` default/null/numeric string/clamp 0..100/round-trip/disk (config); `_next_cooldown` inside `cooldown_ms * (1 ± pct)`, `0` exact, and real fire gaps inside the jitter window (engine). `tools/ui_check.py` 143 → 146 (`±%` header after `cooldown ms` with `settle ms` after it, new row 0 in a 0–100 input, the input saves `cooldown_jitter_pct: 25`).

## 1.19.0 — 2026-12-15

### Added

- **Recovery backoff** — `Config.recover_wait_ms` (0–30 000, default 0 = off) and `Config.recover_wait_max_ms` (0–120 000, default 8000, never below the base). Before each stuck-recovery tap the engine waits `min(max, base * 2 ** consecutive_recoveries)`; the step resets when a real action fires and the wait is sliced so manual Stop or a config swap cuts it short. Logs `stuck recovery · backoff Nms (attempt K)` before the tap. Clamps, JSON round-trip and `crk-daily.json` (300 ms base, 6000 ms cap) included; `#cfgRecoverWait` / `#cfgRecoverWaitMax` added to Settings.
- **Demo scenes** — `DemoDevice` adds `disconnect` (retry button), `popup` (close corner), `mail` (claim all / close) and `battle` (no buttons); any trap-scene button returns to `resume_scene`. They render and tap headlessly for tests and proofs.
- **Stuck recovery proof** — `tools/stuck_check.py` (CI `test` job) builds templates from the demo, runs popup + disconnect traps end-to-end with the real engine, then proves the exhausted path stops cleanly. `tests/test_recovery_scenes.py` (+8 tests) covers scene taps, `resume_scene`, backoff config defaults/round-trip/clamps, doubling/cap/exhaustion, trap recovery with reset, quiet battle, Stop cutting a 5 s backoff and mail template isolation. `tools/ui_check.py` 141 → 143 checks (backoff fields default, save and clear).

### Pending on real MuMu

- ADB connection, templates captured from the live game and a real run to confirm the popup/disconnect close points. Everything above is verified only on the synthetic device.

## 1.18.0 — 2026-12-15

### Added

- **Routine scheduler** — `Config.schedule_enabled` (default false), `schedule_every_min` (5–1440, default 60) and optional `schedule_window_start` / `schedule_window_end` (`HH:MM`, both ends or neither, start != end; past-midnight windows wrap, half-open). `crkwraith/scheduler.py` holds the pure clock helpers (`parse_hhmm`, `in_window`, `seconds_to_window`, `next_eligible_at`). `AppState.scheduler_start()` runs the `crk-scheduler` daemon thread (0.25 s tick, started from the FastAPI lifespan) over `AppState.schedule_tick(now)`, which calls `engine_run_routine()` when the schedule is armed, the engine is idle and the clock is inside the window. Enabling arms a run due now when idle; a running loop arms the next run a full interval after it ends; manual **Stop** resets the timer to a full interval from now. A routine that cannot start (no stop template, missing templates, already running) is logged once and retried after 30 s. `/api/state` exposes `schedule{enabled, every_min, window_start, window_end, in_window, next_run_at, next_run_in_s}`. The Routine card adds an **auto** toggle (`#routineAuto`, saves `schedule_enabled` through `/api/config`) and a row (`#routineSchedule`: `auto off` / `auto every N min · window HH:MM–HH:MM · next mm:ss` / `running now` / `window opens in mm:ss`). Settings grid adds `#cfgScheduleEnabled`, `#cfgScheduleEvery`, `#cfgScheduleStart`, `#cfgScheduleEnd`.
- **Webhook notifications** — `Config.webhook_url` (http/https with host, blank = off, max 2048 chars) and `Config.webhook_events` (subset of `stopped`, `failure_limit`, `auto_restart`; canonical order, deduped; missing/null = all three; unknown names raise). `crkwraith/webhook.py`: `webhook_payload(event, reason, taps, runtime_s, dry)` builds `{content, event, reason, taps, runtime_s, dry}` with the Discord-compatible `content` line `crk-wraith · [dry run · ]<event> — <reason>` (cap 1800); `post_webhook(url, payload, timeout=3.0)` POSTs JSON once and returns `(ok, detail)` without raising; `WebhookNotifier.notify(...)` delivers off the engine thread, skips unsubscribed events, logs `webhook sent · <event>` on success and `webhook failed · <event> · <detail>` once per event/reason; `WebhookNotifier.test(url)` validates and POSTs `{event: "test"}` synchronously. `Engine` takes `on_event(event, reason, taps, runtime_s, dry)`: a natural stop sends `stopped` (`failure_limit` when `stop_kind == failure_limit`), an auto-restart sends `auto_restart` and no `stopped`, manual Stop sends nothing. Settings grid adds `#cfgWebhookUrl`, event toggles `#cfgWebhookStopped` / `#cfgWebhookFailureLimit` / `#cfgWebhookAutoRestart`, and **send test** (`#btnWebhookTest`, `#webhookTestOut`) posting the draft URL to `POST /api/webhook/test` (body `{url?}`; blank uses the saved URL) with `webhook test ok` / `webhook test failed: …` toasts; the route always answers 200 with `{ok, detail, url, status}`.
- **Stop-frame snapshot** — `Config.save_stop_frame` (default true): on a natural stop the engine passes its last colour capture to `on_stop_frame(frame, reason)`; `AppState.save_stop_frame(frame, reason, now)` writes `reports/stop-<YYYYMMDD-HHMMSS-mmm>.png` atomically (`-2`, `-3` suffix on the same ms), prunes to the newest 10 and logs `stop frame saved: <name> — <reason>`. Manual Stop saves nothing. `GET /api/report/frames` lists `{frames: [{name, url, bytes, saved_at}], count, latest}` newest first; `GET /api/report/frames/latest` returns the newest PNG (404 when none); `GET /api/report/frames/{name}` serves a name-checked PNG. `/api/state` carries `stop_frames`; the report JSON and markdown sheet (row `last stop frame`, section `## Stop frames`) list them; the Routine card shows the `last stop frame` thumbnail (`#routineFrame`, `#stopFrameThumb`, `#stopFrameName`). Settings grid adds `#cfgSaveStopFrame`.
- **Today strip** — `AppState._today_summary()` sums the local day from `engine.history()` (runs ended today) plus the live run when the engine is running and started today; a finished run is not counted twice and a run that began yesterday does not leak into today. `/api/state` exposes `today{date, runs, taps, failures}`; the header shows `#todayRuns`, `#todayTaps`, `#todayFailures`.
- **Daily preset** — `presets/crk-daily.json`: schedule on (60 min, 08:00–23:00), webhook placeholder URL with all three events, stop frame on, `max_failures` 5, `recover_taps` `1120,640` then `1090,620`, `quiet_template` battle, `recover_max` 2, `max_runtime_s` 600, same eight template names as the farm preset. Replace the placeholder URL before use.

### Fixed

- `save_stop_frame` and `schedule_enabled` normalise through `_as_bool` so `"false"` / `"0"` strings in JSON do not flip on; the markdown report keeps every existing section and appends `## Stop frames`.

### Tests

- 335 → 371 (+36), sixteen files: adb 20, changelog 11, config 80 (+6), doctor 28, engine 83, frames 9 (new), matcher 19, presets 6 (+1), probe 12, profiles 28, report 11, routine 14, schedule 11 (new), server 19, templates 11, webhook 9 (new).
- `tests/test_schedule.py` (11): clock helpers (day, overnight, half-open, `seconds_to_window`, `next_eligible_at`), fake-clock state machine (due now -> running -> interval after finish -> second run, off clears timer, Stop resets interval, window holds overdue run until it opens, window blocks outside hours, blocked routine retries in 30 s and warns once, enabling while running arms after it ends) and the real routine over HTTP (`PUT /api/config` toggle, scheduler starts routine, history archived, next run armed at 300 s, today 1 run / 19 taps, stop frame saved and served).
- `tests/test_webhook.py` (9): payload fields/cap, loopback HTTP stub delivery (path, headers, JSON, 200/500, refused connection), notifier subscription and log-once throttle, background delivery, `test()` validation, engine events for `stopped` / `failure_limit` / `auto_restart` (no `stopped` on auto-restart) plus the stop-frame callback, `POST /api/webhook/test` with saved URL fallback and failure replies, state wiring of configured events.
- `tests/test_frames.py` (9): PNG write, newest-10 prune, same-ms suffix, toggle off, None guard, frames/latest/by-name endpoints, safe-name checks, report JSON/markdown, routine stop saving one 1280x720 frame while manual Stop saves none, today summary (history + live run, yesterday excluded, midnight crossing), snapshot defaults.
- `tests/test_config.py` (+6) and `tests/test_presets.py` (+1): defaults, disk round-trip, clamps and string booleans, window validation, webhook URL/events validation, legacy defaults; daily preset fields and shared template names.
- `tools/ui_check.py` 120 → 141 checks: lowercase labels for the new rows, today strip cells and live counts, schedule row + **auto** toggle saving `schedule_enabled` off, schedule/window/webhook fields saving and returning, **send test** ok/failed toasts and status lines, stop-frame thumbnail, frames list/latest PNG, settings reset.


## 1.17.0 — 2026-12-15

### Added

- **Retry cap** — `Config.max_failures` (0–10 000, default 0 = unlimited): after this many consecutive failed ticks the loop stops with `failure limit reached (N failed ticks)` and `stop_kind: failure_limit`; with `auto_restart` on, the fresh run starts instead. A successful reconnect resets the streak, and the last failure does not sit out the backoff.
- **Recovery sequence** — `Config.recover_taps` (up to 4 points, `"x,y"` strings or `[x, y]`): each stuck recovery taps the next point in order, wrapping around, so one popup can try a corner then a second close button before the budget (`recover_max`) runs out. `recover_tap` still works alone and loses only when a sequence is set.
- **Per-action settle** — `ActionSpec.settle_ms` (0–10 000, default 0): overrides the global `post_tap_ms` for that action's tap, so a slow scene gets a longer wait without slowing the rest. 0 keeps the global settle.
- **Stop kind** — `EngineStats.to_json()["stop_kind"]` classifies the stop into `stop_template`, `idle_limit`, `max_runtime`, `stuck_exhausted`, `failure_limit`, `manual`, `other` or empty (never stopped). A finished run with failures is now archived in `history` even when it made no tick.
- **Check templates** — `GET /api/templates/check` scores every saved template PNG on the current frame (best score, ok against `confidence`, predicted point, sorted best first), through the same scaling and grayscale path as the engine. Control → Live screen → **check templates** shows a flat panel with a bar, score and `ok` / `below` pill per template. No taps, nothing saved; 400 with no device, 502 on adb.
- **Dashboard** — Routine card adds **scene timing** bars (average gap in ms between steps per action, from `recent`); run history rows show recoveries (`N rec`); Log card adds lowercase kind filters (`all` / `info` / `tap` / `warn` / `error`) that hide the other lines; settings expose `max failures`, `recovery sequence` and an action `settle ms` column.

### Tests

- 320 → 335 (+15), thirteen files. Per file: adb 20, changelog 11, config 74 (+3), doctor 28, engine 83 (+6), matcher 19, presets 5, probe 12 (+3), profiles 28, report 11, routine 14, server 19 (+3), templates 11. New coverage: settle/max_failures/recover_taps round-trips, clamps and rejects; stop_kind buckets; failure limit stop and auto-restart; recovery rotation; per-action settle override and fallback; check_templates sorting, threshold, grayscale and empty store; `/api/templates/check` with and without device/templates; config round-trip of the new fields. `tools/routine_check.py` prints 27 proof points (adds stop kind, per-scene timing and limits). `tools/ui_check.py` 102 → 120: settle column, max failures + recovery sequence save/clear, check templates panel, scene timing bars, stop kind, log filters.

## 1.16.0 — 2026-12-15

### Added

- **Per-action cooldown jitter** — `ActionSpec.cooldown_jitter_pct` (`crkwraith/config.py`, int `0..100`, default `0`; `to_json`; `from_json` via `_as_int_default`). After each fire the engine picks the cooldown that fire will wait as `cooldown_ms * (1 ± pct/100)` with the engine's own RNG (`Engine._next_cooldown`, stored in `_cooldown_for` and cleared with `_fired` on reset, epoch change and auto-restart), so the gap between repeats is not a fixed metronome. `0` keeps the exact `cooldown_ms`.

### Fixed

- Cooldown jitter is chosen once per fire and remembered for the wait after it (not re-rolled per tick), and clears with `_fired` on reset, epoch change and auto-restart.

### Tests

- 309 → 312 (+3). Per file: adb 20, changelog 11, config 69 (+1), doctor 28, engine 76 (+2), matcher 19, presets 5, probe 9, profiles 28, report 11, routine 9, server 16, templates 11 = 312. New coverage: `cooldown_jitter_pct` default/null/numeric string/clamp 0..100/round-trip/disk (config); `_next_cooldown` stays inside `cooldown_ms * (1 ± pct)` and actually varies, `0` returns the exact base, and real fire gaps stay inside the jitter window (engine). `tools/ui_check.py` 87 → 90 (the `±%` header sits after `cooldown ms`, the new row starts at 0 in a 0–100 input, the input saves `cooldown_jitter_pct: 25`).
- **Stuck recovery** — `Config.stuck_after_ticks` (0–1000, default 0 = off), `recover_max` (0–100, default 3) and `recover_tap` (`[x, y]`, `"x,y"` or null, parsed by `parse_point`). After N consecutive idle ticks with no match the engine taps the blind point, logs `stuck-recovery · tap (x, y)`, bumps `stats.recoveries` and adds a `stuck-recovery` step to the timeline; once the budget is spent it stops with `stuck recovery exhausted (N taps)` instead of tapping forever. Dry runs count the recovery without tapping.
- **Quiet template** — `Config.quiet_template` (slug or `""`): an expected idle screen (a battle in progress) that holds off stuck recovery and joins `engine.missing` when its PNG is absent.
- **Routine card** — Control column: **run routine once** (`POST /api/routine/run`), a live step timeline (last 12 fires with the per-step gap in ms), the stop reason and the finished-run history (last 20 runs: time, duration, taps, failures, stop reason). `AppState.engine_run_routine()` resets the scene when the device exposes `reset_scene()` and fails closed with a clear 400 for no stop template, no enabled actions or missing templates.
- **Step timeline and run history** — `EngineStats.recoveries`, `ended_at` and `recent` (12 entries: action, at, score, taps, dry, gap_ms); `Engine.history()` archives finished runs (20 max) with duration, counters and stop reason; `/api/state` carries `engine.recent` and `engine.history`.
- **Routine scenes** — the synthetic routine now has eight scenes: the unknown event popup (closed by one bounded recovery tap) and the two-step mail popup (claim all, then close) join home, battle, ready, result, reward and empty. Two rounds = 19 taps, one recovery; `tools/routine_check.py` prints 25 proof points.

### Fixed

- The battle screen no longer trips stuck recovery: `quiet_template` marks it as expected idle.
- `recover_tap` accepts the same `"x,y"` string form as action taps and rejects malformed points with a clear ValueError.
- `POST /api/routine/run` refuses to start a loop that cannot end (missing stop template or template PNGs) instead of running until the timeout.

### Tests

- 309 → 320 (+11), thirteen test files. Per file: adb 20, changelog 11, config 71, doctor 28, engine 77, matcher 19, presets 5, probe 9, profiles 28, report 11, routine 14, server 16, templates 11 = 320. New coverage — config (+3): stuck recovery defaults/round-trip, clamps and bad points, quiet template sanitising. Engine (+3): bounded recovery with exhaustion and an archived run, quiet template holding recovery off, finished runs archived with recent gaps. Routine (9 → 14): popup + mail scene walk, two-round proof (19 taps, recovery, mail order, transitions, recent), recovery exhaustion, mail disabled, `/api/routine/run` twice plus its 400 guards. `tools/ui_check.py` 87 → 102: routine card, clear error on a non-routine setup, timeline with per-step timing, run history row, the full routine run twice (19 taps each) and no page errors.

## 1.15.0 — 2026-12-15

### Added

- **Auto-restart** — `Config.auto_restart` (bool, default `false`) and `Config.auto_restart_wait_s` (int, `0..3600`, default `0`) in `crkwraith/config.py` (`to_json`, `from_json` with `_as_bool` / `_as_int_default`). With `auto_restart` on, a stop condition (`max_runtime_s`, `idle_limit_ticks`) or a `stop_template` match no longer ends the run: `Engine._restart_after()` logs `auto-restart in <wait>s — <reason>`, waits on the stop event (Stop pressed during the delay still ends the run), then clears `stop_reason`, resets `started_at` (fresh uptime / `max_runtime_s`), bumps `_epoch` (cooldowns, streaks, `require_gone` waits and parked announcements clear) and logs `auto-restarted after <reason>`. Each restart pays one tick period before the next capture, clears cooldowns and `action_counts` (so `max_fires` caps re-arm), bumps `stats.restarts` (in the engine JSON) and throttles the log to the first restart and every 20th. Ticks and taps keep accumulating across restarts.

### Fixed

- `_restart_after(reason, cfg, streak=1)` pays one tick period after a restart (the callers `continue` past the end-of-tick wait), clears `_fired` and `action_counts` so a fresh run starts with cooldowns and `max_fires` caps re-armed, bumps `stats.restarts`, and throttles the log to the first restart and every 20th (`auto-restarted after <reason> (xN)`), with `restarts` in the engine JSON; `auto_restart_wait_s=None` normalises to 0; the `stopping —` line is only logged when auto-restart is off (the final `engine stopped — <reason>` still names the condition after a Stop during the wait). A manually paused run still ends on `max_runtime_s` instead of restarting.

### Tests

- 295 → 309 (+14), thirteen test files. Per file: adb 20, changelog 11, config 68, doctor 28, engine 74, matcher 19, presets 5, probe 9, profiles 28, report 11, routine 9, server 16, templates 11 = 309. New coverage — `tests/test_config.py` (+6): `auto_restart` / `auto_restart_wait_s` defaults and `to_json`, missing or null keys falling back to `false` / `0`, string booleans and numeric strings (`"true"`, `"1"`, `"false"`, `1`, `True` and `"garbage"` on the wait), `0..3600` clamp on both sides, JSON and disk round-trip, and a pre-1.15 config without the keys loading with auto-restart off. `tests/test_engine.py` (+8): idle-limit restart keeps the run alive and taps once the button returns, max-runtime restart resets `started_at` and uptime, stop-template restart logs and taps after the dialog clears, `stop()` during a 5 s wait returns in under a second keeping the stop reason, `auto_restart=False` regression guards for both stop sites, a restart pays one tick period (≤ 14 captures/s, no spin) and a restarted run re-arms `max_fires` (`taps >= 2`). `tools/ui_check.py` 82 → 87: the `#cfgAutoRestart` toggle exists and starts unchecked, `#cfgAutoRestartWait` starts at `0` with `min=0` / `max=3600` / `step=1`, toggle on + wait 15 + save writes `auto_restart: true` / `auto_restart_wait_s: 15`, the saved values round-trip back into the two inputs, and toggle off + `0` + save writes `false` / `0`.

## 1.14.0 — 2026-12-15

### Added

- **Per-action gate** — `ActionSpec.gate_template` (`crkwraith/config.py`, sanitised slug or `None`, in `to_json`, parsed with `raw.get("gate_template") or None`). The engine only fires the action while the gate template is visible: one `best_match` on the whole frame with the action's own `threshold` per gate template per tick (cached across actions that share a gate), and a closed gate discards the `require_gone` wait and the confirmation streak like a miss does. A gate whose PNG is missing fails closed and joins the `template missing` warning set and `engine.missing`. The gate match does not count as the action being matched, so an action behind a closed gate leaves the idle accounting untouched.

### Fixed

- Renaming a template now repoints `action.gate_template` as well as `action.template`/`stop_template`, in the live config and in saved profiles (rollback restores both); `doctor.check_templates` resolves gate references (`template refs` counts them); a whitespace-only `gate_template` normalises to `None` instead of raising; the gate cache is keyed by `(gate_template, threshold)` so two actions sharing a gate with different thresholds each get their own verdict; the run report carries `gate_template` (JSON) and a `gate` column (markdown); toasts carry `data-seq` so the dashboard check waits for the save's own toast instead of a fixed sleep.

### Tests

- 284 → 295 (+11), thirteen test files. Per file: adb 20, changelog 11, config 62, doctor 28, engine 66, matcher 19, presets 5, probe 9, profiles 28, report 11, routine 9, server 16, templates 11 = 295 (the routine line merged from origin stays at 9). New coverage — `tests/test_config.py` (+4): `gate_template` defaults / null / empty-string → `None`, slug normalisation, JSON and disk round-trip, legacy action without the key loading as `None`. `tests/test_engine.py` (+7): a visible gate lets the action fire, a closed gate blocks it until the gate appears mid-run, a missing gate PNG skips the action with one warning and `stats.missing`, a closed gate resets the confirmation streak (`confirm_ticks=2`, tap on the third capture), a flickering gate never fires, a closed gate counts as idle → idle stop with `idle_limit_ticks=3`, two actions sharing one gate both fire, and only the action whose gate is visible fires. `tools/ui_check.py` 75 → 82 (gate header present and right after `template`, a new row's select `(none)`, the select listing `(none)` plus the templates, clearing empties the row, saving writes `gate_template: "replay"`, clearing writes `null`, header count 12 → 13).

## 1.13.0 — 2026-12-15

### Added

- **Run report** — `crkwraith/report.py` (`build_report(snap, generated_at)` pure, `render_markdown(report)`), `AppState.report()` / `report_markdown()`, and `GET /api/report` (JSON) plus `GET /api/report?format=md` (markdown sheet as `text/markdown` with `Content-Disposition: attachment; filename="crk-report-<stamp>.md"`). The report carries the device, every engine number (state, uptime, ticks, taps, idle, fps, failures, reconnects, stop reason, last action/score/target/error), and the config key block. `None` cells render as `-`.
- **Report detail** — the action table in both shapes. JSON `actions[]` carries `name`, `template`, `enabled`, `threshold`, `cooldown_ms`, `confirm_ticks`, `max_fires`, `require_gone`, `tap_all`, `fires` (from `engine.action_counts`) and `parked` (from `engine.parked`), plus the template name list. The markdown sheet has `# CRK Wraith run report — <ts>`, the version/device/templates lines, `## Engine` (omitted → `No engine in this session.`), the `## Actions` table (`No actions configured.` when empty) and `## Config`, with `None`/empty cells as `-` and pipes escaped. Dashboard Log card: `#btnReport` (**run report**) next to **download log** / **copy log** fetches `/api/report?format=md`, downloads under the server's `Content-Disposition` name (`reportFilename`, local `crk-report-<stamp>.md` fallback) and toasts `report saved`, or `report failed: …`.

### Fixed

- Report polish: the device line reads `demo (1280x720)` on a demo session; the state row distinguishes `paused (manual)` from `paused (waiting for package)`; `_cell` escapes backslashes before pipes; the engine table carries a `missing` row; `GET /api/report` takes `format` via a `fmt` alias and builds one timestamp for both the filename and `generated_at`; `#btnReport` has an in-flight guard; the report ui_check waits for the toast before reading the file.

### Tests

- 264 → 284 (+20), thirteen test files. Per file: adb 20, changelog 11, config 58, doctor 28, engine 59, matcher 19, presets 5, probe 9, profiles 28, report 11, routine 9, server 16, templates 11 = 284. New coverage — `tests/test_report.py` (11): `build_report` fires/parked/missing engine/`generated_at`/config subset; `render_markdown` header and engine/actions/config sections, pipe escaping, `-` cells, parked `yes`, `No actions configured.`, all 14 engine rows (including `missing`), paused and idle state; `AppState` demo report; HTTP JSON plus `?format=md`, `markdown`, `MARKDOWN` and `MD`. `tools/ui_check.py` 70 → 75 (run report button in the Log card, download name `crk-report-*.md`, markdown sections, `report saved` toast, `/api/report` JSON shape).
- **Full farm routine proof** — `crkwraith/routine.py`: `RoutineDevice` (a `DemoDevice` subclass) renders a complete six-scene Cookie Run Kingdom farm loop on the 1280x720 demo canvas — `home` (three identical reward tiles cleared in one tick by `tap_all`, then play) -> `battle` (no buttons for two captures) -> `ready` (behind `confirm_ticks: 2`) -> `result` (claim) -> `reward` (confirm; one lagged capture still shows the reward screen so `require_gone`, with cooldown 0, is what stops a second tap) -> `home` again, and after `max_loops` rounds the `empty` out-of-tickets dialog where `stop_template` ends the run with no tap. The device records `capture_log`, `tap_log` and `transitions` with monotonic timestamps. `routine_config()`, `template_data_urls()`, `seed_routine()`, `run_routine()` (drives the real engine through `AppState`), `validate_routine()` (checks tap order, tile coverage, fire counters, transition order, the ready confirmation gate, the lagged reward capture with exactly one confirm tap per round, the `post_tap_ms` floor on every capture after a tap, the untapped stop frame and the event log). `python tools/routine_check.py [--loops N] [--json]` prints the timestamped tap timeline and exits 1 on any failed proof point.
- **`--routine` CLI flag / routine demo mode** — `AppState(home, demo=True, routine=True)` builds a `RoutineDevice` and, on a fresh home, seeds the routine templates and config automatically (`seed_routine`), so `python -m crkwraith --routine` opens the dashboard ready to press Start and watch the whole routine run and stop on the out-of-tickets dialog.

### Tests

- routine line (`tests/test_routine.py`, 9, merged from origin): routine config validation and `post_tap_ms > tick_ms`, distinct template crops, the RoutineDevice scene machine and reset, first-start auto-seed, the two-round run end to end (tap order, `tap_all` batch within one tick, two ready captures before each ready tap, a lagged reward capture after each confirm tap with exactly one confirm tap per round, every post-tap gap above `post_tap_ms` and the tick period, zero failures and the stop-template reason), `require_gone` off on confirm double-tapping the lagged frame (2 confirm taps, validation rejects it), `validate_routine` rejecting a wrong stop reason and a wrong final scene, parser accepts `--routine`, and the routine driven over the HTTP API (`POST /api/engine/start` -> poll `/api/state` -> stop-template reason, 14 taps, ` · x3` tap line and the stop line in `/api/events`). CI `test` job runs `python tools/routine_check.py` after pytest.

## 1.12.0 — 2026-12-15

### Added

- **Per-action fire cap** — `ActionSpec.max_fires` (`crkwraith/config.py`, int, `0` = unlimited, clamped `0..1_000_000`, carried by `to_json()` and parsed with `_as_int_default` so missing/null/bool fall back to `0`). The engine parks an action once `stats.action_counts[name] >= max_fires`: checked after a match is found and before the action counts as matched, so a parked action no longer makes the engine look busy (`idle_limit_ticks` can still trip while its template sits on screen). One log line per action per run — `<name> reached max_fires (N) — parked`. A fire is one fire event, so a `tap_all` batch counts once. `reset_stats()` zeroes `action_counts` and re-arms every cap.
- **Session marker** — `AppState.engine_reset()` logs `session reset (counters zeroed)` after zeroing, so the Log card keeps a visible boundary between sessions.

### Fixed

- `_as_int_default` swallows `OverflowError` (`max_fires: Infinity` no longer escapes `from_json`); `ActionSpec.normalised()` tolerates a hand-built `max_fires=None`; the park line re-announces when `max_fires` is raised mid-run (`capped` is keyed by cap value); the fire counter uses one `self.stats` snapshot so a mid-tick reset cannot write a stale count; `engine.parked` in `/api/state` survives log rotation; the idle stop reason reads `ticks with nothing to fire`; `BUNDLED` is capped at `MAX_VERSIONS`; the `.a-max` input snaps its display back after a clamp.

### Tests

- 254 → 264 (+10). Per file: adb 20, changelog 11, config 58, doctor 28, engine 59, matcher 19, presets 5, probe 9, profiles 28, server 16, templates 11 = 264. New coverage: `max_fires` defaults, null, bool, numeric string, clamp, round-trip and legacy-zero (config); cap at 2 with the single park line and an uncapped second action still firing, a parked action counted as idle → idle stop, `reset_stats()` re-arming the cap (engine); the farm preset actions loading with `max_fires == 0` (presets); `engine_reset()` logging the session marker (profiles). `tools/ui_check.py` 66 → 70 (reset marker in the Log card, `max` header column, new row max 0, typing 2 and saving writes `max_fires: 2`).

## 1.11.0 — 2026-12-15

### Added

- **Manual pause / resume** — `Engine.pause()` / `Engine.resume()` (`crkwraith/engine.py`) hold the loop with a `_pause` event: ticks keep counting uptime but nothing is captured or tapped, `stats.paused` shows `true`, and the pause is cleared on `start()`. `reset_stats()` keeps the pause armed (the next tick re-asserts `paused`). `AppState.engine_pause(paused)` returns the engine JSON, `StateError("no device connected")` without an engine and `StateError("engine is not running")` when idle. `POST /api/engine/pause` with `{"paused": true|false}` (default true) drives it. The log records `engine paused (manual)` and `engine resumed`.
- **Copy log** — dashboard Log card: a copy button next to **download log** writes the same `[date time] LEVEL text` export to the clipboard via `navigator.clipboard.writeText` and toasts `log copied`, falling back to an error toast when the browser refuses clipboard access.

### Fixed

- Manual pause is reported separately from the focus-gate pause: `/api/state` and the engine JSON gain `paused_manual`, the Pause/Resume button and its toast follow the real flag, and the pill reads `paused (manual)` or `paused (focus)`.
- `reset_stats()` keeps `paused` when the manual hold is armed; `pause()` is a real no-op when already paused or when a stop is unwinding; stop clears `_pause`; the pause branch honours `max_runtime_s`; the pause tooltip says matching and taps.

### Tests

- 243 → 254 (+11). Per file: adb 20, changelog 11, config 53, doctor 28, engine 56, matcher 19, presets 4, probe 9, profiles 27, server 16, templates 11 = 254. New coverage: `Engine.pause()` on an idle engine as a no-op, a manual pause skipping capture and taps with `resume()` restoring the loop, `resume()` when not paused returning `False` and logging nothing, stopping while paused clearing the `paused` flag; `state.engine_pause()` round-trip on the demo engine and `StateError("no device connected")` without one; `POST /api/engine/pause` round-trip and 400 while idle. plus (review fixes) pause twice logging once, `reset_stats` preserving the hold, stop clearing `_pause`, `max_runtime_s` stopping a paused engine, `paused_manual` in the snapshot. `tools/ui_check.py` 59 → 66 (pill reads `paused (manual)`, pause disabled while idle, pause/resume pill + `engine.paused` + `engine paused` toast, stop after pause/resume, `copy log` writing the formatted export to the clipboard).

## 1.10.0 — 2026-12-15

### Added

- **Reset counters** — `Engine.reset_stats()` (`crkwraith/engine.py`) replaces `EngineStats` with a fresh one under the engine lock, preserving `running` and `dry`, restarting `uptime`, clearing cooldowns and per-action memory (`_fired`, `_epoch`), and logging `engine counters reset`. `AppState.engine_reset()` (`crkwraith/state.py`) wraps it and returns the engine JSON (`StateError("no device connected")` when no engine exists). `POST /api/engine/reset` returns 200 with that JSON, 400 on `StateError`. Dashboard Engine card: a ghost **reset counters** button (`#btnResetStats`) next to the engine pill, disabled while a reset is in flight or no device is connected.
- **Startup profile** — `--profile NAME` on `python -m crkwraith` loads a saved profile (`AppState.load_profile`) before autoconnect; a bad name logs the failure and the server still starts, so it can be fixed from the dashboard.

### Tests

- 235 → 243 (+8). Per file: adb 20, changelog 11, config 53, doctor 28, engine 49, matcher 19, presets 4, probe 9, profiles 24, server 15, templates 11 = 243. New coverage: `reset_stats` idle (zeros, `running`/`dry` kept), while running (cooldown forgotten → second tap within 2 s, log line), after a failed tick (clears `last_error`/`failures` then recovers); `state.engine_reset()` demo payload and `StateError` without an engine; `POST /api/engine/reset` 200; `--profile` parser. `tools/ui_check.py` 56 → 59 (reset zeroes a running engine's ticks, move-up/move-down bounds, reorder saved).

## 1.9.0 — 2026-12-15

Merge of the two 1.8.0 development lines: dashboard theme/update/fire-counters line and the template-rename/doctor line. 235 tests.

### Added

- **Template rename** — `TemplateStore.rename(old, new) -> TemplateInfo` (`crkwraith/templates.py`) sanitizes both names, returns the existing `TemplateInfo` when the sanitized names match (raising `ValueError("no template named <name>")` if the file is gone), refuses a missing source (`no template named <old>`), and refuses a collision (`template <new> already exists`) without touching either PNG. On success it moves the file with `os.replace` and `reload()`s the store so the image cache, mtime map and scale cache follow the new name. `AppState.rename_template(old, new)` (`crkwraith/state.py`) renames the PNG and then repoints every `action.template` and `stop_template` equal to the old sanitized name; the config is saved only when something actually changed, and the call logs `template renamed: <old>.png -> <new>.png` (with ` (config updated)` appended when it was). `ValueError` becomes `StateError`. Returns `{"template", "config", "repinned", "profiles_updated"}`; saved profiles that referenced the old name are rewritten; a same-slug rename returns early with `repinned: false`. `POST /api/templates/rename` with `{"old", "new"}` returns 200 with that payload and 400 on `StateError` (missing source, collision, punctuation-only name). Dashboard Templates view: a `✎` button on every card (`.tpl-actions`) prompts for the new name, posts the rename, adopts the returned config even over a dirty draft, resets the template/probe caches, and toasts `renamed <old> → <new>` — plus ` · server config applied, draft replaced` when a draft was dropped.
- **Doctor from the dashboard** — `AppState.doctor() -> {"checks", "failures", "ok"}` runs `run_checks(self.home, port=device.port or DEFAULT_PORT, adb_path=getattr(device, "adb_path", None), probe_device=not self.demo)`, so a live run probes the attached device's port and adb path while demo mode skips the emulator probe. `GET /api/doctor` returns `{"checks": [{name, status, detail, hint}], "failures", "ok"}`, where `failures` counts `fail` rows and `ok` is `not has_failures(checks)`. `run_checks(..., probe_device=True)` (`crkwraith/doctor.py`) gained the `probe_device` flag: `False` skips the `Device` probe (the `emulator` row) while the `adb` row still runs. Dashboard Control view: a new Doctor card under the Log card with `#btnDoctor` (**Run checks**), `#doctorSummary` (counts, or `all checks passed`) and `#doctorRows` (status badge + name + detail, muted hint under anything not `ok`); CSS `.doc-*`.

### Tests

- 190 → 235 merged. Per file: adb 20, changelog 11, config 53, doctor 26, engine 46, matcher 19, presets 4, probe 9, profiles 21, server 15, templates 11 = 235. New coverage: store rename preserving PNG bytes and the listing, same-name rename returning info, same-name rename of a missing template, missing source, collision keeping both files, sanitization of both names, noise crop staying readable; `state.rename_template` repointing actions and `stop_template` and persisting to disk, an unreferenced rename leaving the config file byte-identical with `repinned` false, missing template surfacing as `StateError`; HTTP rename 200 with repinned config plus 400 for missing and colliding targets, `GET /api/doctor` in demo mode returning rows, integer `failures`, boolean `ok` and no `emulator` row; `run_checks(probe_device=False)` never constructing a `Device` while the adb row still passes, and `probe_device=True` probing the emulator; saved profiles rewritten on rename and a same-slug rename treated as a no-op. ### Fixed (review) - Demo `doctor()` no longer reports `not a file: demo` for adb; config save errors during rename roll back the PNG and the in-memory repin; no-op renames skip the config write; doctor runs one sweep at a time and returns the last result when busy; dashboard rename keeps a dirty draft and a live ROI draw intact, and toasts rewritten profiles.
- **RGB panel theme** — the `rgb` button in the top bar switches the accent set to a hue that animates on the page root (`@property --crk-hue`, `@keyframes crk-hue`, 12 s loop). Brand mark, primary button, pills, probe fills, slider knobs and the 1 px shell border follow it; the choice is saved in `localStorage` (`crk-theme`) and restored on reload. Dark stays the default. With `prefers-reduced-motion: reduce` the hue stays fixed at 280 and no animation or transition runs.
- **Update button with short changelog** — `update v1.8.0` in the top bar opens a panel with the newest four versions from `CHANGELOG.md` (max three bullets each, markdown stripped; bundled fallback when the file is missing) and a `check github` button that asks `GET /api/update?check=true`. The server compares `releases/latest` with the running version and returns `{version, changelog, latest, update_available, url, checked, error}`; network failures come back as an error string, never a 500. New module `crkwraith/changelog.py`.
- **Per-action fire counters** — `engine.action_counts` (`{name: fires}`) in `EngineStats`, `GET /api/state` and the dashboard Engine card (`fires — play ×3 · claim ×1`). Dry-run fires count too; each fire counts once even when `tap_all` lands a batch.
- **`last_error` on the device** — the Device card shows the last adb error under `last error` when one exists; `demo.py` initialises it empty.
- **Headless browser check and renders in the repo** — `tools/ui_check.py` (56 end-to-end checks in headless Chromium against a throwaway `--demo` server), `tools/render_dashboard.py` (`docs/renders/{control,actions}-{1920x1080,1366x768}.png` plus `rgb-1920x1080.png`), shared `tools/demo_server.py`.

### Fixed

- **ADB connect errors explain the fix** — refused or unparsable `adb connect` output now raises `emulator not listening on 127.0.0.1:<port> — start the emulator, turn on ADB debugging, and check the port (16384 + 32 x instance)` instead of a bare exit code; `get-state` failures name the serial and say to unlock the emulator; every `adb` subprocess gets `stdin=DEVNULL` so it cannot wait on console input.
- **Capture heals a dropped transport** — `Device.capture` retries once after a failed `screencap`: it reconnects (`connect()`), retries, and only marks the device offline (`connected = False`, `last_error`) when the reconnect or the retry fails. Error text keeps both the first failure and the reconnect reason. Empty or undecodable captures have their own messages.
- **Taps clamp to the screen** — `Device.tap` clamps x/y into `[0, width-1] x [0, height-1]` once the screen size is known and names the point in a tap error.
- **No style leftovers** — gradients, text glows, box-shadow accents and sub-120 ms colour transitions are gone from the dashboard; labels lowercase, tabular numbers everywhere, transitions only `transform`/`opacity` at 160–200 ms, pop-in/view-in 180 ms, toasts 200 ms. The actions table keeps a 1260 px minimum width and scrolls inside its card at 1366 instead of squeezing columns; the save bar no longer overlays table rows.
- **Frame errors surface the server reason** — template capture and ROI drawing show the `/api/frame` detail (for example `no device connected`) instead of a generic message.
- **README screenshots point at the current renders** — the stale `assets/screenshot-*.png` files are gone; the README embeds `docs/renders/`.
- **CI** — workflow name `check`: `ruff check .` + pytest on Python 3.11 and 3.12, plus a `ui` job that installs Chromium and runs `tools/ui_check.py`.

### Tests

- adb 6 → 20, changelog 11 new, engine 45 → 46, server 10 → 15 (merged total 235): ADB messages and capture/tap recovery, changelog parsing and limits, bundled fallback, version comparison, GitHub payload and network-error paths, `/api/update` with and without `check`, per-action fire counters.
- `tools/ui_check.py` (not pytest, 56 checks) covers the merged dashboard: RGB toggle and reduce-motion, update panel with mocked newer-release and error replies, grayscale toggle, profile save/load/delete, probe, start/stop, Ctrl+Enter, view keys, add action, duplicate-name 400 toast, save, export, import, reset, template rename via the prompt, template delete, doctor card rows (no emulator row in demo), connect-error toast, MJPEG paint, log export, no stray console errors. Both `ui_check.py` and `render_dashboard.py` read the version from `crkwraith.__version__` instead of hard-coding it; `docs/renders/` regenerated for 1.9.0.

## 1.7.0 — 2026-12-15

### Added

- **Self-healing engine** — `Engine._failed_tick(text, streak, cfg)` (`crkwraith/engine.py`) replaces the flat 1 s wait on a failed tick. Every failed tick (`AdbError` or any other exception) increments `stats.failures`, stores `stats.last_error`, logs the first failure of a streak at error level, and waits `min(retry_max_ms, retry_base_ms * 2 ** (streak - 1))` on the stop event (exponent capped at 16 so it never overflows). Every `reconnect_after` consecutive failures `Engine._reconnect()` calls `device.connect()` when the device exposes it — success bumps `stats.reconnects`, logs `adb reconnected — retrying`, resets the streak and shortens that wait to `min(retry_base_ms, 250 ms)` so a working reconnect does not sit out the grown backoff; failure logs a `reconnect failed: …` warning and the backoff keeps growing. `_reconnect` returns `False` without calling anything once `_stop` is set, and the capped backoff is announced once per streak (`retry backoff capped at <cap>s — retrying every <cap>s`) instead of every tick. A good tick — or a focus-gate pause — after a streak clears `last_error` and resets it, and the good tick logs `recovered after N failed tick(s)`. `EngineStats` gains `failures`, `reconnects` and `last_error`, all three carried in `to_json()` and `/api/state`.
- **Retry config fields** — `Config.retry_base_ms` (default 1000, clamped 200–60000), `retry_max_ms` (default 15000, clamped 1000–120000, raised to the base when lower) and `reconnect_after` (default 3, clamped 0–100, `0` = never reconnect). `from_json` reads them through the new `_as_int_default` helper so `0` survives instead of falling back to the default, and all three are in `normalised()` and `to_json()` (old configs load on the defaults).
- **Doctor** — new `crkwraith/doctor.py`: `Check` (frozen dataclass: `name`, `status`, `detail`, `hint`), `check_python` (version ≥ 3.10 plus `cv2`/`numpy`/`fastapi`/`uvicorn` imports), `check_config` (missing → warn, unreadable → fail, action count and confidence otherwise), `check_templates` (PNG count, missing template references named one by one), `check_adb` (detection or an explicit path, `CRK_WRAITH_ADB` hint), `check_device` (connect, screen size, raw capture timing measured against `CAPTURE_WARN_MS` = 900 ms, focus-gate package check), `run_checks` (full sweep, never raises), `has_failures` and `format_report` (ASCII table with `ok`/`warn`/`FAIL` marks and `-> hint` lines under anything that is not ok).
- **CLI flags** — `--doctor` runs the sweep, prints the report and exits 1 when any row is `fail` (0 otherwise); `--adb PATH` sets `CRK_WRAITH_ADB` before anything else, so adb detection in the doctor, the server and `--autoconnect` all use the given binary.
- **Dashboard error surfacing** — Engine card gains a `failures` row (`#stFailures`, rendered as `N` or `N · M reconnected`) and an amber line (`#stError`, `.engine-reason.warn`) showing `last_error` only while the engine is running; both reset when the engine is stopped. Engine settings card gains `#cfgRetryBase`, `#cfgRetryMax` and `#cfgReconnect` bound to `state.draft`.

### Tests

- 153 → 190 (`tests/test_doctor.py` 24 new, `tests/test_config.py` 45 → 53, `tests/test_engine.py` 40 → 45): doctor rows for python/deps, missing/valid/corrupt config, missing and present template refs, adb detection and explicit paths, connect failure as a fail row rather than a crash, happy path, wrong-package and right-package focus rows, `run_checks` clean and with no adb, report formatting with hints, `has_failures` on fail rows only, frozen `Check`, CLI parser accepts `--doctor` / `--adb` / `--adb-port` and `main --doctor` exits 1 with the adb port in the header; retry defaults, disk round-trip, clamping, `retry_max_ms` raised to the base, `reconnect_after` `0` surviving the pipeline and missing/null falling back to 3, numeric strings, pre-1.7 configs on defaults; a flaky device recovering after two failures, `reconnect_after` calling `connect()`, `reconnect_after` 0 never reconnecting and a device without `connect` staying safe, waits growing between failed ticks, stats JSON exposing the three new fields. Per file: adb 6, config 53, doctor 24, engine 45, matcher 19, presets 4, probe 9, profiles 16, server 10, templates 4 = 190.

## 1.6.0 — 2026-12-15

### Added

- **`match_grayscale`** — `Config.match_grayscale: bool = False` (`crkwraith/config.py`), read with `_as_bool` in `from_json`, carried through `normalised()` and `to_json()` (old configs load with `false`). When on, the engine (`Engine._run`) converts the frame with `cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)` and every scaled template the same way right after `store.scaled(scale)` — before the stop-template check and the action loop, so stop template, `best_match` and `all_matches` all run on single-channel data. `probe_actions` applies the same conversion. Measured ~1.7× faster per `matchTemplate` at 1280×720, and blind to hue — two buttons that differ only in colour score 1.0 against each other, and a solid-colour crop collapses to flat luminance (matches any region within ~15% of that brightness).
- **Grayscale toggle (dashboard)** — `#cfgGray` checkbox “grayscale match” next to `#cfgFastCapture` in the Actions settings card, wired to `state.draft.match_grayscale` (`renderDraft` + change listener).
- **Screenshots refreshed** — `assets/screenshot-{control,actions,templates}.png` regenerated with the current dashboard (probe panel populated in dry run, 11-column table, profile card).

### Fixed

- Grayscale conversion is guarded for already single-channel frames and templates.
- Dashboard hint for the grayscale toggle shortened; screenshots regenerated for the current layout.

### Tests

- 145 → 153 (`tests/test_config.py` 42 → 45, `tests/test_engine.py` 36 → 39, `tests/test_probe.py` 8 → 9; plus a grayscale `stop_template` stop test): grayscale config legacy default, string booleans, `normalised()` + disk round-trip; grayscale match with a colour template, colour-blindness on a hue-swapped screen, exact single match at the expected centre; grayscale probe on luminance only. Per file: adb 6, config 45, engine 39, matcher 19, presets 4, probe 9, profiles 16, server 10, templates 4 = 152.

## 1.5.0 — 2026-12-15

### Added

- **Config profiles** — `AppState` (`crkwraith/state.py`) gains `list_profiles()` (sorted stems of `<home>/profiles/*.json`, `[]` when the folder does not exist), `profile_name()` (`sanitize_name`, `StateError` on a punctuation-only name), `save_profile(name)` (atomic write of the live `config.to_json()` to `profiles/<slug>.json` via tmp + `replace`), `load_profile(name)` (reads the file, validates through `Config.from_json`, replaces `self.config` and saves it to `config/crk_config.json` so it becomes the live config; `no profile named X` / `profile X is unreadable` `StateError`s leave the active config untouched) and `delete_profile(name)`; `snapshot()` now carries `"profiles": [...]`.
- **Profile API** — `GET /api/profiles` → `{"profiles": [...]}`; `POST /api/profiles/{name}` snapshots the live config; `POST /api/profiles/{name}/load` → `{config, profiles}`; `DELETE /api/profiles/{name}`. Save and load return 400 on `StateError`; delete returns 404 for an unknown profile.
- **Profile card (dashboard, Actions view)** — `#profileName`, `#btnProfileSave`, `#profileSelect`, `#btnProfileLoad`, `#btnProfileDelete`. Save snapshots the live config, so a dirty draft is PUT to `/api/config` first; load confirms when the draft is dirty, swaps config + draft + selection and persists it; delete confirms. The select rebuilds only when the profile list changes.
- **Starter preset** — `presets/crk-farm.json`: eleven CRK-flavoured actions (`claim`, `confirm`, `ok`, `next`, `skip`, `replay`, `play`, `ready`, `auto`, `rewards` as `tap_all`, `tickets-empty`), focus gate `com.devsisters.ck`, `tap_jitter_px` 6, `tick_jitter_pct` 12, `post_tap_ms` 350, `confirm_ticks` 2 on `replay` / `play` / `ready`, `require_gone` on `claim` / `confirm` / `ok` / `auto`. Import it from the Actions view and capture templates with the same names.
- **Launchers** — `start.ps1` (creates `.venv`, installs `requirements.txt` when its hash changes, runs `python -m crkwraith @args`, exits with the server's code) and `start.bat` (calls `start.ps1` through `pwsh`, falling back to `powershell`).

### Fixed

- `list_profiles` only lists files whose stem already round-trips through `sanitize_name` (a hand-dropped `Farm Run.json` no longer shows up as an unreachable profile).
- `save_profile` writes a unique tmp file per save, so two concurrent saves of the same profile cannot race on one path.
- Loading a profile (or swapping configs mid-run) resets the engine's per-action memory (`Engine.reset_state()` clears `_fired` and bumps an epoch so the loop drops `gone_waiting` and `streaks`), so the old profile's cooldowns or confirmation streaks do not leak into the new one.
- Active-config save failures surface as `StateError` (400) instead of a 500, and the live config is only swapped after the file is written.
- `DELETE /api/profiles/{name}` returns 404 for an unknown profile (`POST .../load` stays 400).
- The starter preset sets `stop_template` to `tickets-empty` and ships that action disabled, so the out-of-tickets dialog ends the run instead of being tapped.
- Dashboard profile names are slugged client-side (full `sanitize_name` mirror, including the Windows `-tpl` suffix) before building the request URL, so names containing `/`, `..` or punctuation save and load cleanly; save with a dirty draft errors instead of silently posting stale config when the draft is missing.

### Tests

- 124 → 145 (`tests/test_engine.py` 35 → 36, `tests/test_profiles.py` 16, `tests/test_presets.py` 4): profile state round-trip, sanitization, `snapshot()` profile list, unknown/corrupt profile errors with the live config untouched, full HTTP profile lifecycle; the preset validates, its 11 actions are unique and carry the expected fields, both launchers exist.

## 1.4.0 — 2026-12-15

### Added

- **`confirm_ticks`** — per-action int (1–10, default `1`): consecutive matching ticks required before the action may fire. The engine keeps a per-run `streaks: dict[str, int]` in `Engine._run`; every tick an action's template matches its streak increments, a tick where the lookup returns no hits, a missing template, or a fire resets it (`streaks.pop(action.name, None)` / `streaks[name] = 0`), and entries for actions that are no longer enabled are pruned each tick (`streaks` filtered against `enabled_names`). While `streak < action.confirm_ticks` the action is held: counted as matched (not idle), not fired. The streak increments before the `require_gone` and cooldown gates, so both still apply after confirmation. `ActionSpec.normalised()` clamps 1–10; `from_json` reads `int(raw.get("confirm_ticks") or 1)`, so a config written before 1.4 loads with `1`; `to_json` / `save` / `load` round-trip it. Dashboard: Actions table `confirm` column (`.c-confirm` / `.a-confirm`, number input 1–10) between `cooldown ms` and `wait gone`.
- **Log export** — the Log card's `download log` button (`#btnLogExport`) fetches `/api/events?since=0` and downloads `crk-wraith-log.txt`. One line per event: `[YYYY-MM-DD HH:MM:SS] LEVEL  text`, the date stamped as the export day and the time taken from the event's `t` (`HH:MM:SS`). Both downloads now go through a shared `downloadText(name, text, mime)` helper; config export passes `application/json`.

### Fixed

- Confirmation streaks reset on a vanished template and on firing: a deleted-then-restored template no longer resumes a frozen streak, and every repeat tap re-earns its `confirm_ticks` matches.
- Events carry an ISO `ts` timestamp; the dashboard log export stamps lines from it instead of the export day, refuses to download an empty log, and the `confirm` input ignores non-numeric intermediate values.

### Tests

- 113 → 124 (`tests/test_config.py` 39 → 42, `tests/test_engine.py` 30 → 35, `tests/test_probe.py` 5 → 8): `confirm_ticks` legacy default, clamp 1–10 and JSON/disk round-trip; first tap delayed until N consecutive matching ticks, streak reset on a miss, `require_gone` still holding after confirmation, matched-but-confirming not counted as idle; probe `hits` for a `tap_all` action (count and `tap` override ignored), a normal action (1 hit, override honoured), and miss/missing template (0 hits, `point` null on missing).

## 1.3.0 — 2026-12-15

### Added

- **`tap_all`** — per-action bool (default `false`): instead of tapping only the best match, the engine asks the matcher for every distinct hit above threshold (`all_matches(frame, template, threshold, name, roi, limit=TAP_ALL_LIMIT)`, `TAP_ALL_LIMIT = 12`) and taps each one once per fire, best score first. `offset` is applied to every hit, the `tap` override is ignored in `tap_all` mode (`action.tap and not action.tap_all`), `tap_jitter_px` is rolled per hit, `stats.last_score` / `last_target` hold the last hit, and the log line gains ` · xN` when more than one hit is tapped. Cooldown and `require_gone` still apply to the action as a whole; dry mode taps nothing but logs every hit. Dashboard: Actions table `all` column (`.c-all` / `.a-all`).
- **`all_matches` + `_score_map`** — `matcher.py` splits the similarity map out of `_correlate` into `_score_map` (shared by `best_score`, `best_match`, `all_matches`), and adds `all_matches(screen, template, threshold, name, roi, limit)`: greedy non-max suppression blanks a box of half the template width by half its height (`max(4, tw // 2)` x `max(4, th // 2)`) around each accepted hit, honours `roi` (centres back in screen coordinates) and returns `[]` for `None` inputs, `limit <= 0`, oversized templates or an invalid ROI.
- **ROI draw on the live frame** — the Actions table has a `▭` button per action (`.a-roi-draw`): it switches to the Control view, arms a box drag on the frame, converts the box from frame pixels to template pixels by `template_width / frameWidth` and writes the result to the action's `roi`. Esc cancels, a tiny drag (< 6 px) stays armed for another attempt, and a draft refresh never swaps the action out from under an armed draw.
- **Config export / import** — `#btnExport` downloads the current config as `crk-wraith-config.json`; `#btnImport` (backed by `#fileImportConfig`) parses the chosen file and PUTs it to `/api/config`, then reloads state. Bad JSON or a 400 from validation leaves the saved config untouched and shows a toast.

### Fixed

- Matcher NMS is per-axis (a wide button suppresses across its whole width) and blanks cells with `-inf`, so a threshold at or below `-1.0` can never return a blanked cell as a hit.
- `tap_all` log lines carry ` · xN` on the first tap of the batch only, not on every line.
- Probe reports `hits` per action: the predicted tap count in one fire (`len(all_matches(...))` for a `tap_all` action, 1 for a normal hit, 0 otherwise), and `point` honours the `tap` override only when `tap_all` is off.
- `fast_capture` sent as the string `"false"` in an imported config parses as a boolean instead of truthy.

### Tests

- 97 → 113 (`tests/test_config.py` 36 → 39, `tests/test_engine.py` 25 → 30, `tests/test_matcher.py` 11 → 19): `tap_all` JSON round-trip, legacy default and string booleans; every match tapped in one tick, repeat after cooldown, `require_gone` holding a batch to one, `offset` on every hit, best-only when `tap_all` is off; `all_matches` ordering, NMS radius suppression, limit cap, threshold cut, ROI window and screen coordinates, degenerate/out-of-bounds ROI, flat template via SQDIFF, `None` / oversized inputs.

## 1.2.0 — 2026-12-15

### Added

- **Post-tap settle** — `post_tap_ms` (0–10000, default 0): after a real tap the engine waits at least this long before the next capture (floor measured from the tap: `wait = max(period - elapsed, post_tap_ms/1000 - (now - tapped_at))`), so the game can react to the tap before the loop looks again. Dry-run ticks keep the plain period. Dashboard: settings card input `cfgPostTap` (`post-tap settle (ms)`).
- **Stop template** — `stop_template` (slug or `""`): scored full-screen at `confidence` every tick; on a hit the engine logs, sets `stop_reason = "stop template matched (<name>, score 0.XX)"` and stops. A missing stop-template file warns once and the run continues. Dashboard: settings card select `cfgStopTemplate`.
- **`require_gone`** — per-action bool (default `false`): after firing, the action is held in the engine's `gone_waiting` set and does not fire again while its template still matches; the first tick that misses drops the hold and re-arms it. Dashboard: Actions table `wait gone` checkbox column.

### Changed

- Engine loop order: the stop-template check runs after the missing-template scan and **before** action matching, so a stop screen is never tapped whatever the action order is.
- Idle accounting: a matched action held by `require_gone` still counts as matched (not idle), same as one cooling down.

### Fixed

- `stop_template: null` in a saved config came back as the slug `"none"` (armed a stop gate on a template called none.png); null/empty now means disabled, and a punctuation-only value (`"!!!"`) falls back to `""` instead of failing the save with 400.
- `post_tap_ms: null` no longer raises; action booleans sent as `"false"` / `"true"` strings parse as real booleans.
- `require_gone` can no longer wedge: the hold is dropped when the action is disabled mid-run (pruned against the enabled set) or when its template file is missing for a tick, so re-enabling it fires on the next match instead of waiting forever.
- A missing stop template now warns under its own key (an action sharing the name still warns separately) and is included in `stats.missing`.

### Tests

- 83 → 97 (`tests/test_config.py` 28 → 36, `tests/test_engine.py` 19 → 25): stop-template hit, miss and missing-file warning, post-tap wait, `require_gone` hold, re-arm on miss and on disable/re-enable, null/punctuation `stop_template`, string booleans, clamping and JSON round-trip of the new fields.

## 1.1.0 — 2026-12-15

### Added

- **Probe** — `crkwraith/probe.py` and `POST /api/probe` score every action against the current frame without tapping. Each row carries `name`, `template`, `threshold`, `enabled`, `missing`, `score`, `hit` and `point`, where `point` is the predicted tap target (the `tap` override when set, otherwise match centre + `offset`). Returns 400 when no device is connected. Dashboard Probe card shows score bars against threshold markers, hit/miss/missing badges, and the tap point.
- **ROI per action** — `ActionSpec.roi` (`[x, y, w, h]`, min 4×4, clamped) restricts the search rectangle; `best_score` / `best_match` accept `roi` and return the centre in full-screen coordinates. The Actions table gained an `roi (x,y,w,h)` column.
- **Jitter** — `tap_jitter_px` (0–64, random ±px on every tap) and `tick_jitter_pct` (0–75, random ±% on the tick period). Both default to 0 (inert).
- **Focus gate** — `require_package` (Android package, validated `^[a-z0-9][a-z0-9._]*$`). `Device.foreground_package()` reads the focused package from `dumpsys window`; the engine pauses while another app is in front, re-checking at most once per second, and reports `paused` in the stats.
- **Stop conditions** — `max_runtime_s` (0–86400) and `idle_limit_ticks` (0–1000000), enforced in the engine and reported via `stop_reason`; the dashboard shows the reason under the Engine card.
- **Fast raw capture** — `fast_capture` (default `true`) reads `screencap` without `-p` and decodes the raw RGBA buffer for 12- and 16-byte headers (`decode_raw_screencap`, RGBA → BGR), falling back to `screencap -p` PNG when the header is unexpected.
- **Default action outline** — fresh configs start with claim, confirm, ok, replay, ready, play (names and cooldowns, templates missing until captured).
- **Lifespan shutdown** — FastAPI lifespan hook calls `AppState.shutdown()`, stopping the engine when the server exits.
- **Docs** — `docs/ARCHITECTURE.md`, `docs/TEMPLATE_GUIDE.md`, `AGENTS.md`.
- **Tests** — expanded from 30 to 83 across `test_adb.py`, `test_config.py`, `test_engine.py`, `test_matcher.py`, `test_probe.py`, `test_server.py`, `test_templates.py`.

### Fixed

- Flat, constant-colour templates no longer score 1.0 everywhere: `_correlate` falls back to `TM_SQDIFF_NORMED` when the template standard deviation is near zero.
- Config state reset: a config written before 1.1 fields existed loads with inert defaults for the new keys instead of failing; `Config.from_json` round-trips every field.
- Engine start after stop: `Engine.start` waits for a still-unwinding previous thread (up to 2 s) before starting a fresh run instead of refusing or racing.
- Cooldown vs idle: a matching-but-cooling-down action no longer counts toward the idle streak, so `idle_limit_ticks` only fires after ticks where nothing matched at all.
- `EngineStats.to_json` exposes `paused` and `stop_reason` alongside the existing counters, `missing` and `last_target`.
- **FrameHub single-flight capture** — capture now runs outside the lock; concurrent callers (engine, probe, MJPEG stream) wait on the in-flight capture instead of each starting their own `screencap`. The stream reads at tick cadence (`AppState.stream_frame`) so an idle dashboard does not spin adb.
- **Scale guard** — `TemplateStore.scaled()` computes explicit target sizes with `max(1, round(...))` and skips templates that would scale below 2 px instead of letting `cv2.resize` throw and wedge the engine or 500 the Probe.
- **Template store races** — `_scan` tolerates files deleted between `glob` and `stat`; `save_png` writes a unique temp file and swaps it under the store lock.
- **Device.connected** — flips to `False` when `capture()` or `tap()` fails with `AdbError`, so a dead emulator stops reporting `online`; `connect()` sets it back to `True`.
- **Reconnect without freezing** — `AppState.connect()` stops the previous engine outside the state lock; `/api/state` polls no longer block up to 4 s on reconnect.
- **Focus gate edge** — clearing `require_package` mid-run clears a sticky `paused` flag; `max_runtime_s` is still enforced while paused.
- **ROI scales with resolution** — `roi` is expressed in template (capture) pixels and scaled by `scale_roi(roi, scale)` in the engine and the probe, so a rect drawn at capture resolution keeps covering the same element at another device width.
- **Windows device names** — `sanitize_name` appends `-tpl` to `con`, `prn`, `aux`, `nul`, `com1-9`, `lpt1-9` so template files never hit a reserved device path.
- **Payload guard** — template uploads larger than 4 MB are rejected.
- **Dashboard resilience** — probe results reset on external config change, silent poll failures surface as `server unreachable` in the sidebar after two misses, config input listeners guard against a null draft during first load, `pointercancel` clears a stuck crop drag, and drops outside the drop zone no longer navigate away.

## 1.0.0 — 2026-12-15

First release.

- **Engine** — capture → template match → tap loop over ADB, one fresh frame per tick, highest-priority match wins, per-action cooldown, bounded iteration, survives adb hiccups without dying.
- **Dashboard** — local FastAPI app at `http://127.0.0.1:8791/` with a live MJPEG preview, drag-to-crop template capture, action editor with sliders and ordering, template manager with drag-and-drop PNG import, log console, and engine start/stop/dry-run controls.
- **Templates** — PNG crops on disk, hot-reloaded when edited outside the app, auto-scaled from the captured reference width to the running device resolution.
- **Demo device** — `--demo` runs a synthetic 1280x720 screen with a three-scene state machine so the full pipeline and the UI can be exercised with no emulator.
- **Speed hack** — `tools/crk_speed.lua` for GameGuardian (2.5x local time).
- **Tests** — 30 tests across matcher, config, template store, engine and HTTP API.
