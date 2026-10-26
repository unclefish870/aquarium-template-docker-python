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
database for its working data keeps them as files under `/storage`, written atomically. The program writes only to
`/data`, `/backups`, `/storage` and `/tmp`; a structural test checks that `/data` holds only the known files after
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
| File | `reference.sqlite`, built; `reference.tinydb`, the seed itself | `user.sqlite` / `user.tinydb` on `/data` |
| Access | read-only (`?mode=ro`, `access_mode="r"`) | read and write |
| On update | replaced completely | untouched, only pending migrations |

The user database attaches the reference database with `ATTACH`; joins across both are possible. Both kinds exist only
when the data needs them.

**Why.** Shipped data can be replaced by every update without touching anything the user created.

**Rejected alternatives.** "One database for both": every update would have to merge shipped rows into user data.

**Applies when.** Programs with reference data or user data.

---

## DAT-04 Migrations: `user_version`, backup first, automatic at start

**Rule.** Schema changes are numbered SQL migrations in `data/migrations/user/` and `data/migrations/reference/`
(separate series); the version is stored in `PRAGMA user_version`. With Django, Django's migrations keep Django's
database (`/data/web.sqlite`: accounts, sessions, the program's Django models); the tables of the blocks keep their SQL
migrations in the user database. Pending migrations run automatically at start, after a backup made with the backup
function (BAK). If the user refused the `backup` block, there is no backup before migrations and no rollback after an
update (REL-09); the assistant says so when the block is refused, and the refusal ADR records it. A database from a
newer program version is refused with exit code 6 (ARC-11).

**Why.** Users of containers update by pulling a new image; migrations must just work. The backup makes every
migration reversible.

**Rejected alternatives.** "Manual migration commands": users forget them, and the program then runs against an old
schema. "Migrations without backup": a failed migration could lose data.

**Applies when.** Programs with a database.

---

## DAT-05 Program data lives on the local `/data` volume

**Rule.** All internal data lives on the volume mounted at `/data`: the databases (`user.sqlite`, `web.sqlite`, the
reference database, TinyDB files), `settings/user_settings.xml`, generated keys, optional log files (`/data/logs`,
LOG-08), dumps and the instance lock. `/data` must be a local volume; the program refuses to start on a network file
system (CTR-13). The program directory `/app` is read-only. Backups go to the separate volume `/backups` (BAK-05),
working data to `/storage` (DAT-01).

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
data is maintained only in development mode (directly in the database or through the Django admin), then written back
with `dump --reference` and committed. TinyDB seeds stay in TinyDB's native JSON format (FMT-03).

**Why.** A binary database in Git cannot be reviewed; CSV lines can.

**Rejected alternatives.** "Commit the SQLite file": binary diffs, merge conflicts and no review.

**Applies when.** The `reference-db` block is kept.

---

## DAT-10 Jobs: one queue, child processes, resumable

**Rule.**

- **One queue** in `user.sqlite` for every way a job starts: the CLI, the Vue app, the API, MCP and schedules. The
  worker process takes the next job atomically (`BEGIN IMMEDIATE` and `UPDATE … RETURNING`); `QueueStore` is a port
  with SQLite as its only adapter.
- Every job runs as a **child process** of the worker process in its own process group; a time limit or a stop ends
  the whole group (`killpg`, first SIGTERM, after a grace period SIGKILL), grandchildren included.
- **Fairness:** `jobs.max_parallel` (default 1), `jobs.max_per_user`, interactive jobs before scheduled ones,
  identical jobs (same command and arguments) merged; users stop their own jobs, administrators every job.
- **Retries** per command where the command tolerates them (for example up to three times with a pause on exit code
  4); a **time limit** per job stops it like `stop job` and reports it; every failure is in the job history with its
  error ID.
- A job table with a status per item: pending, done, failed with error text. Every operation per item is atomic and
  idempotent; progress is committed per batch in one transaction.
- **Shutdown:** on SIGTERM (`docker stop`) the worker process takes no new jobs; running jobs get
  `jobs.shutdown_grace` (CTR-15), then they are stopped and marked interrupted. Jobs that tolerate it are queued again
  at the next start; `myprog resume job <id>` continues the others, and the status page asks.
- Failed items do not stop the run; `myprog retry job <id>` repeats them.
- A command whose run time can exceed the limit of a synchronous call is a job (UI-18).
- In the memory emergency mode new jobs start one at a time or not at all (CTR-16).

**Why.** Containers are stopped and restarted by updates, NAS reboots and users. One queue makes every way of starting
work behave the same; child processes keep a crashed or runaway job from taking the web interface with it.

**Rejected alternatives.** "Run jobs to the end or not at all": long jobs on a NAS will be interrupted. "A task queue
such as Celery or Huey": a second system next to the jobs and the database (STK-07). "Jobs as threads of the web
server": one stuck job slows every request.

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

Mandatory: a benchmark script in `scripts/` with realistic data volumes (`data_volume`), the result as an ADR. The
number of workers comes from YAML, its default from the CPU cores available to the container. Exactly one writer for
SQLite at a time: workers return their results and the job stores them per batch; a write a worker must make before a
change, such as an undo log entry (DAT-12), is one short transaction of its own. The memory need of parallel processes
is part of the measurement.

**Why.** Parallelism has costs (memory, complexity, SQLite contention) that are only worth paying when a measurement
shows the gain.

**Rejected alternatives.** "Parallelise by default": it often slows down I/O-bound tools and multiplies memory use.
"asyncio everywhere": a second programming model for gains that threads already deliver.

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

**Rule.** Schedules are data in `user.sqlite` (`ScheduleStore`, a port with SQLite as its only adapter), managed by
catalog commands: `dir schedule`, `new schedule`, `edit schedule`, `del schedule`, `run schedule`. Only commands marked
`schedulable` in the catalog can be scheduled (never `serve`, `shell`, `manage` or password and two-factor commands).

- The stored form is always a cron string. The CLI and the API also accept `@hourly`, `@daily`, `@weekly`, `@monthly`
  and `every <n>m` / `every <n>h` for an n that divides 60 or 24; other intervals are refused with the cron string
  that fits. The translation exists once, in the backend. The Vue app offers selection fields and
  shows the schedule in words.
- `platform/cron.py` is the only place that uses `croniter`: `is_valid(…, strict=True)` on input (exit code 2), the
  next time computed in local time with `zoneinfo`.
- The clock loop in the worker process reads the schedules every 30 seconds and queues what is due (DAT-10). A
  schedule never overlaps itself (a due run is skipped and logged while the previous one runs); missed times after a
  downtime run exactly once.
- History per run: start, duration, exit code, error ID; failures notify when `notifications` is kept.
- Creating a schedule for a deleting command shows the dry-run preview once; afterwards it runs without asking.
- The backup schedule is a preset entry, not a separate mechanism.
- Through MCP, schedules are listed always and changed only when `mcp.schedule_changes` allows it (MCP-02).
- Tests: fixed cases for both daylight saving changes and property-based tests over expressions and times.

**Why.** One scheduler for every command, stored like every other program data, survives restarts and restores and is
visible in every interface. Cron strings are the standard that lets advanced users express anything; the short forms
and the selection fields keep simple cases simple.

**Rejected alternatives.** "APScheduler, Huey or schedule": a second store or a scheduler in memory that the CLI in
another process cannot reach (STK-07). "A scheduler on the host": a second place to configure the program.

**Applies when.** Always.
