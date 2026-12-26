# Backup

## Overview

For users and operators: how the program backs up its data, how to check and restore a backup, also into a new
installation, and how to keep backups safe. The settings of the backup (how many to keep, what is left out, how a
signature is checked) are in [configuration.md](configuration.md); what the program keeps where is in
[data.md](data.md).

## What a backup contains

Everything the program owns on `/config`, except logs, caches and temporary files (`backup.exclude`): the databases as a
consistent snapshot, also while the program writes (the settings are in them), and any other file the program keeps
there. A file that disappears while the backup runs is left out. Not included: Docker secrets, the key that signs the
backups, the shipped reference database, the record of which `/data` the data belongs to, the copies and notes of an
update (`/config/update/`, `update.partial/`, `update.failed`), the working data on `/data`,
and data in external folders or in a database another system owns.
<!-- aquarium:begin block external-db -->

With an external database of its own ([data.md](data.md)), every backup has a second part: all tables, the last number
each of them gave, and the revisions it is at, every table from the same moment.
Its form is the same for PostgreSQL, MariaDB, MySQL and a SQLite file, so a backup of one restores into any other <!-- aquarium:part database-servers -->
([data.md](data.md#moving-to-another-database)). <!-- aquarium:part database-servers -->
The database must be reachable: while it is away, a backup fails and
says so, the backup before an update too, so that an update never migrates without a backup of both parts. The export is
made on `/config` first, like the rest, and needs room there as large as the database's tables.

What only one database has, such as a type of an extension or a sequence of its own in PostgreSQL, fails the backup with
the name of the column (`external_backup_type`), so that none looks complete while something is missing. A table without
a primary key keeps no order of its rows.
<!-- aquarium:end block external-db -->

## Commands

| Command | What it does |
| --- | --- |
| `backup` | creates an archive in `/data/backups` and removes older ones according to `backup.keep` |
| `dir backup` | lists the archives, newest first, each with its last check |
| `verify <name>` | checks the signature and every file of an archive against its checksums and names the key that signed it; exit code `5` if anything does not match; the result is kept until the archive changes, so that `dir backup`, the backups page and the status page show it without reading the archive again; a restore always checks every file itself |
| `restore <name>` | shows what the archive brings back, asks, backs up the current state, then replaces the data; with `backup.signature: strict`, `--signed-by <fingerprint>` confirms the key of a backup another key signed |
| `restore <name> --internal-only` | restores only `/config` and leaves the external database as it is (External data) | <!-- aquarium:block external-db --> |

`restore` checks the whole archive and its signature before it changes anything, never removes the archive it
restores, and refuses archives of a newer program version (exit code `6`); an older archive is migrated after the
restore. These commands
work on data of any version, so that an older program can roll back after a failed update. If the program is stopped
while it switches the data over, its next start puts the data back as it was.

A restore runs in two halves, so that the program need not be stopped for it. The first half is a job like any other:
it fetches and checks the archive, makes the safety backup and lays the data out on `/config`, while the program goes
on as before. The second half is the switch, which `serve` makes (`restore_switch`): the Stewards hold new requests,
every process with a database ends, the Watcher ends one that is still there after five seconds, and no document is
written meanwhile (the lock `locks/documents.lock`); a child of `serve` then switches the files while none has them
open and moves the version counters, so that no cached copy of the data before is taken for the restored data.
It also empties Halo 2, the rack cache. <!-- aquarium:part rack-cache -->
Then every process starts again, and the requests that waited go on. From the end of the first half
to the end of the switch the program is in maintenance: the web shows its maintenance page, no job starts, and a
command started meanwhile waits until the switch is over. A switch that does not begin within two minutes is given up,
and the data stays as it was. While `serve` does not run, the command line that started the restore makes the switch
itself.

## Before an update

At every start the program compares its version with the one that last ran on the config volume. When a new version
starts on older data, it first makes a backup with the reason `update`, named after the previous version (for example
`myprog-1.3.2-backup-….tar.gz` before 1.4.0 migrates), then migrates. If a migration fails, the program puts its
databases back as they were: the previous version finds its data unchanged. The web server then answers every page with
a notice that names both versions and the backup, `health` reports the container as unhealthy, and every command stops
with the same message (exit code `6`). Put the previous image back and report the problem; nothing needs to be restored.
Database migrations without a new version also start with a backup (reason `migration`).

## Signature

Every archive is signed with Ed25519. The private key is made at the first start in `/config/keys/backup_signing.key`
(readable only by the program's user and group) and never goes into a backup or onto `/data`: anyone who can read an
archive on the NAS could otherwise sign a changed one. A restore on the same `/config` keeps the key.

Every read checks the signature and the checksums. An archive someone changed without signing it again, or one that
was cut off, is refused like a damaged one (exit code `5`), whatever the setting. Someone who changes an archive and
signs it with their own key is told apart by the key's **fingerprint**, the SHA-256 of the public key in sixteen
groups of four; `status` and the status page show this installation's, `verify` and `dir backup` say whether an
archive was signed by this installation's key or by another one. After the loss of `/config` a new installation has
a new key, so its older backups count as signed by another key too. What a restore does with such a backup,
`backup.signature` decides:

- **`soft`** (the default): it restores without a question, after the usual backup of the current state, and warns:
  a line in the output, the event `backup_other_key` on the status page, and a notification if they are set up. If you
  did not set up the installation anew, check where the backup came from. Nothing ever stands in the way of a
  restore.
- **`strict`**: the fingerprint is confirmed first. In a terminal the preview of `restore <name>` names it, and your
  yes confirms it; with `--yes`, as in a script, `--signed-by <fingerprint>` confirms it (spaces, colons and case do
  not matter), otherwise the restore is refused with exit code `5` and a message that names the option. On the setup
  page, the fingerprint stands below the chosen backup, and a check box confirms it. Compare it with the one you
  noted down from `status`: if they differ, someone else signed the backup.

To keep the key across the loss of `/config`, give it as the Docker secret `backup_signing_key` (the content of
`backup_signing.key`, a PEM private key). The program then uses no file, and a new installation recognizes its own
backups. With `strict` it refuses a backup signed by another key without asking; only `--signed-by` restores one, so
that you are never locked out of your own backup.

## Restoring into a new installation

A new computer or a lost `/config` volume: mount the same `/data` and start the program. As long as there is no
user, the page that creates the first one offers, after the one-time code from the container log, to restore one
of the backups in `/data/backups` instead (with `backup.signature: strict` after confirming the fingerprint of its key,
see Signature); afterward you sign in with the restored users. From a terminal, `restore <name>` does the same.

A restore is refused while a job runs (exit code `7`), and no job starts while a restore runs.

A backup that lies elsewhere, for example on the computer you set up from, is uploaded in the browser instead: on the
page Backups of the administration, or on the setup page after the one-time code. It goes up in pieces, continues
after a broken line, and needs as much free space on `/config` as it is large; then the restore shows what it would
replace, as for any backup. On the page Backups each backup also downloads, with the browser's download, which
continues where it stopped.

A backup does not have to lie in `/data/backups` to be restored. `restore --from <file>` takes one from anywhere in
`/data` or an external folder, for example one you copied to the share by hand; any file name works, the program names
it after its signed manifest. `restore -` reads it from the standard input, so that it comes from any computer
without being put anywhere first:

```text
docker exec -i <container> aquarium restore - --dry-run < myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz
docker exec -i <container> aquarium restore - --yes < myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz
```

The standard input then holds the backup and cannot answer the question, so `-` needs `--yes` or `--dry-run`. Either
way the backup is taken into `/config/inbox/` first and checked like any other: its signature and every checksum.

## The archive

An archive is named `<program>-<version>-backup-<UTC time>.tar.gz`. It contains, in this order, `manifest.json` with
program, the version the data belongs to, time, reason and the schema version of every database; `SHA256SUMS` with
the checksums of `manifest.json` and of every file; `SHA256SUMS.sig`, the signature of `SHA256SUMS`;
`backup_signing.pub`, the public key that checks it; and the files below `config/`. You can check it without the
program (OpenSSL 3):

```text
mkdir check && tar -xzf myprog-1.4.0-backup-2026-10-19T14-30-05Z.tar.gz -C check && cd check
openssl pkeyutl -verify -pubin -inkey backup_signing.pub -rawin -in SHA256SUMS -sigfile SHA256SUMS.sig
sha256sum -c SHA256SUMS
openssl pkey -pubin -in backup_signing.pub -outform DER | sha256sum
```

The first command checks the signature, the second every file, the third prints the fingerprint of the key that
signed, without spaces: compare it with the one you noted down.

## Where backups go

Backups go to the folder `backups/` of the data volume `/data`. Put `/data` on another disk or a NAS share: a
backup on the same disk as the data is lost with that disk. `status` and `dir backup` warn when `/data` and `/config`
are on the same disk. Only the backup commands write to `backups/`.

A backup is made whole on `/config` first, in `/config/outbox/backups/`: the snapshot, the archive and its signature.
Only then is it copied to `/data/backups` and read back; it counts as delivered when the checksums agree. The newest
delivered backup stays in `/config/outbox/backups/sent/` as a local copy, for a restore while `/data` is away; the
archive on `/data` is still the one that `verify` checks and a restore takes when it is there. If `/data` cannot be
reached, the backup waits on `/config`: `backup` says so, `dir backup` marks it `waits for /data`, `status` and the
status page count it, and the worker delivers it as soon as `/data` is back; the clean-up of older backups waits for
that too. While `/data` stays away, only the newest `backup.keep` waiting backups stay on `/config`: each further
backup removes the oldest waiting one and logs the warning `backup_dropped`, so that `/config` does not fill up. The
backups already on `/data` are not counted and not touched. `/config` needs room for about three times the data, and
while `/data` is away for up to `backup.keep` archives more ([installation.md](installation.md#volumes)).

## Schedule and clean-up

The backup schedule is the preset schedule `backup` (`0 3 * * *`, every day at 03:00 local time, `TZ`), held at first:
`unhold schedule backup` lets it run, `edit schedule backup --when` changes the time. It is a schedule like every other
([cli.md](cli.md#dir-schedule)); `dir job --schedule backup` shows its runs.

After each backup the clean-up keeps the newest `backup.keep` archives (by default 5, at least 2) and removes the
older ones; it never removes the archive a restore brings back. Times in file names are UTC; `dir backup` shows them
in local time (`TZ`).

Besides the archives, `/data/backups` holds a hidden part file while an archive is delivered; the archive is made
whole on `/config` first ([data.md](data.md)).

The copies of files a job changed (`protection.originals`, for `undo job`) are in `/data/originals`; they go with
their job after `jobs.keep_days`.
<!-- aquarium:begin block backup-encryption -->

## Encryption

With `backup.encrypt: true` the program encrypts every archive with AES-256-GCM; the file name ends in `.enc`. The
password comes from the Docker secret `backup_password`. `verify` and `restore` need the password the archive was made
with: after changing the secret, older archives need the old password. **A lost password means a lost backup**: keep
it outside the program, for example in a password manager. An encrypted archive is signed inside, before it is
encrypted, and can be checked only with the program.
<!-- aquarium:end block backup-encryption -->

## External data

The backup covers the program's own data, with its own external database. The working data on `/data`, external
folders and databases another system owns need a backup of their own, through the external system or through the
program; the plan records which one.

Because the backup holds the program's databases while `/data` is backed up separately, a restore can leave the two out
of step. Modules that keep files on `/data` alongside database rows keep originals immutable (`new_only`), store the
SHA-256 computed while writing in the database, make imports of identical bytes idempotent, and provide a `check`
command to spot changes or missing records.

Once a restore is complete, each such module compares its restored records with `/data` at once, in the process that
ends the restore (the command line or `serve`). The check is quick: it asks only whether each recorded file is there and
has its size, and which files have no record, and reads none of them. The restore stands whatever the check finds and
ends with exit code `0`; the report names, per module, how many files are missing, have another size or are not
recorded, with up to five of them and the command that compares one file whole. All checks together have one minute; a
check that does not end in time or fails is named in the report as an error with its error ID. The backups page shows
the same until the next restore, and the log has `restore_checked`, as a warning when anything does not match. A
difference is expected when `/data` changed after the backup: bring the files on `/data` back from their own backup, or
keep them as they are and record them again through the module.
<!-- aquarium:begin block example -->

In the example module, uploads to `files` record their SHA-256 in `file_fingerprint`, and `check file <path>` compares
a file with its recorded checksum (`intact`, `changed` or `unknown`; exit code `5` unless `intact`). After a restore its
check `example` compares the records with `/data/files`.
<!-- aquarium:end block example -->
<!-- aquarium:begin block external-db -->

A restore brings both parts back together, because the database's revisions must fit the program's. When the database
cannot be reached and the program has to run again at once, `restore <name> --internal-only` (on the backups page the
check box "Only the data on /config") restores `/config` alone; the database keeps what it holds and is migrated at the
next start.
On MariaDB and MySQL it is migrated with `migrate external`. <!-- aquarium:part database-servers -->

One moment remains in which a stopped program cannot bring both parts back together, because a database and files
never change in one step: when it is stopped after the database took the restored data and before the switch of
`/config` ended, its next start puts `/config` back as it was, while the database keeps the restored data. Then
restore the same archive again; the backup the restore made of the state before it holds that state, if it is the one
wanted after all.

When the restore of the database fails, its old state comes back: the restore is one transaction.

<!-- aquarium:begin part database-servers -->
That holds for PostgreSQL and a SQLite file. MariaDB and MySQL cannot: there the old tables stay in the database under
other names (`aquarium_old_…`) until the restored ones are complete, so the server needs room for both. If the program
or the server is stopped in between, the tables are incomplete and the table `aquarium_restore` stays behind: every
command that needs the database fails with `external_db_interrupted` and names the backup with the state before. Restore
that backup, or the one you wanted, and the database is whole again. When only the old tables could not be removed at
the end, the restored data is complete and the log says `external_db_old_tables`: they take room until the next restore
removes them.

<!-- aquarium:end part database-servers -->
When the backup holds the external database but none is set up here, for example on a new computer, the preview says so,
and a yes restores `/config` alone: in the terminal, on the backups page and on the setup page. To get the database back
as well, set it up first and restore again. With `--yes` nobody is asked, so the restore stops and names
`--internal-only`.
<!-- aquarium:end block external-db -->

## See also

- [data.md](data.md): what lives on `/config` and `/data`, and the external data.
- [configuration.md](configuration.md): the settings `backup.*`, and moving settings without a backup.
- [installation.md](installation.md): the backup an update makes first, and the way back.
- [README.md](README.md): every document with one sentence.
