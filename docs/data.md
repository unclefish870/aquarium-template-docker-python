# Data

## Overview

For developers and operators: where the program keeps its data, how its databases are built and changed, and how
to get the data out. How the data is backed up and restored is in [backup.md](backup.md).

## Inside and outside

The program keeps its own data on the volume `/config`, which must be local: databases (your settings among them),
documents and, if switched on, log files. Your working data, everything you enter, upload or let the program produce,
never goes there: it lives on the volume `/data` (a local volume or a NAS share), in further folders you mount and
list in `external_paths`, or in an external database. The program writes working data only below `/data` and the
external folders that are not read-only.

The two never mix ([architecture.md](architecture.md#the-glass-wall)): the program's own data stays inside, and the
working data passes only through the Aquarium Gateways, the file gateway for `/data` and the external folders and the
relational database gateway for an external database.

Every place the program keeps something is an entry of the data map, `config/build/data_map.toml`: its kind, its
module, what it holds, how long it is kept and whether a backup holds it. The tables below come from it, and the
tests check that the program keeps nothing anywhere else, that `data.folders` and `external_paths` match it, and that
a backup leaves out exactly what it says. A new place is added there first. A module keeps files on `/config` only in
its own folder `program/<module>/`, with its own entry.

What the program needs to know lives in its databases, not in its code. `config/build/facts_in_code.toml` names every
collection at module level in `src/app` and every function that reads a JSON, YAML, CSV or TOML file, each with the
reason why it is there: logic, or an exception with its decision record. A structural test fails for a new one without
an entry, and for an entry whose code is gone.

<!-- aquarium:begin block external-db -->
## The external database

The program supports these external databases:

| Database | Its name in the settings | Tested against | Oldest version | Migrates |
| --- | --- | --- | --- | --- |
| **PostgreSQL**, the recommended one | `postgresql+psycopg` | 19.0 | – | at every start | <!-- aquarium:part database-servers -->
| **MariaDB** | `mariadb+pymysql` | 12.3 | 10.11 | with `migrate external` | <!-- aquarium:part database-servers -->
| **MySQL** | `mysql+pymysql` | 9.7 | 8.4 | with `migrate external` | <!-- aquarium:part database-servers -->
| **SQLite**, a file on a local disk | `sqlite` | 3 | – | at every start |

It holds working data in tables of the program's own, and it belongs to the program alone: a restore replaces
everything in its schema. Every backup holds it, in a form that fits every database ([backup.md](backup.md)). How to set
it up: [installation.md](installation.md#external-database).
`DB_DIALECT` chooses the database. <!-- aquarium:part database-servers -->

- **Tables and revisions.** The modules' tables are SQLAlchemy models; each change of them is an Alembic revision in
  `src/app/platform/gateways/relational_gateway/migrations/versions/` (`scripts/external_migration.py` writes one from
  the models, in the dev container). A revision only goes forward and widens first: a new column comes, the data moves,
  and the old column goes in a later version, so that the previous version still runs on the data until the update.
  Each revision has a number of its own and the chain one head; a test refuses two files with one number.
- **Migrations.** At every start, after the program's own databases, the program brings the external database to the
  revisions of its version (`external_db.migrate: start`), in one transaction that a failure takes back. With `command`
  only `migrate external` does it, and until then the commands that need the database fail with `external_db_outdated`.
  A database from a newer version is refused.
  MariaDB and MySQL cannot take back a changed table, so there it is always `migrate external`. A run that fails there <!-- aquarium:part database-servers -->
  keeps the revisions recorded before it, and the next run goes on after them. <!-- aquarium:part database-servers -->
- **The same on every database.** Models and revisions use only the column types of
  `src/app/platform/gateways/relational_gateway/types.py` (a test checks it), so one chain of revisions serves every
  database. Texts differ by capitals, accents and trailing spaces, times are in UTC, exact decimals come back digit by
  digit, and a value that does not fit is refused (`external_db_value`), never cut. A sum of exact decimals goes
  through `exact_sum` of `types.py`, as SQLite's own sum adds with 15 digits. Only the order of texts and of
  identifiers (UUIDs) is each database's own: the program never sorts or pages by an identifier.
- **Away.** While the database cannot be reached, the program runs on: the status page, `status` and `/metrics` name
  it, `health` stays healthy, and only the commands that need it fail (exit code `4`).
- **A database another system owns** is only read, never migrated and never backed up; the program reads its tables
  as they are.
- **What it can.** Every supported database states its capabilities, and the program follows them, never the name of
  the database: whether a failed migration takes its changes back (transactional DDL), whether it holds a lock while
  one process migrates, whether a backup exports and restores it, and whether a column changes in its table. `status`
  names the database with them.
  PostgreSQL, for example, shows as `postgresql: transactional DDL, migration lock, backup, columns altered in place`. <!-- aquarium:part database-servers -->
  A further database comes as an adapter behind the relational database gateway and passes the same contract
  tests (`tests/contract/test_relational_gateway_contract.py` and `test_external_backup_contract.py`).

<!-- aquarium:begin part database-servers -->
### Moving to another database

A backup of one external database restores into any other, for example from a SQLite file to PostgreSQL:

1. Let no job run and stop changing data, then make a backup: `backup`. It names the archive.
2. Set up the new, empty database and change `DB_DIALECT`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and the password
   ([installation.md](installation.md#external-database)); start the container again.
3. Restore the archive: `restore <name>`. It builds the tables in the new database, fills them and brings them to this
   version's revisions, also on MariaDB and MySQL; `/config` comes back from the same archive.
4. Look at the data and at `status`. The old database is unchanged: to go back, set its variables again. Remove it once
   you need it no more.

Every value comes back as it was. Only the order of texts follows the new database, and MariaDB and MySQL take no row
larger than their `max_allowed_packet` (16 and 64 MB unless set otherwise): the restore then names the table and the
limit (`external_restore_row`), and the new database is as it was before.

<!-- aquarium:end part database-servers -->
<!-- aquarium:end block external-db -->
### What /config holds

Nothing the program keeps for itself grows without bound (DAT-17): the clean-up of the worker process, every ten
minutes, removes what is only kept for a while. It never touches external data on `/data`, in the external folders
or in an external database; the one thing it removes there are its own part files of interrupted writes (see What /data
holds). `status` and `/metrics` show how much each entry takes. The column Backup says whether a backup holds the entry,
with the default `backup.exclude` and `web.backup_key` ([backup.md](backup.md)).

<!-- generated: data config -->
Generated from `config/build/data_map.toml` (`scripts/generate_docs.py`); do not edit.

| Entry | Content | Kept | Backup |
| --- | --- | --- | --- |
| `core.sqlite` | the core database, with the files of SQLite and multiwriter next to it (`-wal`, `-shm`, `-mw*`) | its tables as listed below | yes | <!-- aquarium:variant reef -->
| `program.sqlite` | the program database, with the files of SQLite and multiwriter next to it; there even while no module keeps data in it | its tables as listed below | yes | <!-- aquarium:variant reef -->
| `documents/` | the program's documents in TinyDB, one file per group (`<group>.tinydb`): `system.tinydb` with the tool directory and the system profile, and the program's own; only the scribe writes them | bounded by their content: a document is set or deleted under its ID, never appended; the start replaces the tool directory | yes | <!-- aquarium:variant reef -->
| `documents/results.tinydb` | the kept results: what is expensive to compute and cheap to keep, such as the last check of each backup archive and the version and checksum of each external program; one document per result; a missing one is computed again; never replaced by a restore | at most `cache.files_max_mb` (256) megabytes; the clean-up removes the oldest results first | no | <!-- aquarium:variant reef -->
| `documents/dashboard.tinydb` | where each account put the tiles of the dashboards: one document per account with its layouts and their version, written by `edit layout` and `del layout` and taken over by `import preference` | one document per account, at most 50 dashboards of 200 tiles; deleted with the account | yes | <!-- aquarium:block dashboard --> <!-- aquarium:variant reef -->
| `.instance.lock` | the lock of the running `serve` | one file | no |
| `program.version` | the version that last started on this config volume; another one at the start means an update, which backs up first | one file | yes |
| `external_db.revision` | the external database and the revisions it was last found up to date with, so that a start neither connects nor migrates while nothing changed | one file; removed when a process finds the database lacking migrations; a backup leaves it out and a restore keeps this installation's | no | <!-- aquarium:block external-db -->
| `update/` | copies of the databases while an update migrates them, with the list of the databases that were there; removed when it is done, put back when it fails | during an update | no |
| `work/` | large intermediate data of a running command, such as a temporary SQLite database to sort or look up in, with its sort files, or the local copy of a remote file for a tool (SEC-02), when `/tmp` has no room; 1 GiB or 10% of the volume stays free (DAT-08) | while the command runs; the upkeep of the worker removes what an ended process left | no |
| `update.partial/` | the copies while they are made; renamed to `update/` once complete, removed at the next start if a stop cut it off | while copying | no |
| `update.failed` | the two versions and the backup of a failed update, so that trying it again does not back up again | until an update succeeds | no |
| `data.id` | the identity of the data volume the config volume belongs to (`/data/.aquarium`); a restore keeps the current one | one file | no |
| `web/secret_key` | the secret key of the web interface, made at the first start; none with the Docker secret `web_secret_key`; in a backup only with `web.backup_key`, otherwise a restore keeps the current one | one file | no |
| `web/setup_code` | the one-time code of the first setup, made anew at every start while the setup is open | until the first account exists | yes |
| `keys/backup_signing.key` | the private key that signs the backups, made at the first start; none with the Docker secret `backup_signing_key`; a restore keeps the current one | one file | no |
| `locks/` | lock files of migrations, updates, the data and each job | a job's lock file with its job | no |
| `outbox/` | backups and exported settings, made whole and signed here before the file gateway delivers them to `/data` and reads them back; one waits here while `/data` cannot be reached and the worker delivers it later; `backups/sent/` keeps the newest delivered backup as a local copy, for a restore while `/data` is away; `downloads/` holds the CSV files of `export <object>` and the preference documents of `export preference` and of uploads to `import preference`, one folder per account, until they are downloaded or imported (module `transfer`) | a waiting file until it is delivered, of the waiting backups only the newest `backup.keep` (5); one sent backup; no sent export; a CSV file until it was downloaded whole, at most 5 minutes after it was written or a download of it last began | no |
| `inbox/` | an archive a restore fetched from `/data`, checked and extracted from here, so that a restore never depends on a share that may go away meanwhile; `uploads/` holds the bytes of the uploads that are not complete yet, whose details are in the table `upload` (module `transfer`) | during a restore; an upload until its purpose took the file or it was canceled, or `transfer.unfinished_hours` (24) without a piece | no |
| `logs/` | `app.log` and `error.log` with their lock files, if `log.files` is on | `log.file_count` (5) files of `log.file_max_bytes` each | no |
<!-- end generated -->

Temporary files a killed process left behind, the halves of an atomic write or of the volume check, are removed once
they are an hour old.

### What /data holds

`/data` must be mounted. Its folders are those of `data.folders` ([configuration.md](configuration.md)), and always
`backups/` for the backups ([backup.md](backup.md)); each folder of `external_paths` and each table of the program's own
external database have their entry here as well. How long working data stays is decided when the program is planned, per
folder and per table: without end, or removed after a time or beyond a number by a scheduled command of the program; the
clean-up never does it. The first start sets up an empty data volume: a marker file `.aquarium` in it and in each
folder. From then on the program refuses to start when the data volume is missing, unwritable, or another one than the
data belongs to ([installation.md](installation.md#volumes)). A backup of the program holds none of it
([backup.md](backup.md)).

<!-- generated: data volumes -->
Generated from `config/build/data_map.toml` (`scripts/generate_docs.py`); do not edit.

| Entry | Where | Content | Kept |
| --- | --- | --- | --- |
| `files/` | `/data` | the working data: what you enter or upload and what the program produces from it | until you or a command removes it |
| `exports/` | `/data` | settings documents (JSON) that administrators exported or uploaded to import, delivered from the outbox | until you remove them |
| `originals/` | `/data` | copies of files before a job changes them, for `undo job` (`protection.originals`) | with their job: `jobs.keep_days` (90) days after it ended |
| `.work/` | `/data` | large intermediate data of a running command when neither `/tmp` nor `/config` has room: a temporary database, one process at a time, or the local copy of a remote file for a tool (SEC-02); 1 GiB or 10% of the volume stays free (DAT-08) | while the command runs; the upkeep of the worker removes what an ended process left |
| `backups/` | `/data` | the backups of `/config` as signed archives; the one fixed folder of the data volume | the newest `backup.keep` (5) |
| `checksum_run` | `external-db` | the runs of `run checksum`: folder, numbers of files, times and account of each (`dir checksum-run`) | without end: every run stays, the example removes none | <!-- aquarium:block example-db -->
<!-- end generated -->

The program writes every file on `/data` and in the external folders under a hidden name next to its target first,
`.<name>.<8 hexadecimal digits>.part`, and renames it when it is complete. A write that is killed, loses its power
or its share leaves that part file behind. The clean-up removes such files once they are a day old, when the worker
starts and then once a day, in every folder of `/data` and of the external folders that are not read-only. It removes
nothing else there: a file of another name stays, however old it is, also one that ends with `.part` without the
eight digits, such as the unfinished download of a browser.

An external folder on a WebDAV or SFTP server ([configuration.md](configuration.md#external-folders)) follows the same
rules through its connection: the part file lies on the server, next to its target, and the server renames it into
place in one step (`MOVE`, or SFTP's rename), without replacing a file that must be new. The clean-up removes old part
files there too while the server answers, and leaves the folder alone while it is away.

An external program cannot open a file on such a server. The program copies it to a private folder first, in
`/tmp/aquarium-work/`, `/config/work/` or `/data/.work/`, the first of them with room, and removes the copy when the
program ended, also after an error; what a killed process left, the upkeep of the worker removes. The result of an
external program is written there too and enters its folder in one step, only when the program succeeded.

## Databases

| File | Content | Access |
| --- | --- | --- |
| `/config/core.sqlite` | the core database, the frame every program has: users and sessions, settings, jobs, schedules, events, the audit log, the API call counts, and the catalog and texts mirrored from the files at start | read and write |
| `/config/program.sqlite` | the program database: the data of the program's own modules, such as parameters, lists, rules and states | read and write |
| `/app/reference/reference.sqlite` | data shipped with the program, for example mappings and master data | read only |

<!-- aquarium:begin variant reef -->
Every process of the container writes the core and the program database at the same time, through the SQLite extension
sqlite-multiwriter: each transaction works on a snapshot of its own, and none waits for a lock held by another. Its
files lie next to the database (`-mw*`) and, shared by the processes, in memory in `/dev/shm/aquarium`, which is why the
container needs `shm_size` ([operations.md](operations.md#capacity-and-memory)) and why only one container may work with
a `/config` at a time. The image builds the extension for the SQLite of its Python, and every start checks both; without
it the program does not start.

<!-- aquarium:end variant reef -->
The reference database, which is only read, is plain SQLite.

Django reads the core database as `default`, the program database as `program` and the reference database as
`reference`, read only; a query that joins the core and the reference database attaches it. Each app's tables live in
exactly one database: an app whose `AppConfig` derives from `ProgramApp` (`platform/apps.py`) in the program
database, every other one in the core database (`platform/routers.py`). No foreign key crosses two databases, and no
transaction spans them. An update replaces the reference database completely and never touches the other two except
for pending migrations.

### Tables

| Table | Database | Content | Kept |
| --- | --- | --- | --- |
| `job` | core | a job, one per long-running call or Django task: the queue (DAT-10), its command, task, arguments, user, way (and the access from outside that queued it) and status, priority, attempt and due time, the time limit, its process and the process that started it, what its process used (CPU time, peak memory, wall time), the question of a job that waits for an approval with its random ID and its end, the approval until its run takes it (who gave it, what was entered, sealed), and the result or error once it ended | ended jobs `jobs.keep_days` (90) days, interrupted ones as long after their last change, and at most `jobs.keep_max` (10 000) ended ones; waiting, running and the newest always | |
| `job_attempt` | core | an attempt of a job that failed with exit code 4 and was tried again, with its error and error ID | with its job | |
| `job_item` | core | an item of a job with its state and, if it failed, its error | with its job | |
| `job_output` | core | what a job's process wrote to stdout and stderr, line by line with its stream; a job keeps its newest 10 000 lines and counts the older ones in `job.output_dropped` | `jobs.output_keep_days` (14) days after the job ended, then `job.output_removed` says so; no later than its job | |
| `schedule` | core | a schedule: its name, cron string, command line with its command and arguments, owner, whether it runs, its version, its next time and its last run | until `del schedule` | |
| `shipped` | core | which shipped information was loaded from the files, with its checksum | one row per kind of shipped information | |
| `command` | core | the command catalog, mirrored from the code at start; commands that left it stay marked | one row per command the program ever had | |
| `command_argument` | core | the arguments of each command: name and kind | with its command | |
| `text` | core | the texts of every language, mirrored from `config/frontend/i18n/` at start | one row per text and language | |
| `event` | core | warnings, errors and job events of every process, each error with its error ID and its masked traceback, for the status page, `dir event` and `type error` (LOG-09) | `log.events_keep_days` (90) days, at most `log.events_keep_max` (100 000) entries | |
| `audit` | core | who changed what, when, through which way and, for an access from outside (UI-18), which access, and with which result, and each value it changed before and after | `log.audit_keep_days` (365) days, at most `log.audit_keep_max` (1 000 000) entries | |
| `api_call` | core | how often each user called an expensive API command in the current minute | the current minute | |
| `request_answer` | core | the answer of each request that changed the core database, with its headers and cookies, by its random request ID, stored in the transaction of the change: a request the Steward sends again with the same ID gets it and changes nothing twice | one hour | |
| `program_answer` | program | the same for each request that changed the program database: the answer lies in the database of the change, whose commit it shares | one hour | |
| `program_audit` | program | the audit entry of a change of the program database, written in the transaction of the change and moved into `audit` right after its commit; one a process left behind as it ended is moved by the next one that writes the audit log, the worker's clean-up too, and arrives once (`audit.origin`) | seconds, until it is moved | |
| `setting` | core | the values users stored for the settings of `config/settings/settings.xml`: scope, subject (a role or a user), key and value; only those that differ from what applies anyway | until changed back with `set --reset`; a user's values go with the user | |
| `version` | core | one counter per kind of what the processes keep in memory, `settings`, `accounts` and `sessions`; every change raises its counter in the same transaction, and a process reads anew when it moved; a restore makes them jump | one row per kind | |
| `activity` | core | the program's last day, one row per minute: memory in use and its limit, memory pressure, the stage of the emergency mode, jobs running and waiting, requests; the status page draws it (UI-13) | 24 hours; each minute removes the older rows | |
| `metric` | core | the counters of `/metrics`: requests per URL pattern, method and status, SQLite's write transactions with their lost tries and the Core Web Vitals the browsers reported, summed over every process (LOG-13) | one row per series; only its counts grow | |
| `web_account` | core | a user: name, password hash (scrypt), its one role (a group of Django: `read`, `operate`, `admin` or a custom role, whose commands are permissions of Django; `is_staff` follows `admin`), when it joined and last signed in (UI-04) | until `del user` | |
| `web_retired_account` | core | user names of deleted accounts, retired in the same transaction as `del user` so that no new account ever receives a name previously tied to another person (SEC-09) | without end | |
| `web_account_cleanup` | core | the module cleanups still due for a deleted account, written in the same transaction as `del user`; a row goes once its cleanup ran, and the worker's upkeep runs the rest again (DAT-03); `status` shows the rows still there | until the cleanup ran | |
| `web_signinthrottle` | core | failed sign-ins, password confirmations and codes per client address, and how long it waits (SEC-09) | one hour after its last failure | |
| `web_twofactor` | core | a user's second factor: the encrypted secret, whether it is on, the last accepted step and the hashes of the unused recovery codes (SEC-09) | with its user | <!-- aquarium:block two-factor --> |
| `access` | core | an access from outside of a user (UI-18): its name, role, kind (a personal access token or an OAuth client), when it was created, used last (written every five minutes at most) and expires; its token or client is a row of django-oauth-toolkit | with its user, until revoked | <!-- aquarium:block external-access --> |
| `user_secret` | core | what a user signs in with at another service (SEC-05): its name (a need of `vault.needs`), the login name, the secret (encrypted with a key derived from the program's secret key, for this user and entry alone) and when it was stored | with its user, until `del user-secret` | <!-- aquarium:block user-secrets --> |
| `connection` | core | where a service the program calls is (UI-20): its unique connection name, the need it belongs to (`connections.needs`), base address, how a call signs in, its header, the secret set in the app (encrypted with a key derived from the program's secret key) and its time limit | until `del connection` |
| `webhook` | core | a webhook (UI-20): its name, address, events and its secret (encrypted) | until `del webhook` |
| `webhook_event` | core | an event the program logged that a webhook may get (`connections.webhook_events`), with its time and fields, until the worker turned it into deliveries (UI-20) | the worker's next round, at most 10,000 rows | |
| `webhook_delivery` | core | one event for one webhook: its `webhook-id`, event, body, tries, state, next try and the last HTTP status; never the answer | ended ones `connections.deliveries_keep_days` (7) days; waiting ones until delivered or failed |
| `oauth2_provider_*` | core | django-oauth-toolkit's tables: the OAuth clients with the hash of their secret (scrypt), and the tokens only as their SHA-256 (SEC-09) | a client with its access; a token until it expires or is revoked | <!-- aquarium:block external-access --> |
| `upload` | core | an upload (DAT-05): its random ID, purpose, file name, size, who began it, when, and the purpose's answer once it is complete; the bytes are a file in `/config/inbox/uploads`, whose size is the progress | `transfer.unfinished_hours` (24) after its last piece or its end | |
| `undo_change` | core | a file a job changed, the copy of its original and what the job left | with its job, and the copies of the originals with it | |
| `exclude_pattern` | program | an exclusion of the example module: its name, the glob pattern `run checksum` leaves out, the user who made it (its name only, no relation into the core database; cleared on `del user` via `AccountCleanup`) and when | until `del exclusion` | <!-- aquarium:block example -->
| `file_fingerprint` | program | a file that came in through the upload `files` of the example module: its absolute path, the SHA-256 the writing computed, its size and when; `check file` compares the file with it (BAK-08) | one row per file an administrator uploaded, replaced when a new file is written at the same path | <!-- aquarium:block example --> |
| `pending_approval` | program | a request of the example module that waits for a decision (DAT-10): its random ID, what it is about, when it was submitted and expires, and its state, which only one conditional change moves, so that of two `approve` calls exactly one wins | the clean-up marks a waiting request whose time is over as expired and removes an ended one a week after its time was over; one in `sending` stays until a person resolves it | <!-- aquarium:block example --> |
| `approval_move` | reference | the moves of the example module's requests (DAT-15): for each move (`approve`, `reject`, `sent`, `failed`, `lapse`) and each state it leaves, the state it leads to (one row per move and state); a request moves only where a row leads | replaced with each update | <!-- aquarium:block example --> |
| `media_type` | reference | file extensions and their media types, for the answers of MCP tools with a file | replaced with each update | |
| `schedule_form` | reference | the short forms of a schedule's time, such as `@daily`, and the cron string of each | replaced with each update | |
| `sign_in_way` | reference | the ways to sign in each kind of service allows (`connections.needs`) | replaced with each update | |
| `color_pair` | reference | the colors the interface puts on top of each other and their least contrast, checked by the workbench and the tests | replaced with each update | |
| `app_icon` | reference | the icons of the installed app: file, sizes and purpose | replaced with each update | <!-- aquarium:block installable-app --> |
| `app_shortcut` | reference | the shortcuts in the menu of the installed app: the text of the title and the view | replaced with each update | <!-- aquarium:block installable-app --> |

## Django and the tables

Every table belongs to a Django app: one per module with tables (`jobs`, `schedules`, `system`, `accounts`,
`protection`), one per building block with tables (`two_factor`) and `platform` for what every module shares. The
program reads and writes them through Django's ORM; the few queries the ORM cannot express, such as the fair order of
the queue or the counts that add up, are SQL on Django's connection. The web interface's tables keep their names
(`web_account`, `web_signinthrottle`, `web_twofactor`). Each thread keeps its connection open, so that SQLite's cache
stays warm; a thread of a web worker has a second one to each database for the requests that may change data, so that
the requests that only read never wait behind them.

**Writing.** A commit that lost against another one on the same page fails, and the whole transaction runs again: every
write transaction runs in `retrying()` (`src/app/platform/orm.py`), which waits a short, growing random time and runs
the block again, for at most five seconds. Whatever a transaction does besides the database, a file or a message, comes
after the commit (`transaction.on_commit()`), so that it happens once. No table counts its IDs up with `AUTOINCREMENT`,
which every insert would write in the same row; counters are kept per process and written in batches. `/metrics` counts
the write transactions and their lost tries (`sqlite_commits_*`, `sqlite_retries_*`).

```mermaid
erDiagram
    job ||--o{ job_item : "has"
    job ||--o{ job_output : "wrote"
    job {
        integer id
        text task
        text status
    }
    job_item {
        integer id
        text item
        text state
    }
    job_output {
        integer id
        text stream
        text text
    }
```

```mermaid
erDiagram
    job ||--o{ undo_change : "records"
    undo_change {
        integer id
        text path
        text original
        text result
    }
```

## Migrations

The schema changes in Django's migrations, one series per app (`migrations/` beside each app's `models.py`); Django
records in the table `django_migrations` of each database which ran, every app's in both, also where it has no
tables. At every start the program applies the pending ones, the core database first, then the program database,
which it creates when it is missing, one process at a time, and after a backup of the
data. A database with migrations this version does not
know is refused with exit code `6`: update the program, or restore an older backup with `restore`, which works on any
version. Removing a building block removes its app with its migrations.

A new migration is made in the dev container from the changed models: `scripts/dev scripts/migrations.py new <app>
"<what it changes>"` writes the app's next one, named and documented by the message (`--empty` for a data migration with
`RunPython`). Read it before committing it; a migration that ran on any machine is never changed, a correction is a new
one. A test fails when the models and the migrations differ.

## Caches

The program's caches are Aquarium Halo, and each holds copies only (DAT-18): a record goes to the database at once,
and a missing or removed entry is read or computed anew, never an error.

| Cache | Where | Holds |
| --- | --- | --- |
| Halo 1, the blade cache | the memory of each process, shared by its threads | the settings, the users with their roles and rights, the OpenAPI document |
| Halo 2, the rack cache | SQLite files of diskcache on the tmpfs `/run/aquarium/cache`, shared by every process of the container | the sessions, the counts of the API calls and of the registrations of MCP clients | <!-- aquarium:part rack-cache -->
| the kept results | documents of the group `results` in `/config/documents/`, below `cache.files_max_mb` | what is expensive to compute and cheap to keep across starts: the last check of each backup, the version and checksum of each external program |
| the documents' caches | each process, per file | the query caches and indexes of the documents |
| SQLite's page cache | each connection | every other table |

Each kind of data has exactly one of them, fixed in the code. A copy is kept under the version the table `version` held
when it was read; every change raises that version in the same transaction, so that the next look in any process misses
and reads anew. Nothing is pickled, and neither a cache nor the file of the kept results is ever backed up.
Halo 2 takes plain JSON and raw numbers only and refuses any other entry; `serve` empties it at its start. <!-- aquarium:part rack-cache -->
The memory regulator gives each cache its share of the memory ([operations.md](operations.md#capacity-and-memory)).
Beside them, a process keeps a few values bounded by their design (the effective settings, the counters of a request,
the banner, the migration files), and the browser its last 50 answers with their ETag and the answers of the views it
shows; a structural test lists each of them.

## Exports

Every list exports as CSV: `export <object>` writes every row of `dir <object>`, with the same filters, for spreadsheets
and other tools. The columns are the fields of `--json`, a nested object's as `<field>.<inner>`; an empty cell is no
value. A language that writes a decimal point, such as English, separates with commas; one that writes a decimal comma,
such as German, with semicolons. The text `export.decimal_mark` of each language says which. Always UTF-8 with a byte
order mark; a cell a spreadsheet would read as a formula starts with `'`. The export runs as a job and its
file waits in `/config/outbox/downloads/` for the user who exported it: the web interface downloads it, the CLI
writes it to standard output (`export job > jobs.csv`). It is removed once sent whole, otherwise five minutes after it
was written or a download last began. An export is for people; a backup is the complete state for restoring.

## Reference data

The reference data lives in the repository as CSV files in `reference/seed/`, one per table, and the schema as Django
migrations of the app `reference` (`src/app/platform/reference/migrations/`). The image build turns them into
`reference.sqlite`; the file is never committed. In the dev container the program builds it when it is missing or older
than a seed, unless the database was changed directly since its last build: then it keeps the database and warns
(`reference_kept`). To change reference data, change the CSV file, or change the database directly and write it back
with `scripts/dev scripts/reference.py dump`; then commit the CSV files.

## Documents

Program information without a fixed structure that is mostly read, for example the descriptions of a tool, lives in
`/config/documents/`, one file per group of documents. Everything relational, counters and values that change often
belong in the program database. Every process reads the files itself and reads one again when it changed, with a query
cache and indexes in memory; only one process writes them and bundles the changes of all processes into one write per
file, under the file's lock, atomically.
The files are TinyDB's (`<group>.tinydb`), and the process that writes them is the Scribe. <!-- aquarium:variant reef -->
A change sets a
document under its ID or deletes it, so that a change sent again does no harm. A change may name the version of the
document it was made for, and is written only while the document still has it; otherwise its sender alone gets
`changed_meanwhile` (`412` in the API) and the other changes of the bundle are written. A restore holds the lock
`locks/documents.lock` while it switches `documents/`, so that no change lands in between. Documents shipped with the
program are read from `reference/seed/` and never changed: the build's license inventory
(`scripts/licenses generate`) writes the **component and license directory** (every shipped third-party Python,
frontend, Debian, tool and vendored component plus the Aquarium template itself, with version, SPDX license, source
and NOTICE text) into table `components` (and weak-copyleft, font and template license texts into `license_texts`,
and the license texts of the Rust crates and libraries compiled into the binaries, each once, into `notice_texts`,
which a component names by id in `texts`), which the page About displays and lets users search (LIC-01, LIC-05).

The program itself keeps one document there, the **tool directory with the system profile**. Every start describes
the system it runs on (architecture, the CPU and memory limits of the container, the versions of Python, Django and
Granian, and the base image by its digest) and every external program a wrapper names: its path, the version it
reports, the SHA-256 of its file, what it can do, and its state (`ok`, `missing`, `failed` when it did not answer as
expected, `unfit` when its wrapper cannot work with that version). The start writes the document only when something
differs from the last record. `status`, the page Status and the page About show it, and a job that needs an external
program is queued and started only while its entry says `ok`; otherwise the command ends with exit code 4 and names
the program. Asking a program for its version and hashing its file are kept results (DAT-18) under the file's path,
size, modification time and inode, so that a start measures only programs that changed. A restore records the
directory anew, because the restored one describes the machine the backup came from.

## See also

- [backup.md](backup.md): backing up and restoring the data described here.
- [architecture.md](architecture.md): the Glass Wall and the gateways to external data.
- [configuration.md](configuration.md): the files that configure the program.
- [README.md](README.md): every document with one sentence.
