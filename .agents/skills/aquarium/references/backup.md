# Backup and restore (BAK)

Every program that owns data can back it up, verify the backup and restore it safely. Load this file when the `backup`
block is kept (the default) and for the mandatory item `backup`.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## BAK-01 Backup is part of the core

**Rule.** Every program has backup (BLK-01). It provides the commands `backup` (create), `verify`, `dir backup` (list),
`restore` and the clean-up according to `backup.keep` in YAML, the number of the newest backups that stay (at least two,
by default five), which runs after each backup without asking (CLI-07) and never removes the archive a restore brings
back. The backup before an update and before migrations (DAT-04) uses the
same function.
SQLite databases are copied with SQLite's online backup API and checked with `integrity_check` (DAT-14). In the Vue
app the backups page (administrators only) offers the same functions, and the status page shows the last backup and
where it went (UI-13).

**Why.** Users of self-hosted programs rarely plan backups until they need one. A built-in, tested backup with a safe
restore is the cheapest insurance a program can offer.

**Rejected alternatives.** "Leave backups to the NAS": a snapshot of a running SQLite file can be inconsistent, and
NAS backups do not know about schema versions. "Backup as an optional block": almost every program needs it, and
removing it also removes the backup before migrations.

**Applies when.** Always.
---

## BAK-02 What is backed up

**Rule.** The backup contains everything the program owns on `/config`, except logs, caches and temporary files:

- SQLite databases, as a consistent snapshot through the SQLite backup API,
- TinyDB files,
- settings, job status and login data (they live in the databases),
- generated keys stored on `/config`.

Not included: secrets mounted under `/run/secrets` (they belong to the deployment, SEC-05), the file cache
`/config/cache`, whatever `backup.exclude` says (DAT-18; a restore leaves it alone too), the read-only reference
database (it ships with the program), the record of which data volume the config volume belongs to (it belongs to the installation,
CTR-13), the folders of a running or failed update (DAT-04; restored, they would put their old copies over the restored
databases at the next start, so a restore leaves them alone too), the working data on `/data` and external data (BAK-08). A backup and a `dump` (DAT-06) stay separate.

**Why.** A restore must bring back a working program, not just its data files. Copying a live SQLite file can capture
a half-written transaction; the backup API cannot.

**Rejected alternatives.** "Copy the `/config` folder": inconsistent databases. "Back up only the databases": generated
keys and the files of TinyDB would be lost.

**Applies when.** Always.

---

## BAK-03 Archive, `manifest.json`, `SHA256SUMS`

**Rule.** A backup is one archive named `<program_name>-<version>-backup-<UTC timestamp>.tar.gz` (for example
`myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz`; an encrypted one ends in `.tar.gz.enc`). The version is the one
the data belongs to: the backup before an update carries the previous version, or the running one if no version was
recorded. An existing archive is never replaced: a backup in the same second, for example the safety copy of a
restore, takes the next free second. It contains:

- `manifest.json`: program name, the version the data belongs to, creation time (UTC), the reason (`manual`,
  `scheduled`, `update`, `migration`, `restore`), the schema version of every database, and every file with size and
  SHA-256,
- `SHA256SUMS`, so that the archive can be checked without the program (`sha256sum -c`),
- the backed-up files.

`manifest.json` and `SHA256SUMS` are generated from the same data; a test checks they agree. `manifest.json` is a
listed format exception (FMT-03). `verify` reads every file against its checksum and keeps the result in the file
cache (DAT-18) for the archive as it is (name, size, modification time, inode): `dir backup`, the backups page and the
status page show the last check without reading the archive again, and a changed archive counts as unchecked. A
restore never trusts that result; it checks every file itself (BAK-04).

**Why.** The manifest lets the program decide whether and how to restore; `SHA256SUMS` lets anyone verify a backup
with standard tools, even when the program is gone. Both follow established practice (for example Home Assistant,
Paperless). Named after the version of its data, the backup before an update shows which version to go back to.

**Rejected alternatives.** "A database dump as the backup": loses non-database files and schema information. "A
proprietary archive format": unreadable without the program.

**Applies when.** Always.

---

## BAK-04 Safe restore

**Rule.** `restore`:

1. shows a preview (what is in the backup, which version, what will be replaced),
2. warns and requires confirmation (`--yes` for automation, CLI-07),
3. refuses while jobs are running (exit code 7) and puts the web interface into maintenance mode,
4. makes a safety copy of the current state with the backup function,
5. restores atomically through a temporary directory, then switches over,
6. migrates backups from older versions afterwards (DAT-04) and refuses backups from newer versions (exit code 6),
7. raises every counter of the table `version` by a random amount, so that no process keeps a cached value of the data
   before (DAT-18); the web workers and the worker process open the restored file at their next use (DAT-14).

A new installation restores the same way. As long as no account exists and `/data/backups` holds backups (a new
computer, a lost `/config`), the page that creates the first account (PLN-05) offers, after the one-time code, to restore
one of them instead, listed by name (version, time, encrypted or not, BAK-03); the restore runs as a job, and the
page then leads to the sign-in. With `password_setup: terminal` the page names the `restore` command.

**Why.** A restore replaces everything; a failed or mistaken restore must never leave the program worse off than
before. The safety copy makes even a wrong restore reversible. Because the backups lie on `/data` (BAK-05), a new
installation finds them, and its first page is where users look.

**Rejected alternatives.** "Overwrite files in place": an interruption leaves a mix of old and new state. "Restore
newer backups and hope": the old program cannot know the newer schema. "Restore a new installation only from the
terminal": the users who need it most are the ones without a terminal at hand.

**Applies when.** Always.

---

## BAK-05 Backup location and the same-disk warning

**Rule.** Every backup goes to the fixed folder `backups/` of the data volume `/data`, which may be a NAS share
(CTR-13): every archive is written as a temporary file, renamed when complete, and its checksum is read back. Only the
backup function writes there; no other command may (SEC-03). The assistant recommends placing `/data` on another
disk or a NAS share, and warns if it is on the same disk as `/config`. Where the program can detect that both volumes
are on the same device, it shows the warning on the status page and in `status`.

**Why.** A backup on the same disk as the data dies with that disk. Writing a single archive is safe on a network
share, unlike the locks of a running database. The data volume is mounted anyway, so the backups need no volume of their
own, and a new installation on the same data volume finds them (BAK-04).

**Rejected alternatives.** "A folder inside `/config`": the backup would be backed up into itself and lost with it. "A
volume of its own for backups": one more mount point on every deployment target, which users forget or leave on the
local disk.

**Applies when.** Always.
---

## BAK-06 Schedule: recommended, user decides

**Rule.** The assistant recommends a schedule; the user decides. The backup schedule is a preset entry of the
program's schedules (DAT-16), changed like every other schedule in the Vue app, the CLI or the API. Clean-up follows
`backup.keep`.

**Why.** Backups that depend on remembering them do not happen. One scheduler for every command means the backup
schedule survives restarts and restores like any other.

**Rejected alternatives.** "A separate backup scheduler with its own settings": a second mechanism next to the
schedules. "Host snippets for cron or the NAS's task scheduler": every program container runs permanently (CTR-10),
so the schedule belongs inside it.

**Applies when.** Always.
---

## BAK-07 Encryption: recommended for sensitive data, user decides

**Rule.** For personal, financial or health data the assistant recommends encrypting backups; the user decides. The
`backup-encryption` block encrypts the archive with AES-GCM through `cryptography`; the password comes from a Docker
secret (SEC-05). `verify` and `restore` of an encrypted backup need the same password. The documentation states that a
lost password means a lost backup.

**Why.** Backups often leave the protected system (NAS share, cloud). Encryption keeps sensitive data safe there.

**Rejected alternatives.** "Always encrypt": a forgotten password destroys every backup, which is worse than an
unencrypted backup of harmless data. "Password in YAML": it would sit next to the data it protects.

**Applies when.** Always.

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

**Applies when.** Always.
