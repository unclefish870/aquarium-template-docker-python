"""The program database for the tests of its adapters, with the schema of Django's migrations.

The migrations run once per test run into a template file; each test gets a copy of it, so
that a test may hold several databases, whatever file Django is set up for at the moment.
"""

import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import cast

from app.bootstrap import django_core
from app.platform import django_setup
from app.platform.database import Database
from app.platform.meter import Meter
from conftest import ROOT

_TEMPLATE: list[Path] = []


def _template() -> Path:
    """The migrated, empty program database of this test run."""
    if not _TEMPLATE:
        folder = Path(tempfile.mkdtemp(prefix="program-schema-"))
        database = folder / "program.sqlite"
        django_setup.setup(_settings(database))
        django_setup.migrate(folder / "locks" / "migrate.lock", None)
        from django.db import connections  # noqa: PLC0415 - set up above

        connections.close_all()
        _TEMPLATE.append(database)
    return _TEMPLATE[0]


def schema_copy(path: Path) -> Path:
    """Writes an empty program database with every table of this version to `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with (
        closing(sqlite3.connect(_template())) as source,
        closing(sqlite3.connect(path)) as target,
    ):
        source.backup(target)
    return path


def program_database(path: Path, locks: Path | None = None, waits: Meter | None = None) -> Database:
    """The program database at `path`, with the schema, as the adapters use it.

    Django is set up for it, so that the adapters on the ORM use it too; the next call moves
    Django to its own file.
    """
    schema_copy(path)
    django_setup.setup(_settings(path, waits))
    return Database(path, locks or path.parent, waits=waits)


def empty_database(path: Path) -> None:
    """Sets Django up for a database without tables, where every query fails."""
    path.parent.mkdir(parents=True, exist_ok=True)
    django_setup.setup(_settings(path))


def _settings(database: Path, waits: Meter | None = None) -> dict[str, object]:
    """As the program sets Django up, with the shipped reference database."""
    return django_core(database, "en", waits, ROOT / "data" / "reference.sqlite")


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
