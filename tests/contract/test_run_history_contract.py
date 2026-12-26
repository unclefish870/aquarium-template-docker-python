"""The fake and the SQLAlchemy run history behave the same (QUA-09, DAT-13).

The real one runs on SQLite in memory, built by the shipped revisions, so that the revision and
the model are checked with it.
"""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import Engine, StaticPool, create_engine, inspect

from app.kernel.settings import ExternalDbSettings
from app.modules.example import ChecksumRun, RunHistory
from app.modules.example.adapters.sql_run_history import SqlRunHistory
from app.platform.config_files import ConfigFiles
from app.platform.gateways.relational_gateway.connection import (
    ExternalDatabase,
    ExternalDatabaseMissingError,
)
from app.platform.gateways.relational_gateway.migration import STAMP, ExternalMigrations
from fakes.external_tables import InMemoryRunHistory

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
START = datetime(2026, 11, 9, 8, 0, 30, 123456, tzinfo=UTC)


def _memory() -> Engine:
    return create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )


def _migrated(tmp_path: Path) -> ExternalDatabase:
    """The external database with the program's revisions, checked before its first unit."""
    engine = _memory()

    def ready(connection: object) -> None:
        migrations.require_current(connection)  # type: ignore[arg-type]  # a SQLAlchemy connection, as the gateway hands it

    database = ExternalDatabase(
        SETTINGS,
        lambda: None,  # aquarium:part database-servers
        engine=lambda: engine,
        ready=ready,
    )
    files = ConfigFiles(tmp_path, reserve=0)
    migrations = ExternalMigrations(database, stamp=tmp_path / STAMP, files=files)
    migrations.upgrade()
    return database


@pytest.fixture(params=["fake", "real"])
def history(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[RunHistory]:
    if request.param == "fake":
        yield InMemoryRunHistory()
        return
    database = _migrated(tmp_path)
    yield SqlRunHistory(database)
    database.close()


def _run(job: int, account: str | None = "anna") -> ChecksumRun:
    return ChecksumRun(0, job, "/data/files/a", 5, 3, 1, START, START + timedelta(1), account)


def test_a_kept_run_gets_its_number_and_comes_back_as_given(history: RunHistory) -> None:
    kept = history.record(_run(7))
    assert kept.id > 0
    assert history.page(None) == (replace(_run(7), id=kept.id),)
    assert history.record(_run(8, None)).account is None


def test_the_runs_are_listed_newest_first_in_pages(history: RunHistory) -> None:
    numbers = [history.record(_run(job)).id for job in (1, 2, 3)]
    assert [run.job for run in history.page(None)] == [3, 2, 1]
    assert [run.job for run in history.page(2)] == [3, 2]
    assert [run.job for run in history.page(2, numbers[1])] == [1]
    assert history.page(None, numbers[0]) == ()


def test_a_time_in_another_zone_comes_back_as_the_same_moment_in_utc(history: RunHistory) -> None:
    there = START.astimezone(timezone(timedelta(hours=-5)))
    history.record(ChecksumRun(0, 1, "/data/a", 0, 0, 0, there, there, None))
    (kept,) = history.page(None)
    assert kept.started == START
    assert kept.started.tzinfo == UTC


def test_without_an_external_database_nothing_is_kept_and_the_list_says_so() -> None:
    silent = ExternalDatabase(replace(SETTINGS, host=""), lambda: pytest.fail("the secret is read"))
    history = SqlRunHistory(silent)
    assert history.record(_run(7)) == _run(7)
    assert history.forget_account("anna") == 0
    with pytest.raises(ExternalDatabaseMissingError):
        history.page(None)


def test_forgetting_an_account_clears_only_that_accounts_runs(history: RunHistory) -> None:
    """DAT-03: deleting an account clears its name on kept runs in the external database."""
    history.record(_run(1, "anna"))
    history.record(_run(2, "ben"))
    history.record(_run(3, "anna"))
    history.record(_run(4, None))
    assert history.forget_account("anna") == 2
    assert history.forget_account("anna") == 0
    accounts_by_job = {run.job: run.account for run in history.page(None)}
    assert accounts_by_job == {1: None, 2: "ben", 3: None, 4: None}


def test_the_table_is_the_one_its_revision_builds(tmp_path: Path) -> None:
    database = _migrated(tmp_path)
    with database.connection() as connection:
        columns = {c["name"] for c in inspect(connection).get_columns("checksum_run")}
    database.close()
    assert columns == {
        "id", "job", "folder", "files", "changed", "failed", "started", "ended", "account"
    }  # fmt: skip
