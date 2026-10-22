# Backup and restore (BAK)

Every program that owns data can back it up, verify the backup and restore it safely. Load this file when the `backup`
block is kept (the default) and for the mandatory item `backup`.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## BAK-01 Backup is a default-kept block

**Rule.** The `backup` block stays unless the user explicitly refuses it (BLK-04). It provides the commands `backup`
(create), `verify`, `dir backup` (list), `restore` and the clean-up according to `backup.keep` in YAML, which runs
after each backup without asking (CLI-07) and never removes the archive a restore brings back. The backup
before every migration (DAT-04) uses the same function. In the web interface the "Backup" page (admin only) offers the
same functions, and the status page shows the last backup (UI-13).

**Why.** Users of self-hosted programs rarely plan backups until they need one. A built-in, tested backup with a safe
restore is the cheapest insurance a program can offer.

**Rejected alternatives.** "Leave backups to the NAS": a snapshot of a running SQLite file can be inconsistent, and
NAS backups do not know about schema versions.

**Applies when.** Always, unless refused.

---

## BAK-02 What is backed up

**Rule.** The backup contains everything the program owns on `/data`, except logs, caches and temporary files:

- SQLite databases, as a consistent snapshot through the SQLite backup API,
- TinyDB files,
- `user_settings.xml`,
- job status and login data (they live in the databases or on `/data`),
- generated keys stored on `/data`.

Not included: secrets mounted under `/run/secrets` (they belong to the deployment, SEC-05), the read-only reference
database (it ships with the program), and external data (BAK-08). A backup and a `dump` (DAT-06) stay separate.

**Why.** A restore must bring back a working program, not just its data files. Copying a live SQLite file can capture
a half-written transaction; the backup API cannot.

**Rejected alternatives.** "Copy the `/data` folder": inconsistent databases. "Back up only the databases": settings
and login data would be lost.

**Applies when.** The `backup` block is kept.

---

## BAK-03 Archive, `manifest.json`, `SHA256SUMS`

**Rule.** A backup is one archive named `<program_name>-<version>-backup-<UTC timestamp>.tar.gz` (for example
`myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz`; an encrypted one ends in `.tar.gz.enc`). An existing archive is never
replaced: a backup in the same second, for example the safety copy of a restore, takes the next free second. It
contains:

- `manifest.json`: program name and version, creation time (UTC), the schema version of every database and of the
  settings file, and every file with size and SHA-256,
- `SHA256SUMS`, so that the archive can be checked without the program (`sha256sum -c`),
- the backed-up files.

`manifest.json` and `SHA256SUMS` are generated from the same data; a test checks they agree. `manifest.json` is a
listed format exception (FMT-03).

**Why.** The manifest lets the program decide whether and how to restore; `SHA256SUMS` lets anyone verify a backup
with standard tools, even when the program is gone. Both follow established practice (for example Home Assistant,
Paperless).

**Rejected alternatives.** "A database dump as the backup": loses non-database files and schema information. "A
proprietary archive format": unreadable without the program.

**Applies when.** The `backup` block is kept.

---

## BAK-04 Safe restore

**Rule.** `restore`:

1. shows a preview (what is in the backup, which version, what will be replaced),
2. warns and requires confirmation (`--yes` for automation, CLI-07),
3. refuses while jobs are running (exit code 7) and puts the web interface into maintenance mode,
4. makes a safety copy of the current state with the backup function,
5. restores atomically through a temporary directory, then switches over,
6. migrates backups from older versions afterwards (DAT-04) and refuses backups from newer versions (exit code 6).

**Why.** A restore replaces everything; a failed or mistaken restore must never leave the program worse off than
before. The safety copy makes even a wrong restore reversible.

**Rejected alternatives.** "Overwrite files in place": an interruption leaves a mix of old and new state. "Restore
newer backups and hope": the old program cannot know the newer schema.

**Applies when.** The `backup` block is kept.

---

## BAK-05 Backup location and the same-disk warning

**Rule.** Backups go to the separate volume `/backups`. The assistant recommends placing it on another disk, a NAS
share or S3, and warns if it is on the same disk as `/data`. Where the program can detect that both volumes are on the
same device, it shows the warning on the status page and in `status`.

**Why.** A backup on the same disk as the data dies with that disk.

**Rejected alternatives.** "A folder inside `/data`": the backup would be backed up into itself and lost with it.

**Applies when.** The `backup` block is kept.

---

## BAK-06 Schedule: recommended, user decides

**Rule.** The assistant recommends a schedule; the user decides. Web containers, which run permanently, use the
built-in scheduler. CLI containers, which run per job, get ready-made host snippets for each chosen deployment target
(for example Unraid User Scripts, TrueNAS cron jobs, the Synology Task Scheduler, cron or a systemd timer). Clean-up
follows `backup.keep`.

**Why.** Backups that depend on remembering them do not happen. The container type decides where a schedule can run.

**Rejected alternatives.** "A scheduler in every container": CLI containers are not running between jobs.

**Applies when.** The `backup` block is kept.

---

## BAK-07 Encryption: recommended for sensitive data, user decides

**Rule.** For personal, financial or health data the assistant recommends encrypting backups; the user decides. The
`backup-encryption` block encrypts the archive with AES-GCM through `cryptography`; the password comes from a Docker
secret (SEC-05). `verify` and `restore` of an encrypted backup need the same password. The documentation states that a
lost password means a lost backup.

**Why.** Backups often leave the protected system (NAS share, cloud). Encryption keeps sensitive data safe there.

**Rejected alternatives.** "Always encrypt": a forgotten password destroys every backup, which is worse than an
unencrypted backup of harmless data. "Password in YAML": it would sit next to the data it protects.

**Applies when.** The `backup` block is kept.

---

## BAK-08 Backing up external data is always offered

**Rule.** If the program processes data in an external system (DAT-01), for example a PostgreSQL database, the
assistant always offers a backup of that data too, and the user decides how: through the program (for example with the
database's own dump tool as a bundled tool, called through a tool adapter) or through the external system's own
backup.

**Why.** The program's own backup is worthless if the data it processes is gone. Users assume "backup" covers
everything unless they are told otherwise.

**Rejected alternatives.** "External data is the user's business": then the user must at least be asked.

**Applies when.** The program uses external data.

---

## BAK-09 Backup tests

**Rule.** Tests cover: the round trip (backup, restore, identical state), error cases (damaged archive, wrong
checksum, wrong password, newer version, running jobs, full disk), property-based tests for the manifest (QUA-12), and
an end-to-end test in the container with real volumes.

**Why.** An untested backup is a hope, not a backup. The error cases are where restores fail in practice.

**Rejected alternatives.** "Test the happy path": the happy path is not the one users depend on.

**Applies when.** The `backup` block is kept.
