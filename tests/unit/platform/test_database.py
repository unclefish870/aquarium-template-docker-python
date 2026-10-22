"""SQLite: migrations, transactions, snapshots, dumps, locks and CSV (DAT-04, DAT-06, FMT-08)."""

import tempfile
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import ConfigError, UnsupportedVersionError
from app.kernel.events import Event
from app.platform.database import Database, DatabaseError, dump_tables, read_migrations
from app.platform.files import read_csv, write_csv

NOTES = "CREATE TABLE note (id INTEGER PRIMARY KEY, text TEXT NOT NULL);\n"


def _migrations(folder: Path, files: dict[str, str]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, sql in files.items():
        (folder / name).write_text(sql, encoding="utf-8")
    return folder


@pytest.fixture
def database(tmp_path: Path) -> Database:
    migrations = _migrations(tmp_path / "migrations", {"0001_notes.sql": NOTES})
    return Database(tmp_path / "data" / "user.sqlite", migrations, tmp_path / "data" / "locks")


def test_migrations_are_read_in_order_with_gaps(tmp_path: Path) -> None:
    folder = _migrations(tmp_path, {"0010_c.sql": "", "0002_b.sql": "", "0001_a.sql": ""})
    assert [m.version for m in read_migrations(folder)] == [1, 2, 10]
    assert read_migrations(tmp_path / "missing") == ()


@pytest.mark.parametrize(
    "files",
    [{"1_a.sql": ""}, {"0001_A.sql": ""}, {"0001_a.txt": ""}, {"0001_a.sql": "", "0001_b.sql": ""}],
)
def test_badly_named_or_duplicate_migrations_are_rejected(
    tmp_path: Path, files: dict[str, str]
) -> None:
    with pytest.raises(ConfigError):
        read_migrations(_migrations(tmp_path, files))


def test_a_new_database_gets_every_migration(
    database: Database, events: pytest.LogCaptureFixture
) -> None:
    assert database.version() == 0
    applied = database.migrate()
    assert [m.version for m in applied] == [1]
    assert database.version() == database.latest() == 1
    assert database.tables() == ("note",)
    assert [r.msg for r in events.records].count(Event.MIGRATION_APPLIED) == 1
    assert database.migrate() == ()


def test_the_backup_runs_before_migrating_a_database_with_data(
    database: Database, tmp_path: Path
) -> None:
    calls: list[int] = []
    database.migrate(before=lambda: calls.append(database.version()))
    assert calls == []  # a new database has nothing to lose
    (tmp_path / "migrations" / "0002_more.sql").write_text(
        "ALTER TABLE note ADD COLUMN tag TEXT;\n", encoding="utf-8"
    )
    database.migrate(before=lambda: calls.append(database.version()))
    assert calls == [1]
    database.migrate(before=lambda: calls.append(database.version()))
    assert calls == [1]  # nothing pending, no backup


def test_a_database_from_a_newer_version_is_refused(database: Database) -> None:
    database.migrate()
    with database.connect() as connection:
        connection.execute("PRAGMA user_version = 7")
    with pytest.raises(UnsupportedVersionError) as raised:
        database.migrate()
    assert raised.value.params["version"] == 7
    assert raised.value.params["supported"] == 1


def test_a_failing_migration_is_rolled_back_completely(database: Database, tmp_path: Path) -> None:
    database.migrate()
    (tmp_path / "migrations" / "0002_broken.sql").write_text(
        "CREATE TABLE tag (name TEXT);\nINSERT INTO missing VALUES (1);\n", encoding="utf-8"
    )
    with pytest.raises(DatabaseError) as raised:
        database.migrate()
    assert raised.value.message_key == "migration_failed"
    assert database.version() == 1
    assert database.tables() == ("note",)


def test_statements_with_semicolons_inside_stay_whole(tmp_path: Path) -> None:
    sql = (
        "-- a comment; with a semicolon\n"
        "CREATE TABLE t (a TEXT DEFAULT 'x;y');\n"
        "CREATE TRIGGER t_ins AFTER INSERT ON t BEGIN\n"
        "  UPDATE t SET a = a || ';' WHERE rowid = new.rowid;\n"
        "END;\n"
        "INSERT INTO t DEFAULT VALUES\n"
        "-- trailing comment\n"
    )
    migrations = _migrations(tmp_path / "m", {"0001_t.sql": sql})
    database = Database(tmp_path / "t.sqlite", migrations, tmp_path)
    database.migrate()
    assert list(database.rows("t")) == [("a",), ("x;y;",)]


def test_a_transaction_commits_or_rolls_back(database: Database) -> None:
    database.migrate()
    with database.transaction() as connection:
        connection.execute("INSERT INTO note (text) VALUES ('kept')")
    with pytest.raises(RuntimeError), database.transaction() as connection:
        connection.execute("INSERT INTO note (text) VALUES ('lost')")
        raise RuntimeError
    assert database.count("note") == 1


def test_sqlite_errors_become_database_errors(database: Database) -> None:
    database.migrate()
    with pytest.raises(DatabaseError) as raised, database.connect() as connection:
        connection.execute("SELECT * FROM missing")
    assert raised.value.message_key == "database_failed"


def test_a_damaged_file_is_a_database_error(tmp_path: Path) -> None:
    path = tmp_path / "user.sqlite"
    path.write_bytes(b"not a database, really not" * 100)
    database = Database(path, tmp_path / "none", tmp_path)
    with pytest.raises(DatabaseError):
        database.version()


def test_rows_come_sorted_by_primary_key(tmp_path: Path) -> None:
    sql = "CREATE TABLE pair (b TEXT, a INTEGER, PRIMARY KEY (a, b)) WITHOUT ROWID;\n"
    database = Database(
        tmp_path / "p.sqlite", _migrations(tmp_path / "m", {"0001_p.sql": sql}), tmp_path
    )
    database.migrate()
    with database.transaction() as connection:
        connection.executemany("INSERT INTO pair VALUES (?, ?)", [("z", 2), ("y", 1), ("x", 2)])
    assert list(database.rows("pair")) == [("b", "a"), ("y", 1), ("x", 2), ("z", 2)]


def test_the_reference_database_is_attached_read_only(tmp_path: Path) -> None:
    reference = Database(
        tmp_path / "reference.sqlite",
        _migrations(tmp_path / "ref", {"0001_kind.sql": "CREATE TABLE kind (name TEXT);\n"}),
        tmp_path,
        wal=False,
    )
    reference.migrate()
    with reference.transaction() as connection:
        connection.execute("INSERT INTO kind VALUES ('photo')")
    user = Database(tmp_path / "user.sqlite", tmp_path / "none", tmp_path, reference=reference.path)
    assert user.attached
    assert user.tables("reference") == ("kind",)
    with user.connect() as connection:
        assert connection.execute("SELECT name FROM reference.kind").fetchall() == [("photo",)]
    with pytest.raises(DatabaseError), user.transaction() as connection:
        connection.execute("INSERT INTO reference.kind VALUES ('video')")


def test_tables_are_dumped_as_csv_for_excel_and_git(database: Database, tmp_path: Path) -> None:
    database.migrate()
    with database.transaction() as connection:
        connection.executemany(
            "INSERT INTO note (id, text) VALUES (?, ?)", [(2, 'Grüße, "Welt"'), (1, "a\nb")]
        )
    counts = dump_tables(database, [("main", tmp_path / "dump")])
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
        assert write_csv(path, header, rows) == len(rows)
        read = list(read_csv(path))
    assert read[0] == tuple(header)
    assert read[1:] == [tuple(field or None for field in row) for row in rows]


literals = st.text(st.characters(codec="utf-8", exclude_characters="\x00'\r"), max_size=8)


@given(st.lists(literals, min_size=1, max_size=5))
def test_a_migration_splits_into_its_statements(values: list[str]) -> None:
    statements = [f"INSERT INTO t VALUES ('{v};');\n" for v in values]  # noqa: S608 - a test script
    script = "-- comment; with a semicolon\n" + "".join(statements) + "-- the end\n"
    with tempfile.TemporaryDirectory() as folder:
        migrations = _migrations(Path(folder) / "m", {"0001_t.sql": "CREATE TABLE t (a TEXT);\n"})
        (migrations / "0002_rows.sql").write_text(script, encoding="utf-8")
        database = Database(Path(folder) / "t.sqlite", migrations, Path(folder))
        database.migrate()
        assert [row[0] for row in list(database.rows("t"))[1:]] == [f"{v};" for v in values]


@given(st.text(st.characters(codec="ascii", exclude_characters="/\x00"), min_size=1, max_size=20))
def test_any_file_name_is_a_migration_or_refused(name: str) -> None:
    """QUA-12: a migration's name is NNNN_name.sql; anything else is a ConfigError."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / name
        try:
            path.write_text("", encoding="utf-8")
        except OSError:
            return
        try:
            migrations = read_migrations(Path(folder))
        except ConfigError:
            return
        assert [m.path.name for m in migrations] == [name]
        assert migrations[0].version == int(name[:4]) > 0
