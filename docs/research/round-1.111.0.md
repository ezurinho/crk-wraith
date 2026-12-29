# Round 1.111.0 research — backup keep setting in the App card

What I looked at on the web before building this round, and what came out of it.

## 1. How many backups to keep

- Backup rotation guides (Storware, Grandfather-Father-Son backup:
  https://storware.eu/blog/grandfather-father-son-gfs-backup/ ; Handy Backup,
  backup rotation schemes: https://www.handybackup.net/backup-rotation-schedule.shtml ;
  NFD, backup retention policy:
  https://www.nfd.ca/company-blog/backup-retention-policy-how-long-to-keep-backups)
  say the right number of copies depends on how fast you notice a problem and
  how much disk you want to use. A common small setup keeps a short window of
  recent copies (about 7 to 30) and lets the backup tool expire old ones
  automatically. The 3-2-1 rule is about where the copies live; GFS is about
  how long each copy stays.
- What that means for crk-wraith: the app keeps backup zips in
  `<home>/backups/` and 1.109.0 hard-coded the newest 5. Five is a fine
  default, but a user who saves a backup before every risky change wants more
  copies, and a user on a small disk wants fewer. A small choice of 3, 5, 10
  or 20 covers both without a free number box that can be typed wrong.

## 2. What shipped

- `crkwraith/app_settings.py`: `DEFAULTS["backup_keep"] = 5`,
  `LABELS["backup_keep"] = "backup keep"`, `BACKUP_KEEP_CHOICES = (3, 5, 10, 20)`
  and `clean_keep(raw)`: it accepts only those four numbers (as an int or a
  digit string) and gives the default 5 for anything else. `normalise()` keeps
  the count beside the bools and the skipped version.
- `crkwraith/state.py`: `write_backup()` prunes to
  `self.app_settings["backup_keep"]` instead of the fixed `BACKUP_KEEP`;
  `set_app_settings()` cleans `backup_keep` with `clean_keep`;
  `app_info()["desktop"]["backup_keep"]` reports the current count.
- `web/index.html` and `web/app.js`: the App card actions row adds
  `#appBackupKeep` (`keep 5`). `paintAppInfo` writes `keep N` and a title with
  the four choices; a click cycles 3 -> 5 -> 10 -> 20 -> 3, posts
  `{ backup_keep: next }` to `/api/app/settings`, repaints the card and toasts
  `backup keep N`. A failed save keeps the old count and toasts the error.
- `tests/test_round1111.py`: 8 tests for the choices, normalise, save and
  load, pruning to 3 and 10, the settings clean, the API round trip, the App
  card wiring and the docs.

## 3. What is left out

- No free number box: the four choices keep the UI one click and the file
  simple.
- No per-folder backup target: backups stay in `<home>/backups/`.
