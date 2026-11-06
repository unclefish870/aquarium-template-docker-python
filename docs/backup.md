# Backup

How the program backs up its data, how to check and restore a backup, and how to keep backups safe.

## What a backup contains

Everything the program owns on `/data`, except logs, caches and temporary files (`backup.exclude`): the databases as a
consistent snapshot, also while the program writes (the settings are in them), and any other file the program keeps
there. A file that disappears while the backup runs is left out. Not included: Docker secrets, the shipped reference
database, the record of which `/storage` the data belongs to, the working data on `/storage`, and data in external
folders or databases.

## Commands

| Command | What it does |
| --- | --- |
| `backup` | creates an archive in `/storage/backups` and removes older ones according to `backup.keep` |
| `dir backup` | lists the archives, newest first, each with its last check |
| `verify <name>` | checks every file of an archive against its checksums; exit code `5` if anything does not match; the result is kept in `/data/cache` until the archive changes, so that `dir backup`, the backups page and the status page show it without reading the archive again; a restore always checks every file itself |
| `restore <name>` | shows what the archive brings back, asks, backs up the current state, then replaces the data |

`restore` checks the whole archive before it changes anything, never removes the archive it restores, and refuses
archives of a newer program version (exit code `6`); an older archive is migrated after the restore. These commands
work on data of any version, so that an older program can roll back after a failed update. If the program is stopped
while it switches the data over, its next start puts the data back as it was.

## Before an update

At every start the program compares its version with the one that last ran on the data. When a new version starts on
older data, it first makes a backup with the reason `update`, named after the previous version (for example
`myprog-1.3.2-backup-….tar.gz` before 1.4.0 migrates), then migrates. If a migration fails, the program puts its
databases back as they were: the previous version finds its data unchanged. The web server then answers every page
with a notice that names both versions and the backup, `health` reports the container as unhealthy, and every command
stops with the same message (exit code `6`). Put the previous image back and report the problem; nothing needs to be
restored. Database migrations without a new version also start with a backup (reason `migration`).

## Restoring into a new installation

A new computer or a lost `/data` volume: mount the same `/storage` and start the program. As long as there is no
account, the page that creates the first one offers, after the one-time code from the container log, to restore one
of the backups in `/storage/backups` instead; afterwards you sign in with the restored accounts. From a terminal,
`restore <name>` does the same.

A restore is refused while a job runs (exit code `7`), and no job starts while a restore runs.

## The archive

An archive is named `<program>-<version>-backup-<UTC time>.tar.gz`. It contains `manifest.json` with program,
the version the data belongs to, time, reason and the schema version of every database, `SHA256SUMS`, and the files
below `data/`. You can
check it without the program:

```text
mkdir check && tar -xzf myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz -C check && cd check && sha256sum -c SHA256SUMS
```

## Where backups go

Backups go to the folder `backups/` of the storage `/storage`. Put `/storage` on another disk, a NAS share or S3: a
backup on the same disk as the data is lost with that disk. `status` and `dir backup` warn when `/storage` and `/data`
are on the same disk. Only the backup commands write to `backups/`.

## Schedule and clean-up

The backup schedule is the preset schedule `backup` (`0 3 * * *`, every day at 03:00 local time, `TZ`), off at first:
`edit schedule backup --enabled yes` turns it on, `--when` changes the time. It is a schedule like every other
(docs/cli.md, `dir schedule`); `dir job --schedule backup` shows its runs.

After each backup the clean-up keeps the newest `backup.keep.last` archives and, for each of the most recent `daily`
days, `weekly` weeks and `monthly` months that have a backup, the newest one of it. Times in file names are UTC; `dir
backup` shows them in local time (`TZ`).

Besides the archives, `/storage/backups` holds, while a backup runs, its staging folder. The copies of files a job
changed (`protection.originals`, for `undo job`) are in `/storage/originals`; the clean-up does not remove them, so
delete old ones by hand once you no longer need to undo those jobs.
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
