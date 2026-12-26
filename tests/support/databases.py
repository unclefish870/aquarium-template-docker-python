"""The databases for the tests of their adapters, with the schema of Django's migrations.

The migrations run once per test run into template files; each test gets a copy of them, so
that a test may hold several databases, whatever file Django is set up for at the moment. Next
to each core database lies its program database (`program_beside`).
"""

import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import cast

# aquarium:without rack-cache from django.core.cache import caches
from app.bootstrap import django_core
from app.platform import django_setup, reference
from app.platform.database import Database, reading
from app.platform.meter import Meter
from app.platform.sealed import Sealer
from conftest import ROOT

_TEMPLATE: list[Path] = []
# Seals what a person enters with an approval, as the program's job table does.
SEALER = Sealer(lambda: b"k" * 50, "job-input")
# What the job table hands to the log's mask, for the tests that do not look at it.
REGISTER = list[str]().append


def live(path: Path) -> sqlite3.Connection:
    """A connection to one of the program's databases, through the engine as the program opens
    them (DAT-11): while the program has it open, plain SQLite would miss its newest commits.

    The file must exist; close the connection after use.
    """
    return reading(path)


@contextmanager
def written(database: Database) -> Iterator[sqlite3.Connection]:
    """One write transaction of `database` as one `with`, tried once: the test writes alone.

    A `with` cannot run its block again, so it never wraps the tries (`transactions`).
    """
    attempt = next(database.transactions())
    with attempt as connection:
        yield connection
    assert attempt.conflict is None


def program_beside(core: Path) -> Path:
    """The program database that belongs to a core database in the tests."""
    if core.name == "core.sqlite":
        return core.with_name("program.sqlite")
    return core.with_name(f"{core.stem}.program.sqlite")


def _template() -> Path:
    """The migrated, empty core database of this test run, its program database beside it."""
    if not _TEMPLATE or not _TEMPLATE[0].is_file() or not program_beside(_TEMPLATE[0]).is_file():
        _TEMPLATE.clear()
        folder = Path(tempfile.mkdtemp(prefix="core-schema-"))
        database = folder / "core.sqlite"
        django_setup.setup(_settings(database))
        django_setup.migrate(folder / "locks" / "migrate.lock", None)
        # The shipped reference database is no file of Git (DAT-09): a fresh checkout, like the
        # CI's, has none until something builds it, and no test may count on another one having
        # run first (QUA-09). The build replaces the file in one step, so workers that do it at
        # the same time never see half of it.
        reference.refresh(ROOT / "reference" / "seed", ROOT / "reference" / "reference.sqlite")
        from django.db import connections  # noqa: PLC0415 - set up above

        connections.close_all()
        _TEMPLATE.append(database)
    return _TEMPLATE[0]


def set_up() -> None:
    """Sets Django up as the program does, unless it is set up already.

    For a test of code that otherwise sets up a Django of its own when it is the first to need
    one, such as the build of the reference database in the image: that one would stay for every
    test after it in the same process, whatever the order of the tests.
    """
    _template()


def reference_database() -> Path:
    """The shipped reference database, built from its seed when a fresh checkout has none."""
    path = ROOT / "reference" / "reference.sqlite"
    set_up()
    if not path.is_file():
        reference.refresh(ROOT / "reference" / "seed", path)
    return path


def schema_copy(path: Path) -> Path:
    """Writes an empty core database with every table of this version to `path`.

    The program database goes beside it, empty with its tables too.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    template = _template()
    for source, target in ((template, path), (program_beside(template), program_beside(path))):
        with closing(sqlite3.connect(source)) as reading, closing(sqlite3.connect(target)) as copy:
            reading.backup(copy)
    return path


def core_database(
    path: Path,
    locks: Path | None = None,
    waits: Meter | None = None,
    reference_file: Path | None = None,
) -> Database:
    """The core database at `path` and its program database, with the schema.

    Django is set up for it, so that the adapters on the ORM use it too; the next call moves
    Django to its own file. `reference_file` takes the place of the shipped reference database.
    """
    schema_copy(path)
    django_setup.setup(_settings(path, waits, reference_file))
    # aquarium:without rack-cache caches["default"].clear()  # it lives in the test's process
    return Database(path, locks or path.parent, waits=waits)


def empty_database(path: Path) -> None:
    """Sets Django up for a database without tables, where every query fails."""
    path.parent.mkdir(parents=True, exist_ok=True)
    django_setup.setup(_settings(path))


def _settings(
    database: Path, waits: Meter | None = None, reference_file: Path | None = None
) -> dict[str, object]:
    """As the program sets Django up, with the shipped reference database unless another."""
    reference_file = reference_file or ROOT / "reference" / "reference.sqlite"
    return django_core(database, program_beside(database), "en", waits, reference_file)


def use(path: Path) -> None:
    """Moves Django to the database at `path`, unless it is there already."""
    if not django_setup.is_set_up(path):
        django_setup.setup(_settings(path))


class _OnItsDatabase:
    """An adapter whose every call moves Django to its own database first."""

    def __init__(self, adapter: object, path: Path) -> None:
        self._adapter = adapter
        self._path = path

    def __getattr__(self, name: str) -> object:
        value = getattr(self._adapter, name)
        if not callable(value):
            return value

        def call(*arguments: object, **keywords: object) -> object:
            use(self._path)
            return value(*arguments, **keywords)

        return call


def on_its_database[T](adapter: T, path: Path) -> T:
    """The adapter, for a test that holds two databases: each call works on its own one."""
    return cast("T", _OnItsDatabase(adapter, path))
