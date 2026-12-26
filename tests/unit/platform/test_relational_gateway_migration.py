"""The migrations of the external database (DAT-13, DAT-04): one transaction, the stamp, the start.

The revisions run on SQLite in memory with real transactions (`autocommit=False`), so that a
failed revision rolls back its DDL.
"""

import logging
from collections.abc import Callable, Iterator
from pathlib import Path

import pymysql  # aquarium:part database-servers
import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import (
    Column,
    Connection,  # aquarium:part database-servers
    Engine,
    Integer,
    MetaData,
    StaticPool,
    String,
    Table,
    create_engine,
    event,
    inspect,
    text,
)
from sqlalchemy.exc import OperationalError  # aquarium:part database-servers

import external_migration
from app.bootstrap import EXTERNAL_MODELS
from app.kernel.errors import (
    RefusedError,  # aquarium:part database-servers
    UnsupportedVersionError,
)
from app.kernel.events import Event
from app.kernel.settings import ExternalDbSettings
from app.modules.system import MigrateExternal
from app.modules.system.adapters.external_db_migrations import ExternalDatabaseSchema
from app.modules.system.adapters.external_db_status import ExternalDatabaseConnection
from app.platform.config_files import ConfigFiles
from app.platform.gateways.relational_gateway import migration  # aquarium:part database-servers
from app.platform.gateways.relational_gateway.connection import (
    ExternalDatabase,
    ExternalDatabaseOutdatedError,
    ExternalDatabaseUnavailableError,
)
from app.platform.gateways.relational_gateway.dialects import prepare_sqlite
from app.platform.gateways.relational_gateway.migration import (
    STAMP,
    VERSIONS,
    ExternalMigrations,
    Schema,
    fingerprint,
    model_modules,
)

SETTINGS = ExternalDbSettings(
    host="db",  # aquarium:part database-servers
    port=5432,  # aquarium:part database-servers
    name="aquarium",
    user="app",  # aquarium:part database-servers
    dialect="postgresql+psycopg",  # aquarium:part database-servers
    migrate="start",
    pool_size=2,
    max_overflow=1,
)

SHOWN = "aquarium on db:5432"  # aquarium:part database-servers
# aquarium:without database-servers SHOWN = "aquarium"

FIRST = '''"""Runs of the checksum."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Adds the table of the runs."""
    op.create_table("runs", sa.Column("id", sa.Integer, primary_key=True))
'''
SECOND = '''"""The folder of a run."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Adds the folder."""
    op.add_column("runs", sa.Column("folder", sa.String(200)))
'''
AMOUNTS = '''"""Amounts of money, as a project keeps them."""

import sqlalchemy as sa
from alembic import op

from app.platform.gateways.relational_gateway import types

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Adds the table of the amounts."""
    op.create_table(
        "amounts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("amount", types.Exact(14, 2), nullable=False),
    )
'''
BROKEN = '''"""A revision that fails halfway."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Adds a table, then fails."""
    op.create_table("half", sa.Column("id", sa.Integer, primary_key=True))
    raise RuntimeError("broken revision")
'''


def _engine() -> Engine:
    """SQLite in memory, one connection, with transactions that also hold DDL.

    Prepared as the gateway prepares a SQLite file: a column of `Exact` names its collation.
    """
    engine = create_engine(
        "sqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False, "autocommit": False},
    )
    event.listen(engine, "connect", lambda connection, _record: prepare_sqlite(connection))
    return engine


class Gateway:
    """The connection and its migrations on SQLite in memory, with revisions of the test."""

    def __init__(self, tmp_path: Path, *, settings: ExternalDbSettings = SETTINGS) -> None:
        self.versions = tmp_path / "versions"
        self.versions.mkdir(parents=True)
        self.config = tmp_path / "config"
        self.config.mkdir()
        self.connects = 0  # connections taken from the pool
        self.ready_calls = 0
        engine = _engine()

        def checked_out(*_: object) -> None:
            self.connects += 1

        event.listen(engine, "checkout", checked_out)

        def make() -> Engine:
            return engine

        def ready(connection: object) -> None:
            self.ready_calls += 1
            self.migrations.require_current(connection)  # type: ignore[arg-type]  # a SQLAlchemy connection, as the gateway hands it

        self.database = ExternalDatabase(
            settings,
            lambda: None,  # aquarium:part database-servers
            engine=make,
            ready=ready,
        )
        self.files = ConfigFiles(self.config, reserve=0)
        self.migrations = ExternalMigrations(
            self.database, stamp=self.config / STAMP, files=self.files, versions=self.versions
        )

    def add(self, name: str, source: str) -> None:
        (self.versions / name).write_text(source, encoding="utf-8")

    def tables(self) -> set[str]:
        with self.database.connection() as connection:
            return set(inspect(connection).get_table_names())

    @property
    def stamp(self) -> Path:
        return self.config / STAMP


@pytest.fixture
def gateway(tmp_path: Path) -> Iterator[Gateway]:
    made = Gateway(tmp_path)
    yield made
    made.database.close()


def _backups() -> tuple[list[str], Callable[[], object]]:
    made: list[str] = []
    return made, lambda: made.append("backup")


def test_the_shipped_chain_builds_a_new_database_with_the_tables_of_the_models(
    gateway: Gateway,
) -> None:
    """Every revision of this version runs, in order; then nothing differs from the models."""
    shipped = ExternalMigrations(gateway.database, stamp=gateway.stamp, files=gateway.files)
    numbered = sorted(path.name[:4] for path in VERSIONS.glob("[0-9][0-9][0-9][0-9]_*.py"))
    assert [revision.id for revision in shipped.upgrade()] == numbered
    assert shipped.schema().state == "current"
    assert shipped.upgrade() == ()
    with gateway.database.connection() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        assert compare_metadata(context, model_modules(EXTERNAL_MODELS)) == []


def test_a_revision_with_a_column_of_exact_runs_on_sqlite_as_the_gateway_prepares_it(
    gateway: Gateway,
) -> None:
    """A project's column of `Exact` names a collation that only a prepared SQLite knows."""
    gateway.add("0001_amounts.py", AMOUNTS)
    assert [revision.id for revision in gateway.migrations.upgrade()] == ["0001"]
    assert "amounts" in gateway.tables()


def test_a_new_database_gets_every_revision_without_a_backup(
    gateway: Gateway, caplog: pytest.LogCaptureFixture
) -> None:
    gateway.add("0001_runs.py", FIRST)
    gateway.add("0002_folder.py", SECOND)
    schema = gateway.migrations.schema()
    assert (schema.state, schema.applied) == ("outdated", ())
    assert [(r.id, r.message) for r in schema.pending] == [
        ("0001", "Runs of the checksum."),
        ("0002", "The folder of a run."),
    ]
    backups, before = _backups()
    with caplog.at_level(logging.INFO):
        applied = gateway.migrations.upgrade(before)
    assert [revision.id for revision in applied] == ["0001", "0002"]
    assert backups == []  # nothing to lose yet
    assert {"runs", "alembic_version"} <= gateway.tables()
    assert gateway.migrations.schema().state == "current"
    events = [r for r in caplog.records if r.msg == Event.MIGRATION_APPLIED]
    assert [(r.database, r.migration) for r in events] == [  # type: ignore[attr-defined]  # a field the log event adds
        (SHOWN, "0001"),
        (SHOWN, "0002"),
    ]
    assert gateway.stamp.read_text(encoding="utf-8") == (
        f"{SHOWN}\n{fingerprint(gateway.versions)}\n"
    )


def test_a_database_with_tables_is_backed_up_first_and_a_dry_run_changes_nothing(
    gateway: Gateway,
) -> None:
    gateway.add("0001_runs.py", FIRST)
    gateway.migrations.upgrade()
    gateway.add("0002_folder.py", SECOND)
    backups, before = _backups()
    report = MigrateExternal(ExternalDatabaseSchema(gateway.migrations, before))(dry_run=True)
    assert (report.applied, [s.revision for s in report.revisions]) == (False, ["0002"])
    assert gateway.migrations.schema().state == "outdated"
    assert backups == []
    report = MigrateExternal(ExternalDatabaseSchema(gateway.migrations, before))()
    assert (report.applied, [s.revision for s in report.revisions]) == (True, ["0002"])
    assert report.database == SHOWN
    assert backups == ["backup"]
    assert MigrateExternal(ExternalDatabaseSchema(gateway.migrations, before))().revisions == ()


def test_a_failed_revision_rolls_back_every_revision_of_the_run(gateway: Gateway) -> None:
    gateway.add("0001_runs.py", FIRST)
    gateway.add("0002_broken.py", BROKEN)
    with pytest.raises(RuntimeError, match="broken revision"):
        gateway.migrations.upgrade()
    assert gateway.tables() == set()  # neither 0001 nor the half of 0002
    assert not gateway.stamp.exists()


def test_a_database_from_a_newer_version_is_refused(gateway: Gateway) -> None:
    gateway.add("0001_runs.py", FIRST)
    gateway.migrations.upgrade()
    with gateway.database.connection() as connection, connection.begin():
        connection.execute(text("UPDATE alembic_version SET version_num = 'f00d'"))
    assert gateway.migrations.schema().state == "too_new"
    for call in (gateway.migrations.upgrade, gateway.migrations.pending):
        with pytest.raises(UnsupportedVersionError) as raised:
            call()
        assert raised.value.message_key == "database_too_new"
        assert raised.value.exit_code == 6
        assert raised.value.params == {"file": SHOWN, "migrations": "f00d"}
    with pytest.raises(UnsupportedVersionError), gateway.database.transaction():
        pass


def test_a_process_refuses_tables_that_lack_migrations_and_checks_once(gateway: Gateway) -> None:
    gateway.add("0001_runs.py", FIRST)
    gateway.files.write(gateway.files.relative(gateway.stamp), b"stale\n")
    with pytest.raises(ExternalDatabaseOutdatedError) as raised, gateway.database.transaction():
        pass
    assert (raised.value.message_key, raised.value.exit_code) == ("external_db_outdated", 6)
    assert raised.value.params == {"database": SHOWN, "pending": 1}
    assert not gateway.stamp.exists()  # so that the next start migrates
    gateway.migrations.upgrade()
    calls = gateway.ready_calls
    for _ in range(3):
        with gateway.database.transaction() as session:
            session.execute(text("INSERT INTO runs DEFAULT VALUES"))
    assert gateway.ready_calls == calls + 1


def test_the_start_migrates_once_and_then_costs_nothing(gateway: Gateway) -> None:
    gateway.add("0001_runs.py", FIRST)
    backups, before = _backups()
    gateway.migrations.at_start(before)
    assert "runs" in gateway.tables()
    connects = gateway.connects
    gateway.migrations.at_start(before)  # the stamp is current: no connection at all
    assert gateway.connects == connects
    gateway.add("0002_folder.py", SECOND)  # a new revision changes the fingerprint
    gateway.migrations.at_start(before)
    assert gateway.connects > connects
    assert backups == ["backup"]
    assert gateway.migrations.schema().state == "current"


def test_the_start_leaves_a_database_that_is_away_or_newer_and_goes_on(
    gateway: Gateway, caplog: pytest.LogCaptureFixture
) -> None:
    gateway.add("0001_runs.py", FIRST)
    gateway.migrations.upgrade()
    with gateway.database.connection() as connection, connection.begin():
        connection.execute(text("UPDATE alembic_version SET version_num = 'f00d'"))
    gateway.stamp.unlink()
    with caplog.at_level(logging.WARNING):
        gateway.migrations.at_start(None)
    away = ExternalDatabaseUnavailableError("external_db_unavailable")

    def unreachable(*, retry: bool = True) -> Schema:  # noqa: ARG001 - the signature of `schema`
        raise away

    gateway.migrations.schema = unreachable  # type: ignore[method-assign]  # the test replaces the method
    with caplog.at_level(logging.WARNING):
        gateway.migrations.at_start(None)
    warnings = [r for r in caplog.records if r.msg == Event.EXTERNAL_DB_NOT_MIGRATED]
    assert [r.reason for r in warnings] == ["too_new", "unavailable"]  # type: ignore[attr-defined]  # a field the log event adds
    assert not gateway.stamp.exists()


def test_a_failed_revision_at_the_start_fails_the_start(gateway: Gateway) -> None:
    gateway.add("0001_runs.py", FIRST)
    gateway.add("0002_broken.py", BROKEN)
    with pytest.raises(RuntimeError, match="broken revision"):
        gateway.migrations.at_start(None)


# aquarium:begin part database-servers
@pytest.mark.parametrize(("number", "passes"), [(1684, True), (1412, True), (1146, False)])
def test_a_table_another_process_just_creates_is_read_again(
    gateway: Gateway, monkeypatch: pytest.MonkeyPatch, number: int, *, passes: bool
) -> None:
    """MariaDB and MySQL refuse to describe a table while a migration creates it (DAT-13)."""
    reads: list[int] = []
    real = migration.read_schema

    def refused_once(connection: Connection, versions: Path) -> migration.Schema:
        reads.append(1)
        if len(reads) == 1:
            changing = pymysql.err.OperationalError(number, "names the table")
            raise OperationalError("DESCRIBE alembic_version", {}, changing)
        return real(connection, versions)

    gateway.add("0001_runs.py", FIRST)
    monkeypatch.setattr(migration, "read_schema", refused_once)
    if passes:
        assert gateway.migrations.schema().state == "outdated"
    else:
        with pytest.raises(RefusedError, match="external_db_refused"):
            gateway.migrations.schema()
    assert len(reads) == (2 if passes else 1)


# aquarium:end part database-servers


def test_the_start_leaves_the_database_to_the_command_and_needs_one(tmp_path: Path) -> None:
    by_command = Gateway(tmp_path / "command", settings=_with(migrate="command"))
    by_command.add("0001_runs.py", FIRST)
    assert not by_command.migrations.automatic
    by_command.migrations.at_start(None)
    assert by_command.connects == 0
    assert by_command.migrations.schema().state == "outdated"  # until `migrate external`
    by_command.database.close()
    none = ExternalDatabase(
        _with(host=""),  # aquarium:part database-servers
        # aquarium:without database-servers _with(name=""),
        lambda: pytest.fail("the secret is read"),  # aquarium:part database-servers
    )
    files = ConfigFiles(tmp_path, reserve=0)
    ExternalMigrations(none, stamp=tmp_path / STAMP, files=files).at_start(None)
    assert not (tmp_path / STAMP).exists()


def _with(**changes: str) -> ExternalDbSettings:
    values = {
        "host": SETTINGS.host,  # aquarium:part database-servers
        "port": SETTINGS.port,  # aquarium:part database-servers
        "name": SETTINGS.name,
        "user": SETTINGS.user,  # aquarium:part database-servers
        "dialect": SETTINGS.dialect,  # aquarium:part database-servers
        "migrate": SETTINGS.migrate,
        "pool_size": SETTINGS.pool_size,
        "max_overflow": SETTINGS.max_overflow,
    }
    return ExternalDbSettings(**{**values, **changes})  # type: ignore[arg-type]  # keyword arguments from a dict


def test_the_status_names_tables_that_lack_migrations(gateway: Gateway) -> None:
    status = ExternalDatabaseConnection(gateway.database, gateway.migrations)
    assert status.status().migrations == "current"
    gateway.add("0001_runs.py", FIRST)
    assert status.status().migrations == "outdated"


def test_the_fingerprint_follows_the_revision_files(tmp_path: Path) -> None:
    empty = fingerprint(tmp_path)
    (tmp_path / "__init__.py").write_text("", encoding="utf-8")
    assert fingerprint(tmp_path) == empty
    (tmp_path / "0001_runs.py").write_text(FIRST, encoding="utf-8")
    assert fingerprint(tmp_path) != empty


@pytest.mark.texts
def test_a_new_revision_holds_what_the_models_add(tmp_path: Path) -> None:
    versions = tmp_path / "versions"
    versions.mkdir()
    metadata = MetaData()
    Table("runs", metadata, Column("id", Integer, primary_key=True), Column("folder", String(200)))
    first = external_migration.new("Runs of the checksum", None, metadata, versions)
    assert first.name == "0001_runs_of_the_checksum.py"
    source = first.read_text(encoding="utf-8")
    assert 'revision = "0001"' in source
    assert "down_revision = None" in source
    assert 'op.create_table(\n        "runs"' in source
    assert "def downgrade" not in source
    second = external_migration.new("Nothing new", None, metadata, versions)
    assert second.name == "0002_nothing_new.py"
    later = second.read_text(encoding="utf-8")
    assert 'down_revision = "0001"' in later
    assert "import sqlalchemy" not in later  # an empty revision imports nothing it does not use
