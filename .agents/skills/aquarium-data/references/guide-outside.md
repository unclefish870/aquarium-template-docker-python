# Guide: working data outside the program

How a module reaches external data: files on `/data` and in external paths through the file gateway, records in
the program's own external database through the relational database gateway, a foreign database, large inputs, and
the safeguards when the program changes external data. Not binding by itself; the rules are DAT-01, DAT-08, DAT-12,
DAT-13, DAT-17 and BAK-08 in `rules-persistence.md` and `rules-backup.md`. References in the template: the module
`example` (`area_files.py`, `sql_models.py`, `sql_run_history.py`, `sql_foreign_catalog.py`, `check file`).

## 1. Files on `/data` and in external paths

**The places.** `/data` holds the program's folders, each listed with its purpose under `data.folders` in
`config/backend/app_config.yaml` and with an entry in the data map (`kind = "data-folder"`, `kept` as the user decided
in planning). The template brings `files/` (rename it to what it holds), `exports/` and `originals/`; `backups/` is
fixed and written only by the backup. A folder of another program is an external path:

```yaml
external_paths:
  photos: {path: /media/photos, read_only: true, purpose: "photos to import"}
```

with its volume in `compose.yaml`, the host folder in `.env` (`config/build/environment.toml`), and its entry in the
data map (`kind = "external-path"`, `where = "external_paths.photos"`). The program never cleans up an external path,
writes there only where it is not `read_only`, and holds no lock there.

**The way.** A module never names a path below `/data` and never calls `open()`, `Path.read_bytes()`, `os.listdir` or
`shutil` on working data (`test_working_data_paths.py`). Its adapter gets a `FileArea` from the wiring
(`parts.areas[parts.paths.data].below("<folder>")` for its own folder) and speaks to it in paths relative to the area:

| Need | `FileArea` |
| --- | --- |
| does it exist, what is it | `info(path)`; `FileMissingError` when not; never an `exists()` before the act |
| the entries of a folder | `children(folder)`; every file below it, sorted and one at a time: `files_below(folder)` |
| read, also a range | `with area.read(path, start=..., end=...) as stream:` |
| write atomically | `write(path, content_or_pieces, new_only=True, size=expected)` returns `Written(size, sha256)` |
| copy, move, delete | `copy(..., new_only=...)`, `move(...)`, `delete(path)`; `delete_tree` only in the program's own area |
| space, reachable | `free_bytes()`, `healthy()`, `capabilities` |

An external program gets no path of an area: its adapter in the module asks `parts.tool_files` for the file
(`source(area, path)`, a local copy when the area is remote) or for a place for the result
(`result(area, path, size=...)`, written into the area once the tool succeeded), each for a `with` (SEC-02). The
example's `AreaFileStore.for_tool` is the pattern.

A write goes to a part file and is renamed when complete; a killed write leaves a part file the upkeep removes after a
day. A full volume stops the one write with `data_volume_full`, before the reserve is touched. A `/data` that is away
fails only the commands that need it, with exit code 4.

**Files and rows that belong together** (BAK-08): incoming files are never replaced (`new_only=True`); the SHA-256 that
`write` returns is stored with path and size in a table of the module, in the same use case; importing the same bytes
under the same name again changes nothing, different bytes under an existing name are refused; a `check` command reads
the file and reports `intact`, `changed` or `unknown`. The example's `RecordedFile` and `check file` are the pattern.

## 2. Data the program changes

The plan lists every operation that changes, overwrites or deletes external data, and the user chose its safeguard
(`data_protection`, DAT-12): a dry run (`--dry-run` checks everything and changes nothing), copies of the originals
(under `/data/originals/` through the file gateway, kept "with its job"), an undo log (a table of the module, so that
`undo job` restores), a start warning (`confirm`, `--yes`). An operation that moves or renames files writes the undo
entry before the change, in a short transaction of its own (DAT-11).

## 3. Large inputs

Data that grows with the input is streamed: `files_below` yields one file at a time, a CSV is read row by row, an
answer of a service in pieces (DAT-08). What must be collected, sorted or joined goes into a temporary SQLite database,
never into a list of everything: the use case gets `ScratchDatabases` (`app.kernel.scratch`, wired with
`ScratchPlaces(places(parts.paths))` of `app.platform.scratch`) and calls `filled(estimate, fill)` with the size it
expects, then reads the database inside the `with`. The platform picks `/tmp` (three quarters of its 128 MiB stay
free), `/config/work/` or `/data/.work/` (1 GiB or 10% of the volume stays free) before the work starts, and no file
of the place grows past that line, give or take a MiB for each file that grows at the same time; the database's sort
files and temporary tables lie beside it. A database that runs full while it is filled is built once more in the next
place with room. The work ends with `scratch_full` when no place has room for the estimate, and with
`scratch_ran_full` when the database ran full in the last place with room for it (at most two are tried) or while the
`with` reads it: it is never moved once it is read. So name an estimate with room to sort: a sort or a new index needs
up to as much again as the data it sorts, in the same place. Fill it in large batches and create its indexes after the
rows. A job that processes many items lists them one at a time as items of a task (DAT-10, `aquarium-backend`), and
runs them in parallel only after a measurement (DAT-11).

## 4. The program's own external database

With the block `external-db`, working data that needs a database lives in PostgreSQL (recommended), MariaDB, MySQL or a
SQLite file, reached only through the relational database gateway (DAT-13). The user installed the server (DAT-02,
AUT-09); the connection comes from `DB_DIALECT`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and the secret
`db_password`; for SQLite `DB_NAME` is the path of the file and the rest stays empty. Without `DB_HOST` or a file the
gateway is silent and nothing loads SQLAlchemy.

**A table:**

1. The model in `adapters/sql_models.py` on the gateway's `Base`, typed with `Mapped[...]`; the file named in
   `EXTERNAL_MODELS` of `wiring.py` (between the block's markers when a block owns the module).
2. Its entry in the data map: `name` = the table, `kind = "external-db"`, `where = "external-db"`, `kept` as the user
   decided for this data, `backup = true` (a structural test compares the entries with the models).
3. The revision: `scripts/dev scripts/external_migration.py new "<what it changes>"` writes it into
   `platform/gateways/relational_gateway/migrations/versions/` from the difference between the models and the
   revisions; read it before keeping it. Its file belongs to `[project]` in `config/build/blocks.toml`, as the
   module does (BLK-03).
4. The store `adapters/sql_<thing>.py`: SQLAlchemy and the models imported inside the methods; every method one unit
   of work in `with self._database.transaction() as session:`, which commits at its end and rolls back on an error;
   domain objects out, never a row object.
5. A fake and the contract test (against SQLite in memory in the fast gate); the e2e test against real servers in the
   verify and full gates.
6. A clean-up command of the module (`schedulable`, a dry run, its limit as a setting) when the user decided the data
   goes after a time or beyond a number (DAT-17).

**Schema, the same for every database:**

- Primary keys as a growing integer (`Mapped[int] = mapped_column(primary_key=True)`); a public identifier that must
  not be guessed is a second unique column (a UUIDv7), never a random UUID as the key.
- Constraints and indexes get their names from the naming convention of `Base`; a `CheckConstraint` gets a short
  `name=`, so that a later revision finds it.
- The column types of the gateway's `types.py`, whose docstring lists them: `ShortText(n)` for text with a limit,
  `LongText()` for any other, `UtcMoment()` for every time, `Exact(precision, scale)` for money, never a float,
  `Bytes()`, `BigNumber()` for every whole number (`Mapped[int]` is one), `FloatNumber()` for a measurement,
  `JsonValue()` for a nested value of at most 30 levels, never filtered by; from SQLAlchemy `Boolean`, `Date`, `Uuid`
  and `Enum(..., native_enum=False, length=...)`. Nothing from `sqlalchemy.dialects`, and no `Integer`, `Double` or
  `JSON`, which each database keeps in its own way:
  `tests/unit/platform/test_relational_gateway_tables.py` refuses them.
- These types are also what the backup knows (BAK-02): a column of another type, a sequence of its own or an extension's
  type in a revision fails every backup. A generated column is computed again and needs no care.
- An index holds at most 768 characters, all its columns together, and never `LongText`, `Bytes` or `JsonValue`; these
  have no default in the database either.
- `NOT NULL` wherever a value is required (`Mapped[str]`, not `Mapped[str | None]`); a fixed set of values as a
  `CheckConstraint`, not a native enum type (an enum type is hard to change in a revision).
- Every foreign key column inside the database has its index (PostgreSQL and SQLite create none), with `ON DELETE`
  stated. An account is a name with an index, never a relation: the accounts live in the program's core.

**Revisions:** "expand first, remove later". A version adds a column (nullable or with a default), fills it, and moves
the code over; a later version drops the old column. A revision has no way back: PostgreSQL and SQLite take a failed
run back, and the copies of the program's own SQLite files are put back (DAT-04); MariaDB and MySQL keep what was done
before the failure, so a revision changes one table there, and moving data is a revision of its own. Even one table
can end halfway there: the table is kept before its indexes are made. So a revision looks at what is there
(`sa.inspect(op.get_bind())`, `has_table`, `get_indexes`) and makes only what is missing, and a second run after an
interruption passes; to try it, stop a run between two statements and run it again on each kind of database. A
change of a column goes through `op.batch_alter_table`, which SQLite needs and the others take as a plain change. A
revision that ran on a user's database is never changed. Never `DROP`, a type change that rewrites a large table, or a
new `NOT NULL` without a default in the same version that still reads the old shape.

- **Old columns into the gateway's types.** A column of an older version that one database keeps in its own way, such
  as PostgreSQL's `NUMERIC` without precision for money, moves to `Exact(precision, scale)` in a revision of its own.
  The backup before that migration reads such a `NUMERIC` digit by digit and refuses `NaN` or an infinite number with
  the column's name (`external_backup_value`); it moves to another database only after the revision. The revision reads
  every value in its own transaction first and refuses the run, naming the row, when one does not fit the new type
  exactly; PostgreSQL would round it in silence:

  ```python
  def upgrade() -> None:
      booking = sa.table("booking", sa.column("id"), sa.column("amount", sa.Numeric()))
      for row_id, amount in op.get_bind().execute(sa.select(booking.c.id, booking.c.amount)):
          with decimal.localcontext(prec=100):  # Python's own 28 digits would round a long one
              unfit = amount is not None and (
                  not amount.is_finite() or amount != round(amount, 2) or abs(amount) >= 10**16
              )
          if unfit:
              raise ValueError(f"booking {row_id}: the amount does not fit Exact(18, 2)")
      with op.batch_alter_table("booking") as batch:
          batch.alter_column("amount", type_=types.Exact(18, 2), existing_type=sa.Numeric())
  ```

  Test it with values at the edge: the most digits, a cent behind a large amount, one digit too many.
- **Code of the project's own around Alembic.** A check or a read before the revisions (an old state, a count) ends
  its transaction itself, `commit()` or `rollback()`, before Alembic starts: on MariaDB and MySQL a transaction left
  open swallows the stamps Alembic writes, and the next start runs the revisions again. Such code runs on every kind
  of database in `tests/e2e/database`.
- **Parallel branches.** Each branch that makes a revision takes the next number on its own, so two branches can make
  the same number with different changes; `tests/unit/platform/test_relational_gateway_tables.py` refuses two files
  with one number, a lost `down_revision` and more than one head. Before the merge, the branch merged later gives its
  revisions that ran on no real database the next free numbers and points the first at the other branch's last one;
  the chain stays one line. When both already ran on real databases, each keeps its number of its own and a merge
  revision joins them (`down_revision = ("<one>", "<other>")`, an empty `upgrade()`). Then upgrade a copy of each
  starting state to the new head and restore a backup of each into a fresh database, on every kind the program
  supports.

**Queries:** the same as in `guide-tables.md` §4 (keyset paging, an index per query path, bare columns in filters, no
query per row: `selectinload` for the many side, `joinedload` for one-to-one, or one query with `in_()`), plus:

- Keep each transaction short; nothing waits for a person, a file or a service inside it. A connection idle inside a
  transaction holds back PostgreSQL's clean-up for the whole database, and on SQLite every other writer waits.
- The isolation is `READ COMMITTED` on every server: a new snapshot per statement; a unit of work that reads, decides
  and writes either writes conditionally (`UPDATE ... WHERE state = 'waiting'`, the row count tells who won), or takes
  the row with `with_for_update()` (SQLite has none and needs none: one transaction writes at a time).
- What only one database has stays out: `ON CONFLICT`, `RETURNING` in hand-written SQL, arrays, full-text search.
  SQLAlchemy's own statements work on all four.
- A sum of money or of any other `Exact` column is `exact_sum(column)` from `types.py`, never `func.sum`: SQLite adds
  with floats of 15 digits and loses the cents behind a large amount. It works in `group_by` like any aggregate.
- A `Uuid` is never a key to sort, page or compare by: each database orders it its own way (MariaDB's native UUIDs by
  other bytes than Python). Pages go by the growing integer key or a column of the order the user sees.
- A refusal that may pass later (a lost connection, a serialization failure, a deadlock, a lock or statement timeout)
  becomes `ExternalDatabaseUnavailableError`, exit code 4: a job with `retries` runs again. Any other refusal is a
  `RefusedError` and is not tried again. The store does not retry by itself.
- Many rows in batches of a few hundred to a few thousand per statement; a large import as a task with items.
- Each process keeps a small pool (`external_db.pool_size`, `max_overflow`); processes × (pool + overflow) stays below
  the server's `max_connections`, as `docs/installation.md` shows. Never raise the pool to solve a slow query.

**When it is away:** the commands that need it fail with exit code 4 and name host and database; `health` stays
healthy; nothing else of the program stops. A use case that writes the external database and the SQLite files writes
the business data first, then the core (no transaction across both).

## 5. A foreign database

A database another system owns is read, never migrated and never backed up (DAT-13). The agent adds it as a second
`ExternalDatabase`, built in `src/app/wiring.py`, with settings of its own (`foreign_db.*`) and its own Docker secret, and reads it with SQLAlchemy
Core and reflection behind a port (`sql_foreign_catalog.py` is the reference), on a server inside a read-only
transaction. Its tables have no models in `EXTERNAL_MODELS` and no entries of kind `external-db`; the place is named in
the data map as what it is.

## 6. Backup of working data

The program's own external database is the second part of every backup (BAK-02). For the files on `/data`, the
external paths and a foreign database, the agent always offers a backup and the user decides how: through the program
(a tool of the external system called through a tool adapter) or through the system's own backup; the plan records it
(BAK-08). Backups lie in `/data/backups/`, so the agent recommends a `/data` on another disk than `/config` (BAK-05).
