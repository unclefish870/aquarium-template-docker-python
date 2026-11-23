"""The database arm's connection (DAT-13): silent without a host, pool, retries, sessions."""

import os
import socket
import traceback
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
import stamina
from sqlalchemy import Engine, StaticPool, create_engine, event, text
from sqlalchemy.exc import DBAPIError, OperationalError

from app.kernel.errors import AdapterError, ConfigError, RefusedError
from app.kernel.settings import ExternalDbSettings
from app.modules.system.adapters.external_db_status import ExternalDatabaseConnection
from app.platform import waiting_board
from app.platform.config_files import ConfigFiles
from app.platform.external_db.connection import (
    ATTEMPTS,
    ExternalDatabase,
    ExternalDatabaseMissingError,
    ExternalDatabaseUnavailableError,
    refusal,
)
from app.platform.external_db.health import ExternalDatabaseProbe
from app.platform.external_db.migration import ExternalMigrations
from app.platform.external_db.model import Base
from app.platform.waiting_board import BoardView, board_path

NONE = ExternalDbSettings(
    host="",
    port=5432,
    name="",
    user="",
    dialect="postgresql+psycopg",
    migrate="start",
    pool_size=2,
    max_overflow=1,
)
PASSWORD = "very-secret-password"


def _closed_port() -> int:
    """A port on this machine where nothing listens: connecting is refused at once."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _memory() -> Engine:
    return create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )


@pytest.fixture
def memory() -> Iterator[ExternalDatabase]:
    database = ExternalDatabase(NONE, lambda: None, engine=_memory)
    with database.engine().begin() as connection:
        connection.execute(text("CREATE TABLE runs (id INTEGER PRIMARY KEY, folder TEXT)"))
    yield database
    database.close()


def test_without_a_host_the_arm_is_silent() -> None:
    database = ExternalDatabase(NONE, lambda: pytest.fail("the secret is read"))
    assert not database.configured
    assert database.check().reachable is False
    with pytest.raises(ExternalDatabaseMissingError) as raised, database.transaction():
        pass
    assert raised.value.message_key == "external_db_missing"
    assert raised.value.exit_code == 3


def test_a_unit_of_work_is_committed_at_its_end(memory: ExternalDatabase) -> None:
    with memory.transaction() as session:
        session.execute(text("INSERT INTO runs (folder) VALUES ('photos')"))
    with memory.transaction() as session:
        assert session.execute(text("SELECT folder FROM runs")).scalars().all() == ["photos"]


def test_an_error_rolls_the_unit_of_work_back(memory: ExternalDatabase) -> None:
    with pytest.raises(ValueError, match="stop"), memory.transaction() as session:
        session.execute(text("INSERT INTO runs (folder) VALUES ('photos')"))
        raise ValueError("stop")
    with memory.transaction() as session:
        assert session.execute(text("SELECT count(*) FROM runs")).scalar_one() == 0


def test_a_connection_that_broke_off_is_unavailable(memory: ExternalDatabase) -> None:
    broken = OperationalError("SELECT 1", {}, OSError("gone"), connection_invalidated=True)
    with (
        pytest.raises(ExternalDatabaseUnavailableError) as raised,
        memory.transaction(),
    ):
        raise broken
    assert raised.value.__cause__ is broken
    assert raised.value.exit_code == 4


def test_a_statement_waits_outside_on_the_web_workers_board(
    memory: ExternalDatabase, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The broker does not count a request whose thread waits for the database as a short one."""
    monkeypatch.setattr(waiting_board, "_board", None)  # the test's board alone, gone after it
    waiting_board.open_board(tmp_path)
    view = BoardView(board_path(tmp_path, os.getppid()))
    view.look()
    seen: list[int] = []
    try:
        event.listen(memory.engine(), "after_cursor_execute", lambda *_a: seen.append(-1))
        event.listen(
            memory.engine(), "before_cursor_execute", lambda *_a: seen.append(view.waiting())
        )
        with memory.transaction() as session:
            session.execute(text("INSERT INTO runs (folder) VALUES ('photos')"))
            assert view.waiting() == 0  # between statements it works, inside
        with pytest.raises(AdapterError), memory.transaction() as session:
            session.execute(text("SELECT * FROM missing"))
        assert view.waiting() == 0  # a refused statement leaves the board too
    finally:
        view.close()
    assert 1 in seen


def test_a_refused_statement_names_only_its_kind(memory: ExternalDatabase) -> None:
    """The server's message may quote a value: neither the error nor its traceback carries it."""
    with pytest.raises(AdapterError) as raised, memory.transaction() as session:
        session.execute(text("SELECT * FROM missing_secret_value"))
    assert raised.value.message_key == "external_db_refused"
    assert raised.value.params["detail"] == "OperationalError"
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__
    assert "missing_secret_value" not in "".join(traceback.format_exception(raised.value))


class _DriverError(Exception):
    """A driver's error with its SQLSTATE, as psycopg raises one."""

    def __init__(self, sqlstate: str | None) -> None:
        super().__init__("a server message that may quote a value")
        self.sqlstate = sqlstate


@pytest.mark.parametrize(
    ("sqlstate", "temporary"),
    [
        ("08006", True),  # connection failure
        ("40001", True),  # serialization failure
        ("40P01", True),  # deadlock
        ("53100", True),  # disk full
        ("55P03", True),  # lock not available
        ("57014", True),  # statement timeout
        ("57P01", True),  # administrator shutdown
        ("58030", True),  # I/O error
        (None, True),  # another driver, without a SQLSTATE
        ("42P01", False),  # table does not exist
        ("42501", False),  # permission denied
        ("22P02", False),  # invalid text representation
        ("23505", False),  # unique violation
        ("55000", False),  # object not in the required state
    ],
)
def test_a_refusal_is_temporary_only_when_a_later_attempt_may_pass(
    sqlstate: str | None, *, temporary: bool
) -> None:
    error = refusal(DBAPIError("SELECT 1", {}, _DriverError(sqlstate)), "key", database="db")
    assert error.temporary is temporary
    assert isinstance(error, RefusedError) is not temporary
    assert (error.message_key, error.params) == (
        "key",
        {"database": "db", "detail": "_DriverError"},
    )
    assert error.exit_code == 4


def test_the_check_measures_the_answer(memory: ExternalDatabase) -> None:
    check = memory.check()
    assert check.reachable
    assert check.seconds is not None
    assert check.seconds >= 0


def test_the_url_is_built_from_the_parts_with_the_secret() -> None:
    settings = replace(NONE, host="db", port=5433, name="aquarium", user="app")
    database = ExternalDatabase(settings, lambda: PASSWORD)
    engine = database.engine()
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert (engine.url.host, engine.url.port, engine.url.database) == ("db", 5433, "aquarium")
        assert (engine.url.username, engine.url.password) == ("app", PASSWORD)
        assert PASSWORD not in str(engine.url)
        assert PASSWORD not in repr(engine)
        assert engine.pool.size() == 2  # type: ignore[attr-defined]
        assert database.shown == "aquarium on db:5433"
    finally:
        database.close()


@pytest.mark.parametrize(
    ("name", "user", "missing"), [("", "app", "DB_NAME"), ("", "", "DB_NAME, DB_USER")]
)
def test_a_missing_part_is_named(name: str, user: str, missing: str) -> None:
    database = ExternalDatabase(replace(NONE, host="db", name=name, user=user), lambda: None)
    with pytest.raises(ConfigError) as raised:
        database.engine()
    assert raised.value.message_key == "external_db_incomplete"
    assert raised.value.params == {"missing": missing}


def test_an_unreachable_database_is_tried_again_then_named() -> None:
    settings = replace(NONE, host="127.0.0.1", port=_closed_port(), name="aquarium", user="app")
    database = ExternalDatabase(settings, lambda: PASSWORD)
    try:
        with (
            stamina.set_testing(True, attempts=ATTEMPTS, cap=True),
            pytest.raises(ExternalDatabaseUnavailableError) as raised,
            database.transaction(),
        ):
            pass
        assert raised.value.params == {"database": "aquarium", "host": "127.0.0.1"}
        assert "app" not in raised.value.params.values()
        assert database.check().reachable is False
    finally:
        database.close()


def test_a_child_drops_the_inherited_pool(memory: ExternalDatabase) -> None:
    pool = memory.engine().pool
    memory.forget_inherited()
    try:
        assert memory.engine().pool is not pool
        assert memory.check().reachable
    finally:
        pool.dispose()  # in a real child the parent closes these


def test_the_probe_and_the_status_ask_the_database(memory: ExternalDatabase) -> None:
    assert ExternalDatabaseProbe(memory).name == "external_db"
    assert ExternalDatabaseProbe(memory).healthy()
    migrations = ExternalMigrations(memory, stamp=Path("/nowhere"), files=ConfigFiles(Path("/")))
    connection = ExternalDatabaseConnection(memory, migrations).status()
    assert (connection.name, connection.configured, connection.reachable) == (
        "external_db",
        True,
        True,
    )
    without = ExternalDatabase(NONE, lambda: None)
    none = ExternalDatabaseConnection(without, migrations).status()
    assert (none.configured, none.reachable, none.target, none.seconds) == (
        False,
        None,
        None,
        None,
    )


def test_the_base_names_every_key_and_index() -> None:
    convention = Base.metadata.naming_convention
    assert {"ix", "uq", "ck", "fk", "pk"} <= set(convention)
