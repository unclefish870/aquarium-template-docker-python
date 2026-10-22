"""The fake and the SQLite job store behave the same (QUA-09, jobs module)."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.modules.jobs import JobState, JobStore
from app.modules.jobs.adapters.sqlite_jobs import SqliteJobStore
from app.modules.jobs.domain.job import ItemResult, ItemState
from app.platform.database import Database
from conftest import ROOT
from fakes.jobs import InMemoryJobStore


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[JobStore]:
    if request.param == "fake":
        yield InMemoryJobStore()
        return
    database = Database(tmp_path / "user.sqlite", ROOT / "data" / "migrations" / "user", tmp_path)
    database.migrate()
    yield SqliteJobStore(database, tmp_path / "locks", lambda: datetime(2026, 10, 22, tzinfo=UTC))


def test_a_new_job_runs_without_items(store: JobStore) -> None:
    job = store.create("checksum", {"folder": "/data", "count": 2, "flag": True, "none": None})
    assert store.arguments(job) == {"folder": "/data", "count": 2, "flag": True, "none": None}
    summary = store.summary(job)
    assert summary is not None
    assert (summary.task, summary.counts.total, store.listed(job)) == ("checksum", 0, False)
    assert summary.state is JobState.INTERRUPTED  # nobody holds it
    with store.hold(job) as held:
        assert held
        assert store.summary(job).state is JobState.RUNNING  # type: ignore[union-attr]
        assert store.running() == (job,)
    assert store.summary(9) is None


def test_items_are_added_once_and_come_in_order(store: JobStore) -> None:
    job = store.create("t", {})
    assert store.add_items(job, ["b", "a", "c"], batch=2) == 3
    assert store.add_items(job, ["a", "d"], batch=2) == 1
    store.mark_listed(job)
    assert store.listed(job)
    pending = store.pending(job, 10)
    assert [item for _, item in pending] == ["b", "a", "c", "d"]
    assert [item for _, item in store.pending(job, 2, after=pending[1][0])] == ["c", "d"]


def test_results_are_recorded_and_failures_kept(store: JobStore) -> None:
    job = store.create("t", {})
    store.add_items(job, ["a", "b", "c", "d"], batch=10)
    (a, _), (b, _), (c, _), (d, _) = store.pending(job, 10)
    store.record(
        job,
        [
            ItemResult(a, "a", ItemState.DONE),
            ItemResult(b, "b", ItemState.SKIPPED),
            ItemResult(c, "c", ItemState.FAILED, "file_missing", {"path": "/c"}, 5),
            ItemResult(d, "d", ItemState.FAILED, "item_unexpected", {}, 1, "E-1234"),
        ],
    )
    counts = store.summary(job).counts  # type: ignore[union-attr]
    assert (counts.done, counts.skipped, counts.failed, counts.pending) == (1, 1, 2, 0)
    assert [(f.item, f.error, dict(f.params), f.error_id) for f in store.failures(job, 10)] == [
        ("c", "file_missing", {"path": "/c"}, None),
        ("d", "item_unexpected", {}, "E-1234"),
    ]
    assert store.failure_codes(job) == (1, 5)
    assert store.reset_failed(job) == 2
    assert [item for _, item in store.pending(job, 10)] == ["c", "d"]
    assert store.failure_codes(job) == ()


def test_status_and_stop_requests(store: JobStore) -> None:
    job = store.create("t", {})
    store.request_stop(job)
    assert store.stop_requested(job)
    store.set_status(job, "stopped")
    assert not store.stop_requested(job)
    assert store.summary(job).state is JobState.STOPPED  # type: ignore[union-attr]
    store.set_status(job, "finished")
    assert store.summary(job).state is JobState.FINISHED  # type: ignore[union-attr]


def test_jobs_are_listed_newest_first(store: JobStore) -> None:
    first, second, third = (store.create("t", {}) for _ in range(3))
    store.set_status(second, "finished")
    assert [job.id for job in store.jobs(None, None)] == [third, second, first]
    assert [job.id for job in store.jobs(JobState.INTERRUPTED, 1)] == [third]
    assert [job.id for job in store.jobs(JobState.FINISHED, None)] == [second]


def test_a_held_job_cannot_be_held_twice(store: JobStore) -> None:
    job = store.create("t", {})
    with store.hold(job) as first, store.hold(job) as second:
        assert (first, second) == (True, False)
