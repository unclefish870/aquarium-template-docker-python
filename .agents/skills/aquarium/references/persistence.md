# Persistence (DAT)

Where data lives, how databases are built and migrated, how batch jobs survive interruptions, how parallelism is
decided, and how user data is protected when the program changes it. Load this file when the program stores or
processes data.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## DAT-01 Program data inside, working data outside

**Rule.** The line between the two is fixed:

| Inside (`/config`, local, only the program itself) | Always outside |
| --- | --- |
| accounts, sessions, sign-in protection, settings of the program and of its users, the queue, schedules, job history (status, duration, exit code), events, audit, migration state, shipped reference data, every piece of information the code needs at runtime (DAT-15), and what is derived from these internal data (the caches of DAT-18, a search index over them) | everything the user enters (records, texts, notes), uploads or loads from elsewhere, everything the program produces (reports, exports, result files of jobs), and everything derived from working data (thumbnails, previews, caches and search indexes of them) |

Job status is inside, the job's result outside. What is derived follows its source: thumbnails and caches of working
data lie under `/data` in a folder of their own, a search index of working data in the external database (for example
PostgreSQL's full-text search). A search index as a SQLite file is allowed only on a `/data` that is a local volume,
never on a network share (`platform/volumes.py` tells which it is), since SQLite's locks are not reliable there
(DAT-05). "Outside" means outside the container and outside `/config`, not
necessarily a NAS or a database server: the default is `/data` (CTR-13), a local named volume or a NAS share the
user chooses; a program that needs a database for its working data uses an external one (DAT-13). A program without a
database for its working data keeps them as files under `/data`, written atomically. On `/data` they have
folders of their own, listed with their purpose under `data.folders` in `app_config.yaml`: the template brings
`files/` (the working data), `exports/` (exported settings and data) and `originals/` (DAT-12); a program adds the
folders it needs or renames `files/`. Only `backups/` is fixed and not listed (BAK-05). Folders another program owns
(a photo library, a share of scans) are external paths: the agent adds each one under `external_paths` in
`app_config.yaml` with its purpose and `read_only`, as a volume in `compose.yaml` whose host folder the user chooses in
`.env` (`config/build/environment.toml`, CTR-12), and as an entry of the data map. The program never cleans up an
external path, writes there only where it is not `read_only`, and holds no lock across programs.

The program reaches its data only through the engine and the gateways (ARC-14), working data also for reading, and
writes nowhere else but `/tmp`. Every place where it keeps something is an entry of the data map,
`config/build/data_map.toml` (kind, owner, purpose, retention, backup); a new place is added there first, a module's
own files on `/config` only in `program/<module>/`. An integration test refuses a file on `/config` that the map does
not name, structural tests compare the map with `data.folders`, `external_paths` and what a backup leaves out
(QUA-13), and the review checks what a test cannot see. A table of the program's own external database has its entry
too (kind `external-db`), and a structural test compares these entries with the models (DAT-13). For every folder of
the program under `/data` and every such table, the entry's `kept` is the user's answer to `data_retention` (PLN-05,
DAT-17). External services are not part of the template.

**Why.** The program's own data is small and must move with the program (backup, restore, update). Working data is
often large, valuable on its own and needed without the program; tying it to one container makes it hostage to that
container.

**Rejected alternatives.** "Everything in the container's volume": large data inflates backups and is lost to every
other tool. "Bundle a database server in the template": an extra service every project would have to run, secure and
update, whether it needs it or not.

**Applies when.** Always.
---

## DAT-02 Recommending where working data lives

**Rule.** For the mandatory item `working_data` (PLN-05) the assistant asks which working data the program processes and
recommends where they live: files under `/data` (a local volume or a NAS share), or, when the program needs a
database for them, an external database, recommended PostgreSQL. The user decides. The template brings the relational
database gateway for PostgreSQL as the block `external-db` (DAT-13); without an external database it is pruned. If the
user chooses an external service, the assistant helps install and
configure it; installations on the user's systems follow AUT-09. Whether the program also backs up the working data is
offered and decided by the user (BAK-08).

**Why.** Users rarely think about where working data should live until it is too late. An active recommendation at
planning time is cheap; moving data later is not.

**Rejected alternatives.** "Wait until the user asks": by then the program stores everything in `/config`. "Ship a
driver for every database": code most programs never use; other databases are a deviation (AUT-08) with their own
tests.

**Applies when.** Planning.
---

## DAT-03 Reference data and user data are separate

**Rule.** What the program ships is read-only; what the user creates lives elsewhere. Relational is the default.

| | Reference data (shipped) | User data (runtime) |
| --- | --- | --- |
| Content | translation tables, mappings, master data | everything the program creates for the user |
| Source in the repository | CSV seeds in `reference/seed/` plus Django migrations for the schema; TinyDB seeds in TinyDB's native JSON | created on first start |
| File | `reference.sqlite`, built; `reference.tinydb`, the seed itself | `core.sqlite`, `program.sqlite` / `program.tinydb` on `/config` |
| Access | read-only (`?mode=ro`, `access_mode="r"`) | read and write |
| On update | replaced completely | untouched, only pending migrations |

The reference database is Django's read-only alias `reference`; a query that joins both attaches it (`ATTACH`,
Spezial-SQL, DAT-14). Both kinds exist only when the data needs them.

The user data in SQLite lies in two files with a border between them:

- `core.sqlite` (alias `default`) holds the frame every program has: accounts, sessions, jobs, schedules, settings,
  the audit and the event table, and with the block `external-access` the tables of `django-oauth-toolkit` (its
  applications, tokens and grants), through Django's ORM like every other. Its apps are a fixed list (`CORE_LABELS`,
  also known to `serve` without Django; the block adds `oauth2_provider`); an agent never adds one.
- `program.sqlite` (alias `program`) holds the data of the program's own modules. The `AppConfig` of every such app
  derives from `ProgramApp` (`platform/apps.py`), and the router sends its tables and migrations there. The file
  exists even while no module keeps data in it, so that backup, restore and update never ask whether it is there.
- No relation crosses the border: no `ForeignKey`, `OneToOneField` or `ManyToManyField` between the two. A program
  table names an account by its name only, with an index; removing an account leaves those names, and a use case of
  the program tidies them up where that matters.
- No transaction spans both files. A module writes inside `program_transaction()` (`platform/orm.py`), never inside
  `transaction.atomic()` without `using`, which would open its transaction on the core and leave the module's writes
  without one. A use case that writes to both commits the program's data first, so that a job marked done has its
  data. A module's adapters name their database in errors with `translated(PROGRAM)`.

Structural tests hold the border (`tests/structure/test_databases.py`): every module app is in the list or a program
app, no relation crosses, no plain `atomic()` in a program module; each check is shown to find its case.

**Why.** Shipped data can be replaced by every update without touching anything the user created. The frame and the
program's own data change at different speeds and for different reasons: kept apart, an agent who builds a module
never touches the tables accounts, jobs and the audit depend on, and the frame's migrations never touch the program's.

**Rejected alternatives.** "One database for both": every update would have to merge shipped rows into user data.
"One file for the frame and the program's data": a module's migration or a careless relation could reach into accounts
and jobs. "A transaction across both files": SQLite does not make one atomic across two files in WAL mode.

**Applies when.** Programs with reference data or user data.

---

## DAT-04 Migrations: Django's, backup first, automatic at start

**Rule.** Schema changes are Django migrations, one series per app: each module with tables, each building block with
tables and the platform are apps of their own, and pruning a block removes its app with its migrations (BLK-03). The
frame's tables lie in `/config/core.sqlite`, the program modules' in `/config/program.sqlite` (DAT-03), the reference
database has its own series (DAT-09); Django records what ran in `django_migrations` of each file, and the core is
migrated first, then the program. Pending migrations run automatically at start, one process at a time under a lock file, after a
backup made with the backup function (BAK) when the database holds data. A database with migrations this version does
not know comes from a newer version and is refused with a clear message.

The container never learns that an update comes, so the program records in `/config` the version that last started on
the data and compares it at every start. When it differs and data is there, the program makes a backup with the reason
`update` (named after the previous version, BAK-03), copies its databases to `/config/update.partial/` with the list of
the databases that were there, renames that folder to `/config/update/` once every copy is complete, migrates all of
them, and only then records the new version and removes the copies. When a migration fails, the copies go back and a
database the list does not name is removed, so that the previous version finds its data unchanged; a start that finds
`/config/update/` left by a crash puts them back first, and an `update.partial/` it only removes (the databases were not
touched yet). One process at a time: the update lock in `/config/locks` is held from the comparison to the end of the
update, by `serve` across its preparing child, and every other process waits for it. A version older than its data
backs nothing up (the migration refuses it), and trying a failed update again (`/config/update.failed`) reuses its
backup, so that a restart loop does not push the backup that holds the data out of the rotation.
`serve` then does not end (Docker would restart it into the same failure) but answers every request with 503 and a page
that names both versions, the backup and the advice to put the previous version back; `health` reports the failure,
the notification `update_rolled_back` goes out, and every CLI command stops with the same message (exit code 6).
Pending migrations without a new version get a backup with the reason `migration`.

A database from a newer program
version is refused with exit code 6 (ARC-11). A migration that changes a table's constraints lets Django's schema
editor build the table anew; a data migration (`RunPython`) uses the historical models, never the program's code.

**Why.** Users of containers update by pulling a new image; migrations must just work. The backup makes every
migration reversible.

**Rejected alternatives.** "Manual migration commands": users forget them, and the program then runs against an old
schema. "Migrations without backup": a failed migration could lose data. "SQL migrations of our own with `PRAGMA
user_version`": a second migration system beside Django's for the same file; Django's carry the models' constraints.
"Restore the backup archive automatically after a failure": slow, and it replaces all of `/config` where the database
copies suffice.

**Applies when.** Programs with a database.

---

## DAT-05 Program data lives on the local `/config` volume

**Rule.** All internal data lives on the volume mounted at `/config`: the databases (`core.sqlite`, `program.sqlite`,
`program.tinydb`), generated keys, the program version that last started on it (DAT-04), the record of the
data volume (CTR-13), optional log files (`/config/logs`, LOG-08), exports waiting for their download (DAT-06), the file cache (`/config/cache`, DAT-18) and the
instance lock. Django writes the databases; every other file goes through one writer, `ConfigFiles`
(`platform/config_files.py`, ARC-14): paths relative to the volume, atomic with `fsync` of file and folder, no symbolic
link followed, and before a large write a check that `config.reserve_mb` stays free, so that a full volume stops one
write with a message instead of breaking the databases. The reference database is built into the image and read-only at `/app/reference` (DAT-09). `/config` must be a local volume; the program refuses to start on a network file
system (CTR-13). The program directory `/app` is read-only. Backups go to `/data/backups` (BAK-05), working data
to the other folders of `/data` (DAT-01).

**Why.** One local volume for the program's state makes backup, restore, moving and updating a container simple and
keeps SQLite's locks reliable.

**Rejected alternatives.** "Several volumes for the internal data": more to configure on every deployment target, with
no gain for the program's own small data. "`/config` on the NAS": SQLite's locks and shared memory are not reliable there.

**Applies when.** Always.
---

## DAT-06 Every list exports as CSV

**Rule.** Every list of the catalog (`dir <object>`) has its export `export <object>` right after it, made with
`export_of()` in `catalog/commands.py`; a structural test refuses a list without one. It writes every row of the list,
with the same filters, as one CSV file (FMT-08) whose columns are the fields of `--json`, a nested object's as
`<field>.<inner>`, and it runs as a job (DAT-10). The file waits in `/config/outbox/downloads/` for the account that
exported it and no one else: the web interface hands it to the browser's own download through `transfer` (purpose
`export`; `ExportButton` in the actions of every page with a table, with the filters the page shows), the CLI writes it
to standard output (`export job > jobs.csv`). Once it was sent to its end it is removed, otherwise five minutes after it
was written or a download of it last began; no export is kept, none goes to `/data`. English writes commas and a decimal
point, German semicolons and a decimal comma, always UTF-8 with a byte order mark; the language is the account's, in the
terminal and in MCP the program's (`ui.language`). A cell that a spreadsheet would read as a formula (`=`, `+`, `-`,
`@`, a tab or a carriage return at its start) gets a leading `'` (OWASP, CSV injection). An export holds only what its
list shows, so never a secret (SEC-05). Exports and backups are separate: an export is for people and other tools, a
backup is the complete state for restoring (BAK).

**Why.** Users want every list in a form they can open anywhere, in the format their spreadsheet expects, with all rows,
not only the page they see. A file kept on the server would pile up with every click and hold data longer than anyone
asked for.

**Rejected alternatives.** "Backups are enough": a backup is for the program, not for Excel. "CSV in the browser
(papaparse) or Excel files (write-excel-file)": only the rows loaded, a second library for one format. "A dump of every
table": the tables are the program's inside, the lists are what people see. "Keep the files in `/data/exports`": they
pile up.

**Applies when.** Every list, the template's and every one an agent adds.

---

## DAT-07 TinyDB for document-like program information, with one writer

**Rule.** TinyDB holds document-like program information that is mostly read: the program's own documents in
`/config/program.tinydb`, shipped ones read-only in `reference.tinydb` (DAT-03). Everything relational, everything
changed in the web interface and everything written concurrently goes into SQLite. Because TinyDB has no locks across
processes, only one path writes a document, under a file lock: the start, a migration, or an administrative command
through the queue; never several processes at once, and never a child of the process that writes. A structural test
holds the list of the modules that write (`WRITERS` in `tests/unit/platform/test_documents.py`); a program adds its
one writer there.

The base keeps one document itself, which is also the reference pattern (`adapters/tinydb_tool_directory.py` of the
module `system`): `tool_directory`, the tool directory with the system profile (SEC-02). Its only writer is the start,
the process that also migrates, and it writes only when something differs from the last record.

- **System profile:** the architecture, the cores and the limits of CPU and memory of the container, the versions of
  Python, Django and Granian, and the base image by its digest. An image cannot hold its own digest; the program's
  version stands beside it.
- **Per external program:** its path, version and checksum, what this build can do, and its state: `ok`, `missing` (no
  executable file at its path), `failed` (it did not answer as its wrapper expects) or `unfit` (the wrapper cannot
  work with this version).

What is expensive to measure behind it (asking a tool for its version, hashing its file) lives in the file cache,
never in TinyDB (DAT-18): the documents are a record that a backup holds, the cache only a copy. Which tool a program
takes for a task, where it has several, is the program's own logic; the directory only says what is there.

**Why.** Relational data in a document store loses constraints, joins and migrations, and concurrent writes from
several processes would corrupt the file. A record written by one path at one moment needs neither, and stays readable
as a file.

**Rejected alternatives.** "TinyDB for simplicity": the simplicity ends with the first query across documents or the
second process. "TinyDB as the cache": it writes the whole file for every entry and knows no limit. "Preferences and
layouts in TinyDB": the web changes them from several processes.

**Applies when.** Always for the tool directory; for a program's own documents when it keeps document-like, mostly
read information.
---

## DAT-08 Stream data that grows with the input

**Rule.** Data that grows with the input is streamed. If it must be collected or queried, it goes into a temporary
SQLite database instead of a list. Small, bounded data may stay in memory completely.

**Why.** A program that holds 80,000 file paths in a list works in the test and fails on the user's NAS with little
memory.

**Rejected alternatives.** "Load everything; memory is cheap": not in a container on a small NAS.

**Applies when.** Always.

---

## DAT-09 Seeds as CSV; the reference database is a build artifact

**Rule.** The content of shipped databases is kept as CSV seeds in `reference/seed/` and the schema as the Django
migrations of the app `reference`, so that every row is traceable in Git. The build creates `reference.sqlite` from them; it is never committed. Reference
data is maintained only in development mode (directly in the database), then written back
with `scripts/dev scripts/reference.py dump` and committed. TinyDB seeds stay in TinyDB's native JSON format (FMT-03).

**Why.** A binary database in Git cannot be reviewed; CSV lines can.

**Rejected alternatives.** "Commit the SQLite file": binary diffs, merge conflicts and no review.

**Applies when.** The program ships reference data.

---

## DAT-10 Jobs: one queue, child processes, resumable

**Rule.**

- **One queue** in `core.sqlite` for every way a job starts: the CLI, the Vue app, the API, MCP and schedules. The
  worker process takes the next job atomically (`BEGIN IMMEDIATE` and `UPDATE … RETURNING`); `QueueStore` is a port
  with SQLite as its only adapter. Every long-running command (`queued` in the catalog) is a job in the same table,
  with its command, arguments, account, way, result or error; batch work (`run <task>`) adds its items.
- The CLI queues and waits: it shows the result as if the command ran at once, with the same exit code; Ctrl+C stops
  the job. Without `serve` the CLI starts the job process itself. The API and MCP answer at once with the job (UI-18,
  MCP-01); `type job` shows its state and, once it ended, the command's result as `--json` writes it. A command that works on data of any version
  (`backup`, `verify`, `restore`) runs at once while the core database is not at the program's version (DAT-04).
- A restore replaces the queue with the backup's: its job is entered again, and every job the backup has as waiting
  or running is stopped, so that nothing of the backup's time runs by itself.
- Every job runs as a **child process** of the worker process in its own process group. A time limit or a stop sends
  SIGTERM to the job process alone, so that an item job's parallel workers and tools finish their current items; after
  a grace period, or once the job process ended, the whole group gets SIGKILL (`killpg`), grandchildren included. A
  worker process that starts after a crash ends the job processes its predecessor left behind the same way.
- **Output:** what a job process writes to stdout and stderr goes through a pipe to the executor, which passes every
  byte on to the container's log unchanged (LOG-08) and keeps the lines in `job_output`, so that the interface shows a
  job's output (`type job --output`, `GET /api/v1/jobs/<id>/output`, the log view of the base). A job keeps its newest 10 000
  lines; a store that fails never blocks the job. Only the job's account and administrators read its output, which is
  closer to the log than to the job list.
- **Slots without a setting:** a job starts when what earlier runs of its command needed (CPU time and peak memory
  of the job process, as `os.wait4` reports them) fits what the container offers now (its cores, memory, and CPU and
  I/O pressure from its own cgroup, CTR-16); with nothing running the next job always starts. A command marked
  `exclusive` runs alone. Job processes run with a lower priority (`nice`), so that the web stays quick. Thresholds
  are constants backed by the load test (QUA-14); there is no `jobs.max_parallel`.
- **Fairness without a setting:** interactive jobs before scheduled ones (a schedule that waited 15 minutes counts as
  interactive), then the priority, then the share with the fewest running jobs, then the share that waited longest
  since its last start, then the oldest job; a share is an account, the terminal or the schedules, and one share alone
  gets every slot. The jobs start strictly in this order; running jobs are never displaced. An identical job (same
  command and arguments) of the same share that still waits takes a new call instead of a second job. Accounts stop,
  continue and undo only their own jobs, and only of commands they may run themselves; administrators and the terminal
  every job. The audit log names who continued a job.
- **Retries** through the catalog field `retries`, only on exit code 4 (an outside tool or target) and only when a
  later attempt may pass; a refusal that would come back the same way (`RefusedError`, ARC-09) fails at once. The
  pauses grow (1, 5, 15 minutes); the job keeps its number, and every failed attempt is in its history with its
  error ID (`type job`). A **time limit** per job stops it like `stop job` and reports it.
- **Django Tasks** is the API for background work in program code: `@task` functions at module level, queued with
  `enqueue()`, deferred with `run_after`, moved forward with `priority`, read with `get_result()`; the program's
  backend makes each call a job of this queue. The task calls use cases; its arguments and return value are JSON.
- A job table with a status per item: pending, done, failed with error text. Every operation per item is atomic and
  idempotent; progress is committed per batch in one transaction. A task may bring a `JobEnding` (port of `jobs`,
  handed over in `bootstrap.py` by the task's name), which records the run once all items are through, failed ones
  too, for example in the program's external database; `cont job` calls it at the end of a continued job. If it
  fails, the job stays finished and the log says `job_end_not_recorded`.
- **Shutdown:** on SIGTERM (`docker stop`) the worker process takes no new jobs; running jobs get
  `jobs.shutdown_grace` (CTR-15), then they are stopped and marked interrupted. Jobs that tolerate it are queued again
  at the next start; `myprog cont job <id>` continues the others, and the status page asks.
- Failed items do not stop the run; `myprog retry job <id>` repeats them.
- A command whose run time can exceed the limit of a synchronous call is a job (UI-18).
- In the memory emergency mode new jobs start one at a time (from stage 1) or not at all (stage 3, CTR-16).

**Why.** Containers are stopped and restarted by updates, NAS reboots and users. One queue makes every way of starting
work behave the same; child processes keep a crashed or runaway job from taking the web interface with it.

**Rejected alternatives.** "Run jobs to the end or not at all": long jobs on a NAS will be interrupted. "A task queue
such as Celery or Huey": a second system next to the jobs and the database (STK-07). "Jobs as threads of the web
server": one stuck job slows every request. "A fixed number of jobs, and a limit per account": a fixed number is
wrong for every host but one, and a limit per account leaves slots empty or makes others wait until one account is
done. "The database backend of `django-tasks-db`": a second queue in the ORM and a worker without process groups.

**Applies when.** Always.
---

## DAT-11 Parallelism: measure, don't assume

**Rule.** Choose in this order:

1. Does the external tool offer a batch mode (for example ExifTool `-stay_open`)? It often beats parallelism.
2. I/O-bound work or external tools: `ThreadPoolExecutor`.
3. CPU-bound Python code: `ProcessPoolExecutor`.
4. Free-threaded Python only as an option to check, when every package is compatible.

asyncio is a measured exception: only if the program must hold very many concurrent network connections and a
measurement shows threads are not enough; recorded as an ADR.

Mandatory: a benchmark script in `scripts/` with realistic amounts of data (`data_amount`), the result as an ADR that
chooses threads or processes (`jobs.executor`). How many items run at a time is no setting: the `Controller` of
`adaptive-concurrency` tunes it from the measured time of each item and keeps a worker only while it raises the
throughput, between 1 and the container's cores for processes (four times as many, at most 32, for threads). One
wrapper in `platform/parallel.py` is the only code that knows the package. The results are stored in batches that
close after about two seconds. Exactly one writer for SQLite at a time: workers return their results and the job
stores them per batch; a write a worker must make before a change, such as an undo log entry (DAT-12), is one short
transaction of its own. Each process of the pool sets Django up in its initializer, so that such a write goes through
the ORM like every other. The memory need of parallel processes is part of the measurement.

**Why.** Parallelism has costs (memory, complexity, SQLite contention) that are only worth paying when a measurement
shows the gain.

**Rejected alternatives.** "Parallelise by default": it often slows down I/O-bound tools and multiplies memory use.
"asyncio everywhere": a second programming model for gains that threads already deliver. "Workers and batch size as
settings": values that fit one host and one data set; the tuner measures the actual ones.

**Applies when.** A job processes many items, or parallelism is considered (`data_amount`).

---

## DAT-12 Protecting user data in mutating operations

**Rule.** The plan lists every operation that changes, overwrites or deletes data. For each one the user decides the
safeguard (`data_protection`); combinations are allowed:

| Safeguard | Effect |
| --- | --- |
| Dry run | shows exactly what would happen, without changing anything |
| Back up originals | copy before the change, location configurable |
| Undo log | every change recorded in SQLite and reversible with `undo job` |
| Start warning | confirmation before the start |
| None | explicitly chosen, for example for throwaway data |

Recommendation: irreplaceable data (original photos) → dry run plus backup of originals. Reproducible data
(thumbnails) → a start warning is enough.

Always: a warning names scope and effect and requires confirmation; `--yes` for automation (CLI-07). The chosen
safeguard is recorded as an ADR. A tool that changes data after a warning is explicitly allowed when that is its
purpose.

**Why.** The worst bug a data tool can have is destroying the data it was meant to improve. The right safeguard
depends on how replaceable the data is, which only the user knows.

**Rejected alternatives.** "Always back up everything": doubles storage for data that can be regenerated. "Trust the
user's own backups": many users have none.

**Applies when.** The program changes, overwrites or deletes data.

---

## DAT-13 External databases: the relational database gateway with SQLAlchemy

**Rule.** Working data in a database live in an external one, never in Django's: Django keeps `core.sqlite` and
`program.sqlite` (UI-04). The template brings the relational database gateway as the block `external-db` (ARC-14):
SQLAlchemy 2 with the driver `psycopg` 3 (LGPL, LIC-05) on Debian's `libpq5`, and Alembic for migrations; PostgreSQL is
the supported database (`docs/data.md` lists it).

- **Connection:** from parts, never a URL with the password in it: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` in
  `.env` (SEC-05), the password as the Docker secret `db_password` or the variable `DB_PASSWORD`, as the user chose
  (SEC-05). Without `DB_HOST` the gateway is silent: nothing
  connects, SQLAlchemy is not imported, the status says no external database is set up. The program's account is
  never a superuser. Each process keeps a small pool (`external_db.pool_size`, `max_overflow`), checks a connection
  before use and replaces it after 30 minutes; `docs/operations.md` sets processes × (`pool_size` + `max_overflow`)
  against the server's `max_connections`.
- **Away is not broken:** connecting is retried with `stamina`; a database that stays away fails only the commands that
  need it (exit code 4) with an error that names host and database, never user or password. `health` stays healthy,
  status and `/metrics` name the database's state. A refused statement names only its kind; its SQLSTATE decides
  whether a later attempt may pass (a lost connection, a serialization failure or deadlock, a lock, a statement
  timeout, the server short of resources or shutting down). Any other refusal, such as an unknown table or a missing
  permission, is a `RefusedError`, and a job is not tried again.
- **Own database: models, revisions, migrations.** Tables are SQLAlchemy models on the gateway's declarative base, each
  module's models listed in `EXTERNAL_MODELS` in `bootstrap.py`, so that a prune removes them cleanly. Every table
  has its entry in the data map with what it holds and how long (`kept`, the user's answer to `data_retention`;
  DAT-01, DAT-17); a structural test refuses a table without an entry and an entry without a table. Alembic keeps one
  chain of revisions; a revision is written as "expand first, remove later" (add a column, move the data, drop the old
  one in a later version) and has no way back: a failed migration is rolled back by the database. At the start, after
  the SQLite files and inside the same update guard (DAT-04), the program migrates with `external_db.migrate: start`
  (only on PostgreSQL, under an advisory lock); with `command`, `migrate external` does it, and until then the commands
  that need the database fail with `external_db_outdated` (exit code 6). A stamp in `/config` lets a start without
  changes skip the connection.
- **Foreign database:** a database another system owns is read with SQLAlchemy Core and reflection behind a port
  (reference: `sql_foreign_catalog.py` of the example module). The agent adds its connection as a second
  `ExternalDatabase` with settings of its own (`foreign_db.*`) and its own Docker secret, without the check of
  revisions; the adapter reads on PostgreSQL in a read-only transaction. A foreign database is never migrated and never
  backed up.
- **Where the code lives:** SQLAlchemy and Alembic only in `platform/gateways/relational_gateway/` and the modules'
  adapters named `adapters/sql_*.py`; a use case that writes to the external database and to the SQLite files writes its
  business data first, then the core: there is no transaction across both. Contract tests run against SQLite in memory
  in the fast gate, the e2e test `tests/e2e/database` against a real PostgreSQL in the full gate.
- **Backup:** the own database is the second part of every backup (BAK-02); a foreign one never.

**Why.** External databases start in their own time, especially after a NAS reboot; a program that fails on the first
attempt fails every morning. One gateway with one tool keeps connections, migrations and backups the same in every
program, and a silent gateway costs a program without a database nothing.

**Rejected alternatives.** "`pg8000` instead of `psycopg`": it stays the fallback for a program to which the LGPL of
an imported library matters (LIC-02); `psycopg` uses Debian's `libpq5`, whose security updates and SBOM come with the
other system packages (CTR-05). "`psycopg-binary`": its own copies of libpq, OpenSSL and Kerberos, outside Debian's
updates. "Django's ORM for the external database too": Django's database is the program's own, and a second one in
Django ties the working data to the web framework. "Migrate every database at every start": a foreign database
belongs to another system; on databases without transactional DDL a failed migration leaves half a schema.

**Applies when.** The program keeps working data in an external database.
---

## DAT-14 SQLite at its best

**Rule.** SQLite is the internal database, used to the full, through Django's ORM:

- WAL mode, `busy_timeout` on every connection, `synchronous=FULL` (little writing, safety before speed),
  `foreign_keys=ON`, a page cache of 2 MiB, a memory map of 256 MiB (its pages are shared by every process),
  temporary tables in memory; indexes for every query path,
- Django's tables are no `STRICT` tables: every status, number and yes/no column states its limits as a
  `CheckConstraint`, which a structural test requires,
- short transactions; every `atomic()` starts with `BEGIN IMMEDIATE`, so concurrent writers wait instead of failing,
- warm connections: one per thread, never shared, kept open (`CONN_MAX_AGE=None`) so that SQLite's cache stays warm.
  Every thread is a `ProgramThread`, which closes its connections when it ends and calls `unit()` before each round of
  work; a structural test finds every other thread. A connection remembers the device and inode of its file and opens
  the new file when a restore replaced it (BAK-04),
- `PRAGMA optimize` and a checkpoint with the upkeep and at shutdown, `integrity_check` with every backup,
- Spezial-SQL on Django's connection only where the ORM cannot express it: the fair order of the queue, upserts that
  add or return, PRAGMAs, the checkpoint, the online backup, JSON, FTS5 and the seeds (DAT-09),
- JSON functions and FTS5 may be used, FTS5 for search indexes derived from the internal data (data search runs on
  the server, STK-02); a search index of working data lies outside (DAT-01).

**Why.** With several processes (UI-02), SQLite's locking and WAL decide whether the program stays correct under load;
these settings make concurrent access safe and fast for the write volumes of self-hosted programs. A connection opened
for every request throws SQLite's cache away each time; a warm one keeps it.

**Rejected alternatives.** "PostgreSQL or MySQL inside the container": a server process with its own memory, backup and
upgrades for data that SQLite handles. "Redis or RocksDB for speed": a second store, not relational, and Django's
accounts need SQL (STK-07); the caches of DAT-18 need no server. "`STRICT` tables": Django creates its own tables;
the constraints say what `STRICT` would, and more. "A connection per access": it lost the cache with every close and
cost several connections per request.

**Applies when.** Always.

---

## DAT-15 Database first for the program's own information

**Rule.** Information the code needs often at runtime (lookup tables, mappings, states, setting values, texts and the
like) lives in the internal databases while the program runs, not as constants, lists or scattered files in the code.
What is shipped with the code and reviewed (the catalog, texts, reference data) stays as files in Git, the source;
migrations or the start load it into the database, and the code reads it from there. SQLite holds relational and
concurrently written information, TinyDB document-like, mostly read information (DAT-07). Configuration files stay
files in their formats (JSON, YAML, XML, TOML for the build) and stay the source users and agents edit; their values
may also be loaded into the database at start. Working data is never part of this (DAT-01).

**Why.** The database is the shared state of all processes (ARC-01); information there can be queried, joined and
changed without a release, and every process sees the same.

**Rejected alternatives.** "Constants in the code": every change is a release, and lookups cannot be joined with data.
"The database as the only source": changes would bypass review and Git history.

**Applies when.** Always.

---

## DAT-16 Schedules

**Rule.** Schedules are data in `core.sqlite` (`ScheduleStore`, a port with SQLite as its only adapter), managed by
catalog commands: `dir schedule`, `new schedule`, `edit schedule`, `hold schedule`, `unhold schedule`, `del schedule`,
`run schedule`. Only commands marked `schedulable` in the catalog can be scheduled (never `serve`, `shell`, `manage`,
commands with secret arguments or commands that act for the one who asks).

- A schedule's command is a command line as the CLI takes it, without the program's options:
  `new schedule <name> <when> --command "<line>"`. It is read against the catalog when it is made or changed and again
  before each run, and stored as command and arguments; the line stays for display. The API and the Vue app use the
  same line; the app writes it in the one-line code editor, which completes the commands marked `schedulable`, then
  their options and the choices of an option, from the catalog's `x-aquarium` (the server still checks the line).
- The stored form of the time is always a cron string. The CLI and the API also accept `@hourly`, `@daily`, `@weekly`,
  `@monthly` and `every <n>m` / `every <n>h` for an n that divides 60 or 24; other intervals are refused with the cron
  string that fits. The translation exists once, in the backend. The Vue app offers selection fields and shows the
  schedule in words.
- `platform/cron.py` is the only place that uses `croniter`: `is_valid(…, strict=True)` on input (exit code 2), the
  next time computed in local time with `zoneinfo` (`TZ`, else `/etc/localtime`). On the night the clocks go
  forward, a time that does not exist runs at the first minute after the gap; on the night they go back, a schedule
  with a fixed hour runs once, while one with every hour or minute keeps its real intervals.
- An account schedules only commands it may run itself and changes and deletes its own schedules; administrators and
  the terminal every schedule. A schedule keeps its owner; before each run the clock checks that the owner still
  exists and may still run the command, otherwise it runs nothing and logs `schedule_refused`.
- The clock loop in the worker process reads the schedules every 30 seconds and queues what is due (DAT-10), in the
  share of the schedules. A schedule never overlaps itself (a due run is skipped and logged while the previous one
  waits or runs); missed times after a downtime run exactly once, and the next time counts from now.
- Every run is a job that names its schedule: start, duration, exit code, error ID and attempts come from the job
  table. `dir schedule` shows the next time and the last run, and in `upcoming` the runs of the next seven days (at
  most 50 per schedule, for the week view of the app), `dir job --schedule <name>` the history. A run that
  ended failed, interrupted or stopped by its time limit is reported once (`schedule_failed`), which notifies when
  the event is among `notifications.events` (UI-16).
- A schedule of a command that deletes data asks first: `new schedule` and `edit schedule` with a new command line show
  that command's dry run once (the CLI asks or takes `--yes`, the API needs `confirm`); afterwards it runs without
  asking. Changing a schedule through the API needs its version as `If-Match` (UI-18).
- A held schedule (`hold schedule`) keeps its time and command line, and the clock does not run it; `dir schedule`
  shows it as `held`, and `run schedule` still runs it once. `unhold schedule` lets it run from its next time after
  now; times missed while it was held are not made up.
- The backup schedule is a preset entry (`backup`, `0 3 * * *`, held until the user unholds it), not a separate
  mechanism (BAK-06).
- Through MCP, schedules are listed always and changed only when `mcp.schedule_changes` allows it (MCP-02).
- Tests: fixed cases for both daylight saving changes and property-based tests over expressions and times.

**Why.** One scheduler for every command, stored like every other program data, survives restarts and restores and is
visible in every interface. Cron strings are the standard that lets advanced users express anything; the short forms
and the selection fields keep simple cases simple. A command line takes exactly what the CLI takes, so that nothing
needs a second way to describe a command.

**Rejected alternatives.** "APScheduler, Huey or schedule": a second store or a scheduler in memory that the CLI in
another process cannot reach (STK-07). "A scheduler on the host": a second place to configure the program. "A history
table of its own": the jobs already hold every run. "Only administrators manage schedules": accounts could not plan
their own work.

**Applies when.** Always.

---

## DAT-17 Internal data has a bound

**Rule.** Nothing the program keeps for itself grows without bound. Every table of the core database and every
entry the program creates in `/config` has a stated retention, in the tables of `docs/data.md`: a time (a setting such
as `jobs.keep_days` or `log.events_keep_days`), a number (`backup.keep`, `log.file_count`), "with its parent" (a job's
items, attempts, lock file and copies of the originals for `undo job`), "with the process", or bounded by its content
(one row per command, text or schedule). A job's output goes after `jobs.output_keep_days` and with its job at the
latest, and at most its newest 10 000 lines stay; the measured minutes of the status page keep one day (UI-13); the
file cache keeps below `cache.files_max_mb` (DAT-18). A structural test refuses a table without one; an integration test refuses
an entry of `/config` that the data map (DAT-01) does not name, and `docs/data.md` shows the map's tables, generated.

The clean-up runs in the worker process with its upkeep, every ten minutes, and never touches working data
(`/data`, the external folders, an external database; DAT-01), with one exception: at its start and then once a day
it removes the file gateway's own part files (`.<name>.<8 hexadecimal digits>.part`) that a killed write left on `/data`
or in a writable external folder at least a day ago. A file of any other name stays, however old, also one that only
looks similar. It removes ended jobs after their time, and
interrupted jobs nobody continued as long after their last change (waiting and running jobs stay, and the newest job
of all, so that no number is handed out twice), the lock files
of removed jobs, ended sessions, temporary files of killed processes once they are an hour old, and the entries of the
file cache written longest ago beyond its limit; every minute it removes the exported files nobody fetched (DAT-06). It logs what it removed
(`data_pruned`). `status` and `/metrics` show what each entry of `/config` takes.

Working data are the user's, so their bound is the user's decision, never the clean-up's: for every folder of the
program under `/data` and every table of its own external database the plan holds whether the data may grow without
end or are removed after a time or beyond a number (`data_retention`, PLN-05), and the entry of the data map says so
in `kept`. The agent recommends by the kind of data: what cannot be replaced stays, what can be made again may go; a
rule that removes data counts only when the user stated or confirmed it. Where data are removed, the module that owns
them brings a command of the catalog for it, marked `schedulable`, with a dry run and the limit as a setting, and a
schedule runs it (DAT-16, DAT-12); the base brings no such command. An external path and a foreign database are never
cleaned up (DAT-01, DAT-13).

**Why.** A program that runs for months on a NAS must not fill its volume with its own leftovers, unnoticed. A rule
per table and per file decided when it is added is cheaper than a clean-up added after the disk is full. For working
data only the user knows what is worth keeping; asked in planning, the answer is a visible job with a dry run instead
of a surprise.

**Rejected alternatives.** "Delete the internal data at each start": it holds accounts, schedules, the audit log and
the job history, which are not throwaway. "A cache library with size limits (diskcache) or a scheduler for the
clean-up (APScheduler, Celery)": tools for what the existing upkeep does (STK-07). "A warning when `/config` passes a
size": a threshold that is hard to choose; the sizes are shown instead. "Let the clean-up bound the working data too":
it would remove the user's data by a rule nobody chose. "A general command of the base that removes old working data":
what is old, and what belongs together, only the module that owns the data knows.

**Applies when.** Always.

---

## DAT-18 Caches in three layers, never the only copy

**Rule.** In front of the database stand three caches, each with its own reach and a bound:

| Layer | Where | Holds | Kept current by |
| --- | --- | --- | --- |
| Process | Django's `LocMemCache` (`local`), in the memory of each process | what every request reads: the stored settings, the accounts and their roles, the OpenAPI document | the counters of the table `version` (`settings`, `accounts`, `sessions`): every change raises the counter of its kind in the same transaction; a request reads them once, in one query, and a value is kept per version. The table also holds the version of each subject's settings for `If-Match` (UI-18); no cache depends on those |
| Container | a SQLite file in `/tmp` (a `tmpfs`, `synchronous=OFF`), Django's cache `default` with a backend of its own | what every process of the container shares at once: the sessions (`cached_db`, SEC-08) and the counts of the API calls (UI-18) | `add` and `incr` are one statement each, atomic over every process; a session's entry names the counter `sessions`, which a change outside Django's session store raises; empty at every start of the container |
| Files | JSON files in `/config/cache` (`platform/file_cache.py`) | what is expensive to compute and cheap to keep, such as the last check of each backup archive (BAK-03) and the version and checksum of each external program (SEC-02) | a key that names its source as it is: path, size, modification time and inode |

- Records go to the database at once (ARC-01). Measurements and counts live in memory or in the container's cache,
  and a thread writes them every few seconds and when the process ends: the counts of `/metrics` (LOG-13) and of the
  API calls; the start of the container loads the API calls of the current minute back. One helper,
  `kernel/background.py`, collects and writes for every such writer (the metrics, the API calls, the event table, a
  job's output and item results, the activity of each minute): at intervals, at once when a batch is full, the rest
  at the end, never during a restore (BAK-04).
- No cache holds data only it has, except those counts until their thread writes them. A missing, emptied or damaged
  entry is never an error: it is read or computed anew. A cache that cannot be read or written answers as an empty
  one and is logged once per process (`cache_failed`).
- Nothing is pickled: the container's cache and the files keep numbers and JSON, since a file can be replaced
  (SEC-04).
- Inside a transaction nothing is taken from the process's cache or put into it: what it read may be rolled back. A
  restore raises every counter by a random amount, so that no value cached for the data before matches the restored
  data.
- Bounds (DAT-17): the process's cache 2000 entries, the container's cache 32 MiB in a `/tmp` of 128 MiB, the file
  cache `cache.files_max_mb` (256). The file cache is never backed up and never replaced by a restore (BAK-02).

**Why.** Without them, every signed-in request reads its session, its account, its role and the settings of its
account before its own work. The versions keep the process's copies exactly as current as the database at the cost of
one query; the shared file makes signing out count at once in every worker; the file cache spares reading gigabytes of
archives to show a list.

**Rejected alternatives.** "Redis, Valkey or Memcached": a server process in the container for what a file in memory
does (STK-07). "Django's `FileBasedCache` or `diskcache`": they pickle, and a replaced file would run code (SEC-04).
"Caches with a time to live instead of versions": until it runs out, a process shows old settings or keeps a session
that was signed out. "Tell the other processes of every change": a channel of its own, and a command in another
container cannot reach them; the version in the database reaches every process.

**Applies when.** Always.
