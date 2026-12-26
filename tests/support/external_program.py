"""The program with an external database, for the tests that run its commands (DAT-13, BAK-02)."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from sqlalchemy import URL, Engine, create_engine

from app.kernel.exit_codes import ExitCode
from app.platform.gateways.relational_gateway.connection import ExternalDatabase
from conftest import Run
from external_databases import new_database, variables

# aquarium:begin block example-db
# The example's table in the external database, the kept runs of `run checksum`.
INSERT_RUN = (
    "INSERT INTO checksum_run (job, folder, files, changed, failed, started, ended) VALUES "
    "(1, '{}', 3, 0, 0, '2026-12-12 08:00:00.000000', '2026-12-12 08:00:01.000000')"
)
RUN_FOLDERS = "SELECT folder FROM checksum_run"
# aquarium:end block example-db


@contextmanager
def database_environ(
    kind: str, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[dict[str, str]]:
    """A new database's place for the program; its pools are closed at the end.

    A process of the program ends with its command and so closes its connections; the commands of
    a test all run in the test's process.
    """
    opened: list[ExternalDatabase] = []
    engine = ExternalDatabase.engine

    def recorded(self: ExternalDatabase) -> Engine:
        opened.append(self)
        return engine(self)

    monkeypatch.setattr(ExternalDatabase, "engine", recorded)
    with new_database(kind, folder) as (settings, password):
        yield variables(settings, password)
        for database in opened:
            database.close()


def sql(environ: dict[str, str], *statements: str) -> list[tuple[object, ...]]:
    """Runs statements beside the program and returns the rows of the last."""
    # aquarium:begin part database-servers
    url = URL.create(
        environ["DB_DIALECT"],
        environ.get("DB_USER"),
        environ.get("DB_PASSWORD"),
        environ.get("DB_HOST"),
        int(environ["DB_PORT"]) if "DB_PORT" in environ else None,
        environ["DB_NAME"],
    )
    # aquarium:end part database-servers
    # aquarium:without database-servers url = URL.create("sqlite", database=environ["DB_NAME"])
    engine = create_engine(url)
    rows: list[tuple[object, ...]] = []
    try:
        with engine.connect() as connection, connection.begin():
            for statement in statements:
                result = connection.exec_driver_sql(statement)
                rows = [tuple(row) for row in result] if result.returns_rows else []
        return rows
    finally:
        engine.dispose()


def migrated(cli: Callable[..., Run], environ: dict[str, str]) -> None:
    """The tables are there: the command makes them where the start does not (DAT-13)."""
    assert cli("status", environ=environ).code == ExitCode.SUCCESS
    migrated = cli("migrate", "external", "--yes", environ=environ)
    assert migrated.code == ExitCode.SUCCESS, migrated.stderr


def backed_up(cli: Callable[..., Run], environ: dict[str, str]) -> str:
    """The name of a new backup with both parts."""
    made = cli("backup", environ=environ)
    assert made.code == ExitCode.SUCCESS, made.stderr
    assert "external database too:" in made.stdout
    return made.stdout.split()[1].rstrip(":")
