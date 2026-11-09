"""Django in every process: the backend's rules and the threads' connections (DAT-11, DAT-14)."""

import shutil
import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from sqlite3 import dbapi2
from types import SimpleNamespace
from typing import Any

import pytest
from django.db.utils import DatabaseError, OperationalError

from app.bootstrap import DJANGO_APPS
from app.kernel import threads
from app.platform import django_setup
from app.platform.database import DatabaseError as ProgramDatabaseError
from app.platform.meter import Meter, unmeasured
from app.platform.orm import program_transaction, translated
from app.platform.routers import PROGRAM, DatabaseRouter, database_of
from app.platform.sqlite_backend.base import PRAGMAS


def _set_up(database: Path, waits: Meter | None = None) -> None:
    django_setup.setup(
        django_setup.core_settings(
            database,
            program=database.with_name("program.sqlite"),
            apps=DJANGO_APPS,
            user_model="accounts.Account",
            tasks_backend="app.entrypoints.web.tasks.QueueBackend",
            language="en",
            languages=["en", "de"],
            waits=waits,
        )
    )


def _value(sql: str) -> object:
    from django.db import connection  # noqa: PLC0415 - after setup

    with connection.cursor() as cursor:
        cursor.execute(sql)
        row = cursor.fetchone()
    return None if row is None else row[0]


def _write(database: Path, value: int) -> None:
    with closing(sqlite3.connect(database)) as other, other:
        other.execute("CREATE TABLE IF NOT EXISTS probe (value INTEGER)")
        other.execute("DELETE FROM probe")
        other.execute("INSERT INTO probe VALUES (?)", (value,))


def _app(label: str) -> Any:
    """Stands for a model or instance of an app, as the router reads them."""
    return SimpleNamespace(_meta=SimpleNamespace(app_label=label))


def test_each_app_has_its_tables_in_one_database(tmp_path: Path) -> None:
    """DAT-03: core apps in `default`, program apps in `program`, the reference app read only."""
    from django.apps import apps  # noqa: PLC0415 - after setup
    from django.conf import settings  # noqa: PLC0415

    _set_up(tmp_path / "core.sqlite")
    router = DatabaseRouter()
    account = apps.get_model("accounts", "Account")
    assert (router.db_for_read(account), router.db_for_write(account)) == ("default", "default")
    assert router.allow_migrate("default", "accounts")
    assert not router.allow_migrate("program", "accounts")
    assert router.allow_migrate("reference_build", "reference")
    assert not router.allow_migrate("default", "reference")
    assert database_of("reference") == "reference"
    assert database_of("not_installed") == "default"
    apps.set_installed_apps([*settings.INSTALLED_APPS, "fakes.later_program"])
    try:
        assert database_of("later_program") == "program"
        assert router.allow_migrate("program", "later_program")
        assert not router.allow_migrate("default", "later_program")
        assert router.allow_relation(_app("later_program"), _app("later_program"))
        assert not router.allow_relation(_app("later_program"), _app("accounts"))
        assert not router.allow_relation(_app("accounts"), _app("reference"))
    finally:
        apps.unset_installed_apps()


def _notes() -> int:
    from django.db import connections  # noqa: PLC0415 - after setup

    with connections[PROGRAM].cursor() as cursor:
        cursor.execute("SELECT count(*) FROM note")
        return int(cursor.fetchone()[0])


def _add_note() -> None:
    from django.db import connections  # noqa: PLC0415 - after setup

    with connections[PROGRAM].cursor() as cursor:
        cursor.execute("INSERT INTO note VALUES (1)")


def test_the_program_transaction_rolls_back_the_program_databases_writes(tmp_path: Path) -> None:
    """DAT-03: `program_transaction()` holds the writes to `program.sqlite`; Django's plain
    `atomic()`, the counter-check, holds the core database's and lets them through."""
    from django.db import connections, transaction  # noqa: PLC0415 - after setup

    _set_up(tmp_path / "core.sqlite")
    with connections[PROGRAM].cursor() as cursor:
        cursor.execute("CREATE TABLE note (value INTEGER)")
    with pytest.raises(RuntimeError), program_transaction():
        _add_note()
        raise RuntimeError
    assert _notes() == 0
    with pytest.raises(RuntimeError), transaction.atomic():
        _add_note()
        raise RuntimeError
    assert _notes() == 1


def test_an_error_of_the_program_database_names_its_file(tmp_path: Path) -> None:
    from django.db import connections  # noqa: PLC0415 - after setup

    _set_up(tmp_path / "core.sqlite")
    with pytest.raises(ProgramDatabaseError) as raised, translated(PROGRAM):
        connections[PROGRAM].cursor().execute("SELECT * FROM missing")
    assert raised.value.params["file"] == str(tmp_path / "program.sqlite")
    with pytest.raises(ProgramDatabaseError) as raised, translated():
        connections["default"].cursor().execute("SELECT * FROM missing")
    assert raised.value.params["file"] == str(tmp_path / "core.sqlite")


def test_every_connection_has_the_programs_pragmas(tmp_path: Path) -> None:
    database = tmp_path / "config" / "core.sqlite"
    _set_up(database)
    assert len(PRAGMAS) == 5
    assert _value("PRAGMA journal_mode") == "wal"
    assert _value("PRAGMA synchronous") == 2  # FULL
    assert _value("PRAGMA foreign_keys") == 1
    assert _value("PRAGMA cache_size") == -2048
    assert _value("PRAGMA mmap_size") == 256 * 1024 * 1024
    assert _value("PRAGMA temp_store") == 2  # MEMORY


def test_every_atomic_block_takes_the_write_lock_at_once(tmp_path: Path) -> None:
    from django.db import transaction  # noqa: PLC0415 - after setup

    database = tmp_path / "core.sqlite"
    _set_up(database)
    _value("SELECT 1")
    with transaction.atomic(), closing(sqlite3.connect(database, timeout=0)) as other:
        _value("SELECT 1")  # only reads, and still holds the lock
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            other.execute("BEGIN IMMEDIATE")


def test_the_wait_for_the_write_lock_is_counted_unless_unmeasured(tmp_path: Path) -> None:
    from django.db import transaction  # noqa: PLC0415 - after setup

    meter = Meter()
    _set_up(tmp_path / "core.sqlite", meter)
    with transaction.atomic():
        pass
    with unmeasured(), transaction.atomic():
        pass
    taken = meter.take()
    assert list(taken) == [("sqlite_wait", 'database="core"')]
    assert taken["sqlite_wait", 'database="core"'].count == 1


def test_a_connection_stays_open_between_units_of_work(tmp_path: Path) -> None:
    from django.db import close_old_connections, connection  # noqa: PLC0415 - after setup

    _set_up(tmp_path / "core.sqlite")
    _value("SELECT 1")
    opened = connection.connection
    close_old_connections()
    _value("SELECT 1")
    assert connection.connection is opened


def test_a_replaced_file_is_opened_anew_before_the_next_use(tmp_path: Path) -> None:
    """The identity guard: no thread writes into the file a restore replaced (BAK-04)."""
    database = tmp_path / "core.sqlite"
    _write(database, 1)
    _set_up(database)
    assert _value("SELECT value FROM probe") == 1
    restored = tmp_path / "restored.sqlite"
    _write(restored, 2)
    restored.replace(database)
    assert _value("SELECT value FROM probe") == 2


def test_between_units_of_work_a_replaced_file_closes_the_connection(tmp_path: Path) -> None:
    from django.db import close_old_connections, connection  # noqa: PLC0415 - after setup

    database = tmp_path / "core.sqlite"
    _write(database, 1)
    _set_up(database)
    _value("SELECT 1")
    shutil.copy(database, tmp_path / "copy.sqlite")
    (tmp_path / "copy.sqlite").replace(database)
    close_old_connections()
    assert connection.connection is None


def test_inside_a_transaction_the_connection_stays(tmp_path: Path) -> None:
    from django.db import connection, transaction  # noqa: PLC0415 - after setup

    database = tmp_path / "core.sqlite"
    _write(database, 1)
    _set_up(database)
    with transaction.atomic():
        opened = connection.connection
        restored = tmp_path / "restored.sqlite"
        _write(restored, 2)
        restored.replace(database)
        assert _value("SELECT value FROM probe") == 1  # the transaction's own file to its end
        assert connection.connection is opened


def test_a_program_thread_closes_its_connection_when_it_ends(tmp_path: Path) -> None:
    from django.db import connections  # noqa: PLC0415 - after setup

    _set_up(tmp_path / "core.sqlite")
    seen: list[object] = []

    def work() -> None:
        _value("SELECT 1")
        seen.append(connections["default"])

    for start in (threads.ProgramThread, threading.Thread):
        thread = start(target=work)  # the plain thread is the counter-check
        thread.start()
        thread.join()
    closed, left_open = seen
    assert closed.connection is None  # type: ignore[attr-defined]
    assert left_open.connection is not None  # type: ignore[attr-defined]
    left_open.connection.close()  # type: ignore[attr-defined]


def test_a_program_thread_closes_its_connection_after_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from django.db import connections  # noqa: PLC0415 - after setup

    monkeypatch.setattr(threading, "excepthook", lambda _args: None)
    _set_up(tmp_path / "core.sqlite")
    seen: list[object] = []

    def work() -> None:
        _value("SELECT 1")
        seen.append(connections["default"])
        raise RuntimeError

    thread = threads.ProgramThread(target=work)
    thread.start()
    thread.join()
    assert seen[0].connection is None  # type: ignore[attr-defined]


def test_a_file_that_is_no_database_leaves_no_connection_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Django's own pragma fails on it; the test keeps the connection, the backend closes it."""
    from django.db import connection  # noqa: PLC0415 - after setup

    database = tmp_path / "core.sqlite"
    _set_up(database)
    _value("SELECT 1")
    connection.close()
    database.write_bytes(b"no database here " * 256)
    for companion in ("-wal", "-shm"):
        database.with_name(database.name + companion).unlink(missing_ok=True)
    opened: list[sqlite3.Connection] = []
    connect = dbapi2.connect  # Django's `Database`

    def recorded(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        opened.append(connect(*args, **kwargs))
        return opened[-1]

    monkeypatch.setattr(dbapi2, "connect", recorded)
    with pytest.raises(DatabaseError, match="not a database"):
        _value("SELECT 1")
    (left,) = opened
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        left.execute("SELECT 1")


def test_django_is_set_up_for_one_database_at_a_time(tmp_path: Path) -> None:
    _set_up(tmp_path / "one.sqlite")
    assert django_setup.is_set_up(tmp_path / "one.sqlite")
    assert not django_setup.is_set_up(tmp_path / "two.sqlite")
    _set_up(tmp_path / "two.sqlite")
    assert django_setup.is_set_up(tmp_path / "two.sqlite")


def test_while_the_file_is_missing_the_connection_stays_and_none_is_created(
    tmp_path: Path,
) -> None:
    """BAK-04: at the moment of the switch no empty database appears with a log of its own."""
    from django.db import connection  # noqa: PLC0415 - after setup

    database = tmp_path / "core.sqlite"
    _write(database, 1)
    _set_up(database)
    assert _value("SELECT value FROM probe") == 1
    opened = connection.connection
    database.rename(tmp_path / "aside.sqlite")
    assert _value("SELECT value FROM probe") == 1  # still the file it opened
    assert connection.connection is opened
    connection.close()
    with pytest.raises(OperationalError):
        _value("SELECT 1")
    assert not database.exists()
