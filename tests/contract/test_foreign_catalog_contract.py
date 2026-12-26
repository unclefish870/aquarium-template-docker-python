"""The fake and the reflecting adapter of a foreign database behave the same (QUA-09, DAT-13).

The foreign database is a SQLite file the test makes as another system would; the adapter only
reads it: no write, no table of its own, no revision.

# aquarium:begin part database-servers
Against each server whose variable is set (tests/e2e/database) it reads in a transaction that
refuses a write.
# aquarium:end part database-servers
"""

import os  # aquarium:part database-servers
import secrets  # aquarium:part database-servers
import sqlite3
from collections.abc import (
    Callable,  # aquarium:part database-servers
    Iterator,
)
from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy import (
    create_engine,
    event,
    make_url,  # aquarium:part database-servers
)
from sqlalchemy.exc import DBAPIError  # aquarium:part database-servers

from app.kernel.settings import ExternalDbSettings
from app.modules.example import CatalogEntry, ForeignCatalog, ForeignTableInvalidError
from app.modules.example.adapters.sql_foreign_catalog import SqlForeignCatalog
from app.platform.gateways.relational_gateway.connection import ExternalDatabase
from fakes.external_tables import InMemoryForeignCatalog

FOREIGN = ExternalDbSettings(
    host="media",  # aquarium:part database-servers
    port=5432,  # aquarium:part database-servers
    name="media",
    user="reader",  # aquarium:part database-servers
    dialect="postgresql+psycopg",  # aquarium:part database-servers
    migrate="command",
    pool_size=1,
    max_overflow=0,
)
ENTRIES = (
    CatalogEntry("/photos/b.jpg", "Beach"),
    CatalogEntry("/photos/a.jpg", None),
    CatalogEntry("/photos/c.jpg", "Clouds"),
)


COLUMNS = "file_path TEXT, caption TEXT"


def _other_system(path: Path, *, columns: str = COLUMNS) -> None:
    """The other system's database: its own table, its own names, a column the program ignores."""
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(f"CREATE TABLE media (id INTEGER PRIMARY KEY, {columns}, rating INT)")
        if columns == COLUMNS:
            connection.executemany(
                "INSERT INTO media (file_path, caption, rating) VALUES (?, ?, 3)",
                [(entry.path, entry.title) for entry in ENTRIES],
            )


def _foreign(path: Path) -> tuple[ExternalDatabase, list[str]]:
    """The connection to it, and every statement the adapter sends."""
    engine = create_engine(f"sqlite:///{path}")
    sent: list[str] = []
    event.listen(engine, "before_cursor_execute", lambda *a: sent.append(a[2]))
    database = ExternalDatabase(
        FOREIGN,
        lambda: None,  # aquarium:part database-servers
        engine=lambda: engine,
    )
    return database, sent


@pytest.fixture(params=["fake", "real"])
def catalog(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[ForeignCatalog]:
    if request.param == "fake":
        yield InMemoryForeignCatalog(ENTRIES)
        return
    _other_system(tmp_path / "media.sqlite")
    database, _ = _foreign(tmp_path / "media.sqlite")
    yield SqlForeignCatalog(database)
    database.close()


def test_the_entries_are_read_by_path_in_pages(catalog: ForeignCatalog) -> None:
    assert [e.path for e in catalog.entries(None)] == [
        "/photos/a.jpg", "/photos/b.jpg", "/photos/c.jpg"
    ]  # fmt: skip
    assert catalog.entries(2) == (
        CatalogEntry("/photos/a.jpg", None),
        CatalogEntry("/photos/b.jpg", "Beach"),
    )
    assert catalog.entries(5, "/photos/b.jpg") == (CatalogEntry("/photos/c.jpg", "Clouds"),)


def test_the_adapter_only_reads_and_leaves_the_foreign_database_as_it_was(tmp_path: Path) -> None:
    path = tmp_path / "media.sqlite"
    _other_system(path)
    before = path.read_bytes()
    database, sent = _foreign(path)
    catalog = SqlForeignCatalog(database)
    catalog.entries(None)
    catalog.entries(1, "/photos/a.jpg")
    database.close()
    assert sent
    assert all(s.lstrip().upper().startswith(("SELECT", "PRAGMA")) for s in sent), sent
    assert path.read_bytes() == before  # no table, no revision, no row of its own


# aquarium:begin part database-servers
@pytest.mark.parametrize("server", ["POSTGRES", "MARIADB", "MYSQL"])
def test_a_server_is_read_in_a_transaction_that_refuses_a_write(server: str) -> None:
    address = os.environ.get(f"AQUARIUM_TEST_{server}", "")
    if not address:
        pytest.skip(f"needs a server: AQUARIUM_TEST_{server}")
    name = f"contract_{secrets.token_hex(4)}"
    admin = create_engine(address, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.exec_driver_sql(f"CREATE DATABASE {name}")
    engine = create_engine(make_url(address).set(database=name))
    database = ExternalDatabase(FOREIGN, lambda: None, engine=lambda: engine)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE media (file_path VARCHAR(200) PRIMARY KEY, caption VARCHAR(200))"
            )
            connection.exec_driver_sql(
                "INSERT INTO media VALUES ('/photos/b.jpg', 'Beach'), ('/photos/a.jpg', NULL)"
            )
        catalog = SqlForeignCatalog(database)
        for _ in range(2):  # the second time with the table known and a connection of the pool
            assert catalog.entries(1) == (CatalogEntry("/photos/a.jpg", None),)
            assert catalog.entries(5, "/photos/a.jpg") == (CatalogEntry("/photos/b.jpg", "Beach"),)
        writing = "INSERT INTO media VALUES ('/photos/c.jpg', NULL)"
        event.listen(engine, "before_cursor_execute", _write_instead(writing), retval=True)
        with pytest.raises(DBAPIError):
            catalog.entries(None)
    finally:
        database.close()
        with admin.connect() as connection:
            connection.exec_driver_sql(f"DROP DATABASE {name}")
        admin.dispose()


def _write_instead(writing: str) -> Callable[..., tuple[str, object]]:
    """Sends a write where the adapter reads, to see the transaction refuse it."""

    def replaced(
        _connection: object, _cursor: object, statement: str, parameters: object, *_: object
    ) -> tuple[str, object]:
        return (writing, ()) if statement.startswith("SELECT") else (statement, parameters)

    # aquarium:end part database-servers

    return replaced


def test_the_table_is_read_once_per_process(tmp_path: Path) -> None:
    path = tmp_path / "media.sqlite"
    _other_system(path)
    database, sent = _foreign(path)
    catalog = SqlForeignCatalog(database)
    catalog.entries(None)
    described = len(sent)
    catalog.entries(None)
    database.close()
    assert len(sent) - described == 1  # the second call only selects


@pytest.mark.parametrize(
    ("columns", "table", "missing"),
    [
        ("file_path TEXT, title TEXT", "media", "caption"),
        ("path TEXT, caption TEXT", "media", "file_path"),
        ("file_path TEXT, caption TEXT", "photos", "photos"),
    ],
)
def test_a_changed_foreign_table_is_named_with_what_it_lacks(
    tmp_path: Path, columns: str, table: str, missing: str
) -> None:
    path = tmp_path / "media.sqlite"
    _other_system(path, columns=columns)
    database, _ = _foreign(path)
    with pytest.raises(ForeignTableInvalidError) as raised:
        SqlForeignCatalog(database, table=table).entries(None)
    database.close()
    assert raised.value.message_key == "foreign_table_invalid"
    assert raised.value.params == {"table": table, "missing": missing}
    assert raised.value.exit_code == 4
