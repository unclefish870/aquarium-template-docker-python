# Guide: a table of the program

How a module keeps its own data in `program.sqlite`: the model, the migration, the store, the queries, the bound and
the tests. Not binding by itself; the rules are DAT-03, DAT-04, DAT-11, DAT-14, DAT-15 and DAT-17 in
`rules-persistence.md`. References in the template: the module `example` (`ExcludePattern` with
`django_exclusions.py`, `RecordedFile` with `django_fingerprints.py`, `ApprovalRow` with `django_approvals.py`).

## 1. The model

```python
# modules/invoices/adapters/models.py
class NumberingRule(models.Model):
    """How invoice numbers are made for one series; kept by administrators (program data, DAT-15).

    `owner` is the name of an account, no `ForeignKey`: the accounts live in the core database.
    """

    series: models.CharField[str, str] = models.CharField(primary_key=True, max_length=SERIES_MOST)
    pattern: models.TextField[str, str] = models.TextField()
    next_number: models.IntegerField[int, int] = models.IntegerField()
    owner: models.TextField[str | None, str | None] = models.TextField(null=True)
    changed: models.DateTimeField[datetime, datetime] = models.DateTimeField()

    class Meta:
        db_table = "numbering_rule"
        indexes = (models.Index(fields=("owner",), name="numbering_rule_owner"),)
        constraints = (
            models.CheckConstraint(
                condition=models.lookups.GreaterThanOrEqual(Length("series"), 1)
                & models.lookups.LessThanOrEqual(Length("series"), SERIES_MOST),
                name="numbering_rule_series",
            ),
            models.CheckConstraint(condition=models.Q(next_number__gte=1), name="numbering_rule_next"),
        )
```

- **Name the table** with `db_table`, singular, snake case; name every index and constraint `<table>_<column>`.
- **Primary key:** a natural key when the object has one users type (a name, a series, a path); otherwise an
  `AutoField`. The program's SQLite backend never writes `AUTOINCREMENT` (DAT-11); a table whose ID is an order or a
  cursor never loses its newest row in a clean-up (`older`, `beyond`), so no ID comes back.
- **Constraints:** every status, number, length and yes/no column states its limits as a `CheckConstraint` (DAT-14,
  structural test); the limit is a constant of the domain the check function uses too, so both agree. States are a
  `StrEnum` in the domain; the constraint lists its values.
- **Indexes** for every query path the store has (§4). An account name column (`owner`, `account`, `user`) always has
  one: the account cleanup filters by it.
- **No relation into the core** (`ForeignKey`, `OneToOneField`, `ManyToManyField` to accounts, jobs, settings): the
  name or the ID as a plain column with an index (DAT-03). Relations inside the module's own tables are allowed.
- **Time** as `DateTimeField`, stored in UTC; the use case gets `now` from the wiring (`parts.now`).
- **No logic in the model**: no `save()` override, no signals, no properties the use case depends on. The model is
  the table; the domain object is a frozen dataclass.
- **JSON** in a column only for a value the program never filters by; what it filters by is a column of its own.

## 2. The app and the migration

`adapters/apps.py`:

```python
class InvoicesConfig(ProgramApp):
    """The invoices' tables, in the program database."""

    name = "app.modules.invoices.adapters"
    label = "invoices"
```

Its line in `DJANGO_APPS` of `src/app/wiring.py`, the folder in `config/build/blocks.toml` under its owner.

The migration comes from the models:

```bash
scripts/dev scripts/migrations.py new invoices "The numbering rules of the invoice series"
```

writes `adapters/migrations/0002_the_numbering_rules_of_the_invoice_series.py` (the next number), with the message as
its docstring, formatted by ruff. Django sets up on empty databases in a temporary folder; the dev container's data
stays untouched. Read the file: Django does not see a rename (it drops and adds), and every `db_table`, index and
constraint must be there. `scripts/dev pytest tests/integration/test_django_program.py -k migrations` compares the
models with the migrations and fails on any difference; run it after every change of a model.

- **A migration that ran is never changed.** It may have run on a user's machine; a correction is a new migration.
- **A data migration:** `scripts/dev scripts/migrations.py new invoices "Default series" --empty`, then a
  `RunPython` that uses `apps.get_model("invoices", "NumberingRule")`, the historical model, never
  the module's code, and can run twice without harm. Initial rows that users then keep (a default series) come this
  way.
- **Changing a constraint** lets Django build the table anew; it holds the update lock, so it is safe (DAT-04).
- **Nothing to run by hand:** the start migrates after a backup, the core first, then the program; `manage
  showmigrations` shows the state.

## 3. The store

The port in `application/ports/`, the adapter `adapters/django_<thing>.py`. Django is imported inside the functions,
since `serve` imports the platform without Django.

```python
class DjangoNumberingRules:
    """The numbering rules in the table `numbering_rule`."""

    def get(self, series: str) -> NumberingRule | None:
        with translated(PROGRAM):
            row = _rows().filter(series=series).first()
        return None if row is None else _rule(row)

    def take_number(self, series: str, now: datetime) -> int:
        """The next number of the series, counted up in the same transaction."""
        number = 0
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                row = _rows().filter(series=series).first()
                if row is None:
                    raise SeriesNotFoundError("series_not_found", series=series)
                number = row.next_number
                _rows().filter(series=series).update(next_number=number + 1, changed=now)
        return number
```

A number that must have no gap, such as an invoice series, is the one case for a counted row: one row per series,
counted in the same short transaction as the record that takes the number. A count that only informs is kept in
memory and written in batches (DAT-11).

- **Every write** runs in `for attempt in retrying(PROGRAM): with translated(PROGRAM), attempt:`; the block is the
  whole transaction and runs again after a conflict, so it reads what it needs inside. A value leaves after the loop,
  or through `retried(work, PROGRAM)`. Never `return`, `break` or `yield` inside the block (DAT-11).
- **Every read** runs in `translated(PROGRAM)`, so that Django's errors become `DatabaseError` with the file's name.
- **Side effects** (a file, a notification, a call out) come after the loop or in `transaction.on_commit()`, never
  inside: they would happen once per try.
- **Domain objects out:** the store returns frozen dataclasses (`_rule(row)`), never a model or a `QuerySet`.
- **A state change that only one may win** is one conditional `UPDATE`:
  `_rows().filter(id=id, state="waiting").update(state="sending")` returns how many rows changed; 0 means another
  call won (`django_approvals.py`). Never read, check in Python, then write without the condition.
- **Upserts** with `bulk_create(..., update_conflicts=True, unique_fields=..., update_fields=...)`.
- **Many rows** in batches of a few hundred to a few thousand with `bulk_create`, each batch its own short
  transaction; never one row per transaction in a loop of thousands, never one transaction over minutes.
- **Versioned records** (several people change them, UI-18): a `version` column, and the update filters by the version
  read and raises it: `filter(pk=pk, version=read).update(..., version=read + 1)`; 0 rows → `ChangedMeanwhileError`.
- **No transaction across databases:** a use case that writes `program.sqlite` and the core commits the module's data
  first, then marks the core (DAT-03).

## 4. Queries SQLite likes

The same knowledge as for any relational database, applied to SQLite through Django's ORM:

- **Keyset paging, never offset.** `rows.filter(name__gt=after).order_by("name")[:limit]`; for a sort that is not
  unique, sort by it and the key, and compare both (`Q(at__lt=at) | Q(at=at, id__lt=id)`). An offset reads and throws
  away every row before the page. Lists answer `next` (CLI-06, `kernel/paging.py`).
- **An index per query path.** A composite index puts the columns compared with `=` first and the range or the sort
  last: `filter(owner=o, changed__gte=t).order_by("changed")` wants `(owner, changed)`. An index on `(a, b)` serves `a`
  alone, never `b` alone. Every index costs each write; no index nobody's query uses.
- **Keep the column bare in a filter.** `changed__date=day` wraps the column in a function and reads the whole table;
  `changed__gte=start, changed__lt=end` uses the index. The same for `Lower(...)`, `__icontains` and a leading `%`:
  a search over text is an FTS5 table, not `LIKE '%x%'`.
- **No query per row (N+1).** A loop that touches `row.other` or calls the store per item runs one query each. Inside
  one database: `select_related` (one-to-one, foreign key), `prefetch_related` (the many side). Across the two
  databases (a name in `program.sqlite`, the account in the core): collect the names, one query with `__in`, join in
  Python. An `__in` list stays below a few thousand values; more go in batches.
- **Only the columns needed:** `values_list(..., flat=True)` for one column, `only()` for a few; a count is
  `count()`, a check is `exists()`, never `len(list(...))`.
- **Short readers.** Never `QuerySet.iterator()` and never a cursor kept open while working on its rows: a reader that
  never ends holds back what multiwriter folds into the file (DAT-11). Read a page, close it, work, read the next.
- **`NOT IN` with a NULL** matches nothing; use `~Q(...)` on a column without NULLs or `exists()`.
- **Raw SQL** only where the ORM cannot say it (an upsert that adds, a fair order, JSON functions, FTS5, PRAGMAs,
  DAT-14), through Django's connection with parameters, never with values formatted into the text.
- **Measure, don't guess:** `str(queryset.query)` shows the SQL, `EXPLAIN QUERY PLAN` on it in the dev container
  shows whether SQLite searches an index (`SEARCH ... USING INDEX`) or reads the table (`SCAN`).

## 5. The bound and the clean-up

Every table is bounded (DAT-17). Choose and record it when the table is added:

| The table holds | Bound | Entry in `tests/support/project_stores.py` |
| --- | --- | --- |
| one row per thing users keep (a rule, a series, a connection) | by its content | `PROJECT_FIXED["numbering_rule"] = "one row per invoice series an administrator made"` |
| one row per account | by the accounts, gone with the account | `PROJECT_FIXED`, and an `AccountCleanup` |
| rows that keep coming (runs, history, states of fetches) | a time and a number, settings or constants | `PROJECT_STORES` with the setting or constant, the clean-up method and where it is called (`wiring.py`) |

A clean-up is a method of the store (`forget_older(before)`, `cap(most)`), uses `older()` and `beyond()` from
`platform/orm.py` for tables with a running ID (they need a field `at` and never remove the newest row), runs in the
worker's upkeep (a count in `parts.cleanups` of `wiring.py`, like `_ended_approvals`) and is covered by a test. A limit users may change
is a setting of the module (`invoices.history_keep_days`, FMT-07).

## 6. Accounts and other modules

- **Account names:** a module that stores them registers an `AccountCleanup` in `parts.account_cleanups`
  (`ForgetAccountExclusions` is the reference): idempotent, clears or removes its references, a second run changes
  nothing. `del user` runs it after its own commit and keeps it due until it ran (DAT-03).
- **Another module's data:** never its tables. Through its public interface and a port, or a reference by key without
  a relation (ARC-04, `aquarium-architecture`).
- **Lists:** `dir <object>` reads one page by key; `export <object>` (`export_of(...)` right after it in the catalog)
  writes every row with the same filters (DAT-06).

## 7. Tests

| Test | Shows |
| --- | --- |
| `tests/fakes/<thing>.py` | an in-memory store with the same behavior, for the use cases' unit tests |
| `tests/contract/test_<thing>_store_contract.py` | the fake and the Django store pass the same tests (`params=["fake", "real"]`; `core_database(...)` from `tests/support/databases.py` sets up both files) |
| `tests/integration/test_django_program.py -k migrations` | models and migrations agree |
| `tests/structure/test_databases.py` | the app lies in `program.sqlite`, no relation crosses, no plain `atomic()`, account names have their cleanup |
| `tests/structure/test_internal_stores.py` | the table is bounded and its clean-up runs (its entry in `tests/support/project_stores.py`) |
| `tests/structure/test_transactions.py` | every write in `retrying()`, no open cursor, no `return` in a try |

The contract test covers what the use cases rely on: the page order, the errors (`…ExistsError`, `…NotFoundError`),
a conditional change that loses, the clean-up's limit, the account cleanup run twice.
