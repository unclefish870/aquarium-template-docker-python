"""The job commands against fakes (jobs module, DAT-10).

A run goes as in the program: `SubmitJob` queues it, the executor takes it, `RunItems` processes
the items in the job process.
"""

import json
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from app.kernel.approval import APPROVAL_VALID, Approval, ApprovalNeededError
from app.kernel.errors import (
    AdapterError,
    DomainError,
    NotAllowedError,
    ToolExecutionError,
    ToolNotFoundError,
)
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.requester import TERMINAL, Requester
from app.modules.jobs import (
    ApprovalRefusedError,
    ApprovalRequest,
    ApproveJob,
    ContJob,
    EndedRun,
    JobNotFoundError,
    JobNotRunningError,
    JobNotWaitingError,
    JobReport,
    JobRunner,
    JobRunningError,
    JobState,
    ListJobs,
    ReadOutput,
    RejectJob,
    RunItems,
    RunJob,
    ShowJob,
    StopJob,
    SubmitJob,
)
from app.modules.jobs.application import runner as runner_module
from app.modules.jobs.application.use_cases.submit_job import ON_A_JOB
from app.modules.jobs.domain.job import ItemResult
from conftest import logged
from fakes.jobs import (
    MOMENT,
    FakeInterruption,
    FakeTask,
    InMemoryJobOutput,
    InMemoryJobStore,
    SequentialWorkers,
)

ITEMS = [f"/data/{name}" for name in "abcdefg"]


def _runner(store: InMemoryJobStore, interruption: FakeInterruption | None = None) -> JobRunner:
    return JobRunner(store, SequentialWorkers(), interruption or FakeInterruption())


def _submit(store: InMemoryJobStore, task: FakeTask, *call: str, **arguments: object) -> int:
    """Queues `run_fake`, or the command named, as `SubmitJob` does."""
    command = call[0] if call else "run_fake"
    submit = SubmitJob(store, store, {"run_fake": task})
    return submit(command, arguments, actor=None, way="cli", time_limit=None, requester=TERMINAL)


def _process(
    store: InMemoryJobStore,
    task: FakeTask,
    job: int,
    interruption: FakeInterruption | None = None,
) -> JobReport:
    """What the job process does with an item job the executor took."""
    assert store.take(job) is not None
    try:
        return RunItems({task.name: task}, store, _runner(store, interruption))(job)
    finally:
        store.release(job)


def _run(
    store: InMemoryJobStore,
    task: FakeTask,
    interruption: FakeInterruption | None = None,
    **arguments: object,
) -> JobReport:
    return _process(store, task, _submit(store, task, **arguments), interruption)


def _cont(
    store: InMemoryJobStore, task: FakeTask, job: int = 1, *, retry: bool = False
) -> JobReport:
    _submit(store, task, "retry_job" if retry else "cont_job", job=job)
    return _process(store, task, job)


def test_a_job_processes_every_item_and_is_finished(events: pytest.LogCaptureFixture) -> None:
    store, task = InMemoryJobStore(), FakeTask(ITEMS, skip=["/data/b"])
    report = _run(store, task, folder="/data")
    assert (report.job, report.state) == (1, JobState.FINISHED)
    assert (report.counts.done, report.counts.skipped, report.counts.pending) == (6, 1, 0)
    assert report.exit_status() == ExitCode.SUCCESS
    assert [item for item, _ in task.seen] == ITEMS
    assert {context.job for _, context in task.seen} == {1}
    assert store.arguments(1) == {"folder": "/data"}
    finished = next(r for r in events.records if r.msg is Event.JOB_FINISHED)
    assert (vars(finished)["done"], vars(finished)["skipped"]) == (6, 1)


def test_a_new_job_waits_in_the_queue_until_its_process_takes_it(
    events: pytest.LogCaptureFixture,
) -> None:
    store, task = InMemoryJobStore(), FakeTask(ITEMS)
    job = _submit(store, task, folder="/data")
    summary = store.summary(job)
    assert summary is not None
    assert (summary.state, summary.command, summary.task) == (JobState.QUEUED, "run_fake", "fake")
    assert task.seen == []
    assert logged(events, Event.JOB_QUEUED) == {"job": 1, "command": "run_fake", "way": "cli"}


def test_other_commands_are_queued_without_a_task() -> None:
    store = InMemoryJobStore()
    submit = SubmitJob(store, store, {})
    job = submit("backup", {"reason": "manual"}, actor="anna", way="api", time_limit=360)
    found = store.get(job)
    assert found is not None
    assert (found.command, found.task, found.actor, found.way, found.time_limit) == (
        "backup",
        None,
        "anna",
        "api",
        360,
    )
    assert found.arguments == {"reason": "manual"}


def test_the_items_run_while_the_data_is_shared() -> None:
    store = InMemoryJobStore()
    seen: list[int] = []
    task = FakeTask(ITEMS[:1], during=lambda _item: seen.append(store.shared))
    _run(store, task, folder="/data")
    assert (seen, store.shared) == ([1], 0)


def test_failed_items_do_not_stop_the_job(events: pytest.LogCaptureFixture) -> None:
    store = InMemoryJobStore()
    task = FakeTask(
        ITEMS,
        fail={
            "/data/b": ToolExecutionError("tool_failed", returncode=2, stderr="", tool="x"),
            "/data/d": RuntimeError("bug"),
        },
    )
    report = _run(store, task, folder="/data")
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


def test_wrong_arguments_queue_no_job() -> None:
    store = InMemoryJobStore()
    with pytest.raises(DomainError):
        _submit(store, FakeTask(ITEMS), refuse=True)
    assert store.jobs(None, None) == ()


def test_a_dry_run_creates_no_job_and_changes_nothing() -> None:
    store, task = InMemoryJobStore(), FakeTask(ITEMS, skip=["/data/a"])
    report = RunJob(task, store, _runner(store))(dry_run=True, folder="/data")
    assert (report.job, report.state) == (None, None)
    assert (report.counts.done, report.counts.skipped) == (6, 1)
    assert report.changes == tuple(ITEMS[1:])
    assert {context.dry_run for _, context in task.seen} == {True}
    assert store.jobs(None, None) == ()


def test_a_run_and_a_cont_go_through_the_queue_only() -> None:
    store = InMemoryJobStore()
    with pytest.raises(TypeError, match="queue"):
        RunJob(FakeTask(ITEMS), store, _runner(store))(folder="/data")
    with pytest.raises(TypeError, match="queue"):
        ContJob({}, store)(1)


def test_a_signal_stops_the_job_after_the_current_item() -> None:
    store, interruption = InMemoryJobStore(), FakeInterruption()
    task = FakeTask(ITEMS, during=lambda item: interruption.fire() if item == "/data/c" else None)
    report = _run(store, task, interruption, folder="/data")
    assert report.state is JobState.STOPPED
    assert report.signal
    assert report.exit_status() == ExitCode.ABORTED
    assert (report.counts.done, report.counts.pending) == (3, 4)


def test_cont_continues_with_the_pending_items_only() -> None:
    store, interruption = InMemoryJobStore(), FakeInterruption()
    task = FakeTask(ITEMS, during=lambda item: interruption.fire() if item == "/data/b" else None)
    _run(store, task, interruption, folder="/data")
    task.seen.clear()
    report = _cont(store, FakeTask(ITEMS))
    assert report.state is JobState.FINISHED
    assert report.counts.done == len(ITEMS)
    assert task.seen == []


def _ending(
    store: InMemoryJobStore,
    task: FakeTask,
    ending: Callable[[EndedRun], None],
    interruption: FakeInterruption | None = None,
    job: int | None = None,
) -> JobReport:
    """Processes a job, or continues one, with an ending for its task."""
    job = job or _submit(store, task, folder="/data")
    assert store.take(job) is not None
    try:
        run = RunItems({task.name: task}, store, _runner(store, interruption), {task.name: ending})
        return run(job)
    finally:
        store.release(job)


def test_the_ending_of_a_task_hears_of_every_job_whose_items_are_through() -> None:
    store, ended = InMemoryJobStore(), list[EndedRun]()
    task = FakeTask(ITEMS, skip=["/data/a"], fail={"/data/b": DomainError("x")})
    report = _ending(store, task, ended.append)
    assert report.state is JobState.FAILED  # failed items, but every item is through
    (run,) = ended
    summary = store.summary(1)
    assert summary is not None
    assert (run.job, run.task, dict(run.arguments), run.actor) == (
        1,
        "fake",
        {"folder": "/data"},
        None,
    )
    assert (run.started, run.ended) == (summary.started, summary.ended)
    assert (run.counts.done, run.counts.skipped, run.counts.failed) == (5, 1, 1)


def test_a_stopped_job_ends_only_once_its_cont_is_through() -> None:
    store, interruption, ended = InMemoryJobStore(), FakeInterruption(), list[EndedRun]()
    task = FakeTask(ITEMS, during=lambda item: interruption.fire() if item == "/data/b" else None)
    assert _ending(store, task, ended.append, interruption).state is JobState.STOPPED
    assert ended == []
    _submit(store, task, "cont_job", job=1)
    assert _ending(store, FakeTask(ITEMS), ended.append, job=1).state is JobState.FINISHED
    assert [(run.job, run.counts.done) for run in ended] == [(1, len(ITEMS))]


def test_a_failing_ending_leaves_the_job_finished_and_is_logged(
    events: pytest.LogCaptureFixture,
) -> None:
    def away(_run: EndedRun) -> None:
        raise AdapterError("tool_failed", tool="sha256sum")

    store = InMemoryJobStore()
    report = _ending(store, FakeTask(ITEMS), away)
    assert report.state is JobState.FINISHED
    assert report.exit_status() == ExitCode.SUCCESS
    assert logged(events, Event.JOB_END_NOT_RECORDED) == {
        "job": 1,
        "task": "fake",
        "error": "tool_failed",
    }

    def broken(_run: EndedRun) -> None:
        raise RuntimeError("bug")

    events.clear()
    assert _ending(InMemoryJobStore(), FakeTask(ITEMS), broken).state is JobState.FINISHED
    (record,) = [r for r in events.records if r.msg is Event.JOB_END_NOT_RECORDED]
    assert record.levelname == "ERROR"
    assert record.exc_info is not None
    assert vars(record)["error_id"]


def test_cont_hands_the_stored_arguments_to_the_task() -> None:
    store, interruption = InMemoryJobStore(), FakeInterruption()
    task = FakeTask(ITEMS, during=lambda item: interruption.fire() if item == "/data/b" else None)
    _run(store, task, interruption, folder="/data")
    again = FakeTask(ITEMS)
    _cont(store, again)
    assert [item for item, _ in again.seen] == ITEMS[2:]
    assert {context.arguments["folder"] for _, context in again.seen} == {"/data"}


def test_retry_repeats_only_the_failed_items() -> None:
    store = InMemoryJobStore()
    failing = FakeTask(ITEMS, fail={"/data/c": DomainError("file_missing", path="/data/c")})
    first = _run(store, failing, folder="/data")
    assert first.exit_status() == ExitCode.INPUT
    fixed = FakeTask(ITEMS)
    report = _cont(store, fixed, retry=True)
    assert [item for item, _ in fixed.seen] == ["/data/c"]
    assert (report.state, report.counts.failed) == (JobState.FINISHED, 0)


def test_a_running_or_waiting_job_cannot_be_continued() -> None:
    store, task = InMemoryJobStore(), FakeTask(ITEMS)
    running_job = _submit(store, task, folder="/data")
    assert store.take(running_job) is not None
    with pytest.raises(JobRunningError) as running:
        _submit(store, task, "cont_job", job=running_job)
    assert (running.value.message_key, running.value.params) == ("job_running", {"job": 1})
    waiting = _submit(store, task, folder="/data")
    with pytest.raises(JobRunningError) as queued:
        _submit(store, task, "retry_job", job=waiting)
    assert queued.value.message_key == "job_queued"
    with pytest.raises(JobNotFoundError):
        _submit(store, task, "cont_job", job=9)


@pytest.mark.parametrize("command", sorted(ON_A_JOB))
def test_an_account_continues_or_undoes_only_its_own_jobs_of_commands_it_may_run(
    command: str,
) -> None:
    store = InMemoryJobStore()
    submit = SubmitJob(store, store, {})
    jobs = {
        (actor, key): submit(key, {}, actor=actor, way="api", time_limit=None)
        for actor in ("anna", "ben")
        for key in ("backup", "dump")
    }
    for job in jobs.values():  # ended, so that each could be continued
        assert store.take(job) is not None
        store.complete(job, status="finished", exit_code=0)
    ben = Requester("ben", "operate", frozenset({"backup"}))  # a role without `dump`

    def call(job: int, requester: Requester) -> int:
        return submit(
            command, {"job": job}, actor=None, way="api", time_limit=None, requester=requester
        )

    for refused in (jobs["anna", "backup"], jobs["ben", "dump"]):
        with pytest.raises(NotAllowedError):
            call(refused, ben)
        assert store.summary(refused).state is JobState.FINISHED  # type: ignore[union-attr]  # the test made it, so it is there
    assert call(jobs["ben", "backup"], ben) > 0
    assert call(jobs["anna", "dump"], Requester("cleo", "admin")) > 0
    assert call(jobs["ben", "dump"], TERMINAL) > 0
    with pytest.raises(TypeError):
        submit(command, {"job": 1}, actor=None, way="api", time_limit=None)


def test_a_job_of_a_removed_task_cannot_be_continued() -> None:
    store = InMemoryJobStore()
    _run(store, FakeTask(ITEMS), folder="/data")
    with pytest.raises(DomainError) as raised:
        SubmitJob(store, store, {})(
            "cont_job", {"job": 1}, actor=None, way="cli", time_limit=None, requester=TERMINAL
        )
    assert (raised.value.message_key, raised.value.params) == (
        "job_task_unknown",
        {"job": 1, "task": "fake"},
    )
    with pytest.raises(DomainError):
        ContJob({}, store)(1, dry_run=True)
    with pytest.raises(DomainError):
        RunItems({}, store, _runner(store))(1)


def _tool_missing() -> None:
    raise ToolNotFoundError("tool_not_found", tool="/usr/bin/fake")


def test_no_job_is_queued_while_what_its_start_needs_does_not_hold() -> None:
    store, task = InMemoryJobStore(), FakeTask(ITEMS)
    submit = SubmitJob(store, store, {"run_fake": task}, starts={"fake": _tool_missing})
    with pytest.raises(ToolNotFoundError):
        submit("run_fake", {"folder": "/data"}, actor=None, way="cli", time_limit=None)
    assert store.jobs(None, None) == ()
    # Another task, and a command without a task, are not held up by it.
    other = SubmitJob(store, store, {"run_fake": task}, starts={"other": _tool_missing})
    assert other("run_fake", {"folder": "/data"}, actor=None, way="cli", time_limit=None) == 1
    assert other("backup", {}, actor=None, way="cli", time_limit=None) == 2


def test_a_queued_job_checks_again_before_its_first_item() -> None:
    """Also `cont job`, `retry job` and a schedule's run reach the job process this way."""
    store, task = InMemoryJobStore(), FakeTask(ITEMS)
    job = _submit(store, task, folder="/data")
    assert store.take(job) is not None
    checks: list[str] = []
    run = RunItems(
        {"fake": task}, store, _runner(store), starts={"fake": lambda: checks.append("")}
    )
    assert run(job).state is JobState.FINISHED
    assert len(checks) == 1
    failing = RunItems({"fake": task}, store, _runner(store), starts={"fake": _tool_missing})
    task.seen.clear()
    with pytest.raises(ToolNotFoundError):
        failing(job)
    assert task.seen == []


def test_a_cont_dry_run_processes_nothing() -> None:
    store, task = InMemoryJobStore(), FakeTask(ITEMS)
    _run(store, task, folder="/data")
    task.seen.clear()
    report = ContJob({"fake": task}, store)(1, dry_run=True)
    assert (report.job, report.state, task.seen) == (1, JobState.FINISHED, [])


def test_stop_asks_a_running_job_and_marks_an_interrupted_one() -> None:
    store, task = InMemoryJobStore(), FakeTask(ITEMS)
    first = _submit(store, task)
    assert store.take(first) is not None
    assert StopJob(store, store)(first, requester=TERMINAL, dry_run=True).state is JobState.RUNNING
    assert not store.stop_requested(first)
    StopJob(store, store)(first, requester=TERMINAL)
    assert store.stop_requested(first)
    second = _submit(store, task)
    assert store.take(second) is not None
    store.release(second)  # its process died
    assert StopJob(store, store)(second, requester=TERMINAL).state is JobState.INTERRUPTED
    assert store.summary(second).state is JobState.STOPPED  # type: ignore[union-attr]  # the test made it, so it is there
    with pytest.raises(JobNotRunningError):
        StopJob(store, store)(second, requester=TERMINAL)
    with pytest.raises(JobNotFoundError):
        StopJob(store, store)(9, requester=TERMINAL)


def test_an_account_stops_only_its_own_jobs_an_administrator_every_job() -> None:
    store = InMemoryJobStore()
    anna = store.enqueue("backup", {}, task=None, actor="anna", way="web", time_limit=None).job
    terminal = store.enqueue("dump", {}, task=None, actor=None, way="cli", time_limit=None).job
    stop = StopJob(store, store)
    for job in (anna, terminal):
        with pytest.raises(NotAllowedError):
            stop(job, requester=Requester("ben", "operate", frozenset()))
    assert stop(anna, requester=Requester("anna", "operate", frozenset())).state is JobState.QUEUED
    assert stop(terminal, requester=Requester("root", "admin")).state is JobState.QUEUED


def test_stop_takes_a_waiting_job_out_of_the_queue() -> None:
    store = InMemoryJobStore()
    job = _submit(store, FakeTask(ITEMS))
    assert StopJob(store, store)(job, requester=TERMINAL).state is JobState.QUEUED
    assert store.summary(job).state is JobState.STOPPED  # type: ignore[union-attr]  # the test made it, so it is there
    assert store.take() is None


def test_a_stop_from_another_process_is_seen_while_the_job_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.modules.jobs.application.runner._STOP_POLL_SECONDS", 0)
    store = InMemoryJobStore()
    task = FakeTask(ITEMS, during=lambda item: store.request_stop(1) if item == "/data/a" else None)
    report = _run(store, task, folder="/data")
    assert (report.state, report.counts.done, report.signal) == (JobState.STOPPED, 1, False)
    assert not store.stop_requested(1)


def test_a_run_names_interrupted_jobs_of_the_same_task() -> None:
    store = InMemoryJobStore()
    for task in ("fake", "other"):
        job = store.new(task)
        assert store.take(job) is not None
        store.release(job)  # interrupted
    report = RunJob(FakeTask(ITEMS), store, _runner(store))(dry_run=True, folder="/data")
    assert report.interrupted == (1,)
    assert _run(store, FakeTask(ITEMS), folder="/data").interrupted == (1,)


def test_jobs_are_listed_newest_first_and_filtered() -> None:
    store = InMemoryJobStore()
    for _ in range(3):
        _run(store, FakeTask(ITEMS), folder="/data")
    store.new()
    assert [job.id for job in ListJobs(store)().jobs] == [4, 3, 2, 1]
    assert [job.id for job in ListJobs(store)(reverse=True, limit=2).jobs] == [1, 2]
    assert [job.id for job in ListJobs(store)("queued").jobs] == [4]
    assert [job.id for job in ListJobs(store)(limit=1).jobs] == [4]


def test_type_job_shows_arguments_failures_and_error() -> None:
    store = InMemoryJobStore()
    task = FakeTask(ITEMS, fail={"/data/a": DomainError("file_missing", path="/data/a")})
    _run(store, task, folder="/data")
    details = ShowJob(store, store, InMemoryJobOutput(store), json.loads)(1, requester=TERMINAL)
    assert details.arguments == {"folder": "/data"}
    assert [(f.item, f.error, dict(f.params)) for f in details.failures] == [
        ("/data/a", "file_missing", {"path": "/data/a"})
    ]
    assert details.error is None
    assert details.output is None
    assert details.result is None  # the fake stores none
    store._jobs[1].result = '{"schema_version": 1, "done": 3}'
    shown = ShowJob(store, store, InMemoryJobOutput(store), json.loads)(1, requester=TERMINAL)
    assert shown.result == {"schema_version": 1, "done": 3}
    with pytest.raises(JobNotFoundError):
        ShowJob(store, store, InMemoryJobOutput(store), json.loads)(9, requester=TERMINAL)


def test_the_output_is_only_for_the_jobs_account_and_administrators() -> None:
    store = InMemoryJobStore()
    output = InMemoryJobOutput(store)
    mine = store.enqueue("dump", {}, task=None, actor="anna", way="api", time_limit=None).job
    terminal = store.enqueue("backup", {}, task=None, actor=None, way="cli", time_limit=None).job
    output.append(mine, [("stdout", "first"), ("stderr", "second")])
    show = ShowJob(store, store, output, json.loads)
    lines = show(mine, requester=Requester("anna", "operate", frozenset()), output=True).output
    assert lines is not None
    assert [(line.stream, line.text) for line in lines.lines] == [
        ("stdout", "first"),
        ("stderr", "second"),
    ]
    assert show(mine, requester=Requester("cleo", "admin"), output=True).output == lines
    for job, account in ((mine, "ben"), (terminal, "anna")):
        # The job itself is no secret, as in `dir job`; only what its process wrote.
        assert show(job, requester=Requester(account, "operate", frozenset())).output is None
        with pytest.raises(NotAllowedError):
            show(job, requester=Requester(account, "operate", frozenset()), output=True)
    after = ReadOutput(store, output)(mine, requester=TERMINAL, after=lines.lines[0].id)
    assert [line.text for line in after.lines] == ["second"]
    with pytest.raises(JobNotFoundError):
        ReadOutput(store, output)(9, requester=TERMINAL)


def test_the_job_events_carry_their_fields(events: pytest.LogCaptureFixture) -> None:
    store = InMemoryJobStore()
    task = FakeTask(
        ITEMS[:3],
        fail={"/data/a": DomainError("file_missing", path="/data/a"), "/data/b": KeyError("x")},
        skip=["/data/c"],
    )
    _run(store, task, folder="/data")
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


def test_a_cont_is_logged_with_what_it_retried(events: pytest.LogCaptureFixture) -> None:
    store = InMemoryJobStore()
    task = FakeTask(ITEMS[:2], fail={"/data/a": DomainError("file_missing", path="/data/a")})
    _run(store, task, folder="/data")
    events.clear()
    _submit(store, task, "retry_job", job=1)
    assert logged(events, Event.JOB_QUEUED) == {
        "job": 1,
        "command": "run_fake",
        "continued": True,
        "retried": 1,
    }


def test_a_plain_cont_leaves_failed_items_failed() -> None:
    store = InMemoryJobStore()
    task = FakeTask(ITEMS[:2], fail={"/data/a": DomainError("file_missing", path="/data/a")})
    _run(store, task, folder="/data")
    again = FakeTask(ITEMS[:2])
    report = _cont(store, again)
    assert (again.seen, report.counts.failed) == ([], 1)


def test_a_job_interrupted_while_listing_lists_again_on_cont() -> None:
    store = InMemoryJobStore()
    job = store.new("fake", {"folder": "/data"})
    store.add_items(job, ITEMS[:2], batch=10)  # the process died before all items were listed
    task = FakeTask(ITEMS)
    report = _process(store, task, job)
    assert [item for item, _ in task.seen] == ITEMS
    assert store.listed(job)
    assert (report.counts.done, store.status(job)) == (len(ITEMS), "finished")


def test_a_stopped_job_is_stored_as_stopped() -> None:
    store, interruption = InMemoryJobStore(), FakeInterruption()
    task = FakeTask(ITEMS, during=interruption.fire)
    _run(store, task, interruption, folder="/data")
    assert store.status(1) == "stopped"


def test_errors_name_the_job(events: pytest.LogCaptureFixture) -> None:
    store = InMemoryJobStore()
    for call in (
        lambda: ContJob({}, store)(9, dry_run=True),
        lambda: StopJob(store, store)(9, requester=TERMINAL),
        lambda: ShowJob(store, store, InMemoryJobOutput(store), json.loads)(9, requester=TERMINAL),
        lambda: RunItems({}, store, _runner(store))(9),
    ):
        with pytest.raises(JobNotFoundError) as raised:
            call()
        assert (raised.value.message_key, raised.value.params) == ("job_not_found", {"job": 9})
    _run(store, FakeTask(ITEMS[:1]), folder="/data")
    with pytest.raises(JobNotRunningError) as not_running:
        StopJob(store, store)(1, requester=TERMINAL)
    assert (not_running.value.message_key, not_running.value.params) == (
        "job_not_running",
        {"job": 1, "state": "finished"},
    )
    events.clear()
    second = store.new()
    assert store.take(second) is not None
    StopJob(store, store)(second, requester=TERMINAL)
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
    _run(store, FakeTask(ITEMS[:2]), folder="/data")
    report = ContJob({"fake": FakeTask(ITEMS)}, store)(1, dry_run=True)
    assert (report.task, report.counts.done) == ("fake", 2)
    details = ShowJob(store, store, InMemoryJobOutput(store), json.loads)(1, requester=TERMINAL)
    assert (details.job.id, details.job.task, details.failures) == (1, "fake", ())


def test_arguments_are_stored_as_plain_values() -> None:
    store = InMemoryJobStore()
    _submit(store, FakeTask(ITEMS[:1]), folder=Path("/data/x"), count=3, flag=True, none=None)
    assert store.arguments(1) == {"folder": "/data/x", "count": 3, "flag": True, "none": None}


def test_a_finished_item_is_stored_while_the_next_one_still_runs() -> None:
    """The batch is stored every few seconds, not only when the next result comes (DAT-10)."""
    store = InMemoryJobStore()
    stored_meanwhile: list[int] = []

    def done() -> int:
        summary = store.summary(1)
        assert summary is not None
        return summary.counts.done

    def slow(item: str) -> None:
        if item == ITEMS[1]:  # the second item runs long; the first one's result is stored
            deadline = time.monotonic() + 5
            while done() < 1 and time.monotonic() < deadline:
                time.sleep(0.01)
            stored_meanwhile.append(done())

    runner = JobRunner(store, SequentialWorkers(), FakeInterruption(), batch_seconds=0.05)
    job = store.new()
    assert store.take(job) is not None
    runner.run(job, FakeTask(ITEMS[:2], during=slow), {})
    assert stored_meanwhile == [1]
    assert done() == 2


def test_many_fast_items_share_a_transaction(monkeypatch: pytest.MonkeyPatch) -> None:
    store, task = InMemoryJobStore(), FakeTask(ITEMS)
    sizes: list[int] = []
    record = store.record

    def counted(job: int, results: Sequence[ItemResult]) -> None:
        sizes.append(len(results))
        record(job, results)

    store.record = counted  # type: ignore[method-assign]  # the test replaces the method
    monkeypatch.setattr(runner_module, "MAX_BATCH", 2)
    job = store.new()
    assert store.take(job) is not None
    JobRunner(store, SequentialWorkers(), FakeInterruption(), batch_seconds=60).run(job, task, {})
    assert sum(sizes) == len(ITEMS)
    assert max(sizes) == 2


def test_a_job_whose_process_still_holds_it_shows_running_everywhere() -> None:
    """DAT-10: `type job`, `dir job` and every caller see no ending before the lock is free."""
    store = InMemoryJobStore()
    _run(store, FakeTask(ITEMS), folder="/data")
    store._jobs[1].result = '{"schema_version": 1, "done": 3}'
    store._jobs[1].exit_code = 0
    store.alive.add(1)  # the job process stored the end and still holds the job
    show = ShowJob(store, store, InMemoryJobOutput(store), json.loads)
    held = show(1, requester=TERMINAL)
    assert (held.job.state, held.job.ended, held.job.exit_code) == (JobState.RUNNING, None, None)
    assert (held.result, held.error) == (None, None)
    assert ListJobs(store)().jobs[0].state is JobState.RUNNING
    queued = store.get(1)
    assert queued is not None
    assert queued.ended
    assert not queued.settled(store.running())
    store.alive.discard(1)
    assert queued.settled(store.running())
    free = show(1, requester=TERMINAL)
    assert free.job.state is JobState.FINISHED
    assert free.job.ended is not None
    assert free.result == {"schema_version": 1, "done": 3}


# A person's answer to a job that waits (DAT-10).

ANNA = Requester("anna", "operate", frozenset({"backup", "approve_job", "reject_job"}))


def _asks(store: InMemoryJobStore, *, needs_input: bool = False) -> tuple[int, str]:
    """A job of anna that asked its question and waits; its number and the question's ID."""
    job = store.enqueue(
        "backup", {"path": "/data/a"}, task=None, actor="anna", way="mcp", time_limit=None
    ).job
    assert store.take(job) is not None
    request = ApprovalRequest.ask(
        "backup", {}, needs_input=needs_input, now=store.now, valid_for=timedelta(hours=1)
    )
    assert store.wait(job, request)
    store.release(job)
    return job, request.id


def _approve(store: InMemoryJobStore) -> ApproveJob:
    return ApproveJob(store, store, lambda: store.now)


def test_an_approval_puts_the_job_back_into_the_queue(events: pytest.LogCaptureFixture) -> None:
    store = InMemoryJobStore()
    job, request = _asks(store, needs_input=True)
    approve = _approve(store)
    shown = approve(job, request=request, input="a", requester=ANNA, dry_run=True)
    assert shown.approval is not None  # nothing happened yet
    done = approve(job, request=request, input="s3cr3t", requester=ANNA)
    assert (done.state, done.approval) == (JobState.QUEUED, None)
    assert store.take_approval(job) == Approval("anna", "s3cr3t")
    entry = logged(events, Event.JOB_DECIDED)
    assert (entry["job"], entry["decision"]) == (job, "approved")
    assert "s3cr3t" not in events.text
    assert "s3cr3t" not in repr(Approval("anna", "s3cr3t"))


def test_the_id_of_a_question_never_reads_as_an_option_of_the_command() -> None:
    """The person types it into `approve job <id> --request <id>`; a leading `-` would break it."""
    asked = [
        ApprovalRequest.ask("q", {}, needs_input=False, now=MOMENT, valid_for=APPROVAL_VALID).id
        for _ in range(500)
    ]
    assert len(set(asked)) == len(asked)
    assert all(re.fullmatch(r"[0-9a-f]{32}", request) for request in asked)


def test_a_rejected_job_is_stopped_and_can_ask_again(events: pytest.LogCaptureFixture) -> None:
    store = InMemoryJobStore()
    job, _ = _asks(store)
    reject = RejectJob(store, store)
    assert reject(job, requester=ANNA, dry_run=True).approval is not None
    assert reject(job, requester=ANNA).state is JobState.STOPPED
    entry = logged(events, Event.JOB_DECIDED)
    assert (entry["job"], entry["decision"]) == (job, "rejected")
    with pytest.raises(JobNotWaitingError):
        reject(job, requester=ANNA)


@pytest.mark.parametrize(
    "requester",
    [
        replace(ANNA, account="ben"),  # another account's job
        replace(ANNA, commands=frozenset({"approve_job"})),  # may not run the command itself
        replace(ANNA, access="phone"),  # an access from outside, which may have asked for it
        replace(ANNA, agent=True),  # an AI agent never approves its own work
        replace(TERMINAL, access="phone"),
    ],
)
def test_only_a_person_who_may_run_the_command_decides(requester: Requester) -> None:
    store = InMemoryJobStore()
    job, request = _asks(store)
    with pytest.raises(NotAllowedError):
        _approve(store)(job, request=request, requester=requester)
    with pytest.raises(NotAllowedError):
        RejectJob(store, store)(job, requester=requester)
    assert store.summary(job).approval is not None  # type: ignore[union-attr]  # the test made it, so it is there


def test_an_administrator_and_the_terminal_decide_every_job() -> None:
    store = InMemoryJobStore()
    for requester in (TERMINAL, Requester("eva", "admin")):
        job, request = _asks(store)
        assert _approve(store)(job, request=request, requester=requester).approval is None


def test_an_approval_that_does_not_fit_is_refused() -> None:
    store = InMemoryJobStore()
    job, request = _asks(store, needs_input=True)
    approve = _approve(store)
    with pytest.raises(JobNotFoundError):
        approve(99, request=request, requester=ANNA)
    for given, key in (("another", "job_request_changed"), (request, "job_input_missing")):
        with pytest.raises(ApprovalRefusedError) as refused:
            approve(job, request=given, requester=ANNA)
        assert refused.value.message_key == key
    store.now += timedelta(hours=1)
    with pytest.raises(ApprovalRefusedError) as late:
        approve(job, request=request, input="a", requester=ANNA)
    assert late.value.message_key == "job_approval_late"
    store.expire()
    with pytest.raises(JobNotWaitingError):
        approve(job, request=request, input="a", requester=ANNA)


def test_an_approval_that_lost_against_another_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    store = InMemoryJobStore()
    job, request = _asks(store)
    win = store.approve

    def slower(number: int, question: str, _approval: Approval) -> bool:
        assert win(number, question, Approval("ben"))  # another call came first
        return win(number, question, _approval)

    monkeypatch.setattr(store, "approve", slower)
    with pytest.raises(JobNotWaitingError):
        _approve(store)(job, request=request, requester=ANNA)
    assert store.take_approval(job) == Approval("ben")
    other, _ = _asks(store)
    monkeypatch.setattr(store, "reject", lambda _job: False)
    with pytest.raises(JobNotWaitingError):
        RejectJob(store, store)(other, requester=ANNA)


def test_a_waiting_job_is_listed_by_its_state_stopped_and_not_continued() -> None:
    store = InMemoryJobStore()
    job, _ = _asks(store)
    assert [found.id for found in ListJobs(store)("waiting").jobs] == [job]
    assert ListJobs(store)("queued").jobs == ()
    submit = SubmitJob(store, store, {})
    with pytest.raises(JobRunningError) as raised:
        submit("cont_job", {"job": job}, actor=None, way="cli", time_limit=None, requester=TERMINAL)
    assert raised.value.message_key == "job_waiting"
    assert StopJob(store, store)(job, requester=ANNA).shown_state == "waiting"
    assert store.summary(job).state is JobState.STOPPED  # type: ignore[union-attr]  # the test made it, so it is there


def test_a_question_has_a_long_random_id_and_waits_for_a_while() -> None:
    ids = {
        ApprovalRequest.ask("q", {}, needs_input=False, now=MOMENT, valid_for=APPROVAL_VALID).id
        for _ in range(100)
    }
    assert len(ids) == 100
    assert min(map(len, ids)) >= 22
    asked = ApprovalNeededError("backup", file="a.txt")
    assert (asked.valid_for, asked.values, asked.needs_input) == (
        APPROVAL_VALID,
        {"file": "a.txt"},
        False,
    )
    with pytest.raises(ValueError, match="valid_for"):
        ApprovalNeededError("backup", valid_for=timedelta(0))
