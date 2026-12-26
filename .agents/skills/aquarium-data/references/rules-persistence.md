# Persistence (DAT)

Where data lives, how databases are built and migrated, how batch jobs survive interruptions, how parallelism is
decided, and how user data is protected when the program changes it. Load this file when the program stores or
processes data.

Each rule has the form **Rule**, **Why**, **Rejected alternatives**, **Applies when**; a rule without **Applies when** always applies (PRI-10).

---

## DAT-01 Program data inside, working data outside

**Rule.** The line between the two is fixed:

| Inside (`/config`, local, only the program itself) | Always outside |
| --- | --- |
| accounts, sessions, sign-in protection, settings of the program and of its users, the queue, schedules, job history (status, duration, exit code), events, audit, migration state, shipped reference data, every piece of information the code needs at runtime (DAT-15), and what is derived from this internal data (the caches of DAT-18, a search index over it) | everything the user enters (records, texts, notes), uploads or loads from elsewhere, everything the program produces (reports, exports, result files of jobs), and everything derived from working data (thumbnails, previews, caches and search indexes of them) |

Job status is inside, the job's result outside. What is derived follows its source: thumbnails and caches of working
data lie under `/data` in a folder of their own, a search index of working data in the external database (for example
PostgreSQL's full-text search). A search index as a SQLite file is allowed only on a `/data` that is a local volume,
never on a network share (`platform/volumes.py` tells which it is), since SQLite's locks are not reliable there
(DAT-05). "Outside" means outside the container and outside `/config`, not
necessarily a NAS or a database server: the default is `/data` (CTR-13), a local named volume or a NAS share the
user chooses; a program that needs a database for its working data uses an external one (DAT-13). A program without a
database for its working data keeps it as files under `/data`, written atomically. On `/data` it has
folders of its own, listed with their purpose under `data.folders` in `app_config.yaml`: the template brings
`files/` (the working data), `exports/` (exported settings and data) and `originals/` (DAT-12); a program adds the
folders it needs or renames `files/`. Only `backups/` is fixed and not listed (BAK-05). Folders another program owns
(a photo library, a share of scans) are external paths: the agent adds each one under `external_paths` in
`app_config.yaml` with its purpose and `read_only`, as a volume in `compose.yaml` whose host folder the user chooses in
`.env` (`config/build/environment.toml`, CTR-12), and as an entry of the data map. The program never cleans up an
external path, writes there only where it is not `read_only`, and holds no lock across programs.

The program reaches its data only through the Sanctum and the gateways (ARC-14), working data also for reading, and
writes nowhere else but `/tmp`. Every place where it keeps something is an entry of the data map,
`config/build/data_map.toml` (kind, owner, purpose, retention, backup); a new place is added there first, a module's
own files on `/config` only in `program/<module>/`. An integration test refuses a file on `/config` that the map does
not name, structural tests compare the map with `data.folders`, `external_paths` and what a backup leaves out
(QUA-13), and the review checks what a test cannot see. A table of the program's own external database has its entry
too (kind `external-db`), and a structural test compares these entries with the models (DAT-13). For every folder of
the program under `/data` and every such table, the entry's `kept` is the user's answer to `data_retention` (PLN-05,
DAT-17). External services are not part of the template.

The template supports as storage `/data` and the external paths on a local disk or on a mounted SMB or NFS share, which
the file gateway reaches with its own local adapter, and an external path on a WebDAV or SFTP server: its entry names a
`connection` whose need has the kind `webdav` or `sftp`, and the `folder` below the connection's address; the program
sees it at `path`, and nothing lies there in the container (UI-20). Every other target comes as an adapter behind the
gateway (ARC-14, `further_targets` in PLN-05). Every area meets the contract in
`tests/contract/test_file_area_contract.py` and states its `StorageCapabilities` (local, share or remote, folders,
atomic rename, server-side copy, range reads, free space, set times), which `status` and the status page show; an error
names the key and the path as the caller gave them. A remote area writes through a part file that the server renames
into place in one step, never follows a link, keeps the reserve free only where the server tells its free space, keeps
the server's time where it cannot set one, and is never removed as a tree; a server that is away makes the area
unhealthy, never the program, and the area works again as soon as the server answers. An external program gets the files
of any area, and gives its results back, only through `ToolFiles` (SEC-02), which copies a remote one to a private place
first. The verify and full gates run the contract against a real WebDAV and a real SFTP server (`tests/e2e/storage`).
The port has no `exists` and no `glob`: whether an entry is there `info` tells with its `FileMissingError`, and a module
that looks for names filters `children` or `files_below`, so that no check can race the act that follows it.


**Why.** The program's own data is small and must move with the program (backup, restore, update). Working data is
often large, valuable on its own and needed without the program; tying it to one container makes it hostage to that
container.

**Rejected alternatives.** "Everything in the container's volume": large data inflates backups and is lost to every
other tool. "Bundle a database server in the template": an extra service every project would have to run, secure and
update, whether it needs it or not.

---

## DAT-02 Recommending where working data lives

**Rule.** For the mandatory item `working_data` (PLN-05) the assistant asks which working data the program processes
and recommends where it lives: files under `/data` (a local volume or a NAS share), or, when the program needs a
database for it, an external database, recommended PostgreSQL. The user decides. The template brings the relational
database gateway for PostgreSQL, MariaDB, MySQL and a SQLite file as the block `external-db` (DAT-13); without an
external database it is pruned. If the user chooses an external service, the assistant helps install and configure it;
installations on the user's systems follow AUT-09. Whether the program also backs up the working data is offered and
decided by the user (BAK-08).

**Why.** Users rarely think about where working data should live until it is too late. An active recommendation at
planning time is cheap; moving data later is not.

**Rejected alternatives.** "Wait until the user asks": by then the program stores everything in `/config`. "Ship a driver for every database": code most programs never use; another database comes as an adapter behind the
gateway when a program needs it (ARC-14).

**Applies when.** Planning.

---

## DAT-03 Reference data and user data are separate

**Rule.** What the program ships is read-only; what the user creates lives elsewhere. Relational is the default.

| | Reference data (shipped) | User data (runtime) |
| --- | --- | --- |
| Content | translation tables, mappings, master data | everything the program creates for the user |
| Source in the repository | CSV seeds in `reference/seed/` plus Django migrations for the schema; shipped documents beside them, as text | created on first start |
| File | `reference.sqlite`, built; the shipped documents, the seed itself | `core.sqlite`, `program.sqlite` and the documents in `documents/`, one file per group, on `/config` |
| Access | read-only | read and write |
| On update | replaced completely | untouched, only pending migrations |

The reference database is Django's read-only alias `reference`; a query that joins both attaches it (`ATTACH`,
raw SQL, DAT-14). Both kinds exist only when the data needs them.

The user data in SQLite lies in two files with a border between them:

- `core.sqlite` (alias `default`) holds the frame every program has: accounts, sessions, jobs, schedules, settings,
  the audit and the event table, and with the block `external-access` the tables of `django-oauth-toolkit` (its
  applications, tokens and grants), through Django's ORM like every other. Its apps are a fixed list (`CORE_LABELS`,
  also known to `serve` without Django; the block adds `oauth2_provider`); an agent never adds one.
- `program.sqlite` (alias `program`) holds the data of the program's own modules. The `AppConfig` of every such app
  derives from `ProgramApp` (`platform/apps.py`), and the router sends its tables and migrations there. The file
  exists even while no module keeps data in it, so that backup, restore and update never ask whether it is there.
- No relation crosses the border: no `ForeignKey`, `OneToOneField` or `ManyToManyField` between the two. A program
  table or an external database table names an account by its name only, with an index; because deleting an account
  cannot cascade across databases, each module that stores account names registers an `AccountCleanup` use case in
  `wiring.py` (`parts.account_cleanups`). It must be idempotent: it clears or removes its references, and a second run
  changes nothing. `del user` deletes the account, retires its name (SEC-09) and keeps one row per cleanup still due
  (`web_account_cleanup`) in one transaction of `core.sqlite`; the cleanups run through `once.after_commit` after that
  commits, and a row goes once its cleanup ran. A cleanup that fails, or one a process that ended never ran, stays due:
  the worker's upkeep runs it again until it ran (`FinishAccountCleanups`); the remaining cleanups still run, and a
  failure is logged once per process (`account_cleanup_failed`), which notifies by default. The answer of `del user` is
  kept before the cleanups run, so its report names those that run afterward (`cleanups_due`); one still due shows
  in `status` and on the status page until it ran, by user name for administrators only.
- No transaction spans both files. A module writes inside `retrying(PROGRAM)` or `retried(…, PROGRAM)`
  (`platform/orm.py`), never inside `transaction.atomic()` without `using`, which would open its transaction on the
  core and leave the module's writes without one. A use case that marks something done in one database and writes its data in the other commits the data
  first, so that a job marked done has its data. Deleting an account is the named exception: the core commits first,
  because the name must be retired before anything is cleared, and the cleanups due are kept with it, so none is
  lost. A module's adapters name their database in errors with `translated(PROGRAM)`.

Structural tests hold the border (`tests/structure/test_databases.py`): every module app is in the list or a program
app, no relation crosses, no plain `atomic()` in a program module, and every module with an account-name column in
`program.sqlite` or the external database registers an `AccountCleanup` in `wiring.py`; each check is shown to find
its case.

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
editor build the table anew; a data migration (`RunPython`) uses the historical models, never the program's code. A new
migration is made in the dev container with `scripts/dev scripts/migrations.py new <app> "<what it changes>"` (`--empty`
for a data migration), read before it is committed, and a migration that ran is never changed; the program itself never
makes one (`manage` refuses `makemigrations`).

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

**Rule.** All internal data lives on the volume mounted at `/config`: the databases (`core.sqlite`, `program.sqlite`),
the documents (`documents/`, one file per group, DAT-07), generated keys, the program version that last started on it
(DAT-04), the record of the data volume (CTR-13), optional log files (`/config/logs`, LOG-08), exports waiting for their
download (DAT-06), the bytes of running uploads (`/config/inbox/uploads`, DAT-05) and the instance lock. Django writes
the databases and the document writer the documents (DAT-07); every other file goes through one writer, `ConfigFiles`
(`platform/config_files.py`, ARC-14): paths relative to the volume, atomic with `fsync` of file and folder, no symbolic
link followed, and before a large write a check that `config.reserve_mb` stays free, so that a full volume stops one
write with a message instead of breaking the databases. The reference database is built into the image and read-only at
`/app/reference` (DAT-09). `/config` must be a local volume; the program refuses to start on a network file system
(CTR-13). The program directory `/app` is read-only. Backups go to `/data/backups` (BAK-05), working data to the other
folders of `/data` (DAT-01).

**Why.** One local volume for the program's state makes backup, restore, moving and updating a container simple and
keeps SQLite's locks reliable.

**Rejected alternatives.** "Several volumes for the internal data": more to configure on every deployment target, with
no gain for the program's own small data. "`/config` on the NAS": SQLite's locks and shared memory are not reliable there.

---

## DAT-06 Every list exports as CSV

**Rule.** Every list of the catalog (`dir <object>`) has its export `export <object>` right after it, made with
`export_of()` in `catalog/commands.py`; a structural test refuses a list without one. It writes every row of the list,
with the same filters, as one CSV file (FMT-08) whose columns are the fields of `--json`, a nested object's as
`<field>.<inner>`, and it runs as a job (DAT-10). The file waits in `/config/outbox/downloads/` for the account that
exported it and no one else: the web interface hands it to the browser's own download through `transfer` (purpose
`export`; `ExportButton` in the actions of every page with a table, with the filters the page shows), the CLI writes it
to standard output (`export job > jobs.csv`). Once it was sent to its end it is removed, otherwise five minutes after it
was written or a download of it last began; no export is kept, none goes to `/data`. A language with a decimal point
writes commas, one with a decimal comma (`export.decimal_mark`, German) semicolons, always UTF-8 with a byte order mark;
the language is the account's, in the terminal and in MCP the program's (`ui.language`). A cell that a spreadsheet would
read as a formula (`=`, `+`, `-`, `@`, a tab or a carriage return at its start) gets a leading `'` (CSV injection). An
export holds only what its list shows, so never a secret (SEC-05). Exports and backups are separate: an export is for
people and other tools, a backup is the complete state for restoring (BAK).

**Why.** Users want every list in a form they can open anywhere, in the format their spreadsheet expects, with all rows,
not only the page they see. A file kept on the server would pile up with every click and hold data longer than anyone
asked for.

**Rejected alternatives.** "Backups are enough": a backup is for the program, not for Excel. "CSV in the browser
(papaparse) or Excel files (write-excel-file)": only the rows loaded, a second library for one format. "A dump of every
table": the tables are the program's inside, the lists are what people see. "Keep the files in `/data/exports`": they
pile up.

**Applies when.** Every list, the template's and every one an agent adds.

---

## DAT-07 Documents for document-like program information, with one writer

**Rule.** Document-like program information that is mostly read lives in the program's documents in
`/config/documents/`, one file per group, so that a write touches one group and the readers of the others keep their
caches; shipped ones are read-only and lie beside the reference database (DAT-03). Everything relational, every value
of a setting and everything written often goes into SQLite. The library that keeps the documents is imported only in
`platform/documents.py` (`test_data_worlds.py`).

- **Reading** happens in every process, through `platform/documents.py`. A reader never writes, and it sees a change at
  its next access. The caches and indexes of the documents are one participant of the memory regulator (kind
  `documents`, DAT-18).
- **Writing** goes through the document writer (`platform/document_writer.py`), the one way to change a document from
  any process: the changes of a file are applied one after the other, in the order they came, each changeset whole or
  not at all, and safe on the disk before the sender gets its answer.
- **Every change can be sent again:** it sets a document under its ID, whole, or deletes it; nothing is inserted with
  a counted ID, updated by a function or counted up. Each changeset carries an ID, the same in every try, and one sent
  again that was written already is only confirmed, so that changes sent again in another order never undo the order
  they were written in. Tables whose names begin with `_` are the platform's; no change may name one.
- **Conditional writes:** a change may name the version of the document it was made for; the writer applies it only
  while the document still has that version, and only its sender hears `changed_meanwhile` (`ChangedMeanwhileError`,
  `If-Match`, UI-18), while the others are written. A changeset whose changes are already in the file
  passes, so that sending it again stays harmless.
- **Restore:** every write holds `locks/documents.lock` shared, and the switch of a restore holds it exclusively while
  it moves `documents/` (BAK-04), so that no write lands between the two moves or carries documents of before into the
  restored folder.

A structural test (`test_documents_writer.py`) holds that only the document writer's code writes a file and only by
setting or deleting. A module that keeps documents adds its group and reads and writes it through
`platform/documents.py`; it never writes a file of its own.

<!-- aquarium:begin variant reef -->
How this variant keeps them: in TinyDB, readable JSON, one file `<group>.tinydb` per group and `reference.tinydb` for
the shipped ones, written by the **Aquarium Scribe**.

- **Reading** is in memory: one open instance per file, which compares the file's inode, modification time and size
  before each access and reads it anew when one changed, with a query cache (tinydb-smartcache) and indexes
  (sortedcontainers). An instance of a reader refuses a write.
- **The Scribe** is a process of its own, which `serve` runs as a child and the deputy of the command line starts while
  `serve` does not run. Every process sends its changes over the Scribe's Unix socket, one changeset of one file at a
  time; the Scribe keeps one fair queue in the order the changes came, bundles what waits and writes each file once for
  all of them, under the file's lock, read as it is now, atomically with `fsync` (`ConfigFiles`, DAT-05). Only then does
  each sender get its answer. A process without a Scribe (the preparing child of `serve`, a command line that runs
  without announcement, the tests) writes itself, through the same code under the same lock.
- **When the Scribe ends in the middle,** its senders get no answer and send the same change again to the Scribe `serve`
  starts anew, waiting at most 60 seconds for one that answers; whether the first one was written or not, the result is
  the same. The file notes the IDs written within five minutes in its table `_scribe`, in the same write.
- **Watched:** the Scribe is registered with the Watcher (CTR-15) and opens no database. A write that runs longer than
  10 seconds has the Watcher log its stacks and end it like a hanging request; a Scribe that froze ran nothing
  meanwhile (`halted`), which is no fault of the change. Its counts (the queue, the size of the bundles, the time of
  the writes) go to `/metrics`.

<!-- aquarium:end variant reef -->
The base keeps one document itself, which is also the reference pattern (`adapters/document_tool_directory.py` of the
module `system`): `tool_directory`, the tool directory with the system profile (SEC-02). The start writes it, the
process that also migrates, and only when something differs from the last record.

- **System profile:** the architecture, the cores and the limits of CPU and memory of the container, the versions of
  Python, Django and Granian, and the base image by its digest. An image cannot hold its own digest; the program's
  version stands beside it.
- **Per external program:** its path, version and checksum, what this build can do, and its state: `ok`, `missing` (no
  executable file at its path), `failed` (it did not answer as its wrapper expects) or `unfit` (the wrapper cannot
  work with this version).

The building block `dashboard` keeps the second pattern: what an account keeps beside its settings, one document per
account (the group `dashboard`, `adapters/document_layouts.py` of the module `dashboard`) with the layouts of its
dashboards. The web changes it from any process, so every change names the version it was read at: the writer writes
it only while the document still has that version, and refuses it otherwise (`ChangedMeanwhileError`, `If-Match`,
UI-18); a change sent again after its write changes nothing more. Such a document travels with the account's
preferences (FMT-07) and goes with the account.

What is expensive to measure behind it (asking a tool for its version, hashing its file) is a kept result, a document
of its own in the group `results` (DAT-18): the directory is a record that a backup holds, the kept results are
only copies that a backup leaves out and the program can compute again. Which tool a program
takes for a task, where it has several, is the program's own logic; the directory only says what is there.

**Why.** One writer means that nothing can interleave, whatever process a change comes from. A change that sets a whole
document can be sent again after any crash, and the version keeps a change made on an old reading from overwriting a
newer one.

<!-- aquarium:begin variant reef -->
TinyDB has no locks across processes, and every write rewrites the whole file: one writer that bundles the changes of
every process writes each file once for many. Readers in every process answer at the speed of memory, and the files stay
readable JSON.

<!-- aquarium:end variant reef -->
**Rejected alternatives.** "Documents for simplicity": the simplicity ends with the first query across documents.
"Documents as the cache of requests": only the few kept results, bounded by the clean-up, are documents (DAT-18).
"Settings as documents": their values are relational (scopes, roles, accounts) and written often; only what an account
keeps beside them as a whole, such as its dashboards' layouts, is a document.

<!-- aquarium:begin variant reef -->
"Every process writes itself under the file lock": each change rewrites the whole file, and the writers queue on the
lock one by one. "TinyDB's `CachingMiddleware`": changes stay in memory until the file is closed, and `kill -9` loses
them. "A binary format (MessagePack, BetterJSONStorage)": no longer readable, against FMT-03.

<!-- aquarium:end variant reef -->
**Applies when.** Always for the tool directory; for the layouts with the block `dashboard`; for a program's own
documents when it keeps document-like, mostly read information.

---

## DAT-08 Stream data that grows with the input

**Rule.** Data that grows with the input is streamed. If it must be collected or queried, it goes into a temporary
SQLite database instead of a list, through `ScratchDatabases` (`app.kernel.scratch`): the platform puts it in the
first place with room for the estimate (`/tmp`, which keeps three quarters of its 128 MiB free; `/config/work/` and
`/data/.work/`, which keep 1 GiB or 10% of their volume free), and no file of a place grows past that line, give or
take a MiB for each file that grows at the same time. It sets the database for speed (no journal, `synchronous=OFF`,
an exclusive lock), keeps its sort files and temporary tables beside it (Aquarium's SQLite extension scratchvfs, a VFS
per place), builds it once more in the next place with room when it runs full while it is filled, and ends the work
with `scratch_full` when no place has room, or with `scratch_ran_full` when it ran full in the last place with room
for it (at most two are tried) or while it is read. A backup holds none of them; the upkeep removes what an ended
process left. Small, bounded data may stay in memory completely.

**Why.** A program that holds 80,000 file paths in a list works in the test and fails on the user's NAS with little
memory.

**Rejected alternatives.** "Load everything; memory is cheap": not in a container on a small NAS.

---

## DAT-09 Seeds as CSV; the reference database is a build artifact

**Rule.** The content of shipped databases is kept as CSV seeds in `reference/seed/` and the schema as the Django
migrations of the app `reference`, so that every row is traceable in Git. The build creates `reference.sqlite` from
them; it is never committed. Reference data is maintained only in development mode (directly in the database), then
written back with `scripts/dev scripts/reference.py dump` and committed. The shipped documents are one file of documents
beside the CSV seeds (DAT-07).

**Why.** A binary database in Git cannot be reviewed; CSV lines can.

**Rejected alternatives.** "Commit the SQLite file": binary diffs, merge conflicts and no review.

**Applies when.** The program ships reference data.

---

## DAT-11 Many writers at once; parallel work measured

**Rule.** Every process of the container writes the internal databases: the web workers and their threads, the worker
process and its jobs, the command line and `mcp`. Each database the program writes (`core.sqlite`, `program.sqlite`) is
opened in one way only, through the database engine (`platform/database_engine.py`). When another writer was in the
way, the whole transaction runs again:

- **Every write transaction runs in `retrying()`** (`platform/orm.py`), or `retried()` for one write Django runs in a
  transaction of its own; a statement outside a transaction runs again in the backend. After a conflict it waits a
  short random time that grows with each try and runs the block again, for at most five seconds, then
  `DatabaseBusyError`, and the Steward sends the request again (CTR-15). Inside a try never `return`, `break` or
  `yield`: a commit that lost would go unnoticed.
- **Side effects after the commit:** what a transaction does besides the database (a file, a mail, a message) goes
  after the loop or into `transaction.on_commit()`, or it would happen once per try.
- **No hot rows:** no `AUTOINCREMENT`, since every insert would write the same row of `sqlite_sequence`; counters are
  kept in memory and written in batches (DAT-18). An ID that is an order or a cursor grows in
  the order of the commits, and the clean-up never removes the newest row (`older`, `beyond` in `platform/orm.py`), so
  that no ID comes back.
- **Short readers:** a reader that never ends holds back the clean-up of old page versions, without a warning. No
  query keeps its cursor open while the program works on its rows; a long list is read page by page, each page a
  query of its own.
- **Schema changes** run only under the update lock, before the other processes start (DAT-04): a schema change waits
  for the open transactions and makes them fail.
- **One container:** two containers on the same `/config` would spoil each other's files, so every process that works
  with the databases holds a shared lock on `locks/databases.users`, and a process of another container is refused
  (`database_other_container`) until every process of the first one ended (`platform/database_owner.py`).
- **A process that ends in the middle** leaves nothing half done: SQLite finishes or drops the commits of a dead
  process, the Watcher ends a process that hangs, and the Steward sends its request again with the same request
  ID, whose change is recorded with its result in the same transaction, so that it is made exactly once (CTR-15). An
  end by the kernel's OOM killer is no fault of the request: it never counts toward a poison request, and after three
  such ends the Steward answers 503 with `Retry-After` and the command line does not start the call again, so that a
  request that needs more memory than there is does not end one worker after another. The Watcher keeps the marks of a
  process that ended for 30 seconds, long enough for the Steward to read which requests it ran.

Structural tests hold these rules (`test_transactions.py`): Django's `atomic()` only in `platform/orm.py`, no `return`
or `yield` inside a try, no open cursor (`QuerySet.iterator()`), no step-wise copy through SQLite's backup API (BAK-02),
and every connection opened in `database_engine.opening()`, the lock that keeps a restore's switch away and lets the
first process open a new or restored database alone (BAK-04); a test of the backend shows that no table gets
`AUTOINCREMENT`.

<!-- aquarium:begin variant reef -->
How this variant opens the databases: through the SQLite extension **sqlite-multiwriter**, so that every process writes
at the same time. Every transaction works on a snapshot of its own, and there is no lock for one writer: no
`BEGIN IMMEDIATE` (`test_transactions.py`). A commit that lost against another one on the same page fails with
`SQLITE_BUSY_SNAPSHOT`, and the whole transaction runs again.

- **No fallback:** the image builds the extension from its source for the SQLite version of the program's Python, and
  every start checks the pair against `config/build/targets.toml`; a missing, failing or different extension stops the
  start. There is neither a fallback to plain SQLite nor a setting for one. The reference database, which is only
  read, is plain SQLite (DAT-14).
- **Shared memory:** the processes of a database share multiwriter's files in memory, in `/dev/shm/aquarium` with the
  rights of `/config`. Every process checks at its start that `/dev/shm` holds those of three databases whole (a full
  `/dev/shm` ends a process with SIGBUS); `compose.yaml` gives it `shm_size: 1g`, a ceiling that reserves nothing.
  Each container has its own, so a second one on the same volume never sees the commits of the first.

<!-- aquarium:end variant reef -->
How a job runs its items in parallel is chosen in this order:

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
close after about two seconds: workers return their results and the job's thread stores them per batch; a write a
worker must make before a change, such as an undo log entry (DAT-12), is one short transaction of its own. Each
process of the pool sets Django up in its initializer, so that such a write goes through the ORM like every other.
The memory need of parallel processes is part of the measurement.

**Why.** A request that finds another writer in its way costs one more try of a short transaction, never an error for
the user, and a program that has one way to open its databases has one place where that is right. Parallel items have
costs (memory, complexity, more conflicts) that are only worth paying when a measurement shows the gain.

<!-- aquarium:begin variant reef -->
A lock for one writer makes every writer of the container wait behind the slowest one, and a process that froze while it
held the lock stopped them all. With multiwriter they write side by side, and the checks of the start keep its shared
files consistent.

<!-- aquarium:end variant reef -->
**Rejected alternatives.** "Run a single statement again": a transaction read a snapshot, and only running it whole
keeps what it read and what it wrote together. "A second container on the same volume": neither sees what the other
does with the files. "Parallelize by default": it often slows down I/O-bound tools and multiplies
memory use. "asyncio everywhere": a second programming model for gains that threads already deliver. "Workers and
batch size as settings": values that fit one host and one data set; the tuner measures the actual ones.

<!-- aquarium:begin variant reef -->
"One writer at a time (`BEGIN IMMEDIATE`)": the whole container writes at the speed of one process. "Plain SQLite when
the extension is missing": the program would run with other guarantees than it was built and tested for, unnoticed.

<!-- aquarium:end variant reef -->
**Applies when.** Always for the writers of the internal databases; the choice of parallelism when a job processes many
items, or parallelism is considered (`data_amount`).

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

**Rule.** Working data in a database lives in an external one, never in Django's: Django keeps `core.sqlite` and
`program.sqlite` (UI-04). The template brings the relational database gateway as the block `external-db` (ARC-14):
SQLAlchemy 2 with the drivers `psycopg` 3 (LGPL, LIC-05) on Debian's `libpq5` and `PyMySQL` (MIT, pure Python), and
Alembic for migrations. The supported databases are PostgreSQL (recommended), MariaDB from 10.11, MySQL from 8.4 and a
SQLite file on a local disk (`docs/data.md` lists them); `DB_DIALECT` chooses one, and what they do differently is in
`dialects.py` of the gateway, nowhere else, except how its tables are replaced by a restore (`replacing.py`). Every
supported database meets the contracts in `tests/contract/test_relational_gateway_contract.py` and
`test_external_backup_contract.py` and states its `DatabaseCapabilities` (transactional DDL, a lock while one process
migrates, the backup, changing a column in place); the program follows the capabilities, never the name of the dialect,
and the connection line of `status` shows them. Another database comes as an adapter behind the gateway (ARC-14,
`further_targets` in PLN-05).


- **Connection:** from parts, never a URL with the password in it: `DB_DIALECT`, `DB_HOST`, `DB_PORT`, `DB_NAME`,
  `DB_USER` in `.env` (SEC-05), the password as the Docker secret `db_password` or the variable `DB_PASSWORD`, as the
  user chose (SEC-05). Without `DB_HOST` (or a SQLite file) the gateway is silent: nothing connects, SQLAlchemy is not
  imported, the status says no external database is set up. The program's account is never a superuser. Each process
  keeps a small pool (`external_db.pool_size`, `max_overflow`), checks a connection before use and replaces it after 30
  minutes; `docs/installation.md` sets processes × (`pool_size` + `max_overflow`) against the server's
  `max_connections`. Every connection to MariaDB and MySQL gets the same session, whatever the server's own settings:
  strict mode, UTC, InnoDB, `READ COMMITTED`. The first connection of a process refuses a server that is too old or
  another one than set. The connection is encrypted when the server offers it; its certificate is not checked, as
  `docs/installation.md` says.
- **A SQLite file** is plain SQLite through its own VFS, never the engine of the internal databases (DAT-11), so that
  another program on the same machine may use it too: `DB_NAME` is its absolute path, on a local disk of its own mount;
  a network or FUSE file system is refused (DAT-05). One process writes at a time. It is for working data of one program
  on one machine; the program's own information stays in the internal databases (DAT-03).
- **Away is not broken:** connecting is retried with `stamina`; a database that stays away fails only the commands that
  need it (exit code 4) with an error that names host and database, never user or password. `health` stays healthy,
  status and `/metrics` name the database's state. A refused statement names only its kind; its SQLSTATE, or the number
  of MariaDB, MySQL and SQLite, decides whether a later attempt may pass (a lost connection, a serialization failure or
  deadlock, a lock, a statement timeout, the server short of resources or shutting down). Any other refusal, such as an
  unknown table or a missing permission, is a `RefusedError`, and a job is not tried again.
- **The program's own database: models, revisions, migrations.** Tables are SQLAlchemy models on the gateway's
  declarative base. Models and revisions use only the column types of the gateway's `types.py` and the few of SQLAlchemy
  it names, never one of `sqlalchemy.dialects`: they behave the same on all four databases, refuse a value that does not
  fit (too long, not finite, nested too deep) instead of changing it, and keep an index within 768 characters; a test
  checks both. So one chain of revisions serves every database. A sum of `Exact` is `exact_sum`, never `func.sum`,
  which adds with 15 digits on SQLite; a `Uuid` is never a key to sort, page or compare by, as each database orders it
  its own way. Each module's models are listed in `EXTERNAL_MODELS` of
  `wiring.py`, so that a prune removes them cleanly. Every table has its entry in the data map with what it holds and
  how long (`kept`, the user's answer to `data_retention`; DAT-01, DAT-17); a structural test refuses a table without an
  entry and an entry without a table. Alembic keeps one chain of revisions; a revision is written as "expand first,
  remove later" (add a column, move the data, drop the old one in a later version) and has no way back. PostgreSQL and
  SQLite run all of them in one transaction and take a failed run back; on MariaDB and MySQL a changed table ends the
  transaction, so each revision is recorded on its own, a failed run keeps those before it, and a revision there changes
  one table and makes only what is not there yet, so that it runs again after an interruption (`guide-outside.md`).
  Each revision has a number of its own and the chain one head; branches that made revisions in parallel are
  joined before the merge (`guide-outside.md`), and a structural test refuses two files with one number. One process
  migrates at a time, under a lock of the database. At the start, after the SQLite files and
  inside the same update guard (DAT-04), the program migrates with `external_db.migrate: start` where a failed run is
  taken back (PostgreSQL, SQLite); with `command`, and always on MariaDB and MySQL, `migrate external` does it, and
  until then the commands that need the database fail with `external_db_outdated` (exit code 6). A stamp in `/config`
  lets a start without changes skip the connection.
- **Foreign database:** a database another system owns is read with SQLAlchemy Core and reflection behind a port
  (reference: `sql_foreign_catalog.py` of the example module). The agent adds its connection as a second
  `ExternalDatabase` with settings of its own (`foreign_db.*`) and its own Docker secret, without the check of
  revisions; the adapter reads on a server in a read-only transaction. A foreign database is never migrated and never
  backed up.
- **Where the code lives:** SQLAlchemy and Alembic only in `platform/gateways/relational_gateway/` and the modules'
  adapters named `adapters/sql_*.py`; a use case that writes to the external database and to the SQLite files writes its
  business data first, then the core: there is no transaction across both. Contract tests run against a SQLite file in
  the fast gate, the e2e test `tests/e2e/database` against real servers of all three kinds in the verify and full gates.
- **Backup:** the program's own database is the second part of every backup (BAK-02), in a form that restores into each
  supported database, so the user may start with one and move to another (`docs/data.md`). A revision that adds what
  only one database has would end that and fails the next backup. A foreign database is never in a backup.

**Why.** External databases start in their own time, especially after a NAS reboot; a program that fails on the first
attempt fails every morning. One gateway with one tool keeps connections, migrations and backups the same in every
program, and a silent gateway costs a program without a database nothing.

**Rejected alternatives.** "`pg8000` instead of `psycopg`": it stays the fallback for a program to which the LGPL of an
imported library matters (LIC-02); `psycopg` uses Debian's `libpq5`, whose security updates and SBOM come with the
other system packages (CTR-05). "`mysqlclient` or MariaDB's connector instead of `PyMySQL`": a C library of another
license and another build per architecture, for a speed these programs do not need. "`psycopg-binary`": its own copies
of libpq, OpenSSL and Kerberos, outside Debian's updates. "Django's ORM for the external database too": Django's
database is the program's own, and a second one in Django ties the working data to the web framework. "Migrate every
database at every start": a foreign database belongs to another system; on databases without transactional DDL a failed
migration leaves half a schema. "The collation `utf8mb4_bin` on MariaDB and MySQL": it takes a text with trailing
spaces for the same as one without. "`TIMESTAMP` there": it ends in 2038 and follows the session's time zone.

**Applies when.** The program keeps working data in an external database.

---

## DAT-14 SQLite at its best

**Rule.** SQLite is the internal database, used to the full, through Django's ORM and the database engine (DAT-11):

- WAL mode, `synchronous=FULL` (every commit on disk when it returns, safety before speed), foreign keys, temporary
  tables in memory, a wait of 30 seconds for a lock such as a schema change; indexes for every query path,
- the page cache of each connection is sized by the memory regulator (kind `sqlite`, DAT-18): a connection takes a new
  size at its next use, outside a transaction, and frees what it held above a smaller one. There is no `soft_heap_limit`
  (above it SQLite frees memory of every connection, also in the middle of a transaction), no `auto_vacuum`, no
  `page_size` and no memory map for the databases it writes; the reference database, read through plain SQLite with
  `mode=ro` and `immutable=1`, has a memory map of 256 MiB whose pages every process shares,
- Django's tables are no `STRICT` tables: every status, number and yes/no column states its limits as a
  `CheckConstraint`, which a structural test requires,
- short transactions; every `atomic()` runs inside `retrying()` (DAT-11),
- warm connections: one per thread, never shared, kept open (`CONN_MAX_AGE=None`) so that SQLite's cache stays warm.
  Every thread is a `ProgramThread`, which closes its connections when it ends and calls `unit()` before each round of
  work; a structural test finds every other thread. A thread of a web worker has a second connection to each
  database for the requests that may change data (`platform/change_connections.py`): with one connection the requests
  that only read would wait behind those that change data,
- a restore switches the files only while no process has them open (BAK-04). As a net beside it, a connection
  remembers the device and inode of its file and opens the new file when one replaced it, and a database this process
  opened once is never created anew,
- when the last connection closes, an ordinary SQLite file remains; `PRAGMA optimize` with the upkeep, `integrity_check`
  with every backup,
- Raw SQL on Django's connection only where the ORM cannot express it: the fair order of the queue, upserts that
  add or return, PRAGMAs, the online backup, JSON, FTS5 and the seeds (DAT-09),
- JSON functions and FTS5 may be used, FTS5 for search indexes derived from the internal data (data search runs on
  the server, STK-02); a search index of working data lies outside (DAT-01).

<!-- aquarium:begin variant reef -->
What sqlite-multiwriter adds: every transaction starts with a plain, deferred `BEGIN`. It folds its log into the file
itself, so nothing calls a checkpoint. It supports neither `auto_vacuum` nor another `page_size`, and refuses a commit
when SQLite freed pages in the middle of its transaction. A connection that lost several commits in a row waits for a
shared turn for its next transactions, reading ones too, which is why the changing requests have a connection of their
own.

<!-- aquarium:end variant reef -->
**Why.** With several processes (UI-02), SQLite's settings decide whether the program stays correct under load;
these make concurrent access safe and fast for the write volumes of self-hosted programs. A connection opened for every
request throws SQLite's cache away each time; a warm one keeps it. A page cache the regulator sizes gives memory back
when the container needs it, without touching a transaction that runs.

**Rejected alternatives.** "PostgreSQL or MySQL inside the container": a server process with its own memory, backup and
upgrades for data that SQLite handles. "Redis or RocksDB for speed": a second store, not relational, and Django's
accounts need SQL (STK-07); the caches of DAT-18 need no server. "`STRICT` tables": Django creates its own tables;
the constraints say what `STRICT` would, and more. "A connection per access": it lost the cache with every close and
cost several connections per request. "One connection per thread for every request": a thread's reading requests
would stall behind the turn of its changing ones. "`soft_heap_limit` to bound the memory": it takes memory from a
transaction in the middle and makes its commit fail.

---

## DAT-15 Database first for the program's own information

**Rule.** Everything the program keeps for itself or needs to know at runtime lives in its internal databases:
relational information in SQL, everything that does not fit a table well in the program's documents. This is the core
principle of Aquarium and holds for every program and every module. The agent applies it on its own: it never asks the
user where internal information is kept and never announces it; when the user asks, it answers openly.

**What stays code** is logic only: a limit the domain checks and the table's `CheckConstraint` repeats, the states the
code branches on (a `StrEnum`, mirrored by a `CheckConstraint`), a protocol value, a technical constant of the
platform. A list, mapping, set or table of facts is never a `dict`, `list`, `tuple`, `set` or `Enum` in a `.py` file,
never a JSON, YAML or CSV file a module reads itself, and never a constant "for now"; the same holds for small ones.

**Exceptions.** There are two ways, and no third.

*1. A technical exception*, for one of these reasons only:

- it cannot work: the information is needed before a database is open, while one is replaced, or in a process that opens
  none by design; other software demands a file of its own format (the values stay in the database and the file is made
  from them); or a security value must never change at runtime;
- it is out of proportion, shown by all four: the solution with the database is built, with the right store, index and
  cache; measured, it misses a requirement of the plan or the rules; the other solution meets it and is at least twice
  as fast or needs at most half the memory; and no other internal store solves it.

Few entries, facts that never change, less work, one more migration or test, a single user of the facts, "for now" or
the example of Aquarium Core are never reasons.

*2. The user's own instruction*, given unprompted and clearly for one named thing in a module of their own. The agent
never offers it, hints at it or asks for it. It says once, in plain words, what is lost, then follows. The instruction
covers that one thing, nothing after it. "Save this as a file" is mostly none: it means working data or an export.

**Always in the databases,** whatever the instruction: Aquarium Core and its blocks; accounts, rights, sessions,
settings, schedules, jobs, events and the audit; what a module records about its own work while it runs; and whatever
more than one process writes or another module reads. Secrets are not touched by any of this: they stay Docker secrets
or encrypted (SEC-05).

Both ways are kept as small as possible and recorded: an ADR with the reason (and the measurements), a row under
"Deviations from the standard" (PRI-06) and an entry in `config/build/facts_in_code.toml`. The independent review
confirms a technical exception; every update and every milestone's end checks whether its reason still holds. Aquarium
Core's own exceptions (ADR 0004: the command catalog, the verbs of the CLI, the log events and exit codes, security
values, the mechanics of the jobs) are no pattern for a module, and they are not changed in the program.

**The register.** A structural test finds every collection with content at module level in `src/app` and every function
there that reads a file as JSON, YAML, CSV or TOML, and compares them with `config/build/facts_in_code.toml`: a find
without an entry and an entry without a find are both red. An entry names the file, the finds, the kind and the reason:

| Kind | Means |
| --- | --- |
| `logic` | no fact but logic as "What stays code" says, or a reading place the table below intends; the reason says which code depends on it, and the review checks that sentence |
| `exception` | a technical exception, with its ADR |
| `user` | the user's own instruction, with its ADR |
| `pending` | found by an update in a project older than the test, still to be moved |

What the test finds in the project's own modules when an update brings it is entered as `pending`
(`scripts/facts_in_code.py pending`), and the agent proposes a milestone that moves it; anything new is red at once, and
`pending` is never the answer to it. A deviation recorded before stays valid and is checked against this definition at
the next milestone. What the test cannot see, facts in a class, an `Enum` or a function, the review looks for.

**State machines.** Which transitions are allowed is data: a table of transitions (`from_state`, `to_state`, the
command or event that moves it) in the reference database when the program ships it, in `program.sqlite` when users
keep it. The domain checks every change against these rows through the module's store, with one general check
("is this transition allowed?"); never an `if` chain, a `match` over pairs of states or a mapping of transitions in the
code. What a state does stays logic in the use case; whether a move is allowed is a row.

Where each kind of data goes:

| Data | Place | Tool |
| --- | --- | --- |
| relational information several processes write: accounts, sessions, rights, settings, the queue and the jobs, schedules, events, audit, metrics, the program's own lookup tables | `core.sqlite` for the base and its blocks, `program.sqlite` for the program's modules (DAT-03) | Django's ORM (DAT-11, DAT-14) |
| document-like information of the program, read often and written seldom, one document per subject, such as the record of a start with its tool directory, or the layouts of an account's dashboards (block `dashboard`) | the program's documents, a group in `/config/documents/` | `platform/documents.py` and the document writer (DAT-07) |
| shipped lookup data that never changes while the program runs | the reference database, built from the seeds (DAT-09) | Django's ORM, read only |
| what a process reads often and can make again | Halo 1, the blade cache, in each process; Halo 2, the rack cache, for what all processes share, such as the sessions and the counts of calls | Aquarium Halo (DAT-18) |
| keys, configuration files and the program's other files | `/config`, at the place the data map names (DAT-01) | `ConfigFiles` |
| what is reviewed in Git: the catalog, the texts, the seeds | a file in Git is the source; the start or a migration loads it into the database, and the code reads it there | `platform/shipped.py`, DAT-09 |
| values only developers set, needed before a database is open: `app_config.yaml`, `logging.yaml`, `ui.json`, the build files | definition files in their formats (FMT-01) | read once at the start |
| messages between running processes, such as the state the Watcher and the Stewards write | the run folder `/run/aquarium` in memory, gone with the container | the code of those processes (CTR-15) |
| working data: what the user enters, uploads or loads, and what the program produces | `/data`, an external path, or the external database | the gateways (DAT-01, DAT-13) |


**Why.** The database is the shared state of all processes (ARC-01); information there can be queried, joined and
changed without a release, and every process sees the same.

**Rejected alternatives.** "Constants in the code": every change is a release, and lookups cannot be joined with data.
"Small tables are fine in code": they grow, they are copied, and then they are hard to move. "Transitions in the code,
next to the states": the rules of a process change more often than its states, and a table can be shown, exported and
checked by people who do not read code. "The database as the only source": changes would bypass review and Git
history; shipped data keeps its seeds in Git (DAT-09). "No exceptions at all": some information must exist
before any database does, and some must never change at runtime; a rule without a recorded way out is broken quietly
instead of openly. "An exception with any good reason": an agent finds a good reason for every list; two ways with
fixed conditions leave nothing to argue about. "Ask the user where to keep it": it is no matter of the user's taste,
and the question hands them a decision they cannot judge.

**Applies when.** Designing, building and reviewing any module, and at every update and milestone end.

---

## DAT-17 Internal data has a bound

**Rule.** Nothing the program keeps for itself grows without bound. Every table of the core database and every entry the
program creates in `/config` has a stated retention, in the tables of `docs/data.md`: a time (a setting such as
`jobs.keep_days` or `log.events_keep_days`), a number (`backup.keep`, `log.file_count`), "with its parent" (a job's
items, attempts, lock file and copies of the originals for `undo job`), "with the process", or bounded by its content
(one row per command, text or schedule). A table that a flood could fill within its days has a second bound, its number:
events, audit entries and ended jobs (`log.events_keep_max`, `log.audit_keep_max`, `jobs.keep_max`); beyond it the
oldest go, and the warning `data_capped` says so, which for the audit log, the security trail, never goes unnoticed. A
job's output goes after `jobs.output_keep_days` and no later than its job, and at most its newest 10 000 lines
stay; the answers of requests by their ID (CTR-15) go once their time to be sent again is over; with the block
`external-access`, expired tokens and codes of `django-oauth-toolkit` go, and a rotated refresh token seven days after
its rotation (until then, a client that sends it again loses every token of its sign-in; the toolkit's own `cleartokens`
would keep them for ever); the measured minutes of the status page keep one day (UI-13); the kept results stay below
`cache.files_max_mb` (DAT-18). What a process or the browser keeps in memory beside the caches of DAT-18 (the effective
settings, the counters of a request, a value a function computes once, the browser's last answers) is bounded by its
design. A structural test refuses a table or a value kept by a function without one; an integration test refuses an
entry of `/config` that the data map (DAT-01) does not name, and `docs/data.md` shows the map's tables, generated.

The clean-up runs in the worker process with its upkeep, every ten minutes, and never touches working data
(`/data`, the external folders, an external database; DAT-01), with one exception: at its start and then once a day
it removes the file gateway's own part files (`.<name>.<8 hexadecimal digits>.part`) that a killed write left on `/data`
or in a writable external folder at least a day ago. A file of any other name stays, however old, also one that only
looks similar. It removes ended jobs after their time, and
interrupted jobs nobody continued as long after their last change (waiting and running jobs stay, and the newest job
of all, so that no number is handed out twice), the lock files
of removed jobs, ended sessions, temporary files of killed processes once they are an hour old, and the kept results
written longest ago beyond their limit; every minute it removes the exported files nobody fetched (DAT-06). It logs
what it removed (`data_pruned`). `status` and `/metrics` show what each entry of `/config` takes.

The same holds outside the volume: what a process keeps in its memory, on the tmpfs `/run/aquarium` or in
`/dev/shm/aquarium` (tables of open requests, readings, queues, spools, marks, the label sets of the metrics) has a
bound by number or by bytes and goes when its owner ends or its time is over, so that a program that ran for a year
holds as much as on its first day. Every internal store has its bound and a clean-up that runs: a new table or store
of the program's own data is added to `STORES` in `tests/structure/test_internal_stores.py` with its bound, its
clean-up and the test that covers it, or to `FIXED` when its size is fixed by design, or the structural test fails;
one of the project's modules goes into `PROJECT_STORES` or `PROJECT_FIXED` of `tests/support/project_stores.py`,
which the test adds to these lists.

Working data is the user's, so its bound is the user's decision, never the clean-up's: for every folder of the
program under `/data` and every table of its own external database the plan holds whether the data may grow without
end or is removed after a time or beyond a number (`data_retention`, PLN-05), and the entry of the data map says so
in `kept`. The agent recommends by the kind of data: what cannot be replaced stays, what can be made again may go; a
rule that removes data counts only when the user stated or confirmed it. Where data is removed, the module that owns
it brings a command of the catalog for it, marked `schedulable`, with a dry run and the limit as a setting, and a
schedule runs it (DAT-16, DAT-12); the base brings no such command. An external path and a foreign database are never
cleaned up (DAT-01, DAT-13).

**Why.** A program that runs for months on a NAS must not fill its volume with its own leftovers, unnoticed. A rule
per table and per file decided when it is added is cheaper than a clean-up added after the disk is full. For working
data only the user knows what is worth keeping; asked in planning, the answer is a visible job with a dry run instead
of a surprise.

**Rejected alternatives.** "Delete the internal data at each start": it holds accounts, schedules, the audit log and
the job history, which are not throwaway. "A scheduler for the clean-up (APScheduler, Celery)": a tool for what the
existing upkeep does (STK-07). "A warning when `/config` passes a
size": a threshold that is hard to choose; the sizes are shown instead. "Let the clean-up bound the external data too":
it would remove external data by a rule nobody chose. "A general command of the base that removes old external data":
what is old, and what belongs together, only the module that owns the data knows.

---

## DAT-18 Aquarium Halo: one cache per kind of data, never the only copy

**Rule.** The program's caches are Aquarium Halo. Its levels are named here, in this one place, and everywhere by
these names: "Halo" written out, with its number and its name, never a short form. A variant without the part
`rack-cache` (BLK-02) has Halo 1 alone: what the table below gives to Halo 2 each process then keeps in its Halo 1.

| Level | Name | Shared by | Built on | Kept |
| --- | --- | --- | --- | --- |
| Halo 1 | the blade cache | the threads of one process; each process has its own | cachetools' `TLRUCache` (`platform/cache_blade.py`), Django's cache `blade` | in the process's memory, as bytes: JSON written by `files.encode_json`, or bytes as they are |
| Halo 2 | the rack cache | every process of the container | diskcache with 16 shards and 4 more for counts (`platform/cache_backend.py`, `cache_shards.py`), Django's cache `default` | SQLite files on the tmpfs `/run/aquarium/cache`, plain JSON and raw numbers (`SafeJSONDisk`, SEC-04) |

Beside Halo stand the kept results, documents of the group `results` (`platform/results.py`) for what is
expensive to compute and cheap to keep across starts, the documents' own query caches and indexes (DAT-07), and SQLite's page cache
of each connection (DAT-14).

**Every kind of data has exactly one cache, fixed in the code**, and no access goes around it; there is no decision per
call. The directory:

| Data | Cache | Key | Kept current by |
| --- | --- | --- | --- |
| the stored settings | Halo 1 | `stored` of the kind `settings` | the version `settings` |
| the accounts, their roles and rights | Halo 1 | `account:<id>`, `active:<name>`, `role:<name>`, `rights:<role>` of the kind `accounts` | the version `accounts` |
| the OpenAPI document | Halo 1 | `openapi:<language>:<base>` | built once per process from the catalog, which a release changes |
| what the rack cache holds, for the status | Halo 1 | `cache_entries:<folder>` | a time of two seconds |
| the sessions | Halo 2 | `session:<version>:<key>` (`cached_db`, SEC-08) | the version `sessions` |
| the counts of the API calls (UI-18) | Halo 2, the shards of the counts | `count:…` | written to the core database every five seconds; only their time ends them |
| the registrations of MCP clients per address and hour (MCP-05) | Halo 2, the shards of the counts | `count:mcp_registrations:<address>` | only their hour ends them |
| the last check of each backup archive (BAK-03), the measured facts of each external program (SEC-02) | the kept results | the source as it is: path, size, modification time and inode | the key itself |
| the documents | their query caches and indexes | the file's inode, modification time and size | the file itself (DAT-07) |
| every other table | SQLite's page cache | – | SQLite |

A structural test holds this directory (`DIRECTORY` and `RACK` in `tests/structure/test_cache.py`, the rows of the
project's modules in `PROJECT_CACHES` and `PROJECT_RACK` of `tests/support/project_stores.py`): every key the code gives
Halo 1 starts with a key of its row, only the modules of its rows reach Halo 2, and no row is without its code. A new
kind of data gets its row there and here first.

Halo 1 and Halo 2 form no chain: a miss in Halo 1 reads the database, not Halo 2. A miss in Halo 1 is rare (once per
key, version and process); a chain would save about a quarter of a millisecond at such a miss, and cost a write to
Halo 2 at every build and more parts that can fail. The sessions cannot live in Halo 1: every process writes them, and
signing out counts at once in every process.

- **Versions keep the copies current:** the table `version` holds a counter per kind (`settings`, `accounts`,
  `sessions`), and every change raises the counter of its kind in the same transaction; an entry is kept under the
  version that was current when it was read, so the next look in any process misses and reads anew. A web request
  reads the counters once, in one query. The table also holds the version of each subject's settings for `If-Match`
  (UI-18); no cache depends on those. Inside a transaction nothing is taken from Halo 1 or put into it: what it read
  may be rolled back. A restore raises every counter by a random amount, so that no value cached for the data before
  matches the restored data.
- **Never the only copy:** records go to the database at once (ARC-01). Measurements and counts live in memory or in
  the shards of the counts, and a thread writes them every few seconds and when the process ends: the counts of
  `/metrics` (LOG-13) and of the API calls; the start of the container loads the API calls of the current minute
  back. One helper, `kernel/background.py`, collects and writes for every such writer (the metrics, the API calls, the
  event table, a job's output and item results, the activity of each minute): at intervals, at once when a batch is
  full, the rest at the end, never during a restore (BAK-04). A missing or emptied entry is never an error: it is read
  or computed anew. `serve` empties Halo 2 at its start and before it switches the files of a restore; Halo 2 and the
  kept results are never backed up and never restored (BAK-02).
- **Halo 2 works or the program does not:** every process checks it at its start (a tmpfs, the rights of `/config`,
  every shard opens and takes its write lock) and refuses to start otherwise. A locked shard is waited for, reading and
  writing alike (`retry=True` on every write, which a structural test requires), so a busy cache is slow, never empty,
  and no write is dropped; any other failure fails the request or the command (`CacheError`, `cache_failed`), never a
  silent miss. A row the program never wrote is refused, removed and counted (`cache_refused`), and the value is built
  anew.
- **What a cache takes:** Halo 1 takes what `files.encode_json` writes, datetimes included, and gives back a copy the
  caller may change; Halo 2 takes plain JSON and raw numbers, so a datetime is turned into text first. A tuple comes back as a
  list, and a value JSON cannot hold, such as a `set`, is refused when it is stored. Nothing is pickled, not even
  inside a process (SEC-04).
- **A value is built once:** `get_or_compute` builds a missing value once while the others that want the same key
  wait for it (single flight), in Halo 1 per process, in Halo 2 for the whole container under a lock per key that the
  kernel frees when its holder dies; a caller that waited five seconds builds it itself, so a hanging build never stops
  the others. A value with a time in Halo 2 is built anew shortly before it ends, by the first process whose draw says
  so, while the others still take the old one (probabilistic early recomputation). Django's `get_or_set`, which builds in every thread at once, is never used (structural
  test).
- **Bounds by the memory regulator** (`platform/memory_regulator.py`, CTR-16): every cache that holds memory is a
  participant of one kind, which reports what it holds and how often it was hit, and takes the budget the regulator in
  the Watcher writes, shrinking at once when it is smaller:

  | Kind | Per | Least | Start | Most |
  | --- | --- | --- | --- | --- |
  | `blade`, Halo 1 | process | 2 MiB | 16 MiB | 256 MiB |
  | `documents`, the documents' caches | process | 1 MiB | 8 MiB | 64 MiB |
  | `sqlite`, the page cache | connection | 512 KiB | 2 MiB | 64 MiB |
  | `rack`, Halo 2 | container | 4 MiB | 32 MiB | half its tmpfs |

  The need is what the container cannot give back: `anon` and `shmem` of its cgroup, so the tmpfs of Halo 2 and the
  files in `/dev/shm` count in full, the page cache of files does not. The aim lies between 75% and 80%
  of the limit, the container's or, without one, what it needs and what the host has free. Above it the regulator
  frees at once, Halo 1 first and Halo 2 last, each down to its least; below it, it grows slowly the caches that are
  full, by their hits per byte. Only when every cache holds its least do the stages of the emergency mode follow
  (CTR-16). `compose.yaml` gives the tmpfs `/run/aquarium` a third of the host's memory (`size=33%`), a ceiling that
  reserves nothing; the program refuses to start below 64 MiB. The kept results count against the disk
  instead: they stay below `cache.files_max_mb` (256); the clean-up removes those written longest ago first (DAT-17).

**Why.** Without caches, every signed-in request reads its session, its account, its role and the settings of its
account before its own work. One fixed cache per kind of data keeps the way of every value clear: each cache serves
one part of the program, and nothing decides at run time where to look. The versions keep every copy exactly as
current as the database at the cost of one query; the rack cache makes signing out count at once in every process; the
kept results spare reading gigabytes of archives to show a list. The regulator gives the memory to the cache whose hits
earn it, and takes it back before the container runs short.

**Rejected alternatives.** "Redis, Valkey or Memcached": a server process in the container for what files on a tmpfs
do (STK-07). "Django's `LocMemCache` or `FileBasedCache`, or diskcache's own `Disk`": they pickle, and a replaced
file would run code (SEC-04). "A chain of Halo 1 and Halo 2": it saves little at a rare miss and writes at every
build. "Halo 2 that answers as empty when it fails": a lost count or session would go unnoticed. "Caches with a time to
live instead of versions": until it runs out, a process shows old settings or keeps a session that was signed out.
"Tell the other processes of every change": a channel of its own; the version in the database reaches every process.
"Fixed cache sizes": a size that fits one host is too large for a small NAS and too small for a server.
