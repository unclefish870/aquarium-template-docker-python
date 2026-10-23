# Persistence (DAT)

Where data lives, how databases are built and migrated, how batch jobs survive interruptions, how parallelism is
decided, and how user data is protected when the program changes it. Load this file when the program stores or
processes data.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when** (PRI-10).

---

## DAT-01 Program data inside, processed data outside

**Rule.** Everything that belongs to the program itself (program state, jobs, settings, reference data; in SQLite,
TinyDB, XML, JSON, YAML) stays with the program, on its `/data` volume (DAT-05). The data the program processes (for
example bank statements or photos) belongs outside: an external database (for example PostgreSQL), an external
archive, a NAS share or S3. External services are not part of the template: no extra services, drivers or mirrors.

**Why.** The program's own data is small and must move with the program (backup, restore, update). Processed data is
often large, valuable on its own and already managed elsewhere; tying it to one container makes it hostage to that
container.

**Rejected alternatives.** "Everything in the container's volume": large data inflates backups and is lost to every
other tool. "Bundle a database server in the template": an extra service every project would have to run, secure and
update, whether it needs it or not.

**Applies when.** Always.

---

## DAT-02 Recommending external storage

**Rule.** For the mandatory item `storage` (PLN-05) the assistant actively recommends where processed data should
live, and the user decides. If the user chooses an external service, the assistant helps install and configure it;
installations on the user's systems follow AUT-09.

**Why.** Users rarely think about where processed data should live until it is too late. An active recommendation at
planning time is cheap; moving data later is not.

**Rejected alternatives.** "Wait until the user asks": by then the program stores everything in `/data`.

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

## DAT-05 Program data lives on the `/data` volume

**Rule.** All program data lives on the volume mounted at `/data`: databases, `settings/user_settings.xml`, generated
keys, optional log files (`/data/logs`, LOG-08), dumps. The program directory `/app` is read-only. Backups go to the
separate volume `/backups` (BAK-05).

**Why.** One volume for the program's state makes backup, restore, moving and updating a container simple and
predictable on every NAS system.

**Rejected alternatives.** "Several volumes for different kinds of data": more to configure on every deployment
target, with no gain for the program's own small data.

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

## DAT-07 TinyDB only for schemaless documents

**Rule.** TinyDB is used only for truly schemaless documents, for example tool outputs kept unchanged. Everything with
a known structure goes into SQLite.

**Why.** Relational data in a document store loses constraints, joins and migrations.

**Rejected alternatives.** "TinyDB for simplicity": the simplicity ends with the first query across documents.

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

## DAT-10 Resumable batch jobs

**Rule.**

- A job table in the database with a status per item: pending, done, failed with error text.
- Every operation per item is atomic and idempotent.
- Progress is committed per batch in one transaction.
- Clean shutdown on Ctrl+C and SIGTERM (`docker stop`): the current item is finished or discarded, the status saved.
  The container's stop timeout leaves enough time for it.
- Continue with `myprog resume job <id>`. The next `run` of the same task names interrupted jobs, and the status
  page asks whether to continue them.
- Failed items do not stop the run; `myprog retry job <id>` repeats them.

**Why.** Containers are stopped and restarted by updates, NAS reboots and users. A job that cannot survive that must
start from scratch every time.

**Rejected alternatives.** "Run jobs to the end or not at all": long jobs on a NAS will be interrupted.

**Applies when.** The `jobs` block is kept.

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

**Rule.** If processed data lives in an external database (DAT-01), the driver is chosen by the license rules
(LIC-02): for PostgreSQL, `pg8000` (BSD) is preferred; `psycopg` (LGPL) only after the user's decision (W3), and it is
needed for Django. Credentials come from Docker secrets (SEC-05). At start the program retries the connection with
increasing waits and a limit, and reports a clear error with exit code 3 if the database stays unreachable. Backing up
the external data is always offered (BAK-08).

**Why.** External databases start in their own time, especially after a NAS reboot; a program that fails on the first
attempt fails every morning. Driver licenses matter because the driver is shipped in the image.

**Rejected alternatives.** "psycopg by default": weak copyleft in every image without need. "Fail immediately if the
database is down": breaks every restart of the whole system.

**Applies when.** The program uses an external database.
