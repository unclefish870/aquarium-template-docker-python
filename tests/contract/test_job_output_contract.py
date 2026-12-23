"""Fake and real output store behave alike (QUA-09); the real one forgets in time (DAT-17)."""

import itertools
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.modules.jobs import JobNotFoundError, OutputStore
from app.modules.jobs.adapters.django_jobs import DjangoJobStore
from app.modules.jobs.adapters.django_output import DjangoJobOutput
from app.platform.config_files import ConfigFiles
from app.platform.database import Database
from app.platform.orm import stored_datetime
from databases import REGISTER, SEALER, core_database, live
from fakes.jobs import InMemoryJobOutput, InMemoryJobStore

NOW = datetime(2026, 10, 29, 12, tzinfo=UTC)

type Stores = tuple[InMemoryJobStore | DjangoJobStore, OutputStore]
_SEQ = itertools.count(1)


def _database(folder: Path) -> Database:
    database = core_database(folder / "core.sqlite", folder)
    return database


@pytest.fixture(params=["fake", "real"])
def make(request: pytest.FixtureRequest, tmp_path: Path) -> Callable[[int], Stores]:
    """Makes a job table and its output store; `kept` lines per job."""

    def made(kept: int = 10_000) -> Stores:
        if request.param == "fake":
            store = InMemoryJobStore()
            return store, InMemoryJobOutput(store, kept)
        _database(tmp_path)
        return DjangoJobStore(
            ConfigFiles(tmp_path).below("locks"), lambda: NOW, SEALER, REGISTER
        ), DjangoJobOutput(kept)

    return made


def _job(store: InMemoryJobStore | DjangoJobStore) -> int:
    """A new job; different arguments, so that no waiting job takes the call."""
    arguments = {"call": next(_SEQ)}
    return store.enqueue("dump", arguments, task=None, actor="anna", way="api", time_limit=None).job


def test_lines_come_back_in_order_after_a_number(make: Callable[[int], Stores]) -> None:
    store, output = make(10_000)
    first, second = _job(store), _job(store)
    output.append(first, [("stdout", "a"), ("stderr", "b")])
    output.append(second, [("stdout", "other job")])
    output.append(first, [("stdout", "c")])
    found = output.output(first)
    assert [(line.stream, line.text) for line in found.lines] == [
        ("stdout", "a"),
        ("stderr", "b"),
        ("stdout", "c"),
    ]
    assert found.last == found.lines[-1].id
    assert (found.dropped, found.removed) == (0, False)
    later = output.output(first, after=found.lines[0].id, limit=1)
    assert [line.text for line in later.lines] == ["b"]
    assert later.last == found.lines[1].id
    # Nothing new: the same `after` comes back, so the next call asks from there again.
    assert output.output(first, after=found.last) == type(found)((), found.last)


def test_a_job_keeps_its_newest_lines_and_counts_the_others(make: Callable[[int], Stores]) -> None:
    store, output = make(3)
    job = _job(store)
    output.append(job, [("stdout", str(number)) for number in range(4)])
    output.append(job, [("stdout", "4")])
    found = output.output(job)
    assert [line.text for line in found.lines] == ["2", "3", "4"]
    assert found.dropped == 2


def test_lines_of_a_job_that_is_gone_are_dropped(make: Callable[[int], Stores]) -> None:
    _store, output = make(10_000)
    output.append(9, [("stdout", "after a restore")])
    with pytest.raises(JobNotFoundError):
        output.output(9)


def test_the_output_of_jobs_that_ended_long_ago_goes_and_says_so(tmp_path: Path) -> None:
    database = _database(tmp_path)
    store = DjangoJobStore(ConfigFiles(tmp_path).below("locks"), lambda: NOW, SEALER, REGISTER)
    output = DjangoJobOutput()
    old, recent, running = _job(store), _job(store), _job(store)
    for job in (old, recent, running):
        output.append(job, [("stdout", f"line of {job}")])
    with closing(live(database.path)) as connection, connection:
        for job, days in ((old, 20), (recent, 5)):
            ended = stored_datetime(NOW - timedelta(days=days))
            connection.execute(
                "UPDATE job SET status = 'finished', ended = ? WHERE id = ?", (ended, job)
            )
        connection.execute("UPDATE job SET status = 'running' WHERE id = ?", (running,))
    assert output.prune(NOW - timedelta(days=14)) == 1
    gone = output.output(old)
    assert (gone.lines, gone.removed) == ((), True)
    assert [line.text for line in output.output(recent).lines] == [f"line of {recent}"]
    assert [line.text for line in output.output(running).lines] == [f"line of {running}"]
    assert output.prune(NOW - timedelta(days=14)) == 0  # marked once
    # The job itself stays for `jobs.keep_days`; its lines go no later than the job.
    assert store.summary(old) is not None
    store.prune(NOW)
    with closing(live(database.path)) as connection:
        left = connection.execute("SELECT count(*) FROM job_output WHERE job_id = ?", (recent,))
        assert left.fetchone() == (0,)
