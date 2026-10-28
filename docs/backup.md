# Backup

How the program backs up its data, how to check and restore a backup, and how to keep backups safe.

## What a backup contains

Everything the program owns on `/data`, except logs, caches and temporary files (`backup.exclude`): the databases as a
consistent snapshot, also while the program writes, the settings, and any other file the program keeps there. A file
that disappears while the backup runs is left out. Not included: Docker secrets, the shipped reference database, and
data in external folders or databases.

## Commands

| Command | What it does |
| --- | --- |
| `backup` | creates an archive in `/backups` and removes older ones according to `backup.keep` |
| `dir backup` | lists the archives, newest first |
| `verify <name>` | checks every file of an archive against its checksums; exit code `5` if anything does not match |
| `restore <name>` | shows what the archive brings back, asks, backs up the current state, then replaces the data |

`restore` checks the whole archive before it changes anything, never removes the archive it restores, and refuses
archives of a newer program version (exit code `6`); an older archive is migrated after the restore. These commands
work on data of any version, so that an older program can roll back after a failed update. If the program is stopped
while it switches the data over, its next start puts the data back as it was.

The program also backs up before every database migration.

A restore is refused while a job runs (exit code `7`), and no job starts while a restore runs.

## The archive

An archive is named `<program>-<version>-backup-<UTC time>.tar.gz`. It contains `manifest.json` with program,
version, time, reason and the schema version of every database, `SHA256SUMS`, and the files below `data/`. You can
check it without the program:

```text
mkdir check && tar -xzf myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz -C check && cd check && sha256sum -c SHA256SUMS
```

## Where backups go

Backups go to the volume `/backups`. Put it on another disk, a NAS share or S3: a backup on the same disk as the data
is lost with that disk. `status` and `dir backup` warn when both volumes are on the same disk.

## Schedule and clean-up

The backup schedule is the preset schedule `backup` (`0 3 * * *`, every day at 03:00 local time, `TZ`), off at first:
`edit schedule backup --enabled yes` turns it on, `--when` changes the time. It is a schedule like every other
(docs/cli.md, `dir schedule`); `dir job --schedule backup` shows its runs.

After each backup the clean-up keeps the newest `backup.keep.last` archives and, for each of the most recent `daily`
days, `weekly` weeks and `monthly` months that have a backup, the newest one of it. Times in file names are UTC; `dir
backup` shows them in local time (`TZ`).

Besides the archives, `/backups` holds the copies of files a job changed (`protection.originals`, for `undo job`) and,
while a backup runs, its staging folder. Neither is removed by the clean-up; delete old copies of originals by hand
once you no longer need to undo those jobs.
<!-- aquarium:begin block backup-encryption -->

## Encryption

With `backup.encrypt: true` the program encrypts every archive with AES-256-GCM; the file name ends in `.enc`. The
password comes from the Docker secret `backup_password`. `verify` and `restore` need the password the archive was made
with: after changing the secret, older archives need the old password. **A lost password means a lost backup**: keep
it outside the program, for example in a password manager. An encrypted archive can be checked only with the
program.
<!-- aquarium:end block backup-encryption -->

## External data

The backup covers only the program's own data. Data in external folders or databases needs a backup of its own,
through the external system or through the program; the plan records which one.
