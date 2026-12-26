"""The migrations of the external database with Alembic (DAT-13, DAT-04).

One chain of revisions in `migrations/versions/` for the program's own database; a foreign
database is never migrated. Only forward: a revision has no way back. Where changes of tables
belong to a transaction, all pending revisions run in one, and a failed one takes the whole run
back.

# aquarium:begin part database-servers
- MariaDB and MySQL commit every change of a table at once: each revision is recorded as soon as
  it is done, and one that fails halfway leaves its first changes behind, so a revision for them
  changes one table. An administrator runs `migrate external`.
# aquarium:end part database-servers
- At the start: after the migrations of the SQLite files, guarded by the same update (a failed
  migration puts the SQLite files back too). Only where a failed run is taken back as a whole, and
  only with `external_db.migrate` at `start`; a lock lets one process migrate at a time
  (`dialects.migration_lock`). A database that is away or newer than this version does not stop the
  start: the status names it, and only the commands that need the database fail.
- The stamp `/config/external_db.revision` records the database and the revisions it was last
  found up to date with, so that a start costs nothing while nothing changed: no connection, no
  import of SQLAlchemy or Alembic.
- At the first unit of work of a process, `require_current` compares the tables once more; a
  database that lacks migrations fails with `external_db_outdated` (exit code 6) until
  `migrate external` or the next start applies them.
"""

import hashlib
import logging
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from app.kernel.errors import AppError, RefusedError, UnsupportedVersionError
from app.kernel.events import Event
from app.platform import retries  # aquarium:part database-servers
from app.platform.config_files import ConfigFiles
from app.platform.gateways.relational_gateway.connection import (
    RETRY_SECONDS,  # aquarium:part database-servers
    ExternalDatabase,
    ExternalDatabaseOutdatedError,
    ExternalDatabaseUnavailableError,
)
from app.platform.gateways.relational_gateway.dialects import (
    being_changed,  # aquarium:part database-servers
    kept_counters,
    migration_lock,
)

if TYPE_CHECKING:
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import Connection, MetaData

logger = logging.getLogger(__name__)

FOLDER = Path(__file__).with_name("migrations")
VERSIONS = FOLDER / "versions"
STAMP = "external_db.revision"
INTERRUPTED = "external_db_interrupted"
# Which revisions a new one gets: `0001`, `0002`, … in the order they were made.
FILE_TEMPLATE = "%%(rev)s_%%(slug)s"

type SchemaState = Literal["current", "outdated", "too_new"]


@dataclass(frozen=True, slots=True)
class Revision:
    """One migration of the external database.

    Attributes:
        id: The revision, for example `0001`.
        message: What it changes, the first line of its docstring.
    """

    id: str
    message: str


@dataclass(frozen=True, slots=True)
class Schema:
    """The tables of the database against the revisions of this version.

    Attributes:
        applied: The revisions the database records as its heads; none for a new database.
        pending: The revisions of this version the database lacks, oldest first.
        unknown: Revisions the database records that this version does not know.
    """

    applied: tuple[str, ...]
    pending: tuple[Revision, ...]
    unknown: tuple[str, ...]

    @property
    def state(self) -> SchemaState:
        """Up to date, lacking migrations, or from a newer version."""
        if self.unknown:
            return "too_new"
        return "outdated" if self.pending else "current"


def fingerprint(versions: Path = VERSIONS) -> str:
    """Names the revisions of this version without loading them: their files, sorted."""
    names = sorted(path.name for path in versions.glob("*.py") if path.name != "__init__.py")
    return hashlib.sha256("\n".join(names).encode()).hexdigest()[:16]


def alembic_config(versions: Path = VERSIONS, metadata: MetaData | None = None) -> Config:
    """Alembic's configuration, without a file: the environment and where the revisions are.

    Args:
        versions: The folder of the revisions; tests use their own.
        metadata: The models' tables, for a new revision made by autogenerate.
    """
    from alembic.config import Config  # noqa: PLC0415 - only with a database

    config = Config()
    config.set_main_option("script_location", str(FOLDER))
    config.set_main_option("version_locations", str(versions))
    config.set_main_option("path_separator", "os")
    config.set_main_option("file_template", FILE_TEMPLATE)
    config.attributes["metadata"] = metadata
    return config


def read_schema(connection: Connection, versions: Path = VERSIONS) -> Schema:
    """Compares the revisions the database records with those of this version."""
    from alembic.runtime.migration import MigrationContext  # noqa: PLC0415 - only with a database

    script = _script(versions)
    applied = tuple(MigrationContext.configure(connection).get_current_heads())
    every = list(script.walk_revisions())  # newest first
    known = {revision.revision for revision in every}
    unknown = tuple(revision for revision in applied if revision not in known)
    if unknown:
        return Schema(applied, (), unknown)
    done = (
        {revision.revision for revision in script.iterate_revisions(applied, "base")}
        if applied
        else set()
    )
    pending = tuple(
        Revision(revision.revision, (revision.doc or "").strip())
        for revision in reversed(every)
        if revision.revision not in done
    )
    return Schema(applied, pending, ())


def require_whole(connection: Connection, shown: str) -> None:
    """Refuses a database whose restore ended halfway (backup.py): only a restore helps.

    Args:
        connection: The connection to it.
        shown: The database and where it is, for the message.

    Raises:
        RefusedError: `external_db_interrupted`, with the backup to restore.
    """
    from app.platform.gateways.relational_gateway import replacing  # noqa: PLC0415 - SQLAlchemy

    safety = replacing.interrupted(connection)
    if safety is not None:
        raise RefusedError(INTERRUPTED, database=shown, backup=safety)


def unknown_revisions(revisions: Sequence[str], versions: Path = VERSIONS) -> tuple[str, ...]:
    """The revisions this version does not know, such as those of a newer version's backup."""
    known = {revision.revision for revision in _script(versions).walk_revisions()}
    return tuple(revision for revision in revisions if revision not in known)


def upgrade_on(connection: Connection, target: str, versions: Path = VERSIONS) -> None:
    """Runs the revisions up to `target`.

    Inside the transaction the connection has begun; where the database has none for it, each
    revision is committed with its record.
    """
    from alembic import command  # noqa: PLC0415 - only with a database

    config = alembic_config(versions)
    config.attributes["connection"] = connection
    logging.getLogger("alembic").setLevel(logging.WARNING)  # our events say it
    with kept_counters(connection):
        command.upgrade(config, target)


class ExternalMigrations:
    """Brings the external database to the revisions of this version.

    Args:
        database: The connection of this process.
        stamp: Where the database and its revisions are recorded once found up to date.
        files: The writer of the config volume, which holds the stamp.
        versions: The folder of the revisions; tests use their own.
    """

    def __init__(
        self,
        database: ExternalDatabase,
        *,
        stamp: Path,
        files: ConfigFiles,
        versions: Path = VERSIONS,
    ) -> None:
        self._database = database
        self._stamp = stamp
        self._files = files
        self._versions = versions

    @property
    def shown(self) -> str:
        """The database and where it is; never the user or the password."""
        return self._database.shown

    @property
    def automatic(self) -> bool:
        """Whether the start migrates: only where a failed migration's DDL is rolled back."""
        if self._database.settings.migrate != "start":
            return False
        return self._database.capabilities.transactional_ddl

    def schema(self, *, retry: bool = True) -> Schema:
        """Reads the revisions of the database.

        Raises:
            ExternalDatabaseMissingError: No external database is set up.
            ExternalDatabaseUnavailableError: It cannot be reached.
            RefusedError: `external_db_interrupted`, a restore of it ended halfway.
        """
        with self._database.connection(retry=retry) as connection, self._database.refusing():
            # aquarium:begin part database-servers
            @retries.retry(on=being_changed, attempts=10, timeout=RETRY_SECONDS)
            # aquarium:end part database-servers
            def read() -> Schema:
                connection.rollback()  # what an earlier try began
                require_whole(connection, self.shown)
                return read_schema(connection, self._versions)

            return read()

    def state(self) -> SchemaState | Literal["interrupted"] | None:
        """Whether the tables are current, with one attempt to connect; `None` when unknown.

        `interrupted` when a restore of the database ended halfway.
        """
        from sqlalchemy.exc import SQLAlchemyError  # noqa: PLC0415 - only with a database

        try:
            return self.schema(retry=False).state
        except (SQLAlchemyError, AppError, OSError) as error:
            if isinstance(error, AppError) and error.message_key == INTERRUPTED:
                return "interrupted"
            return None

    def pending(self) -> tuple[Revision, ...]:
        """The revisions `upgrade` would apply, for a dry run.

        Raises:
            UnsupportedVersionError: The database comes from a newer version.
        """
        schema = self.schema()
        self._refuse_newer(schema)
        return schema.pending

    def upgrade(self, before: Callable[[], object] | None = None) -> tuple[Revision, ...]:
        """Applies every pending revision, one process at a time.

        Args:
            before: Makes the backup first, when revisions are pending and the database holds
                tables of an earlier revision (DAT-04).

        Returns:
            The revisions applied, oldest first; none when the database was up to date.

        Raises:
            ExternalDatabaseUnavailableError: The database cannot be reached.
            UnsupportedVersionError: The database comes from a newer version.
        """
        schema = self.schema()
        self._refuse_newer(schema)
        if schema.pending and before is not None and schema.applied:
            before()
        applied: tuple[Revision, ...] = ()
        if schema.pending:
            applied = self._apply()
        self._write_stamp()
        return applied

    def at_start(self, before: Callable[[], object] | None) -> None:
        """The start's migration: quick while the stamp is current, never stopped by the database.

        Args:
            before: Makes the backup first, see `upgrade`.

        Raises:
            ConfigError: The database is a SQLite file on a network or FUSE file system.
            Exception: A revision failed; its transaction is rolled back, and the caller puts the
                SQLite files of an update back.
        """
        if not self._database.configured:
            return
        self._database.require_place()
        if not self.automatic or self._stamped():
            return
        try:
            self.upgrade(before)
        except ExternalDatabaseUnavailableError:
            self._not_migrated("unavailable")
        except UnsupportedVersionError:
            self._not_migrated("too_new")

    def require_current(self, connection: Connection) -> None:
        """Refuses tables that do not belong to this version, before the first unit of work.

        Raises:
            ExternalDatabaseOutdatedError: Migrations of this version are pending.
            RefusedError: `external_db_interrupted`, a restore of it ended halfway.
            UnsupportedVersionError: The database comes from a newer version.
        """
        require_whole(connection, self.shown)
        schema = read_schema(connection, self._versions)
        self._refuse_newer(schema)
        if schema.pending:
            self._files.remove(self._files.relative(self._stamp))  # the next start migrates
            raise ExternalDatabaseOutdatedError(
                "external_db_outdated", database=self._database.shown, pending=len(schema.pending)
            )

    def _apply(self) -> tuple[Revision, ...]:
        """Runs the pending revisions under the lock, in one transaction where one can hold them.

        Another process may have migrated or restored meanwhile: the revisions are read again once
        the lock is held.
        """
        whole = self._database.capabilities.transactional_ddl
        with (
            self._database.connection() as connection,
            self._database.refusing(),
            connection.begin() if whole else nullcontext(),
            migration_lock(connection),
        ):
            require_whole(connection, self.shown)
            schema = read_schema(connection, self._versions)
            self._refuse_newer(schema)
            if not whole:
                connection.commit()  # the reading transaction; Alembic begins one per revision
            if schema.pending:
                upgrade_on(connection, "heads", self._versions)
        for revision in schema.pending:
            logger.info(
                Event.MIGRATION_APPLIED,
                extra={"database": self._database.shown, "migration": revision.id},
            )
        return schema.pending

    def _not_migrated(self, reason: str) -> None:
        logger.warning(
            Event.EXTERNAL_DB_NOT_MIGRATED,
            extra={"database": self._database.shown, "reason": reason},
        )

    def _refuse_newer(self, schema: Schema) -> None:
        if schema.unknown:
            raise UnsupportedVersionError(
                "database_too_new",
                file=self._database.shown,
                migrations=", ".join(schema.unknown),
            )

    def _stamped(self) -> bool:
        try:
            return self._stamp.read_text(encoding="utf-8") == self._stamp_text()
        except OSError:
            return False

    def _write_stamp(self) -> None:
        relative = self._files.relative(self._stamp)
        self._files.write(relative, self._stamp_text().encode())

    def _stamp_text(self) -> str:
        return f"{self._database.shown}\n{fingerprint(self._versions)}\n"


def _script(versions: Path) -> ScriptDirectory:
    from alembic.script import ScriptDirectory  # noqa: PLC0415 - only with a database

    return ScriptDirectory.from_config(alembic_config(versions))


def model_modules(names: Sequence[str]) -> MetaData:
    """Imports the modules' model files and returns the tables they declare, for autogenerate."""
    import importlib  # noqa: PLC0415 - only for a new revision

    from app.platform.gateways.relational_gateway.model import Base  # noqa: PLC0415 - SQLAlchemy

    for name in names:
        importlib.import_module(name)
    return Base.metadata
