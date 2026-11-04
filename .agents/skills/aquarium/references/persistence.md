# Persistence (DAT)

Where data lives, how databases are built and migrated, how batch jobs survive interruptions, how parallelism is
decided, and how user data is protected when the program changes it. Load this file when the program stores or
processes data.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## DAT-01 Program data inside, working data outside

**Rule.** The line between the two is fixed:

| Inside (`/data`, local, only the program itself) | Always outside |
| --- | --- |
| accounts, sessions, sign-in protection, settings of the program and of its users, the queue, schedules, job history (status, duration, exit code), events, audit, migration state, shipped reference data, every piece of information the code needs at runtime (DAT-15), and what can be derived again at any time (cache, search index, thumbnails) | everything the user enters (records, texts, notes), uploads or loads from elsewhere, and everything the program produces (reports, exports, result files of jobs) |

Job status is inside, the job's result outside. "Outside" means outside the container and outside `/data`, not
necessarily a NAS or a database server: the default is `/storage` (CTR-13), a local named volume or a NAS share the
user chooses; a program that needs a database for its working data uses an external one (DAT-13). A program without a
database for its working data keeps them as files under `/storage`, written atomically. On `/storage` they have
folders of their own, listed with their purpose under `storage.folders` in `app_config.yaml`: the template brings
`files/` (the working data), `exports/` (exported settings and data) and `originals/` (DAT-12); a program adds the
folders it needs or renames `files/`. Only `backups/` is fixed and not listed (BAK-05). The program writes only to
`/data`, `/storage` and `/tmp`; a structural test checks that `/data` holds only the known files after
example data was written (QUA-13), and the review checks what a test cannot see. External services are not part of the
template.

**Why.** The program's own data is small and must move with the program (backup, restore, update). Working data is
often large, valuable on its own and needed without the program; tying it to one container makes it hostage to that
container.

**Rejected alternatives.** "Everything in the container's volume": large data inflates backups and is lost to every
other tool. "Bundle a database server in the template": an extra service every project would have to run, secure and
update, whether it needs it or not.

**Applies when.** Always.
---

## DAT-02 Recommending where working data lives

**Rule.** For the mandatory item `storage` (PLN-05) the assistant asks which working data the program processes and
recommends where they live: files under `/storage` (a local volume or a NAS share), or, when the program needs a
database for them, an external database, recommended PostgreSQL. The user decides. The template ships no driver; the
agent adds the chosen one (DAT-13, STK-06). If the user chooses an external service, the assistant helps install and
configure it; installations on the user's systems follow AUT-09. Whether the program also backs up the working data is
offered and decided by the user (BAK-08).

**Why.** Users rarely think about where working data should live until it is too late. An active recommendation at
planning time is cheap; moving data later is not.

**Rejected alternatives.** "Wait until the user asks": by then the program stores everything in `/data`. "Ship a
driver for every database": code most programs never use.

**Applies when.** Planning.
---

## DAT-03 Reference data and user data are separate

**Rule.** What the program ships is read-only; what the user creates lives elsewhere. Relational is the default.

| | Reference data (shipped) | User data (runtime) |
| --- | --- | --- |
| Content | translation tables, mappings, master data | everything the program creates for the user |
| Source in the repository | CSV seeds in `data/seed/` plus SQL migrations for the schema; TinyDB seeds in TinyDB's native JSON | created on first start |
| File | `reference.sqlite`, built; `reference.tinydb`, the seed itself | `program.sqlite` / `program.tinydb` on `/data` |
| Access | read-only (`?mode=ro`, `access_mode="r"`) | read and write |
| On update | replaced completely | untouched, only pending migrations |

The program database attaches the reference database with `ATTACH`; joins across both are possible. Both kinds exist only
when the data needs them.

**Why.** Shipped data can be replaced by every update without touching anything the user created.

**Rejected alternatives.** "One database for both": every update would have to merge shipped rows into user data.

**Applies when.** Programs with reference data or user data.

---

## DAT-04 Migrations: `user_version`, backup first, automatic at start

**Rule.** Schema changes are numbered SQL migrations in `data/migrations/program/` and `data/migrations/reference/`
(separate series); the version is stored in `PRAGMA user_version`. With Django, Django's migrations keep Django's
database (`/data/web.sqlite`: accounts, sessions, the program's Django models); the tables of the blocks keep their SQL
migrations in the program database. Pending migrations run automatically at start, after a backup made with the backup
function (BAK).

The container never learns that an update comes, so the program records in `/data` the version that last started on
the data and compares it at every start. When it differs and data is there, the program makes a backup with the reason
`update` (named after the previous version, BAK-03), copies its databases to `/data/update.partial/` with the list of
the databases that were there, renames that folder to `/data/update/` once every copy is complete, migrates all of
them, and only then records the new version and removes the copies. When a migration fails, the copies go back and a
database the list does not name is removed, so that the previous version finds its data unchanged; a start that finds
`/data/update/` left by a crash puts them back first, and an `update.partial/` it only removes (the databases were not
touched yet). One process at a time: the update lock in `/data/locks` is held from the comparison to the end of the
update, by `serve` across its preparing child, and every other process waits for it. A version older than its data
backs nothing up (the migration refuses it), and trying a failed update again (`/data/update.failed`) reuses its
backup, so that a restart loop does not push the backup that holds the data out of the rotation.
`serve` then does not end (Docker would restart it into the same failure) but answers every request with 503 and a page
that names both versions, the backup and the advice to put the previous version back; `health` reports the failure,
the notification `update_rolled_back` goes out, and every CLI command stops with the same message (exit code 6).
Pending migrations without a new version get a backup with the reason `migration`.

If the user refused the `backup` block, there is no backup before migrations and no rollback after an update (REL-09);
the assistant says so when the block is refused, and the refusal ADR records it. A database from a newer program
version is refused with exit code 6 (ARC-11). A migration that changes a table's constraints builds the
table anew (create, copy, drop, rename) and starts with `PRAGMA foreign_keys = OFF;`, so that dropping the old table
empties no table that refers to it; the keys are checked before the commit.

**Why.** Users of containers update by pulling a new image; migrations must just work. The backup makes every
migration reversible.

**Rejected alternatives.** "Manual migration commands": users forget them, and the program then runs against an old
schema. "Migrations without backup": a failed migration could lose data. "All migrations in one transaction": Django's
database is migrated in another process. "Restore the backup archive automatically after a failure": slow, and it
replaces all of `/data` where two database copies suffice.

**Applies when.** Programs with a database.

---

## DAT-05 Program data lives on the local `/data` volume

**Rule.** All internal data lives on the volume mounted at `/data`: the databases (`program.sqlite`, `web.sqlite`,
`program.tinydb`), generated keys, the program version that last started on the data (DAT-04), the record of the
storage (CTR-13), optional log files (`/data/logs`, LOG-08), dumps and the instance lock. The reference database is built into the image and read-only at `/app/data` (DAT-09). `/data` must be a local volume; the program refuses to start on a network file
system (CTR-13). The program directory `/app` is read-only. Backups go to `/storage/backups` (BAK-05), working data
to the other folders of `/storage` (DAT-01).

**Why.** One local volume for the program's state makes backup, restore, moving and updating a container simple and
keeps SQLite's locks reliable.

**Rejected alternatives.** "Several volumes for the internal data": more to configure on every deployment target, with
no gain for the program's own small data. "`/data` on the NAS": SQLite's locks and shared memory are not reliable there.

**Applies when.** Always.
---

## DAT-06 Dumps

**Rule.** `myprog dump` writes the databases as CSV (FMT-08) to `/data/dumps/`. With `--reference` the same command
writes the reference data back to `data/seed/` (development mode, from the repository only). Dumps and backups are
separate: a dump is an export for people and other tools, a backup is the complete state for restoring (BAK).

**Why.** Users want their data in a form they can open anywhere; developers need the reference data as reviewable CSV.

**Rejected alternatives.** "Backups are enough": a backup is for the program, not for Excel.

**Applies when.** Programs with a database.

---

## DAT-07 TinyDB for document-like program information, with one writer

**Rule.** TinyDB holds document-like program information that is mostly read (for example shipped documents or tool
descriptions kept unchanged). Everything relational or written concurrently goes into SQLite. Because TinyDB has no
locks across processes, only one path writes to it, under a file lock: a migration, the start, or an administrative
command through the queue; never several processes at once.

**Why.** Relational data in a document store loses constraints, joins and migrations, and concurrent writes from
several processes would corrupt the file.

**Rejected alternatives.** "TinyDB for simplicity": the simplicity ends with the first query across documents or the
second process.

**Applies when.** The `tinydb` block is kept.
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

**Rule.** The content of shipped databases is kept as CSV seeds in `data/seed/` and the schema as SQL migrations, so
that every row is traceable in Git. The build creates `reference.sqlite` from them; it is never committed. Reference
data is maintained only in development mode (directly in the database), then written back
with `dump --reference` and committed. TinyDB seeds stay in TinyDB's native JSON format (FMT-03).

**Why.** A binary database in Git cannot be reviewed; CSV lines can.

**Rejected alternatives.** "Commit the SQLite file": binary diffs, merge conflicts and no review.

**Applies when.** The `reference-db` block is kept.

---

## DAT-10 Jobs: one queue, child processes, resumable

**Rule.**

- **One queue** in `program.sqlite` for every way a job starts: the CLI, the Vue app, the API, MCP and schedules. The
  worker process takes the next job atomically (`BEGIN IMMEDIATE` and `UPDATE … RETURNING`); `QueueStore` is a port
  with SQLite as its only adapter. Every long-running command (`queued` in the catalog) is a job in the same table,
  with its command, arguments, account, way, result or error; batch work (`run <task>`) adds its items.
- The CLI queues and waits: it shows the result as if the command ran at once, with the same exit code; Ctrl+C stops
  the job. Without `serve` the CLI starts the job process itself. A command that works on data of any version
  (`backup`, `verify`, `restore`) runs at once while the program database is not at the program's version (DAT-04).
- A restore replaces the queue with the backup's: its job is entered again, and every job the backup has as waiting
  or running is stopped, so that nothing of the backup's time runs by itself.
- Every job runs as a **child process** of the worker process in its own process group. A time limit or a stop sends
  SIGTERM to the job process alone, so that an item job's parallel workers and tools finish their current items; after
  a grace period, or once the job process ended, the whole group gets SIGKILL (`killpg`), grandchildren included. A
  worker process that starts after a crash ends the job processes its predecessor left behind the same way.
- **Output:** what a job process writes to stdout and stderr goes through a pipe to the executor, which passes every
  byte on to the container's log unchanged (LOG-08) and keeps the lines in `job_output`, so that the interface shows a
  job's output (`type job --output`, `GET /api/v1/jobs/<id>/output`, block `logview`). A job keeps its newest 10 000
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
- **Retries** through the catalog field `retries`, only on exit code 4 (an outside tool or target), after growing
  pauses (1, 5, 15 minutes); the job keeps its number, and every failed attempt is in its history with its error ID
  (`type job`). A **time limit** per job stops it like `stop job` and reports it.
- **Django Tasks** is the API for background work in program code: `@task` functions at module level, queued with
  `enqueue()`, deferred with `run_after`, moved forward with `priority`, read with `get_result()`; the program's
  backend makes each call a job of this queue. The task calls use cases; its arguments and return value are JSON.
- A job table with a status per item: pending, done, failed with error text. Every operation per item is atomic and
  idempotent; progress is committed per batch in one transaction.
- **Shutdown:** on SIGTERM (`docker stop`) the worker process takes no new jobs; running jobs get
  `jobs.shutdown_grace` (CTR-15), then they are stopped and marked interrupted. Jobs that tolerate it are queued again
  at the next start; `myprog resume job <id>` continues the others, and the status page asks.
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

Mandatory: a benchmark script in `scripts/` with realistic data volumes (`data_volume`), the result as an ADR that
chooses threads or processes (`jobs.executor`). How many items run at a time is no setting: the `Controller` of
`adaptive-concurrency` tunes it from the measured time of each item and keeps a worker only while it raises the
throughput, between 1 and the container's cores for processes (four times as many, at most 32, for threads). One
wrapper in `platform/parallel.py` is the only code that knows the package. The results are stored in batches that
close after about two seconds. Exactly one writer for SQLite at a time: workers return their results and the job
stores them per batch; a write a worker must make before a change, such as an undo log entry (DAT-12), is one short
transaction of its own. The memory need of parallel processes is part of the measurement.

**Why.** Parallelism has costs (memory, complexity, SQLite contention) that are only worth paying when a measurement
shows the gain.

**Rejected alternatives.** "Parallelise by default": it often slows down I/O-bound tools and multiplies memory use.
"asyncio everywhere": a second programming model for gains that threads already deliver. "Workers and batch size as
settings": values that fit one host and one data set; the tuner measures the actual ones.

**Applies when.** The `parallel` block is kept.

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

## DAT-13 External databases: drivers by license, connection and retry

**Rule.** If working data lives in an external database (DAT-01), the template ships no driver: the agent adds it
(STK-06), chosen by the license rules (LIC-02): for PostgreSQL, `pg8000` (BSD) is preferred; `psycopg` (LGPL) only
after the user's decision (W3). The external database is never Django's database; Django keeps `web.sqlite`
(UI-04). Credentials come from Docker secrets or the environment (SEC-05), never in the log and never in the internal
backups. At start the program retries the connection with increasing waits and a limit, and reports a clear error with
exit code 3 if the database stays unreachable. Backing up the external data is always offered (BAK-08).

**Why.** External databases start in their own time, especially after a NAS reboot; a program that fails on the first
attempt fails every morning. Driver licenses matter because the driver is shipped in the image.

**Rejected alternatives.** "psycopg by default": weak copyleft in every image without need. "Fail immediately if the
database is down": breaks every restart of the whole system. "A connector kit for every database in the template":
code most programs never use.

**Applies when.** The program uses an external database.
---

## DAT-14 SQLite at its best

**Rule.** SQLite is the internal database, used to the full:

- WAL mode, `busy_timeout` on every connection, `synchronous=FULL` (little writing, safety before speed),
  `foreign_keys=ON`, `STRICT` tables, indexes for every query path,
- short transactions; writes start with `BEGIN IMMEDIATE`, so concurrent writers wait instead of failing,
- one connection per process or thread, never shared,
- `PRAGMA optimize` regularly, a checkpoint at intervals and at shutdown, `integrity_check` with every backup,
- JSON functions and FTS5 may be used, FTS5 for derived search indexes (data search runs on the server, STK-02).

**Why.** With several processes (UI-02), SQLite's locking and WAL decide whether the program stays correct under load;
these settings make concurrent access safe and fast for the write volumes of self-hosted programs.

**Rejected alternatives.** "PostgreSQL or MySQL inside the container": a server process with its own memory, backup and
upgrades for data that SQLite handles. "Redis or RocksDB for speed": a second store, not relational, and Django's
accounts need SQL (STK-07). "`temp_store=MEMORY`": `/tmp` is already in memory.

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

**Rule.** Schedules are data in `program.sqlite` (`ScheduleStore`, a port with SQLite as its only adapter), managed by
catalog commands: `dir schedule`, `new schedule`, `edit schedule`, `del schedule`, `run schedule`. Only commands marked
`schedulable` in the catalog can be scheduled (never `serve`, `shell`, `manage`, commands with secret arguments or
commands that act for the one who asks).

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
  `notifications` is kept.
- A schedule of a command that deletes data asks first: `new schedule` and `edit schedule` with a new command line show
  that command's dry run once (the CLI asks or takes `--yes`, the API needs `confirm`); afterwards it runs without
  asking. Changing a schedule through the API needs its version as `If-Match` (UI-18).
- The backup schedule is a preset entry (`backup`, `0 3 * * *`, off until the user turns it on), not a separate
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

**Rule.** Nothing the program keeps for itself grows without bound. Every table of the program database and every
entry the program creates in `/data` has a stated retention, in the tables of `docs/data.md`: a time (a setting such
as `jobs.keep_days` or `log.events_keep_days`), a number (`dump.keep`, `log.file_count`), "with its parent" (a job's
items, attempts, lock file and copies of the originals for `undo job`), "with the process", or bounded by its content
(one row per command, text or schedule). A job's output goes after `jobs.output_keep_days` and with its job at the
latest, and at most its newest 10 000 lines stay; the measured minutes of the status page keep one day (UI-13). A
structural test refuses a table without one; an integration test refuses
an entry of `/data` that is not on its list, and an entry of the list without its row in `docs/data.md`.

The clean-up runs in the worker process with its upkeep, every ten minutes, and never touches working data
(`/storage`, the external folders, an external database; DAT-01). It removes ended jobs after their time, and
interrupted jobs nobody continued as long after their last change (waiting and running jobs stay, and the newest job
of all, so that no number is handed out twice), the lock files
of removed jobs, all but the newest dumps, ended sessions, and temporary files of killed processes once they are an
hour old. It logs what it removed (`data_pruned`). `status` and `/metrics` show what each entry of `/data` takes.

**Why.** A program that runs for months on a NAS must not fill its volume with its own leftovers, unnoticed. A rule
per table and per file decided when it is added is cheaper than a clean-up added after the disk is full.

**Rejected alternatives.** "Delete the internal data at each start": it holds accounts, schedules, the audit log and
the job history, which are not throwaway. "A cache library with size limits (diskcache) or a scheduler for the
clean-up (APScheduler, Celery)": tools for what the existing upkeep does (STK-07). "A warning when `/data` passes a
size": a threshold that is hard to choose; the sizes are shown instead.

**Applies when.** Always.

