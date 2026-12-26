"""The connection to the program's own external database (DAT-13), one pool per process.

The connection is made of settings from the environment. A SQLite database is a file at the path
in `DB_NAME`. Without a database the gateway is silent: nothing connects, and SQLAlchemy is never
imported. What the databases do differently is in dialects.py.

# aquarium:begin part database-servers
- Servers: `DB_DIALECT` chooses among PostgreSQL, MariaDB, MySQL and SQLite. A server has
  `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and the password, the Docker secret `db_password` or
  the variable `DB_PASSWORD` as the user chose (SEC-05); the URL is built from these parts, never
  as a text with the password in it. The first connection of a process refuses a server that is
  too old or another database than `DB_DIALECT` says.
# aquarium:end part database-servers
- Pool: `pool_size` connections per process, `max_overflow` on top for a moment, each checked
  before use. A child made by `fork` drops the inherited pool
  without closing the parent's connections, as SQLAlchemy asks.
- Not reachable: connecting is tried a few times (stamina), then the command fails with
  `ExternalDatabaseUnavailableError`, which names host and database, never user or password.
  The program goes on; only the commands that need the database fail.
- Transactions: `transaction()` gives one session per unit of work, committed at its end and
  rolled back on an error. There is no transaction shared with the SQLite files: a use case that
  writes to both writes its business data first, then the core.
- Tables of this version: before the first unit of work of a process, `ready` checks that the
  database holds every migration of this version and none it does not know (migration.py).
- Waiting: while a statement runs or a connection is made, a web worker's thread stands on its
  waiting board, so that the steward does not count its request as one that uses the CPU
  (platform/waiting_board.py).
- Capabilities: what the database can do follows from its dialect (`capabilities_of`); the
  migrations and the backup act on it, never on the dialect's name.
- A refused statement: its SQLSTATE or the database's own number tells whether a later attempt
  may pass (a lost connection, a serialization failure or deadlock, a lock, a statement timeout,
  a database short of resources); every other refusal is a `RefusedError`, and a job is not tried
  again (DAT-10).
"""

import os
import threading
import time
import weakref
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from app.kernel.databases import DatabaseCapabilities
from app.kernel.errors import AdapterError, AppError, ConfigError, RefusedError
from app.kernel.exit_codes import ExitCode
from app.kernel.settings import ExternalDbSettings
from app.platform import retries, waiting_board
from app.platform.gateways.relational_gateway import dialects
from app.platform.gateways.relational_gateway.dialects import capabilities_of

if TYPE_CHECKING:
    from sqlalchemy import (
        URL,  # aquarium:part database-servers
        Connection,
        Engine,
    )
    from sqlalchemy.orm import Session

# aquarium:begin part database-servers
SECRET = "db_password"  # noqa: S105 - the secret's name
POOL_RECYCLE_SECONDS = 30 * 60
CONNECT_TIMEOUT_SECONDS = 2  # one attempt to connect; a host that does not answer fails fast
# aquarium:end part database-servers
ATTEMPTS = 3
RETRY_SECONDS = 5.0  # all attempts together


class ExternalDatabaseUnavailableError(AdapterError):
    """The external database cannot be reached; the program goes on, only this command fails."""


class ExternalDatabaseMissingError(ConfigError):
    """The command needs the external database, but none is set up."""


class ExternalDatabaseOutdatedError(AppError):
    """The external database lacks migrations of this version; `migrate external` applies them."""

    exit_code = ExitCode.VERSION


class _ConnectFailed(Exception):  # noqa: N818 - a step of the retry, never shown on its own
    """One failed attempt to connect, named by the kind of error and its SQLSTATE only."""

    def __init__(self, error: Exception) -> None:
        original = getattr(error, "orig", None) or error
        super().__init__(
            f"{type(original).__name__} {getattr(original, 'sqlstate', None) or ''}".strip()
        )


def refusal(error: Exception, key: str, **params: object) -> AdapterError:
    """A statement the database refused, naming only its kind, never the server's message.

    Args:
        error: SQLAlchemy's error; the driver's is its `orig`.
        key: The message key.
        **params: Further values for the message.

    Returns:
        An `AdapterError` when a later attempt may pass (`dialects.may_pass`), otherwise a
        `RefusedError`.
    """
    original = getattr(error, "orig", None) or error
    passing = dialects.may_pass(original)
    kind = type(original).__name__
    return (AdapterError if passing else RefusedError)(key, **params, detail=kind)


@dataclass(frozen=True, slots=True)
class Check:
    """One probe of the connection.

    Attributes:
        reachable: A connection was made and answered.
        seconds: How long connecting and the answer took; `None` when it failed.
    """

    reachable: bool
    seconds: float | None


class ExternalDatabase:
    """The pool of this process and the sessions of the adapters.

    Args:
        settings: Where the database is.
        # aquarium:begin part database-servers
        password: Reads the Docker secret `db_password` or the variable `DB_PASSWORD`; `None`
            when neither is set.
        # aquarium:end part database-servers
        engine: Makes the engine instead of the settings, for tests (SQLite in memory).
        ready: Checks the tables before the first unit of work of this process and raises when
            they do not belong to this version; `None` checks nothing.
    """

    def __init__(
        self,
        settings: ExternalDbSettings,
        password: Callable[[], str | None],  # aquarium:part database-servers
        *,
        engine: Callable[[], Engine] | None = None,
        ready: Callable[[Connection], None] | None = None,
    ) -> None:
        self._settings = settings
        self._password = password  # aquarium:part database-servers
        self._make = engine or self._new_engine
        self._given = engine is not None
        self._dialect = settings.dialect.partition("+")[0]  # aquarium:part database-servers
        # aquarium:without database-servers self._dialect = "sqlite"
        self._server_known = False  # aquarium:part database-servers
        self._ready = ready
        self._checked = ready is None
        self._engine: Engine | None = None
        self._lock = threading.Lock()

    @property
    def settings(self) -> ExternalDbSettings:
        """Where the database is and how the program migrates it."""
        return self._settings

    @property
    def configured(self) -> bool:
        """Whether the program has an external database."""
        if self._settings.host:  # aquarium:part database-servers
            return True  # aquarium:part database-servers
        return self._given or self.file is not None

    @property
    def file(self) -> Path | None:
        """The SQLite file, or `None` when the database is none."""
        name = self._settings.name
        return Path(name) if self._dialect == "sqlite" else None  # aquarium:part database-servers
        # aquarium:without database-servers return Path(name) if name else None

    @property
    def shown(self) -> str:
        """The database and where it is, for messages; never the user or the password."""
        # aquarium:begin part database-servers
        if self.file is None:
            return f"{self._settings.name} on {self._settings.host}:{self._port()}"
        # aquarium:end part database-servers
        return str(self.file)

    @property
    def capabilities(self) -> DatabaseCapabilities:
        """What the database can do, by its dialect; known without connecting.

        An engine given instead of the settings (the tests' SQLite) tells its own dialect.
        """
        if self._given:
            return capabilities_of(self.engine().dialect.name)
        return capabilities_of(self._dialect)

    def require_place(self) -> None:
        """Refuses a SQLite file on a network or FUSE file system, at the start of the program.

        Raises:
            ConfigError: See `dialects.require_local`.
        """
        if self.file is not None and not self._given:
            dialects.require_local(self.file)

    def engine(self) -> Engine:
        """The engine of this process, made at the first call.

        Raises:
            ExternalDatabaseMissingError: No external database is set up.
            ConfigError: A part of the connection is missing.
        """
        with self._lock:
            if self._engine is None:
                if not self.configured:
                    raise ExternalDatabaseMissingError("external_db_missing")
                self.require_place()
                self._engine = self._make()
                _wait_outside(self._engine)
                _drop_after_fork(self)
            return self._engine

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        """One unit of work: committed at its end, rolled back on an error.

        Raises:
            ExternalDatabaseUnavailableError: The database cannot be reached, or the connection
                broke off.
            ExternalDatabaseOutdatedError: The tables lack migrations of this version.
            UnsupportedVersionError: The tables come from a newer version.
            AdapterError: `external_db_refused`, the database refused a statement; it names only
                the kind, since the server's message may quote a value (LOG-11).
        """
        from sqlalchemy.orm import Session  # noqa: PLC0415 - only with a database

        with self.connection() as connection, self.refusing():
            if not self._checked and self._ready is not None:
                self._ready(connection)
                connection.commit()  # the check's reading transaction ends before the work
                self._checked = True
            with Session(bind=connection) as session, session.begin():
                yield session

    @contextmanager
    def refusing(self) -> Iterator[None]:
        """Turns what the database refuses in the block into errors that name only its kind.

        Never with the cause: its traceback would quote the server's message (LOG-11).

        Raises:
            ExternalDatabaseUnavailableError: The connection broke off.
            AdapterError: `external_db_refused`, see `transaction`.
        """
        from sqlalchemy.exc import DBAPIError  # noqa: PLC0415 - only with a database

        try:
            yield
        except DBAPIError as error:
            if error.connection_invalidated:  # the connection broke off, not the statement
                raise self.unavailable() from None
            raise self.refused(error) from None

    @contextmanager
    def connection(self, *, retry: bool = True) -> Iterator[Connection]:
        """A connection of the pool, without the check of the tables, for the migrations.

        Args:
            retry: Try again for a few seconds when connecting fails; one attempt otherwise.

        Raises:
            ExternalDatabaseUnavailableError: The database cannot be reached.
        """
        connection = self._connect(attempts=ATTEMPTS if retry else 1)
        try:
            yield connection
        finally:
            connection.close()

    def check(self) -> Check:
        """Connects once, without trying again, and asks for an answer; never raises.

        A database the program cannot work with, such as an older server, counts as none.
        """
        from sqlalchemy.exc import SQLAlchemyError  # noqa: PLC0415 - only with a database

        start = time.monotonic()
        try:
            with self.engine().connect() as connection:
                dialects.require_server(connection)  # aquarium:part database-servers
                connection.exec_driver_sql("SELECT 1").close()
        except SQLAlchemyError, AppError, OSError:
            return Check(reachable=False, seconds=None)
        return Check(reachable=True, seconds=time.monotonic() - start)

    def close(self) -> None:
        """Closes every connection of the pool, for example at the end of a test or process."""
        with self._lock:
            if self._engine is not None:
                self._engine.dispose()
                self._engine = None
            self._checked = self._ready is None
            self._server_known = False  # aquarium:part database-servers

    def forget_inherited(self) -> None:
        """Drops the pool a child inherited by `fork`, leaving the parent's connections open."""
        engine = self._engine
        if engine is not None:
            engine.dispose(close=False)

    def _connect(self, attempts: int = ATTEMPTS) -> Connection:
        from sqlalchemy.exc import (  # noqa: PLC0415 - only with a database
            DBAPIError,
            InvalidRequestError,  # aquarium:part database-servers
        )

        engine = self.engine()

        def attempt() -> Connection:
            # The server's message names the user ("password authentication failed for user
            # ..."); neither the log of a retry nor a traceback may carry it (LOG-11).
            try:
                return engine.connect()
            except DBAPIError as error:
                raise _ConnectFailed(error) from None
            # aquarium:begin part database-servers
            except InvalidRequestError:
                if self._dialect != "mariadb":
                    raise
                # SQLAlchemy: a MySQL server where MariaDB is set
                raise ConfigError(
                    "external_db_other_server", expected="MariaDB", found="MySQL"
                ) from None
            # aquarium:end part database-servers

        connect = retries.retry(on=_ConnectFailed, attempts=attempts, timeout=RETRY_SECONDS)(
            attempt
        )
        try:
            with waiting_board.outside():  # connecting, the check of the pool and the tries
                connection = connect()
        except _ConnectFailed as failed:
            raise self.unavailable() from failed
        # aquarium:begin part database-servers
        if not self._server_known:
            try:
                dialects.require_server(connection)
            except ConfigError:
                connection.close()
                raise
            self._server_known = True
        # aquarium:end part database-servers
        return connection

    def refused(self, error: Exception) -> AdapterError:
        """The error of a refused statement, naming only its kind, never the server's message."""
        return refusal(error, "external_db_refused", database=self.shown)

    def unavailable(self) -> ExternalDatabaseUnavailableError:
        """The error of a database that cannot be reached, naming only where it is."""
        # aquarium:begin part database-servers
        if self.file is None:
            return ExternalDatabaseUnavailableError(
                "external_db_unavailable", database=self._settings.name, host=self._settings.host
            )
        # aquarium:end part database-servers
        return ExternalDatabaseUnavailableError("external_db_file_unavailable", file=self.shown)

    def _new_engine(self) -> Engine:
        from sqlalchemy import QueuePool, create_engine  # noqa: PLC0415 - only with a database

        settings = self._settings
        file = self.file  # aquarium:part database-servers
        # aquarium:without database-servers file = Path(settings.name)
        # One pool for every database. Values of statements stay out of error messages and so out
        # of the log (LOG-11).
        # aquarium:begin part database-servers
        if file is None:
            return create_engine(
                self._url(),
                pool_size=settings.pool_size,
                max_overflow=settings.max_overflow,
                pool_pre_ping=True,
                pool_recycle=POOL_RECYCLE_SECONDS,
                hide_parameters=True,
                # PostgreSQL's default, for MariaDB and MySQL too, whose own is another.
                isolation_level="READ COMMITTED",
                connect_args=dialects.connect_args(self._dialect, CONNECT_TIMEOUT_SECONDS),
            )
        # aquarium:end part database-servers
        return create_engine(
            "sqlite://",
            creator=lambda: dialects.open_sqlite(file),
            poolclass=QueuePool,
            pool_size=settings.pool_size,
            max_overflow=settings.max_overflow,
            hide_parameters=True,
        )

    # aquarium:begin part database-servers
    def _port(self) -> int | None:
        """The port as set, or the usual one of the database."""
        return self._settings.port or dialects.DATABASES[self._dialect].port

    def _url(self) -> URL:
        from sqlalchemy import URL  # noqa: PLC0415 - only with a database

        settings = self._settings
        missing = [
            variable
            for variable, value in (("DB_NAME", settings.name), ("DB_USER", settings.user))
            if not value
        ]
        if missing:
            raise ConfigError("external_db_incomplete", missing=", ".join(missing))
        return URL.create(
            settings.dialect,
            username=settings.user,
            password=self._password(),
            host=settings.host,
            port=self._port(),
            database=settings.name,
        )

    # aquarium:end part database-servers


def _wait_outside(engine: Engine) -> None:
    """Every statement of the engine waits outside the program, on the waiting board."""
    from sqlalchemy import event  # noqa: PLC0415 - only with a database

    event.listen(engine, "before_cursor_execute", lambda *_args: waiting_board.entered())
    event.listen(engine, "after_cursor_execute", lambda *_args: waiting_board.left())
    event.listen(engine, "handle_error", lambda *_args: waiting_board.left())


def _drop_after_fork(database: ExternalDatabase) -> None:
    """A child made by `fork` must not use the parent's connections (SQLAlchemy, "pooling")."""
    reference = weakref.ref(database)

    def after_in_child() -> None:
        alive = reference()
        if alive is not None:
            alive.forget_inherited()

    os.register_at_fork(after_in_child=after_in_child)
