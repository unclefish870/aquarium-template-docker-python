# Backup and restore (BAK)

Every program that owns data can back it up, verify the backup and restore it safely. Load this file whenever backup or
restore is touched, and for the mandatory item `backup`.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## BAK-01 Backup is part of the core

**Rule.** Every program has backup (BLK-01). It provides the commands `backup` (create), `verify`, `dir backup` (list),
`restore` and the clean-up according to `backup.keep` in YAML, the number of the newest backups that stay (at least two,
by default five), which runs after each backup without asking (CLI-07) and never removes the archive a restore brings
back. The backup before an update and before migrations (DAT-04) uses the
same function.
SQLite databases are copied with SQLite's online backup API and checked with `integrity_check` (DAT-14). In the Vue
app the backups page (administrators only) offers the same functions and uploads and downloads backups through the
module `transfer` (STK-02), and the status page shows the last backup and where it went (UI-13).

**Why.** Users of self-hosted programs rarely plan backups until they need one. A built-in, tested backup with a safe
restore is the cheapest insurance a program can offer.

**Rejected alternatives.** "Leave backups to the NAS": a snapshot of a running SQLite file can be inconsistent, and
NAS backups do not know about schema versions. "Backup as an optional block": almost every program needs it, and
removing it also removes the backup before migrations.
---

## BAK-02 What is backed up

**Rule.** The backup contains everything the program owns on `/config`, except logs, caches and temporary files:

- SQLite databases, as a consistent snapshot through the SQLite backup API, from a connection of its own that writes
  nothing, in one step (`pages=-1`, a structural test refuses every other): a step-wise copy begins anew at every
  commit of another connection and never ends while the program writes; the copy is checked with `integrity_check`,
- the documents (`documents/`, DAT-07),
- settings, job status and login data (they live in the databases),
- generated keys stored on `/config`, except the key that signs the backups (BAK-03), and the web interface's secret
  key only when `web.backup_key` is on (SEC-08): without it a restore keeps the key of the installation it runs on, and in
  another installation the secrets sealed with the old key cannot be opened (SEC-05),
- with an external database of the program's own (DAT-13), that database as the **second part**: every table of the
  program's models, the last number each gave and its Alembic revisions, read in one transaction of one snapshot, so
  that all tables come from the same moment, as JSON lines in `external/` of the archive and listed in the manifest
  with the number of their form. The form is the same for every supported database: each column has one of ten kinds
  (`portable.py` of the gateway), read and written through the column types of the gateway, so a backup of one
  database restores into any other. A column without a kind, a sequence of its own or a value another database cannot
  hold fails the backup by name; nothing is left out. The database belongs to the program alone: a restore replaces
  everything in its schema.

Not included: secrets mounted under `/run/secrets` (they belong to the deployment, SEC-05), the kept results
(`/config/documents/results.tinydb`) and the rack cache on its tmpfs (DAT-18), whatever `backup.exclude` says (a restore leaves it alone
too), the lock files in `/config/locks`, the read-only reference
database (it ships with the program), the record of which data volume the config volume belongs to (it belongs to the installation,
CTR-13), the folders of a running or failed update (DAT-04; restored, they would put their old copies over the restored
databases at the next start, so a restore leaves them alone too), the working data on `/data`, external paths and foreign databases (BAK-08). A backup and an export of a list (DAT-06) stay separate.

**Why.** A restore must bring back a working program, not just its data files. Copying a live SQLite file can capture
a half-written transaction; the backup API cannot.

**Rejected alternatives.** "Copy the `/config` folder": inconsistent databases. "Back up only the databases": generated
keys and the documents would be lost. "A step-wise copy that lets writers through": with writers at work it never
ends.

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
- `SHA256SUMS`, so that the archive can be checked without the program (`sha256sum -c`); it covers `manifest.json` too,
- `SHA256SUMS.sig`, the Ed25519 signature of `SHA256SUMS`, and `backup_signing.pub`, the public key that checks it,
- the backed-up files.

**Signature.** The private key is made at the first start in `/config/keys/backup_signing.key` (`0640`, like the web's
secret key) and is never backed up and never on the data volume: in an unencrypted archive on the NAS, anyone who can
read the share could sign a changed one. As the Docker secret `backup_signing_key` it survives the loss of `/config`.
Every read of an archive checks the signature and the checksums; a missing or wrong signature is a damaged archive
(exit code 5). The key's **fingerprint** (SHA-256 of the public key, in groups) is shown by `status`, the status page and
the setup page, and `docs/backup.md` names the `openssl` commands that check an archive without the program. An archive
another key signed (a new installation after the loss of `/config`, or a stranger) is handled by
`backup.signature`: `soft` (the default) restores it after the safety copy and warns (`backup_other_key`, a
notification); `strict` asks for its fingerprint first (the preview in the terminal, `--signed-by <fingerprint>` for
scripts, a check box on the setup page) and, with the key as a Docker secret, refuses it unless `--signed-by` names it.
No setting locks a user out: a refusal names the way to restore.

`manifest.json` and `SHA256SUMS` are generated from the same data; a test checks they agree. `manifest.json` is a
listed format exception (FMT-03). `verify` reads every file against its checksum and keeps the result in the file
cache (DAT-18) for the archive as it is (name, size, modification time, inode): `dir backup`, the backups page and the
status page show the last check without reading the archive again, and a changed archive counts as unchecked. A
restore never trusts that result; it checks every file itself (BAK-04).

**Why.** The manifest lets the program decide whether and how to restore; `SHA256SUMS` lets anyone verify a backup
with standard tools, even when the program is gone. Named after the version of its data, the backup before an update shows which version to go back to.

**Rejected alternatives.** "A database dump as the backup": loses non-database files and schema information. "A
proprietary archive format": unreadable without the program. "Checksums without a signature": anyone who can write to
the share can change an archive and its checksums together. "The signing key in the backup": it would travel with the
archives it is meant to protect.

---

## BAK-04 Safe restore

**Rule.** `restore`:

1. shows a preview (what is in the backup, which version, what will be replaced),
2. warns and requires confirmation (`--yes` for automation, CLI-07),
3. refuses while jobs are running (exit code 7) and puts the web interface into maintenance mode,
4. makes a safety copy of the current state with the backup function,
5. restores atomically through a temporary directory, then switches over while no process has the databases open,
6. migrates backups from older versions afterward (DAT-04) and refuses backups from newer versions (exit code 6),
7. raises every counter of the table `version` by a random amount, so that no process keeps a cached value of the data
   before (DAT-18).

The processes of a database share multiwriter's files, named after the database's path (DAT-11): a file switched
under an open connection would leave that process on the old file and spoil the new one. So a restore runs in two
halves (`platform/restore_handover.py`):

- **The job** checks and extracts the backup into a staging folder and makes the safety copy while everything runs;
  then it writes the handover into the run folder in memory and leaves the switch to one that can make sure no process
  has the databases open. A pending handover is maintenance: no job starts, the web shows the maintenance page, the
  event table waits.
- **The switch**, with `serve` running, is `serve`'s: it holds the Steward's requests, ends every process with a
  database (the web workers, the worker process, `mcp`), empties the rack cache, and runs the switch in a child of its
  own, which then prepares as at every start; afterward it starts the processes again, and the held requests go on.
  The Watcher ends every other registered process after five seconds (reason `restoring`, no fault of a request); a
  command line's parent starts its child again once the switch is over, with the same request ID. Without `serve`, the
  process that started the job and waits for it switches, the command line's. When the processes with a database have
  not ended after two minutes, `serve` gives the switch up, starts them again, and the data stays as it was. The log
  says `restore_switch` at each step.
- **The switch itself** takes multiwriter's lock of every database exclusively, so that it runs only while no process,
  no other thread of its own either, has one open. A connection opens the file before it takes that lock, so every
  opening holds a lock of Aquarium's own around both (`database_engine.opening()`), which the switch takes as well: one
  that opens meanwhile waits, then starts on the new file and on fresh shared files, the first process alone, because
  it switches the restored file to WAL. The switch takes the locks of all databases at once and holds none while it
  waits, since a process with one database open may need another one to end. After 30 seconds it gives up
  (`database_in_use`). It holds `locks/documents.lock` exclusively while it moves `documents/`, so that no write of the
  Scribe lands between the two moves (DAT-07). A connection that still finds a replaced file opens the new one at its
  next use (DAT-14), a net beside the rule.

The handover lives in memory: a restart of the container forgets it, and the staging folders it names on `/config` are
removed as left over. A restore without a job, such as the way back of a failed update (DAT-04), switches at once in
its own process.

The archive is taken into `/config/inbox/` first, through the file gateway from `/data/backups`, from anywhere in
`/data` or an external path (`restore --from <file>`), from the standard input (`restore -`, with `--yes` or
`--dry-run`) or as an upload through `transfer` (the backups page, the setup page); its signature and every checksum are
checked there before anything changes (BAK-03). With an external database both parts are restored together, since the
database's revisions must fit the program's; `--internal-only` (also in the API and on the backups page) restores
`/config` alone, for when the database cannot be reached. The old state of the database goes only once `/config` is
switched: PostgreSQL and SQLite hold the restore in one transaction, MariaDB and MySQL keep the old tables under other
names beside the new ones and take them back after a failure. While they do, the table `aquarium_restore` names the
safety copy, and removing it is the one step from which the new state counts; if it stays behind because the process or
the server ended, every use of the database is refused with `external_db_interrupted` until a backup is restored, and
that restore makes no copy of the half. When the backup holds an external database and none is set up on this
installation, the preview says so instead of refusing, and a yes to it restores `/config` alone: in the terminal, on the
backups page and on the setup page. A restore nobody was asked about (`--yes`, the API without `internal_only`) refuses
and names the option, so that no part of a backup is ever left out unnoticed.

A new installation restores the same way. As long as no account exists and `/data/backups` holds backups (a new
computer, a lost `/config`), the page that creates the first account (PLN-05) offers, after the one-time code, to restore
one of them instead, listed by name (version, time, encrypted or not, BAK-03); the restore runs as a job, and the
page then leads to the sign-in. With `password_setup: terminal` the page names the `restore` command.

**Why.** A restore replaces everything; a failed or mistaken restore must never leave the program worse off than
before. The safety copy makes even a wrong restore reversible. Because the backups lie on `/data` (BAK-05), a new
installation finds them, and its first page is where users look.

**Rejected alternatives.** "Overwrite files in place": an interruption leaves a mix of old and new state. "Switch the
files while the processes run and let each open the new one": a process with an open connection stays on the shared
files of the old database and spoils the new one. "Restore
newer backups and hope": the old program cannot know the newer schema. "Restore a new installation only from the
terminal": the users who need it most are the ones without a terminal at hand.

---

## BAK-05 Backup location and the same-disk warning

**Rule.** Every backup goes to the fixed folder `backups/` of the data volume `/data`, which may be a NAS share
(CTR-13). It is made whole on `/config` first, in the outbox `/config/outbox/backups/` (snapshot, archive, signature,
with a check of the free space); then the file gateway copies it to `/data/backups` as a part file, renames it when
complete and reads its checksum back. The newest delivered backup stays in the outbox as the one local copy, for a
restore while `/data` is away. If `/data` cannot be reached, the backup waits in the outbox: `backup`, `dir backup`,
`status` and the status page say so, the worker delivers it once `/data` is back, and the clean-up waits too. The
waiting backups are bounded as well: only the newest `backup.keep` of them stay, the oldest go first, each with a
warning in the log (`backup_dropped`), so that `/config` never fills up with backups that cannot leave. Only the
backup function writes to `backups/`; no other command may (SEC-03). The assistant recommends placing `/data` on another
disk or a NAS share, and warns if it is on the same disk as `/config`. Where the program can detect that both volumes
are on the same device, it shows the warning on the backups page, in `status` and in `dir backup`.

**Why.** A backup on the same disk as the data dies with that disk. Writing a single archive is safe on a network
share, unlike the locks of a running database. The data volume is mounted anyway, so the backups need no volume of their
own, and a new installation on the same data volume finds them (BAK-04).

**Rejected alternatives.** "A folder inside `/config`": the backup would be backed up into itself and lost with it. "A
volume of its own for backups": one more mount point on every deployment target, which users forget or leave on the
local disk.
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
---

## BAK-07 Encryption: recommended for sensitive data, user decides

**Rule.** For personal, financial or health data the assistant recommends encrypting backups; the user decides. The
`backup-encryption` block encrypts the archive with AES-GCM through `cryptography`; the password comes from a Docker
secret (SEC-05). The archive is signed first, then encrypted (BAK-03). `verify` and `restore` of an encrypted backup need the same password. The documentation states that a
lost password means a lost backup.

**Why.** Backups often leave the protected system (NAS share, cloud). Encryption keeps sensitive data safe there.

**Rejected alternatives.** "Always encrypt": a forgotten password destroys every backup, which is worse than an
unencrypted backup of harmless data. "Password in YAML": it would sit next to the data it protects.

---

## BAK-08 Backing up external data is always offered

**Rule.** The program's own external database is part of every backup (BAK-02). For the other data outside the
program, the working data on `/data`, external paths and foreign databases (DAT-01), the assistant always offers a
backup too, and the user decides how: through the program (for example with a tool of the external system, called
through a tool adapter) or through the external system's own backup. The plan records the answer (PLN-05).

When a program keeps working files on `/data` alongside rows in its own database, a backup holds the database as one
consistent state while `/data` is backed up separately, so the two can diverge after a restore. Every such module
follows the pattern shown in the example module (`file_check.py`, `transfer_files.py`, `check file`):

- **Immutable originals:** incoming files on `/data` are never overwritten (`new_only` in the file gateway, ARC-14).
- **SHA-256 in the database:** the SHA-256 computed while writing the file (never a second read) is stored with the
  file's path and size in the program's database.
- **Idempotent imports:** importing the same bytes under the same name again changes nothing (completing a missing
  database record if an earlier import ended before writing it); different bytes under an existing name are refused.
- **A `check` command (CLI-04):** reads the file and compares its SHA-256 with the recorded one, reporting `intact`,
  `changed` or `unknown` (exit code 5 unless `intact`).
- **A check after a restore:** the module registers a `RestoreCheck` in `parts.restore_checks` (`src/app/wiring.py`,
  like `CheckAfterRestore` of the example module): a `name` and a call that returns what it compared (`checked`,
  `missing`, `changed`, `unrecorded`, a few `examples`, the `command` of the full comparison). It runs once the
  restored data is in place and the job is open again, in the process that ends the restore, and must be quick:
  whether each recorded file is there and has its size, and which files have no record; never reading the files,
  which `check` does one at a time, and asking the database for the records in groups, never one query per file. All
  checks together have one minute: the call gets the moment it ends (`until`, of `time.monotonic()`) and raises
  `TimeoutError` past it; a check that runs out of time or fails is named as an error of its own. It changes nothing; the restore stands and ends with exit code 0 whatever it finds; the report, the backups page and
  the event `restore_checked` (a warning when anything does not match) name the difference.

**Why.** The program's own backup is worthless if the data it processes is gone. Users assume "backup" covers
everything unless they are told otherwise. Recording immutable originals with their SHA-256 makes any mismatch between
the restored database and `/data` visible instead of silent, and the check after a restore names it at once, before
anyone works on data that no longer fits.

**Rejected alternatives.** "External data is the user's business": then the user must at least be asked. "Pack `/data`
into the program's own backup": working data can be large and lives on `/data` so that backups of `/config` stay small
and fast; immutable originals with recorded checksums make divergence after a restore visible instead.

**Applies when.** The program uses external data.

---

## BAK-09 Backup tests

**Rule.** Tests cover: the round trip (backup, restore, identical state), error cases (damaged archive, wrong
checksum, missing or wrong signature, another key in both modes, wrong password, newer version, running jobs, full
disk, `/data` away), property-based tests for the manifest (QUA-12), and end-to-end tests in the container with real
volumes; with an external database, the round trip of both parts from each supported database into each
(`tests/contract/test_external_backup_contract.py`, with real servers in `tests/e2e/database`), and a restore that fails
or ends at each of its steps.

**Why.** An untested backup is a hope, not a backup. The error cases are where restores fail in practice.

**Rejected alternatives.** "Test the happy path": the happy path is not the one users depend on.
