"""The fake and the SQLite job store behave the same, as job table and as queue (QUA-09, DAT-10)."""

import itertools
import os
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

import pytest

from app.kernel.approval import Approval
from app.kernel.threads import ProgramThread
from app.modules.jobs import (
    ApprovalRequest,
    JobFailure,
    JobState,
    JobStore,
    QueueStore,
    Taken,
    Usage,
)
from app.modules.jobs.adapters.django_jobs import DjangoJobStore
from app.modules.jobs.domain.job import ItemResult, ItemState, JobRunningError
from app.platform import locks
from app.platform.config_files import ConfigFiles
from app.platform.orm import stored_datetime
from app.platform.sealed import Sealer
from databases import REGISTER, SEALER, core_database, live, on_its_database, written
from fakes.jobs import InMemoryJobStore


class Store(JobStore, QueueStore, Protocol):
    """One table, both ports."""


@pytest.fixture(params=["fake", "real"])
def make_store(request: pytest.FixtureRequest, tmp_path: Path) -> Callable[[], Store]:
    """Makes empty job tables of one kind, for example the one a restore brings back."""
    made = itertools.count()

    def make() -> Store:
        if request.param == "fake":
            return InMemoryJobStore()
        folder = tmp_path / f"store-{next(made)}"
        database = core_database(folder / "core.sqlite", folder)
        store = DjangoJobStore(
            ConfigFiles(tmp_path).below("locks"),
            lambda: datetime(2026, 10, 22, tzinfo=UTC),
            SEALER,
            REGISTER,
        )
        return on_its_database(store, database.path)

    return make


@pytest.fixture
def store(make_store: Callable[[], Store]) -> Store:
    return make_store()


_SEQ = itertools.count(1)


def _new(store: Store, task: str | None = "scan", **arguments: str | int | bool | None) -> int:
    """A new job; without arguments it gets one of its own, so that it is never merged."""
    command = f"run_{task}" if task else "backup"
    arguments = arguments or {"seq": next(_SEQ)}
    return store.enqueue(command, arguments, task=task, actor="anna", way="api", time_limit=60).job


def _taken(store: Store, job: int | None = None) -> Taken:
    taken = store.take(job)
    assert taken is not None
    return taken


def _release(store: Store, taken: Taken) -> None:
    """The job process ends: its lock is free."""
    if isinstance(store, InMemoryJobStore):
        store.release(taken.job.id)
    else:
        os.close(taken.lock)


def test_a_new_job_waits_in_the_queue(store: Store) -> None:
    job = _new(store, folder="/data", count=2, flag=True, none=None)
    assert store.arguments(job) == {"folder": "/data", "count": 2, "flag": True, "none": None}
    summary = store.summary(job)
    assert summary is not None
    assert (summary.command, summary.task, summary.counts.total) == ("run_scan", "scan", 0)
    assert (summary.state, summary.exit_code, store.listed(job)) == (JobState.QUEUED, None, False)
    queued = store.get(job)
    assert queued is not None
    assert (queued.actor, queued.way, queued.time_limit, queued.state) == (
        "anna",
        "api",
        60,
        JobState.QUEUED,
    )
    assert (store.summary(9), store.get(9)) == (None, None)


def test_a_taken_job_runs_as_long_as_its_lock_is_held(store: Store) -> None:
    job = _new(store)
    taken = _taken(store)
    assert (taken.job.id, taken.job.state) == (job, JobState.RUNNING)
    assert store.summary(job).state is JobState.RUNNING  # type: ignore[union-attr]  # the test made it, so it is there
    assert store.running() == (job,)
    assert store.interrupted() == ()
    _release(store, taken)
    assert store.summary(job).state is JobState.INTERRUPTED  # type: ignore[union-attr]  # the test made it, so it is there
    assert [found.id for found in store.interrupted()] == [job]
    assert store.running() == ()


def test_the_oldest_waiting_job_is_taken_first_and_only_once(store: Store) -> None:
    first, second = _new(store), _new(store)
    assert store.take(99) is None
    taken = _taken(store, second)
    assert taken.job.id == second
    assert store.take(second) is None
    again = _taken(store)
    assert again.job.id == first
    assert store.take() is None
    _release(store, taken)
    _release(store, again)


def test_a_held_job_is_left_for_the_next_round(store: Store) -> None:
    first, second = _new(store), _new(store)
    with store.hold(first) as held:  # for example during `undo job`
        assert held
        taken = _taken(store)
        assert taken.job.id == second
    _release(store, taken)
    _release(store, _taken(store, first))


def test_a_job_that_ended_keeps_its_result_or_error(store: Store) -> None:
    good, bad = _new(store, None), _new(store, None)
    _release(store, _taken(store, good))
    _release(store, _taken(store, bad))
    store.complete(good, status="finished", exit_code=0, result='{"name":"x"}')
    failure = JobFailure("backup_failed", {"detail": "disk full"}, 4, "E-1")
    store.complete(bad, status="finished", exit_code=4, error=failure)
    done, failed = store.get(good), store.get(bad)
    assert done is not None
    assert failed is not None
    assert (done.state, done.exit_code, done.result, done.error) == (
        JobState.FINISHED,
        0,
        '{"name":"x"}',
        None,
    )
    assert (failed.state, failed.result, failed.error) == (JobState.FAILED, None, failure)
    assert store.summary(bad).exit_code == 4  # type: ignore[union-attr]  # the test made it, so it is there


def test_a_job_finished_while_it_is_read_is_never_seen_interrupted_without_its_result(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its process stores its end, then lets go of the lock: between the row and the lock.

    A caller that waits for the job (`run` after its restart, DAT-11) would take it for ended
    without its result, exit 1.
    """
    if isinstance(store, InMemoryJobStore):
        pytest.skip("the fake reads the row and the lock in one step")
    job = _new(store, None)
    taken = _taken(store, job)
    held = locks.is_held

    def ends_meanwhile(path: Path) -> bool:
        monkeypatch.setattr(locks, "is_held", held)
        store.complete(job, status="finished", exit_code=0, result='{"name":"x"}')
        _release(store, taken)
        return held(path)

    monkeypatch.setattr(locks, "is_held", ends_meanwhile)
    found = store.get(job)
    assert found is not None
    assert (found.state, found.exit_code, found.result) == (JobState.FINISHED, 0, '{"name":"x"}')


def test_an_item_job_marked_finished_runs_until_its_process_stored_its_end(store: Store) -> None:
    """The runner marks it after its last item; the result and the exit code come after that."""
    job = _new(store)
    taken = _taken(store, job)
    store.set_status(job, "finished")
    found = store.get(job)
    assert found is not None
    assert (found.state, found.ended) == (JobState.RUNNING, False)
    store.complete(job, status="finished", exit_code=0, result='{"name":"x"}')
    _release(store, taken)
    found = store.get(job)
    assert found is not None
    assert (found.state, found.exit_code, found.result) == (JobState.FINISHED, 0, '{"name":"x"}')


def test_an_item_job_whose_process_stores_its_end_while_it_is_read_brings_its_result(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    if isinstance(store, InMemoryJobStore):
        pytest.skip("the fake reads the row and the lock in one step")
    job = _new(store)
    taken = _taken(store, job)
    store.set_status(job, "finished")
    held = locks.is_held

    def ends_meanwhile(path: Path) -> bool:
        monkeypatch.setattr(locks, "is_held", held)
        store.complete(job, status="finished", exit_code=0, result='{"name":"x"}')
        _release(store, taken)
        return held(path)

    monkeypatch.setattr(locks, "is_held", ends_meanwhile)
    found = store.get(job)
    assert found is not None
    assert (found.state, found.exit_code, found.result) == (JobState.FINISHED, 0, '{"name":"x"}')


def test_a_job_whose_process_ended_without_its_end_stays_interrupted(store: Store) -> None:
    job = _new(store, None)
    _release(store, _taken(store, job))
    found = store.get(job)
    assert found is not None
    assert (found.state, found.result) == (JobState.INTERRUPTED, None)
    assert store.summary(job).state is JobState.INTERRUPTED  # type: ignore[union-attr]  # the test made it, so it is there


def test_a_job_that_ended_is_queued_again_without_its_result(store: Store) -> None:
    job = _new(store)
    store.add_items(job, ["a", "b"], batch=10)
    (a, _), (b, _) = store.pending(job, 10)
    store.record(job, [ItemResult(a, "a", ItemState.DONE), ItemResult(b, "b", ItemState.FAILED)])
    _release(store, _taken(store))
    store.complete(job, status="finished", exit_code=1, result="{}")
    assert store.requeue(job, retry=False) == 0
    assert store.summary(job).counts.failed == 1  # type: ignore[union-attr]  # the test made it, so it is there
    found = store.get(job)
    assert found is not None
    assert (found.state, found.exit_code, found.result) == (JobState.QUEUED, None, None)
    _release(store, _taken(store))
    store.complete(job, status="finished", exit_code=1, result="{}")
    assert store.requeue(job, retry=True) == 1
    assert [item for _, item in store.pending(job, 10)] == ["b"]


def test_a_running_job_keeps_its_process_for_a_later_worker_process(store: Store) -> None:
    job = _new(store)
    assert store.left_behind() == ()
    taken = _taken(store)
    store.started(job, 4321, 1234)
    ((found, pid, parent),) = store.left_behind()
    assert (found.id, found.state, pid, parent) == (job, JobState.RUNNING, 4321, 1234)
    _release(store, taken)  # its process ended: nothing is left behind
    assert store.left_behind() == ()


def test_a_job_that_waits_or_runs_is_not_queued_again(store: Store) -> None:
    """A second `cont job`, checked under the write lock, never queues a running job again."""
    job = _new(store)
    with pytest.raises(JobRunningError):
        store.requeue(job, retry=False)
    taken = _taken(store)
    with pytest.raises(JobRunningError):
        store.requeue(job, retry=False)
    _release(store, taken)  # its process is gone: interrupted, and it may go back
    assert store.requeue(job, retry=False) == 0


def test_only_a_waiting_job_is_canceled(store: Store) -> None:
    waiting, running = _new(store), _new(store)
    taken = _taken(store, running)
    assert store.cancel(waiting)
    assert not store.cancel(running)
    assert store.summary(waiting).state is JobState.STOPPED  # type: ignore[union-attr]  # the test made it, so it is there
    assert store.summary(running).state is JobState.RUNNING  # type: ignore[union-attr]  # the test made it, so it is there
    _release(store, taken)


def test_what_the_executor_marks_never_undoes_a_finished_job(store: Store) -> None:
    finished, stopped, interrupted = _new(store), _new(store), _new(store)
    for job in (finished, stopped, interrupted):
        _release(store, _taken(store, job))
    store.complete(finished, status="finished", exit_code=0, result="{}")
    limit = JobFailure("job_time_limit", {"minutes": 1}, 130)
    for job in (finished, stopped):
        store.stopped(job, limit)
    store.complete(interrupted, status="stopped", exit_code=130, result="{}")
    store.interrupt(interrupted)
    store.interrupt(finished)
    assert [store.summary(job).state for job in (finished, stopped, interrupted)] == [  # type: ignore[union-attr]  # the test made it, so it is there
        JobState.FINISHED,
        JobState.STOPPED,
        JobState.INTERRUPTED,
    ]
    found = store.get(stopped)
    assert found is not None
    assert (found.error, found.exit_code) == (limit, 130)


def test_a_restored_job_table_gets_the_restore_back(make_store: Callable[[], Store]) -> None:
    now, backup = make_store(), make_store()
    _new(now)
    restore = _new(now, None)
    taken = _taken(now, restore)
    waiting = _new(backup)  # the job table of the backup's time, without the restore
    number = backup.restored(taken.job, exit_code=0, result='{"name":"b"}')
    assert number == restore
    found = backup.get(restore)
    assert found is not None
    assert (found.state, found.result) == (JobState.FINISHED, '{"name":"b"}')
    before = backup.get(waiting)
    assert before is not None
    assert before.state is JobState.STOPPED
    assert before.error == JobFailure("job_restored", {}, 130)
    _release(now, taken)


def test_a_restore_whose_number_is_taken_gets_a_new_one(store: Store) -> None:
    job = _new(store, None)
    taken = _taken(store, job)
    number = store.restored(taken.job, exit_code=0, result="{}")  # the backup had the number
    assert number != job
    assert store.get(number).state is JobState.FINISHED  # type: ignore[union-attr]  # the test made it, so it is there
    _release(store, taken)


def test_items_are_added_once_and_come_in_order(store: Store) -> None:
    job = _new(store, "t")
    assert store.add_items(job, ["b", "a", "c"], batch=2) == 3
    assert store.add_items(job, ["a", "d"], batch=2) == 1
    store.mark_listed(job)
    assert store.listed(job)
    pending = store.pending(job, 10)
    assert [item for _, item in pending] == ["b", "a", "c", "d"]
    assert [item for _, item in store.pending(job, 2, after=pending[1][0])] == ["c", "d"]


def test_results_are_recorded_and_failures_kept(store: Store) -> None:
    job = _new(store, "t")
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
    counts = store.summary(job).counts  # type: ignore[union-attr]  # the test made it, so it is there
    assert (counts.done, counts.skipped, counts.failed, counts.pending) == (1, 1, 2, 0)
    assert [(f.item, f.error, dict(f.params), f.error_id) for f in store.failures(job, 10)] == [
        ("c", "file_missing", {"path": "/c"}, None),
        ("d", "item_unexpected", {}, "E-1234"),
    ]
    assert store.failure_codes(job) == (1, 5)


def test_status_and_stop_requests(store: Store) -> None:
    job = _new(store, "t")
    store.request_stop(job)
    assert store.stop_requested(job)
    store.set_status(job, "stopped")
    assert not store.stop_requested(job)
    assert store.summary(job).state is JobState.STOPPED  # type: ignore[union-attr]  # the test made it, so it is there
    store.set_status(job, "finished")
    assert store.summary(job).state is JobState.FINISHED  # type: ignore[union-attr]  # the test made it, so it is there


def test_jobs_are_listed_newest_first(store: Store) -> None:
    first, second, third = (_new(store, "t") for _ in range(3))
    store.set_status(second, "finished")
    assert [job.id for job in store.jobs(None, None)] == [third, second, first]
    assert [job.id for job in store.jobs(JobState.QUEUED, 1)] == [third]
    assert [job.id for job in store.jobs(JobState.FINISHED, None)] == [second]


def test_jobs_are_listed_after_a_number_in_either_order(store: Store) -> None:
    first, second, third = (_new(store, "t") for _ in range(3))
    store.set_status(first, "stopped")
    assert [job.id for job in store.jobs(None, 1, after=third)] == [second]
    assert [job.id for job in store.jobs(None, None, oldest_first=True)] == [first, second, third]
    assert [job.id for job in store.jobs(None, None, after=first, oldest_first=True)] == [
        second,
        third,
    ]
    assert [job.id for job in store.jobs(JobState.STOPPED, None, after=second)] == [first]
    assert store.jobs(JobState.STOPPED, None, after=first) == ()


def test_jobs_are_listed_by_when_they_ended(store: Store) -> None:
    """The bars of the status page's chart lead to the jobs of one hour (UI-13)."""
    waiting, finished, stopped = (_new(store, None) for _ in range(3))
    store.complete(finished, status="finished", exit_code=0)
    assert store.cancel(stopped)
    day = datetime(2026, 10, 22, tzinfo=UTC)

    def ended(since: datetime | None, before: datetime | None) -> list[int]:
        return [job.id for job in store.jobs(None, None, ended=(since, before))]

    assert ended(day, day + timedelta(days=1)) == [stopped, finished]
    assert ended(day + timedelta(days=1), None) == []
    assert ended(None, day) == []
    assert waiting in [job.id for job in store.jobs(None, None)]
    # The same moments in another zone: the jobs ended at midnight UTC, 02:00 at +02:00.
    east = timezone(timedelta(hours=2))
    assert ended(datetime(2026, 10, 22, 1, 30, tzinfo=east), None) == [stopped, finished]
    assert ended(None, datetime(2026, 10, 22, 1, 0, tzinfo=east)) == []


def test_a_held_job_cannot_be_held_twice(store: Store) -> None:
    job = _new(store, "t")
    with store.hold(job) as first, store.hold(job) as second:
        assert (first, second) == (True, False)


def test_two_executors_never_take_the_same_job(tmp_path: Path) -> None:
    core_database(tmp_path / "core.sqlite", tmp_path)
    store = DjangoJobStore(
        ConfigFiles(tmp_path).below("locks"),
        lambda: datetime(2026, 10, 22, tzinfo=UTC),
        SEALER,
        REGISTER,
    )
    jobs = {store.enqueue("backup", {"n": n}, task=None, actor=None, way="cli", time_limit=None).job
            for n in range(40)}  # fmt: skip
    taken: list[list[Taken]] = [[], [], [], []]

    def executor(mine: list[Taken]) -> None:
        while (found := store.take()) is not None:
            mine.append(found)

    threads = [ProgramThread(target=executor, args=(mine,)) for mine in taken]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    numbers = [found.job.id for mine in taken for found in mine]
    assert sorted(numbers) == sorted(jobs)
    for found in (found for mine in taken for found in mine):
        os.close(found.lock)


PAST = datetime(2000, 1, 1, tzinfo=UTC)
FUTURE = datetime(2100, 1, 1, tzinfo=UTC)


def _queue(store: Store, command: str, actor: str | None, way: str, **arguments: int) -> int:
    return store.enqueue(command, arguments, task=None, actor=actor, way=way, time_limit=None).job


def test_an_identical_waiting_job_of_the_same_share_takes_the_call(store: Store) -> None:
    first = store.enqueue("backup", {"n": 1}, task=None, actor="anna", way="web", time_limit=None)
    again = store.enqueue("backup", {"n": 1}, task=None, actor="anna", way="api", time_limit=None)
    assert (first.merged, again.merged, again.job) == (False, True, first.job)
    others = [
        _queue(store, "backup", "ben", "web", n=1),
        _queue(store, "backup", None, "cli", n=1),
        _queue(store, "backup", None, "schedule", n=1),
        _queue(store, "backup", "anna", "web", n=2),
        _queue(store, "dump", "anna", "web", n=1),
    ]
    assert len({first.job, *others}) == 6
    _taken(store, first.job)
    assert _queue(store, "backup", "anna", "web", n=1) not in {first.job, *others}


def test_the_heads_are_the_first_waiting_job_of_each_share(store: Store) -> None:
    old = _queue(store, "backup", "anna", "web", n=1)
    urgent = store.enqueue(
        "dump", {}, task=None, actor="anna", way="web", time_limit=None, priority=50
    ).job
    ben = _queue(store, "backup", "ben", "web", n=1)
    started = _queue(store, "backup", "ben", "web", n=2)
    terminal = _queue(store, "backup", None, "cli", n=1)
    later = store.enqueue(
        "backup", {}, task=None, actor="carl", way="web", time_limit=None, due=FUTURE
    ).job
    assert started and later
    _release(store, _taken(store, ben))
    heads = {head.job.id: head for head in store.heads(PAST.replace(year=2050))}
    assert set(heads) == {urgent, started, terminal}
    assert heads[urgent].job.priority == 50
    assert heads[urgent].last_start is None
    assert heads[started].last_start is not None
    assert old not in heads


def test_a_retried_job_keeps_its_failed_attempt_and_waits_until_it_is_due(store: Store) -> None:
    job = _new(store, task=None)
    _release(store, _taken(store, job))
    store.retry(job, JobFailure("tool_failed", {"tool": "rsync"}, 4, "E-1"), FUTURE)
    found = store.get(job)
    assert found is not None
    assert (found.state, found.attempt, found.error) == (JobState.QUEUED, 2, None)
    assert store.take(job) is None
    assert store.heads(datetime(2050, 1, 1, tzinfo=UTC)) == ()
    (attempt,) = store.attempts(job)
    assert (attempt.attempt, attempt.failure) == (
        1,
        JobFailure("tool_failed", {"tool": "rsync"}, 4, "E-1"),
    )
    with pytest.raises(JobRunningError):  # it waits for its next attempt
        store.requeue(job, retry=False)
    store.complete(job, status="finished", exit_code=4)  # its last attempt failed too
    store.requeue(job, retry=False)
    assert store.get(job).attempt == 1  # type: ignore[union-attr]  # the test made it, so it is there
    assert store.take(job) is not None
    assert len(store.attempts(job)) == 1


def test_a_stop_asked_before_the_retry_stops_the_job_with_its_failure(store: Store) -> None:
    job = _new(store, task=None)
    taken = _taken(store, job)
    store.request_stop(job)
    failure = JobFailure("tool_failed", {"tool": "rsync"}, 4, "E-1")
    assert store.retry(job, failure, FUTURE) is False
    _release(store, taken)
    found = store.get(job)
    assert found is not None
    assert (found.state, found.error, found.attempt) == (JobState.STOPPED, failure, 1)
    assert store.attempts(job) == ()


def test_the_demand_of_a_command_comes_from_its_recent_runs(store: Store) -> None:
    assert store.demands(["backup"]) == {}
    for cpu in (2.0, 4.0, 6.0):
        job = _queue(store, "backup", None, "cli", n=int(cpu))
        store.record_usage(job, Usage(cpu_seconds=cpu, max_rss=int(cpu) * 1024, seconds=2.0))
    demand = store.demands(["backup", "dump"])
    assert list(demand) == ["backup"]
    assert (demand["backup"].cores, demand["backup"].memory) == (2.0, 6144)


def test_a_running_job_shows_what_it_uses_now_and_an_ended_one_its_average_and_peak(
    store: Store,
) -> None:
    """UI-13: the executor's measurement while the job runs; its usage once its process ended."""
    job = _new(store, None)
    store.record_load(job, 50.0, 2048)  # still queued: nothing to show
    assert _cpu_memory(store, job) == (None, None)
    taken = _taken(store, job)
    store.record_load(job, 150.0, 4096)
    assert _cpu_memory(store, job) == (150.0, 4096)
    store.record_usage(job, Usage(cpu_seconds=3.0, max_rss=8192, seconds=4.0))
    store.complete(job, status="finished", exit_code=0)
    _release(store, taken)
    assert _cpu_memory(store, job) == (75.0, 8192)


def _cpu_memory(store: Store, job: int) -> tuple[float | None, int | None]:
    summary = store.summary(job)
    assert summary is not None
    return summary.cpu, summary.memory


def test_jobs_interrupted_long_ago_go_like_ended_ones(tmp_path: Path) -> None:
    """DAT-17: an interrupted job nobody continued goes after `jobs.keep_days` from its last change;
    a job whose process holds its lock runs and stays, however old its last change is."""
    now = datetime(2026, 10, 29, tzinfo=UTC)
    database = core_database(tmp_path / "core.sqlite", tmp_path)
    store = DjangoJobStore(ConfigFiles(tmp_path).below("locks"), lambda: now, SEALER, REGISTER)
    interrupted, running, recent, newest = (_new(store, None) for _ in range(4))
    old = stored_datetime(now - timedelta(days=100))
    with written(database) as connection:
        connection.execute(
            "UPDATE job SET status = 'running', updated = ? WHERE id IN (?, ?)",
            (old, interrupted, running),
        )
        connection.execute("UPDATE job SET status = 'running' WHERE id = ?", (recent,))
    (tmp_path / "locks").mkdir(exist_ok=True)
    held = locks.take(tmp_path / "locks" / f"job-{running}.lock")
    assert held is not None
    try:
        assert store.prune(now - timedelta(days=90)) == 1
    finally:
        os.close(held)
    assert store.summary(interrupted) is None
    assert store.summary(running) is not None
    assert store.summary(recent) is not None  # interrupted, but not long enough
    assert store.summary(newest) is not None


def _store_with_ended_jobs(tmp_path: Path, number: int) -> tuple[DjangoJobStore, list[int]]:
    """A job store with a waiting job first and then `number` ended ones, the last the newest."""
    now = datetime(2026, 10, 29, tzinfo=UTC)
    database = core_database(tmp_path / "core.sqlite", tmp_path)
    store = DjangoJobStore(ConfigFiles(tmp_path).below("locks"), lambda: now, SEALER, REGISTER)
    waiting, *ended = (_new(store, None) for _ in range(number + 1))
    with written(database) as connection:
        connection.execute(
            "UPDATE job SET status = 'finished', ended = ? WHERE id != ?",
            (stored_datetime(now), waiting),
        )
    return store, [waiting, *ended]


def test_the_oldest_ended_jobs_beyond_the_number_go_and_waiting_ones_stay(tmp_path: Path) -> None:
    """DAT-17: `jobs.keep_max` bounds a flood of jobs inside the days the list keeps them."""
    store, (waiting, *ended) = _store_with_ended_jobs(tmp_path, 5)
    assert store.cap(10) == 0
    assert store.cap(5) == 0
    assert store.cap(3) == 2
    assert [store.summary(job) is not None for job in (waiting, *ended)] == [
        True,
        False,
        False,
        True,
        True,
        True,
    ]
    assert store.cap(3) == 0  # nothing more beyond the number
    assert store.cap(1) == 2
    assert store.summary(ended[-1]) is not None  # the newest job always stays
    assert store.summary(waiting) is not None


def test_a_job_whose_lock_is_held_stays_beyond_the_number(tmp_path: Path) -> None:
    store, (_waiting, first, second, *_rest) = _store_with_ended_jobs(tmp_path, 4)
    (tmp_path / "locks").mkdir(exist_ok=True)
    held = locks.take(tmp_path / "locks" / f"job-{first}.lock")
    assert held is not None
    removed: list[tuple[int, ...]] = []
    try:
        assert store.cap(2, removed.append) == 1  # of the two beyond, one is still held
    finally:
        os.close(held)
    assert removed == [(second,)]  # `removing` hears of the jobs that go, before they go
    assert store.summary(first) is not None
    assert store.summary(second) is None


# Jobs that wait for a person's approval (DAT-10).


def _asked(store: Store, *, hours: int = 1, needs_input: bool = False) -> tuple[int, str]:
    """A job that ran, asked its question and waits; its number and the question's ID."""
    job = _new(store, None)
    taken = _taken(store, job)
    request = ApprovalRequest.ask(
        "backup",
        {"file": "a.txt"},
        needs_input=needs_input,
        now=datetime(2026, 10, 22, tzinfo=UTC),
        valid_for=timedelta(hours=hours),
    )
    assert store.wait(job, request)
    _release(store, taken)
    return job, request.id


def _at(store: Store, moment: datetime) -> None:
    """Moves the store's clock."""
    if isinstance(store, InMemoryJobStore):
        store.now = moment
    else:
        real: Any = getattr(store, "_adapter", store)  # without the wrapper of `on_its_database`
        real._now = lambda: moment


@pytest.fixture
def waiting_store(store: Store) -> Store:
    _at(store, datetime(2026, 10, 22, tzinfo=UTC))
    return store


def test_a_job_that_asks_waits_without_a_process(waiting_store: Store) -> None:
    store = waiting_store
    job, request = _asked(store, needs_input=True)
    summary, queued = store.summary(job), store.get(job)
    assert summary is not None
    assert queued is not None
    assert summary.approval == queued.approval
    assert summary.approval == ApprovalRequest(
        request, "backup", {"file": "a.txt"}, True, datetime(2026, 10, 22, 1, tzinfo=UTC)
    )
    # the clients of the API know six states: it is one that is still to run (UI-18)
    assert (summary.state, summary.shown_state, summary.ended) == (JobState.QUEUED, "waiting", None)
    assert queued.settled(store.running())
    assert store.take(job) is None  # nothing runs it before the approval
    assert store.take() is None
    assert store.heads(datetime(2026, 10, 23, tzinfo=UTC)) == ()
    assert [found.id for found in store.jobs("waiting", None)] == [job]
    assert store.jobs(JobState.QUEUED, None) == ()
    assert store.interrupted() == ()


def test_an_approval_counts_for_one_run(waiting_store: Store) -> None:
    store = waiting_store
    job, request = _asked(store)
    assert store.approve(job, request, Approval("anna", "a.txt"))
    approved = store.summary(job)
    assert approved is not None
    assert (approved.state, approved.approval) == (JobState.QUEUED, None)
    _release(store, _taken(store, job))
    assert store.take_approval(job) == Approval("anna", "a.txt")
    assert store.take_approval(job) is None


def test_an_approval_without_an_input_or_from_the_terminal(waiting_store: Store) -> None:
    job, request = _asked(waiting_store)
    assert waiting_store.approve(job, request, Approval(None))
    assert waiting_store.take_approval(job) == Approval(None)


def test_of_two_decisions_exactly_one_wins(waiting_store: Store) -> None:
    store = waiting_store
    job, request = _asked(store)
    assert store.approve(job, request, Approval("anna"))
    assert not store.approve(job, request, Approval("ben"))
    assert not store.reject(job)
    assert store.take_approval(job) == Approval("anna")
    other, request = _asked(store)
    assert store.reject(other)
    assert not store.approve(other, request, Approval("anna"))
    assert not store.reject(other)
    rejected = store.get(other)
    assert rejected is not None
    assert (rejected.state, rejected.exit_code, rejected.approval) == (JobState.STOPPED, 130, None)
    assert rejected.error == JobFailure("job_rejected", {}, 130)


def test_an_approval_names_the_question_it_answers(waiting_store: Store) -> None:
    store = waiting_store
    job, first = _asked(store)
    assert store.approve(job, first, Approval("anna"))
    taken = _taken(store, job)
    again = ApprovalRequest.ask(
        "backup", {}, needs_input=False, now=datetime(2026, 10, 22, tzinfo=UTC),
        valid_for=timedelta(hours=1),
    )  # fmt: skip
    assert store.wait(job, again)
    _release(store, taken)
    assert first != again.id
    assert not store.approve(job, first, Approval("anna"))
    assert store.approve(job, again.id, Approval("anna"))


def test_an_approval_never_takes_back_a_stop(waiting_store: Store) -> None:
    """`stop job` marks the job first and takes it out of the queue then (DAT-10)."""
    job, request = _asked(waiting_store)
    waiting_store.request_stop(job)
    assert not waiting_store.approve(job, request, Approval("anna"))
    assert waiting_store.cancel(job)


def test_a_late_approval_is_refused_and_the_job_expires(waiting_store: Store) -> None:
    store = waiting_store
    short, request = _asked(store, hours=1)
    long, _ = _asked(store, hours=2)
    assert store.expire() == ()
    _at(store, datetime(2026, 10, 22, 1, tzinfo=UTC))
    assert not store.approve(short, request, Approval("anna"))
    assert store.expire() == (short,)
    assert store.expire() == ()
    late = store.get(short)
    assert late is not None
    assert late.error == JobFailure("job_approval_expired", {}, 130)
    assert (late.state, late.approval) == (JobState.STOPPED, None)
    assert [found.id for found in store.jobs("waiting", None)] == [long]


def test_a_waiting_job_is_stopped_but_never_continued(waiting_store: Store) -> None:
    store = waiting_store
    job, _ = _asked(store)
    with pytest.raises(JobRunningError) as raised:
        store.requeue(job, retry=False)
    assert raised.value.message_key == "job_waiting"
    assert store.cancel(job)
    stopped = store.get(job)
    assert stopped is not None
    assert (stopped.state, stopped.exit_code, stopped.approval) == (JobState.STOPPED, 130, None)
    store.requeue(job, retry=False)  # `cont job` runs it from its start: it asks again
    assert store.take_approval(job) is None


def test_a_job_that_goes_back_into_the_queue_forgets_an_approval_it_did_not_use(
    waiting_store: Store,
) -> None:
    store = waiting_store
    job, request = _asked(store)
    assert store.approve(job, request, Approval("anna", "a.txt"))
    _release(store, _taken(store, job))  # its process died before the command took the approval
    store.requeue(job, retry=False)
    assert store.take_approval(job) is None


def test_a_stop_comes_before_the_question(waiting_store: Store) -> None:
    store = waiting_store
    job = _new(store, None)
    taken = _taken(store, job)
    store.request_stop(job)
    request = ApprovalRequest.ask(
        "backup", {}, needs_input=False, now=datetime(2026, 10, 22, tzinfo=UTC),
        valid_for=timedelta(hours=1),
    )  # fmt: skip
    assert not store.wait(job, request)
    _release(store, taken)
    stopped = store.summary(job)
    assert stopped is not None
    assert (stopped.state, stopped.approval) == (JobState.STOPPED, None)


def test_a_shutdown_leaves_a_job_waiting_that_asked_just_before(waiting_store: Store) -> None:
    """The executor marks its jobs interrupted at the end; this one has no process to lose."""
    store = waiting_store
    job, request = _asked(store)
    store.interrupt(job)
    assert [found.id for found in store.jobs("waiting", None)] == [job]
    assert store.approve(job, request, Approval("anna"))
    store.interrupt(job)
    assert [found.id for found in store.jobs(JobState.QUEUED, None)] == [job]


def test_a_restore_stops_the_jobs_that_waited(waiting_store: Store) -> None:
    store = waiting_store
    job, request = _asked(store)
    restore = store.get(_new(store, None))
    assert restore is not None
    store.restored(restore, exit_code=0, result="{}")
    stopped = store.get(job)
    assert stopped is not None
    assert (stopped.state, stopped.approval) == (JobState.STOPPED, None)
    assert not store.approve(job, request, Approval("anna"))


def test_the_log_masks_the_input_once_the_run_takes_it(tmp_path: Path) -> None:
    core_database(tmp_path / "core.sqlite", tmp_path)
    now = datetime(2026, 10, 22, tzinfo=UTC)
    masked: list[str] = []
    store = DjangoJobStore(ConfigFiles(tmp_path).below("locks"), lambda: now, SEALER, masked.append)
    job, request = _asked(store)
    assert store.approve(job, request, Approval("anna", "a code"))
    assert masked == []  # not in the process that serves every user
    assert store.take_approval(job) == Approval("anna", "a code")
    assert masked == ["a code"]


def test_the_input_is_sealed_until_the_run_takes_it(tmp_path: Path) -> None:
    """SEC-05: a code a person enters stands in no database, and so in no backup, as plain text."""
    database = core_database(tmp_path / "core.sqlite", tmp_path)
    now = datetime(2026, 10, 22, tzinfo=UTC)
    store = DjangoJobStore(ConfigFiles(tmp_path).below("locks"), lambda: now, SEALER, REGISTER)
    job, request = _asked(store)
    assert store.approve(job, request, Approval("anna", "s3cr3t-code"))
    with closing(live(database.path)) as connection:
        (row,) = connection.execute("SELECT * FROM job WHERE id = ?", [job]).fetchall()
    assert b"s3cr3t-code" not in repr(tuple(row)).encode()
    other = Sealer(lambda: b"x" * 50, "job-input")  # a restore without the key
    lost = DjangoJobStore(ConfigFiles(tmp_path).below("locks"), lambda: now, other, REGISTER)
    assert lost.take_approval(job) is None  # the command asks again
