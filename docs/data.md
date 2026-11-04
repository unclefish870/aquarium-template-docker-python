# Data

Where the program keeps its data, how its databases are built and changed, and how to get the data out.

## Inside and outside

The program keeps its own data on the volume `/data`, which must be local: databases (your settings among them),
documents and, if switched on, log files. Your working data, everything you enter, upload or let the program produce,
never goes there: it lives on the volume `/storage` (a local volume or a NAS share), in further folders you mount and
list in `external_paths`, or in an external database. The program writes working data only below `/storage` and the
external folders that are not read-only.

`/storage` must be mounted. Its folders are listed in `storage.folders` (docs/configuration.md): `files/` for the
working data, `exports/` for exported settings and data, with the block `data-protection` `originals/` for the copies
`undo job` needs, and always `backups/` for the backups (docs/backup.md). The first start sets up an empty storage: a marker file `.aquarium` in it
and in each folder. From then on the program refuses to start when the storage is missing, unwritable, or another one
than the data belongs to (docs/operations.md).

### What /data holds

Nothing the program keeps for itself grows without bound (DAT-17): the clean-up of the worker process, every ten
minutes, removes what is only kept for a while. It never touches `/storage`, the external folders or an external
database. `status` and `/metrics` show how much each entry takes.

| Entry | Content | Kept |
| --- | --- | --- |
| `program.sqlite` | the program database, with its `-wal` and `-shm` | its tables as listed below |
| `program.tinydb` | the program's documents in TinyDB | bounded by its content: only the start, a migration or an administrator's command writes it | <!-- aquarium:block tinydb -->
| `web.sqlite` | accounts, sessions and the sign-in throttle of the web interface, with its `-wal` and `-shm` | accounts until `del user`; sessions until they end, removed by the clean-up; failed sign-ins one hour |
| `.instance.lock` | the lock of the running `serve` | one file |
| `program.version` | the version that last started on this data; another one at the start means an update, which backs up first | one file |
| `update/` | copies of the databases while an update migrates them, with the list of the databases that were there; removed when it is done, put back when it fails | during an update |
| `update.partial/` | the copies while they are made; renamed to `update/` once complete, removed at the next start if a stop cut it off | while copying |
| `update.failed` | the two versions and the backup of a failed update, so that trying it again does not back up again | until an update succeeds |
| `storage.id` | the identity of the storage the data belongs to (`/storage/.aquarium`); never in a backup | one file |
| `web/` | the secret key and, while the first setup is open, the one-time code | the code until the first account exists |
| `locks/` | lock files of migrations, updates, the data and each job | a job's lock file with its job |
| `dumps/` | the CSV dumps of `dump` | the newest `dump.keep` (5) |
| `logs/` | `app.log` and `error.log` with their lock files, if `log.files` is on | `log.file_count` (5) files of `log.file_max_bytes` each |

Temporary files a killed process left behind, the halves of an atomic write or of the volume check, are removed once
they are an hour old. With the block `data-protection`, the copies of the originals for `undo job` live in
`protection.originals` and go with their job.

## Databases

| File | Content | Access |
| --- | --- | --- |
| `/data/program.sqlite` | the program's own data: jobs, events, the audit log, the API call counts, and the catalog and texts mirrored from the files at start | read and write |
| `/app/data/reference.sqlite` | data shipped with the program, for example mappings and master data | read only |

The program database attaches the reference database as `reference`, so that one query can join both. An update replaces
the reference database completely and never touches the program database except for pending migrations.

### Tables

| Table | Database | Content | Kept |
| --- | --- | --- | --- |
| `job` | program | a job, one per long-running call or Django task: the queue (DAT-10), its command, task, arguments, account, way and status, priority, attempt and due time, the time limit, its process and the process that started it, what its process used (CPU time, peak memory, wall time), and the result or error once it ended | ended jobs `jobs.keep_days` (90) days, interrupted ones as long after their last change; waiting, running and the newest always | |
| `job_attempt` | program | an attempt of a job that failed with exit code 4 and was tried again, with its error and error ID | with its job | |
| `job_item` | program | an item of a job with its state and, if it failed, its error | with its job | |
| `job_output` | program | what a job's process wrote to stdout and stderr, line by line with its stream; a job keeps its newest 10 000 lines and counts the older ones in `job.output_dropped` | `jobs.output_keep_days` (14) days after the job ended, then `job.output_removed` says so; with its job at the latest | |
| `schedule` | program | a schedule: its name, cron string, command line with its command and arguments, owner, whether it runs, its version, its next time and its last run | until `del schedule` | |
| `shipped` | program | which shipped information was loaded from the files, with its checksum | one row per kind of shipped information | |
| `command` | program | the command catalog, mirrored from the code at start; commands that left it stay marked | one row per command the program ever had | |
| `command_argument` | program | the arguments of each command: name and kind | with its command | |
| `text` | program | the texts of every language, mirrored from `config/frontend/i18n/` at start | one row per text and language | |
| `event` | program | warnings, errors and job events of every process, for the status page | `log.events_keep_days` (30) days | |
| `audit` | program | who changed what, when, through which way and with which result, and each value it changed before and after | `log.audit_keep_days` (365) days | |
| `api_call` | program | how often each account called an expensive API command in the current minute | the current minute | |
| `setting` | program | the values users stored for the settings of `config/settings/settings.xml`: scope, subject (a role or an account), key and value; only those that differ from what applies anyway | until changed back with `set --reset`; an account's values go with the account | |
| `settings_version` | program | one row: the version of the stored settings, which every change raises; the processes read the settings again when it moved | always one row | |
| `activity` | program | the program's last day, one row per minute: memory in use and its limit, memory pressure, the stage of the emergency mode, jobs running and waiting, requests; the status page draws it (UI-13) | 24 hours; each minute removes the older rows | |
| `metric` | program | the counters of `/metrics`: requests per URL pattern, method and status, the waits for SQLite's write lock and the Core Web Vitals the browsers reported, summed over every process (LOG-13) | one row per series; only its counts grow | |
| `undo_change` | program | a file a job changed, the copy of its original and what the job left | with its job, and the copies of the originals with it | <!-- aquarium:block data-protection --> |
| `media_type` | reference | sample reference data: file extensions and their media types | replaced with each update | <!-- aquarium:block reference-db --> |

## Django's database

`/data/web.sqlite` belongs to the web interface: the accounts (`web_account`), their groups and permissions, the
sessions, the sign-in throttle (`web_signinthrottle`) and, with two-factor sign-in, the encrypted second factors
(`web_twofactor`). Django's migrations keep it up to date at the start of `serve` and `manage`, after a backup. The
program's own tables stay in the program database.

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
<!-- aquarium:begin block data-protection -->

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
<!-- aquarium:end block data-protection -->

## Migrations

The schema of a database changes in numbered steps, `data/migrations/program/0001_<name>.sql` and so on. The database
records its step in `PRAGMA user_version`. At every start the program applies the steps it has not applied yet, each
in one transaction, and, with the `backup` block, after a backup of the data. A database from a newer program version
is refused with exit code `6`: update the program, or restore an older backup with `restore`, which works on any
version. Numbers may have gaps, for example after a building block was removed; a block added back later gets new
numbers after the last one.

## Dumps

`dump` writes every table as a CSV file to a new folder below `/data/dumps`, for spreadsheets and other tools: UTF-8
with a byte order mark, commas, a header row. An empty field is NULL. All tables come from one consistent read. A dump
is an export; a backup is the complete state for restoring.
<!-- aquarium:begin block reference-db -->

## Reference data

The reference data lives in the repository as CSV files in `data/seed/`, one per table, and the schema as migrations
in `data/migrations/reference/`. The image build turns them into `reference.sqlite`; the file is never committed. In
the dev container the program builds it when it is missing or older than a seed, unless the database was changed
directly since its last build: then it keeps the database and warns (`reference_kept`). To change reference data,
change the CSV file, or change the database directly and write it back with `dump --reference`; then commit the CSV
files.
<!-- aquarium:end block reference-db -->
<!-- aquarium:begin block tinydb -->

## Documents

Program information without a fixed structure that is mostly read, for example the descriptions of a tool, lives in
`/data/program.tinydb`, a TinyDB file. Everything relational or written by several processes belongs in the program
database. Only one way writes to the file, under a lock: the start, a migration or an administrator's command.
Shipped documents are read from `data/seed/reference.tinydb` and never changed.
<!-- aquarium:end block tinydb -->
