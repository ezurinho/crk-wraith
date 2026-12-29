# Round 1.112.0 research — download and import a saved backup

What I looked at before building this round, and what came out of it.

## 1. Why download and import

- 1.109.0 added auto backup: the app writes `crk-wraith-backup-YYYYMMDD-HHMMSS.zip`
  into `<home>/backups/`. 1.110.0 added the saved backups list with restore and
  delete. 1.111.0 added the `keep` choice.
- The saved zips stayed inside `<home>/backups/` on one PC. `backup zip` in the
  Data card builds a fresh zip from the live home and downloads it, but a zip
  already saved in the list had no download button. Moving a backup to another
  PC or to a USB stick meant opening the data folder by hand.
- The other half is the way back: the `restore zip` button in the Data card
  applies a zip straight away, but there was no way to put an outside zip into
  the saved list so it can be kept, rotated and restored later. A backup copied
  from another PC should join the list like one saved here.
- A backup only helps when a copy lives on a second place too (the common
  3-2-1 rule: three copies, two kinds of media, one off the PC). Download and
  import make that one click each.

## 2. Download one saved backup

- MDN, `Content-Disposition`:
  https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Content-Disposition
  An `attachment` header with a `filename` tells the browser to save the
  response as a file. The `download` attribute on an anchor does the same on
  the page side.
- What shipped: `AppState.read_backup(name)` returns the raw bytes of one saved
  zip and uses `backup_path(name)` (only bare `crk-wraith-backup-*.zip` names
  inside `<home>/backups/`, `backup not found: <name>` otherwise).
  `GET /api/backups/{name}/download` sends the bytes as `application/zip` with
  `Content-Disposition: attachment; filename="<name>"` and
  `Cache-Control: no-store`. The file name in the header keeps only letters,
  digits, dots, dashes and underscores. The route answers 404 for a missing or
  bad name, like restore and delete.
- Dashboard: every `.backup-row` gets a `download` button
  (`.backup-download`) before `restore` and `delete`.
  `downloadSavedBackup(name)` clicks a hidden anchor with
  `href = /api/backups/<name>/download` and `download = name`, then toasts
  `backup downloading: <name>`.

## 3. Import a backup zip

- OWASP File Upload Cheat Sheet:
  https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
  The sheet says to check the file type and size, never trust the uploaded
  name, and store the file with a name the server picks. The Python `zipfile`
  docs (https://docs.python.org/3/library/zipfile.html) and the OpenSSF
  Secure Coding Guide, pyscg-0012
  (https://best.openssf.org/Secure-Coding-Guide-for-Python/04_neutralization/pyscg-0012/),
  say member names can hold `..` or absolute paths and the caller must check
  them.
- What shipped: `AppState.import_backup(raw)` runs the same zip checks as
  `restore_zip(raw)` — `empty body`, `body is not a zip archive`,
  `not a CRK Wraith backup zip`, `config in the backup is invalid: …` — so a
  stray or broken zip never joins the list. Two more guards:
  `BACKUP_MAX_MB = 64` (`BACKUP_MAX_BYTES`) rejects a body over 64 MB with
  `backup zip is too big (max 64 MB)`, and `BACKUP_CONFIG_MAX = 1024 * 1024`
  reads at most 1 MB of `config/crk_config.json` before parsing it, so a small
  zip cannot make the app read a huge config. The shared helpers are
  `_open_backup_zip(raw)` and `_read_backup_config(archive, names)`.
- The uploaded name is ignored. The zip is written with tmp + replace under a
  fresh `crk-wraith-backup-YYYYMMDD-HHMMSS.zip` name (`_backup_name(folder)`),
  pruned to `backup_keep` through `_prune_backups(folder, name)`, and logged as
  `backup imported: backups/<name> (N KB)`. Import only saves the zip; it never
  touches the live config, templates or macros. Restore stays a separate
  button with its own confirm.
- Routes: `POST /api/backups/import` takes the raw zip body and returns
  `{ok, name, bytes, removed, backup}`; 400 with the same messages on a bad
  body. Dashboard: `import backup` (`#btnImportBackup`) next to `save backup`
  opens the hidden file picker (`#fileImportBackup`). `importBackupFile(file)`
  posts the file to `/api/backups/import`, repaints the list with
  `paintBackup(payload.backup)` and toasts `backup imported: <name>` or
  `import failed: …`.

## 4. What is left out

- No automatic restore after import: the user picks `restore` on the row.
- No drag and drop onto the App card.
- No backup contents preview before restore.
