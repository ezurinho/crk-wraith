# Round 1.113.0 research — preview a saved backup before restore

What I looked at before building this round, and what came out of it.

## 1. Why preview before restore

- 1.110.0 added the saved backups list with restore and delete. 1.111.0 added
  the `keep` choice and 1.112.0 added download and import. The list shows only
  the date, size and file name of each zip, and restore replaces the live
  config, templates, macros and profiles right away.
- A zip saved weeks ago can hold an old config, fewer templates or a different
  set of macros. Before clicking `restore` the user had no way to see what is
  inside without opening the zip by hand in Explorer. The 1.112.0 research
  note listed "No backup contents preview before restore" as left out, so this
  round closes that gap.

## 2. Reading a zip safely for the preview

- Python `zipfile` docs: https://docs.python.org/3/library/zipfile.html
  The docs list `namelist()`, `infolist()` and `open(name)` and warn that
  member names can hold paths the caller must validate. The app still never
  calls `extractall()`; preview only reads member names and a few small JSON
  or text members.
- OWASP File Upload Cheat Sheet:
  https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
  and OpenSSF Secure Coding Guide, pyscg-0012:
  https://best.openssf.org/Secure-Coding-Guide-for-Python/04_neutralization/pyscg-0012/
  A small compressed file can expand to a very large one (zip bomb). The
  preview therefore reads `config/app.json`, `reports/runs.jsonl` and
  `reports/schedule.json` through `_read_backup_member(archive, names, name,
  limit)` with the same 1 MB `BACKUP_CONFIG_MAX` cap that
  `_read_backup_config` already uses for `config/crk_config.json`. A member
  over the cap, missing, or unreadable counts as absent, and a bad config
  still fails with `config in the backup is invalid: …` like restore does.
- What shipped: `AppState.preview_backup_zip(raw)` runs `_open_backup_zip` and
  `_read_backup_config` (the same `empty body`, `body is not a zip archive`,
  `not a CRK Wraith backup zip` and `config in the backup is invalid: …`
  errors as restore), then returns:
  - `config`: `present`, `actions`, `enabled`, `tick_ms`, `stop_template`,
    `quiet_template`, `daily_tap_goal`, `schedule_enabled`.
  - `templates`, `macros`, `profiles`: `{count, names, new, replaces}`. The
    `new` and `replaces` lists compare the zip names with the templates,
    macros and profiles already in this home.
  - `app_settings`: `present` and the normalized settings from
    `config/app.json` (bad JSON counts as absent).
  - `history`: `runs` and `new` — rows in `reports/runs.jsonl` whose
    `(started_at, ended_at)` key is not in `engine.history` yet.
  - `schedule`: `present` and `runs_done` from `reports/schedule.json`.
  - `changes`: `{new, replaces}` totals across templates, macros and profiles.
- `AppState.preview_backup(name)` checks the name with `backup_path` (bare
  `crk-wraith-backup-*.zip` inside `<home>/backups/`), reads the zip through
  `read_backup`, adds `name`, `bytes` and `mtime`, and raises
  `backup not found: <name>` for a missing or bad name. It never writes a
  file, changes the config or logs an event.
- Route: `GET /api/backups/{name}/preview` returns the preview JSON; 404 with
  `backup not found: <name>` for a missing or bad name, 400 for a broken zip
  or bad config.

## 3. Showing the preview before the confirm dialog

- NN/g, "Confirmation Dialogs Can Prevent User Errors":
  https://www.nngroup.com/articles/confirmation-dialog/
  A confirmation must restate the request and say what will happen.
- Microsoft Windows UX guidelines, "Confirmations":
  https://learn.microsoft.com/en-us/windows/win32/uxguide/mess-confirm
  Name the action and what it replaces, and keep the dialog short.
- The restore confirm already names the backup and says it replaces the
  config, templates, macros and profiles. The preview panel puts the exact
  numbers next to that button first, so the user can see what is new and what
  is replaced before the confirm opens.
- What shipped: every `.backup-row` gets a `preview` button
  (`.backup-preview`) before `download`; the row and its panel sit inside a
  `.backup-item` block. `previewSavedBackup(name)` fetches
  `/api/backups/{name}/preview`, stores the reply in the `backupPreviews` map
  and redraws the list; a second click removes it. `renderBackupPreview(data)`
  builds the `.backup-preview-panel` with `previewBackupLines(data)`:
  `config: N actions (M on) · tick X ms · stop NAME`,
  `templates: N — X new, Y replace: …`, the same for macros and profiles,
  `app settings: auto backup on/off · keep N · connect on start on/off`,
  `history: N runs, M new`, `schedule: N runs done` and
  `restore would add N files and replace M files`. Restore clears the map,
  delete drops that row's entry, and a saved backup that no longer exists is
  dropped on the next redraw. The open toast reads `backup preview: <name>`,
  a failure reads `preview failed: …`.

## 4. What is left out

- No preview inside the file picker before a zip is imported: import it first,
  then press `preview` on the row.
- No per-action config diff (which action changed its threshold or tap point).
- No drag and drop onto the App card.
