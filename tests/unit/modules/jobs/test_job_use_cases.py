"""The job commands against fakes (jobs module, DAT-10)."""

from pathlib import Path

import pytest

from app.kernel.errors import DomainError, ToolExecutionError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.modules.jobs import (
    JobNotFoundError,
    JobNotRunningError,
    JobRunner,
    JobRunningError,
    JobState,
    ListJobs,
    ResumeJob,
    RunJob,
    SequentialWorkers,
    ShowJob,
    StopJob,
)
from conftest import logged
from fakes.jobs import FakeInterruption, FakeTask, InMemoryJobStore

ITEMS = [f"/data/{name}" for name in "abcdefg"]


def _runner(store: InMemoryJobStore, interruption: FakeInterruption | None = None) -> JobRunner:
    return JobRunner(store, SequentialWorkers(), interruption or FakeInterruption(), batch=3)


def test_a_job_processes_every_item_and_is_finished(events: pytest.LogCaptureFixture) -> None:
    store, task = InMemoryJobStore(), FakeTask(ITEMS, skip=["/data/b"])
    report = RunJob(task, store, _runner(store))(folder="/data")
    assert (report.job, report.state) == (1, JobState.FINISHED)
    assert (report.counts.done, report.counts.skipped, report.counts.pending) == (6, 1, 0)
    assert report.exit_status() == ExitCode.SUCCESS
    assert [item for item, _ in task.seen] == ITEMS
    assert {context.job for _, context in task.seen} == {1}
    assert store.arguments(1) == {"folder": "/data"}
    finished = next(r for r in events.records if r.msg is Event.JOB_FINISHED)
    assert (vars(finished)["done"], vars(finished)["skipped"]) == (6, 1)


def test_failed_items_do_not_stop_the_job(events: pytest.LogCaptureFixture) -> None:
    store = InMemoryJobStore()
    task = FakeTask(
        ITEMS,
        fail={
            "/data/b": ToolExecutionError("tool_failed", returncode=2, stderr="", tool="x"),
            "/data/d": RuntimeError("bug"),
        },
    )
    report = RunJob(task, store, _runner(store))(folder="/data")
    assert report.state is JobState.FAILED
    assert (report.counts.done, report.counts.failed) == (5, 2)
    assert report.exit_status() == ExitCode.UNEXPECTED
    assert [(f.item, f.error) for f in report.failures] == [
        ("/data/b", "tool_failed"),
        ("/data/d", "item_unexpected"),
    ]
    unexpected = report.failures[1]
    assert unexpected.error_id is not None
    failed = [r for r in events.records if r.msg is Event.JOB_ITEM_FAILED]
    assert vars(failed[1])["error_id"] == unexpected.error_id
    assert failed[1].exc_info is not None


def test_wrong_arguments_create_no_job() -> None:
    store = InMemoryJobStore()
    with pytest.raises(DomainError):
        RunJob(FakeTask(ITEMS), store, _runner(store))(refuse=True)
    assert store.jobs(None, None) == ()


def test_a_dry_run_creates_no_job_and_changes_nothing() -> None:
    store, task = InMemoryJobStore(), FakeTask(ITEMS, skip=["/data/a"])
    report = RunJob(task, store, _runner(store))(dry_run=True, folder="/data")
    assert (report.job, report.state) == (None, None)
    assert (report.counts.done, report.counts.skipped) == (6, 1)
    assert report.changes == tuple(ITEMS[1:])
    assert {context.dry_run for _, context in task.seen} == {True}
    assert store.jobs(None, None) == ()


def test_a_signal_stops_the_job_after_the_current_item() -> None:
    store, interruption = InMemoryJobStore(), FakeInterruption()
    task = FakeTask(ITEMS, during=lambda item: interruption.fire() if item == "/data/c" else None)
    report = RunJob(task, store, _runner(store, interruption))(folder="/data")
    assert report.state is JobState.STOPPED
    assert report.signal
    assert report.exit_status() == ExitCode.ABORTED
    assert (report.counts.done, report.counts.pending) == (3, 4)


def test_resume_continues_with_the_pending_items_only() -> None:
    store, interruption = InMemoryJobStore(), FakeInterruption()
    task = FakeTask(ITEMS, during=lambda item: interruption.fire() if item == "/data/b" else None)
    RunJob(task, store, _runner(store, interruption))(folder="/data")
    task.seen.clear()
    report = ResumeJob({"fake": task}, store, _runner(store))(1)
    assert report.state is JobState.FINISHED
    assert [item for item, _ in task.seen] == ITEMS[2:]
    assert {context.arguments["folder"] for _, context in task.seen} == {"/data"}


def test_retry_repeats_only_the_failed_items() -> None:
    store = InMemoryJobStore()
    failing = FakeTask(ITEMS, fail={"/data/c": DomainError("file_missing", path="/data/c")})
    first = RunJob(failing, store, _runner(store))(folder="/data")
    assert first.exit_status() == ExitCode.INPUT
    fixed = FakeTask(ITEMS)
    report = ResumeJob({"fake": fixed}, store, _runner(store), retry=True)(1)
    assert [item for item, _ in fixed.seen] == ["/data/c"]
    assert (report.state, report.counts.failed) == (JobState.FINISHED, 0)


def test_a_job_another_process_runs_cannot_be_resumed() -> None:
    store = InMemoryJobStore()
    RunJob(FakeTask(ITEMS), store, _runner(store))(folder="/data")
    store.alive.add(1)
    with pytest.raises(JobRunningError):
        ResumeJob({"fake": FakeTask(ITEMS)}, store, _runner(store))(1)
    with pytest.raises(JobNotFoundError):
        ResumeJob({"fake": FakeTask(ITEMS)}, store, _runner(store))(9)


def test_a_job_of_a_removed_task_cannot_be_resumed() -> None:
    store = InMemoryJobStore()
    RunJob(FakeTask(ITEMS), store, _runner(store))(folder="/data")
    with pytest.raises(DomainError) as raised:
        ResumeJob({}, store, _runner(store))(1)
    assert raised.value.message_key == "job_task_unknown"


def test_a_resume_dry_run_processes_nothing() -> None:
    store, task = InMemoryJobStore(), FakeTask(ITEMS)
    RunJob(task, store, _runner(store))(folder="/data")
    task.seen.clear()
    report = ResumeJob({"fake": task}, store, _runner(store))(1, dry_run=True)
    assert (report.job, report.state, task.seen) == (1, JobState.FINISHED, [])


def test_stop_asks_a_running_job_and_marks_an_interrupted_one() -> None:
    store = InMemoryJobStore()
    first = store.create("fake", {})
    store.alive.add(first)
    assert StopJob(store)(first, dry_run=True).state is JobState.RUNNING
    assert not store.stop_requested(first)
    StopJob(store)(first)
    assert store.stop_requested(first)
    second = store.create("fake", {})  # running, but no process holds it
    assert StopJob(store)(second).state is JobState.INTERRUPTED
    assert store.summary(second).state is JobState.STOPPED  # type: ignore[union-attr]
    with pytest.raises(JobNotRunningError):
        StopJob(store)(second)
    with pytest.raises(JobNotFoundError):
        StopJob(store)(9)


def test_a_stop_from_another_process_is_seen_while_the_job_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.modules.jobs.application.runner._STOP_POLL_SECONDS", 0)
    store = InMemoryJobStore()
    task = FakeTask(ITEMS, during=lambda item: store.request_stop(1) if item == "/data/a" else None)
    report = RunJob(task, store, _runner(store))(folder="/data")
    assert (report.state, report.counts.done, report.signal) == (JobState.STOPPED, 1, False)
    assert not store.stop_requested(1)


def test_a_new_run_names_interrupted_jobs_of_the_same_task() -> None:
    store = InMemoryJobStore()
    store.create("fake", {})
    store.create("other", {})
    report = RunJob(FakeTask(ITEMS), store, _runner(store))(folder="/data")
    assert report.interrupted == (1,)


def test_jobs_are_listed_newest_first_and_filtered() -> None:
    store = InMemoryJobStore()
    for _ in range(3):
        RunJob(FakeTask(ITEMS), store, _runner(store))(folder="/data")
    store.create("fake", {})
    assert [job.id for job in ListJobs(store)().jobs] == [4, 3, 2, 1]
    assert [job.id for job in ListJobs(store)(reverse=True, limit=2).jobs] == [1, 2]
    assert [job.id for job in ListJobs(store)("interrupted").jobs] == [4]
    assert [job.id for job in ListJobs(store)(limit=1).jobs] == [4]


def test_type_job_shows_arguments_and_failures() -> None:
    store = InMemoryJobStore()
    task = FakeTask(ITEMS, fail={"/data/a": DomainError("file_missing", path="/data/a")})
    RunJob(task, store, _runner(store))(folder="/data")
    details = ShowJob(store)(1)
    assert details.arguments == {"folder": "/data"}
    assert [(f.item, f.error, dict(f.params)) for f in details.failures] == [
        ("/data/a", "file_missing", {"path": "/data/a"})
    ]
    with pytest.raises(JobNotFoundError):
        ShowJob(store)(9)


def test_the_job_events_carry_their_fields(events: pytest.LogCaptureFixture) -> None:
    store = InMemoryJobStore()
    task = FakeTask(
        ITEMS[:3],
        fail={"/data/a": DomainError("file_missing", path="/data/a"), "/data/b": KeyError("x")},
        skip=["/data/c"],
    )
    RunJob(task, store, _runner(store))(folder="/data")
    assert logged(events, Event.JOB_STARTED) == {"job": 1, "task": "fake"}
    finished = logged(events, Event.JOB_FINISHED)
    assert int(str(finished.pop("ms"))) < 60_000
    assert finished == {
        "job": 1,
        "task": "fake",
        "state": JobState.FAILED,
        "done": 0,
        "skipped": 1,
        "failed": 2,
        "pending": 0,
    }
    failed = [r for r in events.records if r.msg is Event.JOB_ITEM_FAILED]
    assert {k: vars(failed[0])[k] for k in ("job", "item", "error")} == {
        "job": 1,
        "item": "/data/a",
        "error": "file_missing",
    }
    assert {k: vars(failed[1])[k] for k in ("job", "item")} == {"job": 1, "item": "/data/b"}
    assert str(vars(failed[1])["error_id"]).startswith("E-")
    assert store.status(1) == "finished"
    assert [context.dry_run for _, context in task.seen] == [False, False, False]


def test_a_resume_is_logged_with_what_it_retried(events: pytest.LogCaptureFixture) -> None:
    store = InMemoryJobStore()
    task = FakeTask(ITEMS[:2], fail={"/data/a": DomainError("file_missing", path="/data/a")})
    RunJob(task, store, _runner(store))(folder="/data")
    events.clear()
    ResumeJob({"fake": FakeTask(ITEMS[:2])}, store, _runner(store), retry=True)(1)
    assert logged(events, Event.JOB_STARTED) == {
        "job": 1,
        "task": "fake",
        "resumed": True,
        "retried": 1,
    }


def test_a_plain_resume_leaves_failed_items_failed() -> None:
    store = InMemoryJobStore()
    task = FakeTask(ITEMS[:2], fail={"/data/a": DomainError("file_missing", path="/data/a")})
    RunJob(task, store, _runner(store))(folder="/data")
    again = FakeTask(ITEMS[:2])
    report = ResumeJob({"fake": again}, store, _runner(store))(1)
    assert (again.seen, report.counts.failed) == ([], 1)


def test_a_job_interrupted_while_listing_lists_again_on_resume() -> None:
    store = InMemoryJobStore()
    job = store.create("fake", {"folder": "/data"})
    store.add_items(job, ITEMS[:2], batch=10)  # the process died before all items were listed
    task = FakeTask(ITEMS)
    report = ResumeJob({"fake": task}, store, _runner(store))(job)
    assert [item for item, _ in task.seen] == ITEMS
    assert store.listed(job)
    assert (report.counts.done, store.status(job)) == (len(ITEMS), "finished")


def test_a_stopped_job_is_stored_as_stopped() -> None:
    store, interruption = InMemoryJobStore(), FakeInterruption()
    task = FakeTask(ITEMS, during=interruption.fire)
    RunJob(task, store, _runner(store, interruption))(folder="/data")
    assert store.status(1) == "stopped"


def test_errors_name_the_job(events: pytest.LogCaptureFixture) -> None:
    store = InMemoryJobStore()
    for call in (
        lambda: ResumeJob({}, store, _runner(store))(9),
        lambda: StopJob(store)(9),
        lambda: ShowJob(store)(9),
    ):
        with pytest.raises(JobNotFoundError) as raised:
            call()
        assert (raised.value.message_key, raised.value.params) == ("job_not_found", {"job": 9})
    RunJob(FakeTask(ITEMS[:1]), store, _runner(store))(folder="/data")
    with pytest.raises(DomainError) as unknown:
        ResumeJob({}, store, _runner(store))(1)
    assert unknown.value.params == {"job": 1, "task": "fake"}
    with pytest.raises(JobNotRunningError) as not_running:
        StopJob(store)(1)
    assert (not_running.value.message_key, not_running.value.params) == (
        "job_not_running",
        {"job": 1, "state": "finished"},
    )
    store.alive.add(1)
    with pytest.raises(JobRunningError) as running:
        ResumeJob({"fake": FakeTask(ITEMS)}, store, _runner(store))(1)
    assert (running.value.message_key, running.value.params) == ("job_running", {"job": 1})
    store.alive.discard(1)
    events.clear()
    second = store.create("fake", {})
    store.alive.add(second)
    StopJob(store)(second)
    assert logged(events, Event.JOB_STOP_REQUESTED) == {"job": 2, "state": JobState.RUNNING}


def test_a_dry_run_counts_and_names_the_failing_items() -> None:
    store = InMemoryJobStore()
    task = FakeTask(ITEMS[:3], fail={"/data/b": DomainError("file_missing", path="/data/b")})
    report = RunJob(task, store, _runner(store))(dry_run=True, folder="/data")
    assert (report.counts.done, report.counts.failed) == (2, 1)
    assert [(f.item, f.error, dict(f.params)) for f in report.failures] == [
        ("/data/b", "file_missing", {"path": "/data/b"})
    ]
    assert report.exit_status() == ExitCode.INPUT  # the code the run would end with


def test_a_type_job_report_has_the_task_and_counts() -> None:
    store = InMemoryJobStore()
    RunJob(FakeTask(ITEMS[:2]), store, _runner(store))(folder="/data")
    report = ResumeJob({"fake": FakeTask(ITEMS)}, store, _runner(store))(1, dry_run=True)
    assert (report.task, report.counts.done) == ("fake", 2)
    details = ShowJob(store)(1)
    assert (details.job.id, details.job.task, details.failures) == (1, "fake", ())


def test_arguments_are_stored_as_plain_values() -> None:
    store = InMemoryJobStore()
    RunJob(FakeTask(ITEMS[:1]), store, _runner(store))(
        folder=Path("/data/x"), count=3, flag=True, none=None
    )
    assert store.arguments(1) == {"folder": "/data/x", "count": 3, "flag": True, "none": None}
