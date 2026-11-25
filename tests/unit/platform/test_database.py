"""SQLite without Django: multiwriter, transactions run again, dumps, CSV (DAT-06, DAT-11)."""

import os
import sqlite3
import stat
import tempfile
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import ConfigError
from app.platform.config_files import ConfigFiles
from app.platform.database import (
    RETRY_SECONDS,
    Database,
    DatabaseBusyError,
    DatabaseError,
    attempts,
    dump_tables,
    is_busy,
    reading,
    run_again,
    shared_file,
    uri,
)
from app.platform.files import read_csv, write_csv
from databases import written

NOTES = "CREATE TABLE note (id INTEGER PRIMARY KEY, text TEXT NOT NULL);\n"


@pytest.fixture
def database(tmp_path: Path) -> Database:
    """A database with the table `note`."""
    database = Database(tmp_path / "config" / "core.sqlite", tmp_path / "config" / "locks")
    with written(database) as connection:
        connection.execute(NOTES)
    return database


def _busy() -> sqlite3.OperationalError:
    """SQLite's error of a commit that lost against another one (`SQLITE_BUSY_SNAPSHOT`)."""
    error = sqlite3.OperationalError("database is locked")
    error.sqlite_errorcode = 517  # set by SQLite itself
    return error


def test_a_transaction_commits_or_rolls_back(database: Database) -> None:
    with written(database) as connection:
        connection.execute("INSERT INTO note (text) VALUES ('kept')")
    with pytest.raises(RuntimeError), written(database) as connection:
        connection.execute("INSERT INTO note (text) VALUES ('lost')")
        raise RuntimeError
    assert database.count("note") == 1


def test_a_transaction_that_lost_is_run_again_whole(database: Database) -> None:
    """DAT-11: the first try loses at its commit; the second runs the block anew and commits."""
    tries = 0
    for attempt in database.transactions():
        with attempt as connection:
            tries += 1
            connection.execute("INSERT INTO note (text) VALUES (?)", (f"try {tries}",))
            if tries == 1:
                raise _busy()
    assert tries == 2
    assert [row[1] for row in list(database.rows("note"))[1:]] == ["try 2"]


def _raise_elsewhere(path: Path) -> None:
    """Another writer through multiwriter raises the counter of note 1 and commits."""
    with closing(sqlite3.connect(uri(path, created=True), uri=True, autocommit=True)) as other:
        other.execute("UPDATE note SET text = CAST(text AS INTEGER) + 1 WHERE id = 1")


def test_a_real_conflict_with_another_connection_is_run_again_and_counts_once(
    database: Database,
) -> None:
    """DAT-11: multiwriter itself refuses the commit (`SQLITE_BUSY_SNAPSHOT`), no stand-in.

    The first try reads a counter; another connection, through multiwriter as well, raises it and
    commits before the try writes the same row. The try's commit loses, the second try reads the
    new value: both raises count, each once.
    """
    with written(database) as connection:
        connection.execute("INSERT INTO note (id, text) VALUES (1, '0')")
    tries = 0
    conflicts: list[BaseException] = []
    for attempt in database.transactions():
        with attempt as connection:
            tries += 1
            (value,) = connection.execute("SELECT text FROM note WHERE id = 1").fetchone()
            if tries == 1:
                _raise_elsewhere(database.path)
            connection.execute("UPDATE note SET text = ? WHERE id = 1", (str(int(value) + 1),))
        if attempt.conflict is not None:
            conflicts.append(attempt.conflict)
    assert tries == 2
    (conflict,) = conflicts
    assert isinstance(conflict, DatabaseError)  # the program's error, SQLite's as its cause
    cause = conflict.__cause__
    assert isinstance(cause, sqlite3.Error)
    assert cause.sqlite_errorcode == 517  # SQLITE_BUSY_SNAPSHOT, from multiwriter itself
    with database.connect() as connection:
        assert connection.execute("SELECT text FROM note WHERE id = 1").fetchone() == ("2",)


def test_a_transaction_gives_up_after_the_limit(tmp_path: Path) -> None:
    """DAT-11: then the caller hears `DatabaseBusyError`; the clock runs past the limit at once."""
    times = iter([0.0, 0.0, RETRY_SECONDS, RETRY_SECONDS])
    waits: list[float] = []

    @contextmanager
    def losing() -> Iterator[None]:
        yield
        raise _busy()

    with pytest.raises(DatabaseBusyError) as refused:
        for attempt in attempts(
            losing, tmp_path / "x.sqlite", clock=lambda: next(times), sleep=waits.append
        ):
            with attempt:
                pass
    assert refused.value.message_key == "database_busy"
    assert refused.value.params["tries"] == 1
    assert waits == []


def test_the_wait_between_tries_grows_and_stays_short(tmp_path: Path) -> None:
    """DAT-11: a random wait below 0.2 ms times the tries, at most 1.6 ms."""
    waits: list[float] = []
    left = 12

    @contextmanager
    def losing_a_while() -> Iterator[None]:
        nonlocal left
        yield
        left -= 1
        if left > 0:
            raise _busy()

    for attempt in attempts(losing_a_while, tmp_path / "x.sqlite", sleep=waits.append):
        with attempt:
            pass
    assert len(waits) == 11
    assert all(0 <= wait < 0.0002 * min(n, 8) for n, wait in enumerate(waits, start=1))


def test_an_error_that_is_no_conflict_is_never_run_again(tmp_path: Path) -> None:
    tries = 0
    with pytest.raises(sqlite3.OperationalError):
        for attempt in attempts(closing_nothing, tmp_path / "x.sqlite"):
            with attempt:
                tries += 1
                raise sqlite3.OperationalError("no such table: missing")
    assert tries == 1


@contextmanager
def closing_nothing() -> Iterator[None]:
    yield


def test_inside_an_open_transaction_a_conflict_goes_up(tmp_path: Path) -> None:
    """The outermost try runs everything again; an inner one must not keep the conflict."""
    with pytest.raises(sqlite3.OperationalError):
        for attempt in attempts(closing_nothing, tmp_path / "x.sqlite", again=False):
            with attempt:
                raise _busy()


def test_a_conflict_is_told_through_djangos_errors_and_its_own() -> None:
    try:
        try:
            raise _busy()
        except sqlite3.OperationalError as error:
            raise RuntimeError("wrapped") from error
    except RuntimeError as wrapped:
        assert is_busy(wrapped)
    try:
        try:
            raise _busy()
        except sqlite3.OperationalError:
            raise KeyError("raised while handling it")  # noqa: B904 - as Django's sessions do
    except KeyError as handled:
        assert is_busy(handled)
    assert not is_busy(sqlite3.OperationalError("no such table"))
    assert not is_busy(ValueError())


def test_a_statement_alone_is_run_again_until_it_commits(tmp_path: Path) -> None:
    calls = 0

    def statement() -> int:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise _busy()
        return 7

    assert run_again(statement, tmp_path / "x.sqlite", sleep=lambda _: None) == 7
    assert calls == 3


def test_writers_in_threads_write_at_the_same_time_and_lose_nothing(database: Database) -> None:
    """DAT-11: through multiwriter every commit counts, also those that had to run again."""
    errors: list[BaseException] = []

    def add(text: str) -> None:
        for attempt in database.transactions():
            with attempt as connection:
                connection.execute("INSERT INTO note (text) VALUES (?)", (text,))

    def write(name: str) -> None:
        try:
            for n in range(40):
                add(f"{name} {n}")
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=write, args=(f"t{i}",)) for i in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert database.count("note") == 240


def test_a_database_is_written_through_multiwriter(database: Database) -> None:
    """DAT-11: while a connection is open, multiwriter keeps its log next to the file."""
    with database.connect() as connection:
        connection.execute("SELECT count(*) FROM note").fetchone()
        assert list(database.path.parent.glob("core.sqlite-mw*"))
        with closing(reading(database.path)) as reader:
            assert reader.execute("SELECT count(*) FROM note").fetchone() == (0,)
    assert not list(database.path.parent.glob("core.sqlite-mw*"))


def test_a_new_database_is_never_made_beside_multiwriters_files_of_an_earlier_one(
    tmp_path: Path,
) -> None:
    """DAT-11: those files hold commits of a database that is gone; they would spoil a new one."""
    path = tmp_path / "core.sqlite"
    (tmp_path / "core.sqlite-mw").write_bytes(b"left over")
    with pytest.raises(DatabaseError) as refused, Database(path, tmp_path).connect():
        pass
    assert refused.value.message_key == "database_stray_files"
    assert refused.value.params["files"] == "core.sqlite-mw"
    assert not path.exists()


def test_optimize_brings_the_statistics_up_to_date(database: Database) -> None:
    with written(database) as connection:
        connection.execute("CREATE INDEX note_text ON note (text)")
        connection.executemany("INSERT INTO note (text) VALUES (?)", [(str(n),) for n in range(50)])
    database.optimize()
    Database(database.path.with_name("missing.sqlite"), database.path.parent).optimize()
    assert not database.path.with_name("missing.sqlite").exists()


def test_sqlite_errors_become_database_errors(database: Database) -> None:
    with pytest.raises(DatabaseError) as raised, database.connect() as connection:
        connection.execute("SELECT * FROM missing")
    assert raised.value.message_key == "database_failed"


def test_a_damaged_file_is_a_database_error(tmp_path: Path) -> None:
    path = tmp_path / "core.sqlite"
    path.write_bytes(b"not a database, really not" * 100)
    database = Database(path, tmp_path)
    with pytest.raises(DatabaseError):
        database.tables()


def test_rows_come_sorted_by_primary_key(tmp_path: Path) -> None:
    sql = "CREATE TABLE pair (b TEXT, a INTEGER, PRIMARY KEY (a, b)) WITHOUT ROWID"
    database = Database(tmp_path / "p.sqlite", tmp_path)
    with written(database) as connection:
        connection.execute(sql)
        connection.executemany("INSERT INTO pair VALUES (?, ?)", [("z", 2), ("y", 1), ("x", 2)])
    assert list(database.rows("pair")) == [("b", "a"), ("y", 1), ("x", 2), ("z", 2)]


def test_the_reference_database_is_attached_read_only(tmp_path: Path) -> None:
    """DAT-03: plain SQLite, `immutable`, not through multiwriter: nothing to coordinate."""
    reference = tmp_path / "reference.sqlite"
    with closing(sqlite3.connect(reference)) as building, building:
        building.execute("CREATE TABLE kind (name TEXT)")
        building.execute("INSERT INTO kind VALUES ('photo')")
    assert Database(reference, tmp_path, plain=True).tables() == ("kind",)
    user = Database(tmp_path / "core.sqlite", tmp_path, reference=reference)
    assert user.tables("reference") == ("kind",)
    with user.connect() as connection:
        assert connection.execute("SELECT name FROM reference.kind").fetchall() == [("photo",)]
    with pytest.raises(DatabaseError), written(user) as connection:
        connection.execute("INSERT INTO reference.kind VALUES ('video')")


def test_tables_are_dumped_as_csv_for_excel_and_git(database: Database, tmp_path: Path) -> None:
    with written(database) as connection:
        connection.executemany(
            "INSERT INTO note (id, text) VALUES (?, ?)", [(2, 'Grüße, "Welt"'), (1, "a\nb")]
        )
    counts = dump_tables(database, [("main", ConfigFiles(tmp_path).below("dump"))])
    assert counts == {("main", "note"): 2}
    content = (tmp_path / "dump" / "note.csv").read_bytes()
    assert content == 'id,text\n1,"a\nb"\n2,"Grüße, ""Welt"""\n'.encode("utf-8-sig")


def test_csv_without_header_or_with_ragged_rows_is_rejected(tmp_path: Path) -> None:
    empty, ragged = tmp_path / "empty.csv", tmp_path / "ragged.csv"
    empty.write_bytes(b"")
    ragged.write_text("a,b\n1,2\n3\n", encoding="utf-8")
    for path in (empty, ragged, tmp_path / "missing.csv"):
        with pytest.raises(ConfigError):
            list(read_csv(path))


fields = st.text(st.characters(codec="utf-8", exclude_characters="\x00"), max_size=8)


@given(
    st.lists(
        st.text(st.characters(categories=["L"]), min_size=1, max_size=5), min_size=1, max_size=4
    ),
    st.data(),
)
def test_csv_round_trips_except_that_empty_becomes_null(
    header: list[str], data: st.DataObject
) -> None:
    rows = data.draw(
        st.lists(st.lists(fields, min_size=len(header), max_size=len(header)), max_size=5)
    )
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "t.csv"
        with ConfigFiles(Path(folder)).writing("t.csv") as file:
            assert write_csv(file, header, rows) == len(rows)
        read = list(read_csv(path))
    assert read[0] == tuple(header)
    assert read[1:] == [tuple(field or None for field in row) for row in rows]


def test_every_connection_is_set_up_for_safety(database: Database) -> None:
    with database.connect() as connection:
        settings = [
            connection.execute(f"PRAGMA {name}").fetchone()[0]
            for name in ("journal_mode", "synchronous", "foreign_keys")
        ]
    assert settings == ["wal", 2, 1]  # synchronous 2 = FULL (DAT-14)


def test_every_user_id_of_group_0_may_write_the_database(tmp_path: Path) -> None:
    """CTR-13: under the program's umask SQLite alone would make the file 0640."""
    previous = os.umask(0o007)
    try:
        database = Database(tmp_path / "p.sqlite", tmp_path / "locks")
        with written(database) as connection:
            connection.execute("CREATE TABLE t (x INTEGER) STRICT")
            modes = {
                found.name: stat.S_IMODE(found.stat().st_mode)
                for found in tmp_path.glob("p.sqlite*")
            }
        assert set(modes.values()) == {0o660}  # multiwriter's files take the database's mode
        assert any(name.startswith("p.sqlite-mw") for name in modes)
        older = tmp_path / "older.sqlite"
        sqlite3.connect(older).close()
        older.chmod(0o640)
        shared_file(older)
        assert stat.S_IMODE(older.stat().st_mode) == 0o660
    finally:
        os.umask(previous)


def test_a_dump_leaves_out_the_tables_it_is_told_to(database: Database, tmp_path: Path) -> None:
    """DAT-09: Django's record of the migrations is written by the build, never by a seed."""
    with written(database) as connection:
        connection.execute("CREATE TABLE django_migrations (app TEXT, name TEXT)")
    leave_out = frozenset({"django_migrations"})
    counts = dump_tables(database, [("main", ConfigFiles(tmp_path).below("seed"))], leave_out)
    assert counts == {("main", "note"): 0}
    assert not (tmp_path / "seed" / "django_migrations.csv").exists()


def test_a_database_opened_once_is_never_created_anew(database: Database) -> None:
    """BAK-04: at the moment a restore switches the files, a new empty file would spoil it."""
    database.path.rename(database.path.with_name("aside.sqlite"))
    with pytest.raises(DatabaseError), database.connect():
        pass
    assert not database.path.exists()


def test_a_value_comes_out_only_of_the_try_whose_commit_went_through(tmp_path: Path) -> None:
    """`run_again` (as `orm.retried`) gives the value of the try that committed, never of one
    whose commit lost in `__exit__` (`Attempt.committed`, DAT-11)."""
    commits = iter([False, False, True])

    @contextmanager
    def committing() -> Iterator[None]:
        yield
        if not next(commits):
            raise _busy()  # the commit itself lost, after the block had its value

    values = iter(["rolled back", "rolled back too", "committed"])
    found = []
    for attempt in attempts(committing, tmp_path / "x.sqlite", sleep=lambda _s: None):
        with attempt:
            value = next(values)
        if attempt.committed:
            found.append(value)
    assert found == ["committed"]
