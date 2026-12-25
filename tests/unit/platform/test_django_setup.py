"""Django in every process: the backend's rules and the threads' connections (DAT-11, DAT-14)."""

import shutil
import sqlite3
import threading
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from sqlite3 import dbapi2
from types import SimpleNamespace

# Any (QUA-02): Django's app configs and stand-ins that pass on any arguments.
from typing import Any

import pytest
from django.db.utils import DatabaseError, OperationalError

from app.bootstrap import django_core
from app.kernel import threads
from app.platform import django_setup, multiwriter
from app.platform.database import DatabaseBusyError, reading
from app.platform.database import DatabaseError as ProgramDatabaseError
from app.platform.memory_regulator import KINDS, SQLITE
from app.platform.meter import Meter, unmeasured
from app.platform.orm import older, retried, retrying, translated
from app.platform.routers import PROGRAM, DatabaseRouter, database_of
from app.platform.sqlite_backend import base as sqlite_base
from app.platform.sqlite_backend.base import pragmas


def _set_up(database: Path, waits: Meter | None = None) -> None:
    # The program's own settings: a Django set up first by this test stays for every later test of
    # the process, so it must lack nothing the program sets, such as a block's settings.
    django_setup.setup(django_core(database, database.with_name("program.sqlite"), "en", waits))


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


def _set_counter(n: int) -> None:
    from django.db import connection  # noqa: PLC0415 - after setup

    with connection.cursor() as cursor:
        cursor.execute("UPDATE counter SET n = %s", [n])


def _app(label: str) -> Any:
    """Stands for a model or instance of an app, as the router reads them."""
    return SimpleNamespace(_meta=SimpleNamespace(app_label=label))


def test_each_app_has_its_tables_in_one_database(tmp_path: Path) -> None:
    """DAT-03: core apps in `default`, program apps in `program`, the reference app read only."""
    from django.apps import apps  # noqa: PLC0415 - after setup
    from django.conf import settings  # noqa: PLC0415 - after setup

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
    """DAT-03: `retrying(PROGRAM)` holds the writes to `program.sqlite`; Django's plain
    `atomic()`, the counter-check, holds the core database's and lets them through."""
    from django.db import connections, transaction  # noqa: PLC0415 - after setup

    _set_up(tmp_path / "core.sqlite")
    with connections[PROGRAM].cursor() as cursor:
        cursor.execute("CREATE TABLE note (value INTEGER)")
    with pytest.raises(RuntimeError):
        for attempt in retrying(PROGRAM):
            with attempt:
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
    assert len(pragmas(writing=True)) == 3
    assert _value("PRAGMA journal_mode") == "wal"
    assert _value("PRAGMA synchronous") == 2  # FULL
    assert _value("PRAGMA foreign_keys") == 1
    assert _value("PRAGMA cache_size") == -(KINDS[SQLITE].start // 1024)
    assert _value("PRAGMA mmap_size") == 0  # multiwriter reads the pages through its own store
    assert _value("PRAGMA temp_store") == 2  # MEMORY
    assert _value("PRAGMA auto_vacuum") == 0  # multiwriter cannot do it
    assert list(tmp_path.glob("config/core.sqlite-mw*"))  # written through multiwriter (DAT-11)


def test_the_page_cache_follows_the_memory_regulator(tmp_path: Path) -> None:
    """DAT-14, CTR-16: a connection takes each new budget at its next use, in its own thread.

    Never inside a transaction; a smaller one frees what the connection held above it, and no
    soft limit of the process frees the memory of other connections.
    """
    from django.db import connection, transaction  # noqa: PLC0415 - after setup

    _set_up(tmp_path / "config" / "core.sqlite")
    _value("SELECT 1")
    before = KINDS[SQLITE].start  # as long as the regulator did not decide
    seen: list[str] = []
    try:
        sqlite_base.SHARE.set_limit(4 * 1024 * 1024)
        assert _value("PRAGMA cache_size") == -4096
        assert _value("PRAGMA soft_heap_limit") == 0
        connection.connection.set_trace_callback(seen.append)
        with transaction.atomic():
            _value("SELECT 1")
            sqlite_base.SHARE.set_limit(1024 * 1024)
            assert _value("PRAGMA cache_size") == -4096  # not inside the transaction
            assert "PRAGMA shrink_memory" not in seen
        assert _value("PRAGMA cache_size") == -1024  # once it ended
        assert seen.index("PRAGMA shrink_memory") > seen.index("COMMIT")  # freed at once
        seen.clear()
        sqlite_base.SHARE.set_limit(3 * 1024 * 1024)
        assert _value("PRAGMA cache_size") == -3072
        assert "PRAGMA shrink_memory" not in seen  # a larger one has nothing to free
        assert sqlite_base.SHARE.units() >= 1
        assert 0 < sqlite_base.SHARE.current_bytes() <= 1024 * 1024 * sqlite_base.SHARE.units()
        used, _ = sqlite_base.SHARE.hits()
        _value("SELECT 1")
        assert sqlite_base.SHARE.hits()[0] > used
    finally:
        connection.connection.set_trace_callback(None)
        sqlite_base.SHARE.set_limit(before)


def test_no_table_has_autoincrement(tmp_path: Path) -> None:
    """DAT-11: every insert would write the same row of `sqlite_sequence`; all would conflict."""
    from databases import schema_copy  # noqa: PLC0415 - only this test

    database = schema_copy(tmp_path / "core.sqlite")
    for path in (database, tmp_path / "program.sqlite"):
        with closing(sqlite3.connect(path)) as connection:
            found = connection.execute(
                "SELECT name FROM sqlite_schema WHERE sql LIKE '%AUTOINCREMENT%'"
            ).fetchall()
        assert found == []


def test_a_transaction_that_lost_against_another_writer_runs_again(tmp_path: Path) -> None:
    """DAT-11: `BEGIN` is deferred; the commit that loses runs its whole block again."""
    database = tmp_path / "core.sqlite"
    _set_up(database)
    _value("CREATE TABLE IF NOT EXISTS counter (n INTEGER)")
    _value("INSERT INTO counter VALUES (0)")
    tries = 0

    def add_one() -> None:
        nonlocal tries
        tries += 1
        n = _value("SELECT n FROM counter")
        if tries == 1:  # another writer commits on the same page meanwhile
            with closing(reading(database)) as other, other:
                other.execute("UPDATE counter SET n = n + 10")
        _set_counter(int(str(n)) + 1)

    for attempt in retrying():
        with attempt:
            add_one()
    assert tries == 2
    assert _value("SELECT n FROM counter") == 11


def test_a_conflict_outside_retrying_is_told_as_busy(tmp_path: Path) -> None:
    """DAT-11: a write Django runs in a transaction of its own may be sent again by the caller."""
    from django.db import transaction  # noqa: PLC0415 - after setup

    database = tmp_path / "core.sqlite"
    _set_up(database)
    _value("CREATE TABLE IF NOT EXISTS counter (n INTEGER)")
    _value("INSERT INTO counter VALUES (0)")
    with pytest.raises(DatabaseBusyError) as refused, translated(), transaction.atomic():
        _value("SELECT n FROM counter")
        with closing(reading(database)) as other, other:
            other.execute("UPDATE counter SET n = n + 10")
        _value("UPDATE counter SET n = n + 1")
    assert refused.value.message_key == "database_busy"
    assert retried(lambda: _value("SELECT n FROM counter")) == 10


def test_the_newest_row_is_never_removed_so_that_no_id_comes_back(tmp_path: Path) -> None:
    """DAT-11: SQLite gives the next ID after the largest; `after=<id>` must never see it again."""

    from databases import core_database  # noqa: PLC0415 - only this test

    core_database(tmp_path / "core.sqlite")
    from app.platform.models import Event  # noqa: PLC0415 - after setup

    old = datetime(2020, 1, 1, tzinfo=UTC)
    for name in ("a", "b"):
        Event.objects.create(at=old, level="warning", event=name, fields={})
    removed, _ = retried(lambda: older(Event.objects, old + timedelta(days=1)).delete())
    assert removed == 1
    newest = Event.objects.get()
    assert newest.event == "b"
    assert Event.objects.create(at=old, level="warning", event="c", fields={}).id > newest.id


def test_write_transactions_are_counted_unless_unmeasured(tmp_path: Path) -> None:
    """LOG-13: each commit with its time from `BEGIN`; a rolled back one is not counted."""
    from django.db import transaction  # noqa: PLC0415 - after setup

    meter = Meter()
    _set_up(tmp_path / "core.sqlite", meter)
    with transaction.atomic():
        pass
    with unmeasured(), transaction.atomic():
        pass
    with pytest.raises(RuntimeError), transaction.atomic():
        raise RuntimeError
    taken = meter.take()
    assert list(taken) == [("sqlite_commit", 'database="core"')]
    assert taken["sqlite_commit", 'database="core"'].count == 1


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
    assert closed.connection is None  # type: ignore[attr-defined]  # the connection of Django's wrapper
    assert left_open.connection is not None  # type: ignore[attr-defined]  # the connection of Django's wrapper
    left_open.connection.close()  # type: ignore[attr-defined]  # the connection of Django's wrapper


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
    assert seen[0].connection is None  # type: ignore[attr-defined]  # the connection of Django's wrapper


def test_a_file_that_is_no_database_leaves_no_connection_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A connection opened before something fails on it is closed: none stays open.

    multiwriter reads the file when it opens it, so the failure may come before any connection;
    plain SQLite opened it and failed at Django's first pragma.
    """
    from django.db import connection  # noqa: PLC0415 - after setup

    database = tmp_path / "core.sqlite"
    _set_up(database)
    _value("SELECT 1")
    connection.close()
    database.write_bytes(b"no database here " * 256)
    for companion in database.parent.glob(database.name + "-*"):
        companion.unlink()
    opened: list[sqlite3.Connection] = []
    connect = dbapi2.connect  # Django's `Database`

    def recorded(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        opened.append(connect(*args, **kwargs))
        return opened[-1]

    monkeypatch.setattr(dbapi2, "connect", recorded)
    with pytest.raises(DatabaseError, match="not a database"):
        _value("SELECT 1")
    for left in opened:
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


def test_a_restore_closes_the_idle_connection_of_another_thread_which_connects_anew(
    tmp_path: Path,
) -> None:
    """BAK-04, DAT-11: multiwriter shares a file's state between all connections of a process."""
    from django.db import connections  # noqa: PLC0415 - after setup

    database = tmp_path / "core.sqlite"
    _write(database, 1)
    _set_up(database)
    used, again = threading.Event(), threading.Event()
    seen: list[object] = []

    def work() -> None:
        seen.append(_value("SELECT value FROM probe"))
        used.set()
        again.wait(10)
        seen.append(_value("SELECT value FROM probe"))  # the same file, a new connection
        connections.close_all()

    thread = threading.Thread(target=work)
    thread.start()
    used.wait(10)
    django_setup.close_connections()
    with multiwriter.exclusive([database], wait=1):  # no connection of the process holds it
        pass
    again.set()
    thread.join(10)
    assert seen == [1, 1]


def test_a_thread_that_connects_during_the_switch_works_with_the_new_file(tmp_path: Path) -> None:
    """BAK-04: a connection to the old file would spoil the new one, and the identity guard would
    take it for one to the new file, which is in its place once the connection is there.
    """
    from django.db import connections  # noqa: PLC0415 - after setup

    database = tmp_path / "core.sqlite"
    _write(database, 1)
    restored = tmp_path / "restored.sqlite"
    _write(restored, 2)
    _set_up(database)
    seen: list[object] = []

    def work() -> None:
        seen.append(_value("SELECT value FROM probe"))
        connections.close_all()

    thread = threading.Thread(target=work)
    with multiwriter.exclusive([database], wait=1):
        thread.start()
        thread.join(1)
        assert thread.is_alive()  # it waits
        restored.replace(database)
    thread.join(10)
    assert seen == [2]
