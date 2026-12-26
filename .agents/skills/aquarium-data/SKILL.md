---
name: aquarium-data
description: "Where every piece of data of an Aquarium program lives and how it is kept: the border between program data inside and working data outside, every piece of information the code needs in the internal databases (tables in SQLite through Django's ORM, documents through their one writer, shipped reference data), the data map, tables, migrations, transactions under many writers, the files on /data through the file gateway, the external database through SQLAlchemy, caches, retention, exports, file formats, backup and restore. Use when: storing, reading or migrating data, adding a table, a document group, reference data, a folder or an external path, deciding where something lives or whether a value belongs in the code, choosing a format, touching exports, retention, backup or restore. Not for: the command, use case and job around the data (aquarium-backend), module boundaries and ports (aquarium-architecture), test levels and gates (aquarium-testing)."
license: MIT
metadata:
  version: "1.5.0-rc.1"
  author: "Andreas Manz [unclefish870]"
---

# aquarium-data

Two things decide almost everything an agent does with data in an Aquarium program:

1. **The border.** Program data lives inside, on `/config`, in the internal databases; working data lives outside,
   on `/data`, in external paths or in an external database. Every piece of data is on exactly one side, and the side
   is decided before the first line of code (DAT-01).
2. **The database first.** Everything the program keeps for itself or needs to know at runtime lives in the internal
   databases: in a table of SQLite or a document, never as a list, a mapping or a file of its own in the code
   (DAT-15). The code asks the database. The agent does this on its own: no question to the user, no announcement.

This skill belongs to the Aquarium skill pack. `aquarium-main` comes first: precedence, the binding rules summary and
the map of all skills are there. The command, the use case and the job that use the data are in `aquarium-backend`;
ports, layers and the gateways as architecture in `aquarium-architecture`.

## 1. Inside or outside: the border

| Inside: program data (`/config`, the internal databases) | Outside: working data (`/data`, external paths, the external database) |
| --- | --- |
| what the program needs to run, and everything that says how it works | what the program works on for the user, and everything it produces for the user |
| accounts, roles, sessions, sign-in protection | records, texts and notes the user writes as content |
| settings of the program, of roles and of accounts; an account's preferences and dashboards | files the user uploads, imports or keeps in a folder of another program |
| lists and rules users keep to steer the program (patterns a job leaves out, connections, webhooks) | reports, result files of jobs, generated documents |
| the queue, jobs with status, duration and exit code, schedules, approvals waiting | the results of the jobs |
| events, audit, metrics, migration state | thumbnails, previews, caches and search indexes of working data |
| shipped lookup data, the catalog, the texts, the tool directory | |
| the program's records about working data: a file's path, size and SHA-256 when it came in | |
| what is derived from program data: caches, a search index over the audit | |

Decide each new piece of data with these questions, in this order, and write the answer into the plan:

1. **Is it the user's content, or made for the user?** Would the user want to keep it, open it with another tool, or
   take it along without this program? Then it is **working data**, outside.
2. **Does the program need it to run, or does it say how the program behaves?** Then it is **program data**, inside.
3. **Is it derived?** It follows its source: thumbnails of photos lie under `/data`, a cache of settings in Halo.
4. **Is it both?** Split it: the content goes outside, the program's bookkeeping about it stays inside. A file the
   user uploads lies on `/data`; its path, size and SHA-256 are a row of the program database (BAK-08).

Program data stays small, moves with the program and is in every backup. Working data may be large, belongs to the
user, and is backed up as the user decided (BAK-08). Where working data lives was asked in planning (`working_data`,
DAT-02): files under `/data` by default, an external database (PostgreSQL, MariaDB, MySQL or a SQLite file, block
`external-db`) when the program needs one for them, never Django's databases. Cases and borderline examples:
[guide-placement.md](references/guide-placement.md).

## 2. Everything the code needs is in a database

Information the code needs at runtime is data, and data lives in the internal databases (DAT-15, DAT-01). Where each
kind goes:

| The information | Place | Way |
| --- | --- | --- |
| relational, or written by several processes: accounts, rights, settings, the queue, schedules, events, audit, the program's own lookup tables and lists users keep | a table: `core.sqlite` for the base and its blocks, `program.sqlite` for the program's modules (DAT-03) | Django's ORM in an adapter `django_*.py` (DAT-11, DAT-14) |
| document-like, read often and written seldom, one document per subject: the tool directory, an account's dashboard layouts, a description without a fixed structure | a document of a group in `/config/documents/` | `platform/documents.py` to read, the document writer to write (DAT-07) |
| shipped with the code and never changed while the program runs: units, rates, mappings, categories, codes, media types | the reference database `reference.sqlite` from CSV seeds, shipped documents beside them (DAT-09) | Django's ORM, read only |
| shipped and reviewed in Git, but needed in queries: the catalog, the texts | Git stays the source; the start mirrors it into the core database when its checksum changed (`platform/shipped.py`) | read from the database |
| a value users change | `config/settings/settings.xml` defines it, the table `setting` holds it (FMT-07) | `SettingsOf` |
| a value only developers set | `config/backend/app_config.yaml` | `Settings`, built at the start |

**What stays code:** what is part of the code's logic and changes only with it. A limit the domain checks and the
table's `CheckConstraint` repeats (`NAME_MOST`), the states of a state machine the code branches on, a protocol value,
a technical constant of the platform. Which transitions between those states are allowed is data: rows of a table of
transitions, checked by one general check in the domain (DAT-15). The test: if a person who knows the subject but not the code could change the
value without changing any line of logic, it is data. A table of facts (`{"jpg": "image/jpeg", …}`, a list of
countries, units, tax rates, default categories, message texts, descriptions of tools) is never a `dict`, `tuple` or
`Enum` in a `.py` file, never a JSON or CSV file a module reads itself, and never a constant "for now".

**Always in the databases,** whatever anyone says: Aquarium Core and its blocks; accounts, rights, sessions, settings,
schedules, jobs, events, audit; what a module records about its own work; whatever more than one process writes or
another module reads.

**Two exceptions, and no third** (DAT-15). *Technical:* it cannot work (needed before a database is open, while one is
replaced or in a process that opens none; other software demands its own file; a security value that must never change
at runtime), or it is measured to be out of proportion, with all four proofs. *The user's own instruction:* unprompted
and clear, for one named thing in a module of their own; never offer it, say once what is lost, then follow. "Save this
as a file" mostly means an export or working data, which is no exception. Either one needs its ADR, its row under
"Deviations from the standard" and its entry in the register. "Only a few entries" is no reason, and Aquarium Core's own
exceptions are not a pattern and are not changed in the program.

**The register** `config/build/facts_in_code.toml` names every collection at module level in `src/app` and every
function that reads a JSON, YAML, CSV or TOML file, with its kind and its reason; `tests/structure/test_facts_in_code.py`
is red for a find without an entry. When it is red, move the facts into the database first; an entry `logic` is right
only when its reason names the code that depends on it. Cases: [guide-placement.md](references/guide-placement.md) §5.

## 3. Where things are

| Place | Holds | An agent adds there |
| --- | --- | --- |
| `modules/<module>/adapters/models.py`, `apps.py`, `migrations/` | the module's Django models in `program.sqlite`; the app derives from `ProgramApp` | every table of the module (§4) |
| `modules/<module>/adapters/django_<thing>.py` | the store: the ORM behind the module's port | its store |
| `modules/<module>/adapters/document_<thing>.py` | a document store; the group `<module>` | a document group (§5) |
| `modules/<module>/adapters/sql_models.py`, `sql_<thing>.py` | tables and stores in the external database | with block `external-db` only (§6) |
| `platform/reference/models.py`, `migrations/`; `reference/seed/<table>.csv` | the reference database and its seeds | shipped lookup data (§5) |
| `platform/orm.py` | `retrying`, `retried`, `translated`, `older`, `beyond` | nothing; every adapter uses them |
| `platform/gateways/file_gateway/` | the only way to `/data` and the external paths | nothing; a module gets a `FileArea` through its port |
| `platform/gateways/relational_gateway/` | the only engine, sessions, Alembic revisions in `migrations/versions/` | the revisions (`scripts/external_migration.py`) |
| `config/build/data_map.toml` | every place the program keeps something | the entry of every new place, first |
| `config/build/facts_in_code.toml` | why each collection and each reading place in the code is there (DAT-15) | an entry only for logic or a recorded exception; facts go into a table |
| `config/backend/app_config.yaml` | `data.folders`, `external_paths`, `external_db.*` | a folder of `/data`, an external path |
| `wiring.py` | `DJANGO_APPS`, `EXTERNAL_MODELS`, the stores wired to the use cases, `parts.account_cleanups`, `parts.restore_checks` | the app, the store, the cleanup, the check after a restore |
| `tests/support/project_stores.py` | `PROJECT_STORES` (bounded and cleaned) and `PROJECT_FIXED` (bounded by design), which `tests/structure/test_internal_stores.py` adds to Aquarium Core's | every new table |

## 4. A table, step by step

1. **Decide the side** (§1) and the place (§2): a table of the program's own data goes to `program.sqlite`.
2. **Model** in `adapters/models.py`: explicit `db_table`, a primary key that is a natural key or an `AutoField`
   (the program's SQLite backend never writes `AUTOINCREMENT`, DAT-11), an index for every query path, a `CheckConstraint` for every status, number and
   yes/no column (DAT-14), an account only by its name with an index, never a `ForeignKey` into the core (DAT-03).
3. **App:** `apps.py` with a `ProgramApp` subclass, its line in `DJANGO_APPS` of `wiring.py`, its owner in
   `config/build/blocks.toml`.
4. **Migration:** `scripts/dev scripts/migrations.py new <app> "<what it changes>"` writes the app's next one from
   the models, with the message as its docstring; read it before keeping it. A data migration (`--empty`, then
   `RunPython`) uses the historical models, never the program's code; a migration that ran is never changed (DAT-04).
   The integration test `test_the_migrations_hold_every_change_of_the_models` fails when models and migrations differ.
5. **Store:** the port in `application/ports/`, the adapter `django_<thing>.py`: every write in
   `for attempt in retrying(PROGRAM): with translated(PROGRAM), attempt:`, every read in `translated(PROGRAM)`,
   domain objects out, never a model (DAT-11, ARC-09).
6. **Fake and contract test:** `tests/fakes/<thing>.py` and `tests/contract/test_<thing>_store_contract.py`, the same
   tests against both (QUA-09).
7. **Bound:** the table in `PROJECT_STORES` with its setting or constant, its clean-up and the test, or in
   `PROJECT_FIXED` with why its size is bounded (`tests/support/project_stores.py`) (DAT-17); a clean-up that removes old rows uses `older()` and `beyond()`.
8. **Account cleanup** when it holds account names: an idempotent `AccountCleanup` in `account_cleanups` (DAT-03).
   **Check after a restore** when it records files on `/data`: a quick `RestoreCheck` in `restore_checks` (BAK-08).
9. **List and export:** a `dir <object>` pages by key (`after`, `next`) and gets its `export <object>` (DAT-06).
10. **Docs:** `scripts/dev scripts/generate_docs.py` brings the table into `docs/data.md`.

The full walk with code, the queries SQLite likes and the traps of the ORM:
[guide-tables.md](references/guide-tables.md).

## 5. Documents, reference data and mirrors

- **Documents** (DAT-07): one group per module, one file in `/config/documents/`, its entry in the data map. Read
  through `Documents.of(group_file(folder, GROUP))` in every process; write only through `transaction(...)` and the
  writer's `write`: set a whole document under its ID or delete it. The ID comes from the subject (a hash of the
  account's name), never from a counter; a document that several may change carries `version`, and the change names the
  version it read (`ChangedMeanwhileError`, 412). References: `document_layouts.py` (module `dashboard`),
  `document_tool_directory.py` (module `system`).
- **Reference data** (DAT-09): a model in `platform/reference/models.py` with its migration, the rows as
  `reference/seed/<table>.csv` (commas, UTF-8 with BOM, header row, FMT-08). Changed in the dev container directly in
  the database, written back with `scripts/dev scripts/reference.py dump`. The template's own
  tables there (`docs/data.md`) stay; the program adds its own beside them.
- **Mirrors:** what is reviewed as a file but must be queried (the catalog, the texts) is loaded by the start into a
  table when its checksum changed, in one transaction under the migration lock (`platform/shipped.py`).

Guide: [guide-documents.md](references/guide-documents.md).

## 6. Working data

- **Files** on `/data` and in external paths only through the file gateway: a module gets a `FileArea` through its
  port and reads, writes, copies and lists with it, never with `open()`, `Path` or `os` on a data path (DAT-01). A
  folder of the program is listed under `data.folders` in `app_config.yaml` and in the data map, with `kept` as the
  user decided in planning (`data_retention`, DAT-17). A folder of another program is an external path with
  `read_only`, a volume in `compose.yaml`, and an entry of the data map; it is never cleaned up.
- **An external database** (block `external-db`, DAT-13): SQLAlchemy 2 models on `Base` in `sql_models.py`, named in
  `EXTERNAL_MODELS`; stores `sql_<thing>.py` with one `transaction()` per unit of work; Alembic revisions from
  `scripts/dev scripts/external_migration.py new "<what>"`, "expand first, remove later"; every table in the data map
  (kind `external-db`). A foreign database is read with SQLAlchemy Core behind a port and never migrated.
- **Large inputs** are streamed; what must be collected or queried goes into a temporary SQLite database, never into
  a list (DAT-08).
- **Data the program changes** gets the safeguard the user chose: dry run, copies of the originals, undo log, start
  warning (DAT-12).

Guide: [guide-outside.md](references/guide-outside.md).

## 7. Many writers, caches, bounds

- **Every process writes** the databases, through the database engine: every write transaction runs in `retrying()`
  or `retried()` and may run again whole; nothing besides the database inside it (a file, a mail goes after the loop
  or into `transaction.on_commit()`); no `return`, `break` or `yield` inside a try; no open cursor
  (`QuerySet.iterator()`); no transaction across `core.sqlite` and `program.sqlite` (DAT-03, DAT-11).
- **Caches** are copies, never the truth (DAT-18). Each kind of data has exactly one cache, fixed in
  `DIRECTORY` of `tests/structure/test_cache.py`, a kind of the project's modules in `PROJECT_CACHES` or
  `PROJECT_RACK` of `tests/support/project_stores.py`; a module's own tables need none (SQLite's page cache), and a
  new kind gets its row there first. No `lru_cache` over data, no dictionary at module level that keeps records.
- **Everything internal is bounded** (DAT-17): a time, a number, "with its parent" or bounded by content, and a
  clean-up in the worker's upkeep. Working data is bounded only as the user decided, by a `schedulable` command of
  the module with a dry run.

## 8. Formats, exports, backup

- **The format tells who owns a file** (FMT-01): TOML the build, YAML how the backend works (`app_config.yaml`), JSON
  how the frontend looks and speaks, XML the settings definition, CSV the exports and seeds. A format appears only
  with its data (FMT-02); another one only where a tool demands it, listed in `docs/configuration.md` (FMT-03). YAML
  only with `safe_load`, XML only with defusedxml, never `pickle` (FMT-12).
- **Exports** (DAT-06): every `dir` gets `export_of(...)`; the CSV is made and handed over by the base.
- **Backup** (BAK): built for `/config` and the program's own external database. An agent adds nothing to make data
  part of it: what lies in the databases, in `documents/` or in `program/<module>/` is in every backup. It sets
  `backup` in the data map right, leaves keys out as the base does, offers a backup of the working data (BAK-08), and
  follows the immutable-originals pattern when files on `/data` and rows belong together.

## 9. Commands and checks

All in the dev container through `scripts/dev`:

| Command | Does |
| --- | --- |
| `scripts/dev pytest tests/structure/test_databases.py tests/structure/test_internal_stores.py tests/structure/test_data_map.py` | the border of the two databases, the bound of every table, the data map |
| `scripts/dev pytest tests/structure/test_data_worlds.py tests/structure/test_working_data_paths.py` | each data world only through its tool; working data only through the file gateway |
| `scripts/dev pytest tests/structure/test_transactions.py tests/structure/test_documents_writer.py tests/structure/test_cache.py` | retries, the one writer of the documents, the cache directory |
| `scripts/dev pytest tests/contract/test_<thing>_store_contract.py` | a store against its fake |
| `scripts/dev scripts/migrations.py new <app> "<what it changes>"` | the app's next Django migration from its models (`--empty` for a data migration) |
| `scripts/dev pytest tests/integration/test_django_program.py -k migrations` | models and migrations agree |
| `scripts/dev pytest tests/integration/test_internal_data_program.py` | `/config` holds only what the data map names |
| `scripts/dev scripts/reference.py dump` | the changed reference database back to its seeds |
| `scripts/dev scripts/external_migration.py new "<what>"` | an Alembic revision for the external database |
| `scripts/dev scripts/generate_docs.py` | `docs/data.md` with the data map and the tables |

## 10. Rules of this area

| Rule | In one sentence |
| --- | --- |
| DAT-01 | Program data inside on `/config`, working data outside; every place in the data map; data only through the Sanctum and the gateways |
| DAT-02 | In planning, ask which working data there is and recommend where it lives |
| DAT-03 | Reference data apart from user data; `core.sqlite` and `program.sqlite` with no relation and no transaction across |
| DAT-04 | Django's migrations, automatic at start after a backup; an update that fails is rolled back |
| DAT-05 | All program data on the local `/config`; every other file through `ConfigFiles` |
| DAT-06 | Every list exports as CSV, made as a job, kept five minutes for its account |
| DAT-07 | Documents for document-like program information, written only by their writer |
| DAT-08 | Data that grows with the input is streamed, or collected in temporary SQLite |
| DAT-09 | Reference data as CSV seeds in Git; the reference database is built |
| DAT-11 | Many writers through the one database engine; every write transaction can run again; parallel work measured |
| DAT-12 | Every operation that changes user data gets the safeguard the user chose |
| DAT-13 | Working data in a database lives in an external one, through SQLAlchemy and Alembic |
| DAT-14 | SQLite used to the full: settings, constraints, warm connections, short transactions |
| DAT-15 | Everything the program keeps for itself or needs to know lives in the internal databases; two exceptions, a test and a register; no question to the user |
| DAT-17 | Nothing internal grows without bound; working data only as the user decided |
| DAT-18 | Aquarium Halo: one cache per kind of data, never the only copy |
| FMT-01–FMT-14 | Formats by owner, settings in XML with values in the database, CSV, loading checked, banned parsers, packages |
| BAK-01–BAK-09 | Backup in the core: content, archive, signature, safe restore, place, schedule, encryption, working data, tests |

All in [rules-persistence.md](references/rules-persistence.md), [rules-data-formats.md](references/rules-data-formats.md)
and [rules-backup.md](references/rules-backup.md). Close by: DAT-10, DAT-16 (in `aquarium-backend`); ARC-01, ARC-06,
ARC-09, ARC-14 (in `aquarium-architecture`); QUA-09, QUA-13 (in `aquarium-testing`); SEC-04, SEC-05 (in
`aquarium-security`); CTR-13 (in `aquarium-container`).

## 11. Traps

| Habit from elsewhere | Here |
| --- | --- |
| a `dict` or list of facts at module level, a `choices` list as the only source, a JSON file next to the module | a reference table from a seed, or a program table users keep (DAT-15) |
| "Should I keep this in a table or in the code?" | no question and no announcement: the database (DAT-15) |
| an entry in `facts_in_code.toml` to turn the test green | move the facts; an entry only for logic, with the code that depends on it (DAT-15) |
| everything in one database, or the user's records in `program.sqlite` | program data inside, working data outside (DAT-01); working data in a database → the external one (DAT-13) |
| `ForeignKey(User)`, `settings.AUTH_USER_MODEL` in a module | the account's name with an index, and an `AccountCleanup` (DAT-03) |
| `transaction.atomic()`, `@transaction.atomic`, `select_for_update()` | `retrying(PROGRAM)` / `retried()`; the whole block runs again (DAT-11) |
| a counter row everyone updates, `AUTOINCREMENT` in raw SQL | a natural key or an `AutoField`; counts in memory, written in batches (DAT-11); only a number that must have no gap (an invoice series) is one row per series, counted in the same short transaction |
| `QuerySet.iterator()`, a cursor kept open while working on rows | page by key, each page one query |
| `offset`/`[100:120]` for paging | keyset: `filter(name__gt=after).order_by("name")[:limit]` |
| a loop that queries per row (N+1) | `select_related` inside one database, `values_list` / `in_bulk` for a batch |
| `Model.save()` holding logic, signals for follow-up work | the use case does it; the adapter only stores |
| `manage.py makemigrations`, a migration committed unread, a changed old migration | `scripts/migrations.py new`, read it; an old one never changes, a correction is a new one |
| `open("/data/…")`, `Path(settings.DATA)`, `os.listdir` on working data | a `FileArea` from the port (DAT-01) |
| `json.dump` to a file in `/config`, a file of `documents/` opened in a module | `ConfigFiles`; documents through `platform/documents.py` and their writer (DAT-05, DAT-07) |
| a document inserted with a counted ID, or updated by a function | set the whole document under its ID, or delete it (DAT-07) |
| Redis, Memcached, `LocMemCache`, `functools.lru_cache` over records | the cache of its kind in the directory, or none (DAT-18) |
| a second Django database for working data, Django's ORM on PostgreSQL or MariaDB | the relational database gateway with SQLAlchemy (DAT-13) |
| a URL with the password, `DATABASE_URL` | `DB_DIALECT`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and the secret `db_password` (DAT-13, SEC-05) |
| a table without a clean-up "because it stays small" | `PROJECT_STORES` or `PROJECT_FIXED` with the reason (DAT-17) |
| `yaml.load`, `pickle`, `xml.etree` | `safe_load`, JSON, defusedxml (FMT-12) |

## 12. Never

- A piece of data on both sides of the border, or on a side nobody decided.
- Information the code needs at runtime as a constant, list, mapping or file of a module.
- A place on `/config`, a folder on `/data`, a table of the external database without its entry in the data map.
- A relation or a transaction across `core.sqlite` and `program.sqlite`; a table of the program in the core.
- A write transaction outside `retrying()`; a side effect inside it.
- A document written past the document writer, or changed by anything but set and delete.
- Working data read or written past the file gateway or the relational database gateway; an external path cleaned up.
- A table or store without a bound; working data removed by a rule the user did not state.
- A cache as the only copy, or a second cache for the same data.
- A secret in a table, a document, a setting, an export or a seed.

## 13. Files of this skill

| File | Load when |
| --- | --- |
| [references/guide-placement.md](references/guide-placement.md) | deciding inside or outside, database or code, table or document, for any new piece of data; reviewing a plan or a module for misplaced data |
| [references/guide-tables.md](references/guide-tables.md) | a model, a migration, a store, queries, indexes, retention and cleanup of a table |
| [references/guide-documents.md](references/guide-documents.md) | a document group, reference data and seeds, a mirror of shipped files |
| [references/guide-outside.md](references/guide-outside.md) | files on `/data` and external paths, the external database and its migrations, a foreign database |
| [references/rules-persistence.md](references/rules-persistence.md) | the binding rules of storage, databases, transactions, caches and bounds (DAT) |
| [references/rules-data-formats.md](references/rules-data-formats.md) | a file format, the settings definition, stored settings, CSV, loaders (FMT) |
| [references/rules-backup.md](references/rules-backup.md) | backup, verify, restore, signature, encryption, working data in the backup (BAK) |
