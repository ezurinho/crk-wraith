# Round 1.110.0 research — saved backups list, restore and delete from the App card

What I looked at on the web before building this round, and what came out of it.

## 1. Saved backups list

- 1.109.0 added auto backup: the app writes `crk-wraith-backup-YYYYMMDD-HHMMSS.zip`
  into `<home>/backups/` on close and once a day, keeps the newest 5, and
  `AppState.list_backups()` already returned the rows newest first. But the
  dashboard only showed `auto on · last 2 h ago` in `#appBackup`; the list
  itself was never drawn, and the only way to restore was the `restore zip`
  button with a file picker. A backup saved by the app could not be restored
  from inside the app without finding the folder by hand.
- What shipped: `AppState.backup_info()` adds `items` (the same rows as
  `list_backups()`: `name`, `bytes`, `mtime`), `GET /api/backups` returns
  `{backups, info}`, and the App card has a `#backupList` block under the
  `save backup` / `open data folder` buttons. `paintBackup(bk)` calls
  `renderBackupList(bk.items || [])`, so the list redraws after every save,
  restore and delete. Each `.backup-row` shows the local date and time
  (`backupWhen(ms)`), the size (`backupSize(bytes)`: `N KB` or `N.N MB`) and
  two buttons: `restore` and `delete`. With no backups the list shows
  `no saved backups yet — save backup writes one in the backups folder`.
  The rows are built with `document.createElement` and `textContent`, so a
  file name never becomes HTML.

## 2. Restore a saved backup

- Zip path rules — Python `zipfile` docs:
  https://docs.python.org/3/library/zipfile.html
  The docs warn that member names can hold absolute paths or `..`
  components and that the caller must validate names before extracting.
  OpenSSF Secure Coding Guide, pyscg-0012 "Extract Archives Safely":
  https://best.openssf.org/Secure-Coding-Guide-for-Python/04_neutralization/pyscg-0012/
  Zip slip attacks use `../` or absolute member names to write outside the
  target folder; the guide recommends canonicalizing the path and checking
  it stays under the base folder.
- This app never calls `extractall()`: `restore_zip` reads each member by
  name and writes it through `TemplateStore.save_png`, `MacroStore.save`
  and `restore_profile`, which clean names with `sanitize_name`. The new
  `backup_path(name)` check adds the same idea for the file on disk: the
  name must be a bare file name (`Path(clean).name == clean`), start with
  `crk-wraith-backup-` and end with `.zip`, and the file must exist inside
  `<home>/backups/`. Anything else raises `StateError("backup not found: …")`
  and the route answers 404. `../x.zip`, `sub/x.zip`, `C:/Windows/win.ini`
  and other names are rejected before any file is read.
- What shipped: the zip checks and apply steps that lived in
  `POST /api/restore` moved into `AppState.restore_zip(raw)` so the upload
  route and the saved-backup route share one code path. The route still
  answers 400 with the same messages (`empty body`, `body is not a zip
  archive`, `not a CRK Wraith backup zip`, `config in the backup is
  invalid: …`). `AppState.restore_backup(name)` reads the zip, logs
  `restoring saved backup: backups/<name>`, calls `restore_zip` and returns
  the restore counts plus `name` and the fresh `backup` info.
  `POST /api/backups/{name}/restore` exposes it.

## 3. Delete a saved backup and confirm dialogs

- NN/g, "Confirmation Dialogs Can Prevent User Errors":
  https://www.nngroup.com/articles/confirmation-dialog/
  A confirmation must restate the request and say what will happen, not ask
  "are you sure?". Do not use dialogs for routine actions; use them for
  actions that cannot be undone, and offer undo where possible.
- Microsoft Windows UX guidelines, "Confirmations":
  https://learn.microsoft.com/en-us/windows/win32/uxguide/mess-confirm
  Provide undo when possible; deleting a file usually needs no dialog
  because the Recycle Bin can bring it back. A restore that replaces the
  live config, templates, macros and profiles cannot be undone, so it asks
  first and names the backup and what it replaces.
- What shipped: `restore` asks
  `restore <name>? this replaces the config, templates, macros and profiles in this home`
  and `delete` asks `delete backup <name>?` — both name the exact file, so
  the user can spot the wrong row before it runs. `AppState.delete_backup(name)`
  removes the zip through `backup_path`, logs `backup deleted: backups/<name>`
  and returns `{ok, name, backup, backups}`; `DELETE /api/backups/{name}`
  exposes it and answers 404 with `backup not found: <name>` for a missing
  or bad name. The toast reads `backup deleted: <name>` and the list
  redraws. The restore toast lists what came back (`restored N templates,
  config, N macros, N profiles, app settings`) and the page refreshes.

## 4. Tests and checks

- `tests/test_round1110.py` adds 12 tests: backup info items newest first,
  `backup_path` name checks, restore of config, macros, profiles and app
  settings, missing and bad names, bad zip payloads, delete, the
  `/api/backups` routes, the `/api/restore` errors, UI hooks, ui_check
  coverage, research note and docs.
- `tools/ui_check.py` adds three checks: the saved backups list shows the
  backup with restore and delete, restore from the saved backups list works,
  and delete removes the saved backup and shows the empty hint.
