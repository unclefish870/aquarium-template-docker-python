"""SQLite without Django: transactions, checkpoints, dumps, locks and CSV (DAT-06, FMT-08)."""

import os
import sqlite3
import stat
import tempfile
import time
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import ConfigError
from app.platform import database as database_module
from app.platform.config_files import ConfigFiles
from app.platform.database import (
    Database,
    DatabaseError,
    Secrets,
    dump_tables,
    shared_file,
)
from app.platform.files import read_csv, write_csv

NOTES = "CREATE TABLE note (id INTEGER PRIMARY KEY, text TEXT NOT NULL);\n"


@pytest.fixture
def database(tmp_path: Path) -> Database:
    """A database with the table `note`."""
    database = Database(tmp_path / "config" / "core.sqlite", tmp_path / "config" / "locks")
    with database.transaction() as connection:
        connection.execute(NOTES)
    return database


def test_a_transaction_commits_or_rolls_back(database: Database) -> None:
    with database.transaction() as connection:
        connection.execute("INSERT INTO note (text) VALUES ('kept')")
    with pytest.raises(RuntimeError), database.transaction() as connection:
        connection.execute("INSERT INTO note (text) VALUES ('lost')")
        raise RuntimeError
    assert database.count("note") == 1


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
    with database.transaction() as connection:
        connection.execute(sql)
        connection.executemany("INSERT INTO pair VALUES (?, ?)", [("z", 2), ("y", 1), ("x", 2)])
    assert list(database.rows("pair")) == [("b", "a"), ("y", 1), ("x", 2), ("z", 2)]


def test_the_reference_database_is_attached_read_only(tmp_path: Path) -> None:
    reference = Database(tmp_path / "reference.sqlite", tmp_path, wal=False)
    with reference.transaction() as connection:
        connection.execute("CREATE TABLE kind (name TEXT)")
        connection.execute("INSERT INTO kind VALUES ('photo')")
    user = Database(tmp_path / "core.sqlite", tmp_path, reference=reference.path)
    assert user.attached
    assert user.tables("reference") == ("kind",)
    with user.connect() as connection:
        assert connection.execute("SELECT name FROM reference.kind").fetchall() == [("photo",)]
    with pytest.raises(DatabaseError), user.transaction() as connection:
        connection.execute("INSERT INTO reference.kind VALUES ('video')")


def test_tables_are_dumped_as_csv_for_excel_and_git(database: Database, tmp_path: Path) -> None:
    with database.transaction() as connection:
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


def test_a_checkpoint_empties_the_write_ahead_log(database: Database) -> None:
    wal = database.path.with_name(database.path.name + "-wal")
    # While another process keeps a connection open, SQLite keeps the log; that is when it grows.
    with database.connect() as other:
        other.execute("SELECT count(*) FROM note").fetchone()
        with database.transaction() as connection:
            connection.executemany("INSERT INTO note (text) VALUES (?)", [("x",)] * 100)
        assert wal.stat().st_size > 0
        database.checkpoint()
        assert wal.stat().st_size == 0
    assert database.count("note") == 100


def test_a_checkpoint_gives_up_soon_while_someone_reads(
    database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    """New writers wait for a checkpoint that waits for readers: it must not wait long (DAT-14)."""
    monkeypatch.setattr(database_module, "CHECKPOINT_WAIT_SECONDS", 0.2)
    with database.transaction() as connection:
        connection.executemany("INSERT INTO note (text) VALUES (?)", [("x",)] * 100)
    with database.connect() as reader:
        reader.execute("BEGIN")
        reader.execute("SELECT count(*) FROM note").fetchone()  # a long read, like a dump
        started = time.monotonic()
        database.checkpoint()
        assert time.monotonic() - started < 2
        reader.execute("COMMIT")
    assert database.count("note") == 100


def test_every_user_id_of_group_0_may_write_the_database(tmp_path: Path) -> None:
    """CTR-13: under the program's umask SQLite alone would make the file 0640."""
    previous = os.umask(0o007)
    try:
        database = Database(tmp_path / "p.sqlite", tmp_path / "locks")
        with database.transaction() as connection:
            connection.execute("CREATE TABLE t (x INTEGER) STRICT")
            modes = {
                name: stat.S_IMODE((tmp_path / name).stat().st_mode)
                for name in ("p.sqlite", "p.sqlite-wal", "p.sqlite-shm")
            }
        assert modes == {"p.sqlite": 0o660, "p.sqlite-wal": 0o660, "p.sqlite-shm": 0o660}
        older = tmp_path / "older.sqlite"
        sqlite3.connect(older).close()
        older.chmod(0o640)
        shared_file(older)
        assert stat.S_IMODE(older.stat().st_mode) == 0o660
    finally:
        os.umask(previous)


def test_a_dump_leaves_out_secret_tables_and_masks_secret_columns(
    database: Database, tmp_path: Path
) -> None:
    """DAT-06, SEC-05: no session, password hash or second factor in a dump."""
    with database.transaction() as connection:
        connection.execute("CREATE TABLE secret (key TEXT PRIMARY KEY)")
        connection.execute("CREATE TABLE account (name TEXT PRIMARY KEY, password TEXT)")
        connection.execute("INSERT INTO secret VALUES ('session key')")
        connection.execute("INSERT INTO account VALUES ('anna', 'scrypt$hash')")
    secrets = Secrets(frozenset({"secret"}), {"account": frozenset({"password"})})
    counts = dump_tables(database, [("main", ConfigFiles(tmp_path).below("dump"))], secrets)
    assert ("main", "secret") not in counts
    assert not (tmp_path / "dump" / "secret.csv").exists()
    content = (tmp_path / "dump" / "account.csv").read_text(encoding="utf-8-sig")
    assert content == "name,password\nanna,***\n"


def test_a_database_opened_once_is_never_created_anew(database: Database) -> None:
    """BAK-04: at the moment a restore switches the files, a new empty file would spoil it."""
    database.path.rename(database.path.with_name("aside.sqlite"))
    with pytest.raises(DatabaseError), database.connect():
        pass
    assert not database.path.exists()
