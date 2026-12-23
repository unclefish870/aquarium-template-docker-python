"""The job executor against fakes: slots, fairness, stop, time limit, shutdown (DAT-10, CTR-15)."""

import threading
from datetime import timedelta

import pytest

from app.kernel.approval import Approval
from app.kernel.events import Event
from app.modules.jobs import (
    ApprovalRequest,
    JobExecutor,
    JobFailure,
    JobState,
    Policy,
    Supply,
    Usage,
)
from app.modules.jobs.application import executor as executor_module
from conftest import logged
from fakes.jobs import Clock, FakeCapacity, FakeProcess, FakeProcesses, InMemoryJobStore

GRACE = 45.0
POLICIES = {
    "backup": Policy(retries=2, repeatable=True),
    "run_fake": Policy(repeatable=True),
    "restore": Policy(exclusive=True),
}


@pytest.fixture(autouse=True)
def _no_poll_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(executor_module, "STOP_POLL_SECONDS", 0.0)


def _executor(  # noqa: PLR0913 - the parts a test changes
    store: InMemoryJobStore,
    processes: FakeProcesses,
    clock: Clock,
    *,
    cores: int = 1,
    paused: bool = False,
    capacity: FakeCapacity | None = None,
) -> JobExecutor:
    return JobExecutor(
        store,
        processes,
        policies=POLICIES,
        grace=GRACE,
        capacity=capacity or FakeCapacity(cores),
        paused=lambda: paused,
        now=lambda: store.now,
        clock=clock,
        sleep=clock.sleep,
    )


def _setup(**options: int | bool) -> tuple[InMemoryJobStore, FakeProcesses, Clock, JobExecutor]:
    store, clock = InMemoryJobStore(), Clock()
    processes = FakeProcesses(store)
    return store, processes, clock, _executor(store, processes, clock, **options)  # type: ignore[arg-type]  # keyword arguments from a dict


def _backup(store: InMemoryJobStore, time_limit: int | None = None, *, n: int = 0) -> int:
    """A backup job; `n` makes its arguments differ, so that it is not merged with another."""
    arguments = {"n": n} if n else {}
    return store.enqueue(
        "backup", arguments, task=None, actor=None, way="cli", time_limit=time_limit
    ).job


def _job(store: InMemoryJobStore, command: str, actor: str | None = None, *, n: int = 0) -> int:
    return store.enqueue(
        command, {"n": n}, task=None, actor=actor, way="web" if actor else "cli", time_limit=None
    ).job


def test_as_many_jobs_start_as_cores_leave_room_for_oldest_first() -> None:
    store, processes, _, executor = _setup(cores=2)
    first, second, third = (_backup(store, n=n) for n in (1, 2, 3))
    executor.round()
    assert executor.running == (first, second)
    assert store.summary(third).state is JobState.QUEUED  # type: ignore[union-attr]  # the test made it, so it is there
    assert executor.waiting == (third, "cores")
    processes.started[first].end(0)
    executor.round()
    assert executor.running == (second, third)
    assert executor.waiting is None


def test_with_nothing_running_the_next_job_always_starts() -> None:
    store, processes, _, executor = _setup()
    capacity = FakeCapacity(1)
    capacity.offer = Supply(1, memory_used=99, memory_limit=100, cpu_pressure=90.0)
    executor = _executor(store, processes, Clock(), capacity=capacity)
    job = _backup(store)
    executor.round()
    assert executor.running == (job,)


def test_the_slots_are_shared_by_turns_between_accounts() -> None:
    store, processes, _, executor = _setup()
    many = [_job(store, "backup", "anna", n=n) for n in range(3)]
    other = _job(store, "backup", "ben")
    started = []
    for _ in range(4):
        executor.round()
        (running,) = executor.running
        started.append(running)
        store.now += timedelta(seconds=1)
        processes.started[running].end(0)
        executor.round()
    assert started == [many[0], other, many[1], many[2]]


def test_interactive_jobs_go_before_scheduled_ones_that_did_not_wait_long() -> None:
    store, _, _, executor = _setup()
    scheduled = store.enqueue("backup", {}, task=None, actor=None, way="schedule", time_limit=None)
    interactive = _backup(store, n=1)
    executor.round()
    assert executor.running == (interactive,)
    assert scheduled.job != interactive


def test_a_job_that_needs_more_than_is_free_holds_back_those_behind_it() -> None:
    store, processes, _, executor = _setup(cores=4)
    store.record_usage(_backup(store, n=9), Usage(cpu_seconds=30.0, max_rss=0, seconds=10.0))
    store.complete(1, status="finished", exit_code=0)
    light = _job(store, "verify")
    heavy = _backup(store, n=1)
    after = _job(store, "verify", n=1)
    executor.round()
    assert executor.running == (light, heavy)  # 1 + 3 cores
    assert executor.waiting == (after, "cores")
    processes.started[light].end(0)
    executor.round()
    assert executor.running == (heavy, after)


def test_an_exclusive_job_runs_alone() -> None:
    store, processes, _, executor = _setup(cores=8)
    first = _backup(store)
    restore = _job(store, "restore")
    later = _backup(store, n=1)
    executor.round()
    assert executor.running == (first,)
    assert executor.waiting == (restore, "exclusive")
    processes.started[first].end(0)
    executor.round()
    assert executor.running == (restore,)
    assert store.summary(later).state is JobState.QUEUED  # type: ignore[union-attr]  # the test made it, so it is there


@pytest.mark.parametrize(("stage", "started"), [(0, 3), (1, 1), (2, 1), (3, 0)])
def test_the_emergency_mode_holds_new_jobs_back(stage: int, started: int) -> None:
    """The stages build on each other: from stage 1 jobs start one at a time (CTR-16)."""
    store = InMemoryJobStore()
    capacity = FakeCapacity(8)
    capacity.offer = Supply(8, stage=stage)
    executor = _executor(store, FakeProcesses(store), Clock(), capacity=capacity)
    for n in range(3):
        _backup(store, n=n)
    executor.round()
    assert len(executor.running) == started


def test_a_due_retry_waits_until_its_time() -> None:
    store, _, _, executor = _setup()
    job = _backup(store)
    store.retry(job, JobFailure("tool_failed", {}, 4), store.now + timedelta(minutes=1))
    executor.round()
    assert not executor.running
    store.now += timedelta(minutes=1)
    executor.round()
    assert executor.running == (job,)


def test_what_a_job_used_is_learned_for_its_command() -> None:
    store, processes, clock, executor = _setup()
    job = _backup(store)
    executor.round()
    processes.started[job].used = (12.0, 4096)
    clock.now = 4.0
    processes.started[job].end(0)
    executor.round()
    demand = store.demands(["backup"])["backup"]
    assert (demand.cores, demand.memory) == (3.0, 4096)


def test_what_a_running_job_uses_is_measured_every_few_seconds() -> None:
    """UI-13: one measurement every LOAD_SECONDS, stored with the job."""
    store, processes, clock, executor = _setup()
    job = _backup(store)
    executor.round()
    process = processes.started[job]
    process.using = (80.0, 2048)
    executor.round()
    clock.now += executor_module.LOAD_SECONDS - 0.1
    executor.round()
    assert store.summary(job).cpu is None  # type: ignore[union-attr]  # the test made it, so it is there
    clock.now += 0.1
    executor.round()
    summary = store.summary(job)
    assert (summary.cpu, summary.memory) == (80.0, 2048)  # type: ignore[union-attr]  # the test made it, so it is there


def test_a_restore_that_gave_its_number_to_another_job_learns_nothing() -> None:
    store, processes, _, executor = _setup()
    job = _job(store, "restore")
    executor.round()
    # The restore put the backup's job table in place: its number belongs to a verify there.
    store._jobs[job].command = "verify"
    processes.started[job].used = (12.0, 4096)
    processes.started[job].end(0)
    executor.round()
    assert store.demands(["restore", "verify"]) == {}


def test_no_job_starts_during_a_restore() -> None:
    store, processes, _, executor = _setup(paused=True)
    _backup(store)
    executor.round()
    assert (executor.running, processes.started) == ((), {})


def test_a_stop_request_ends_the_job_process_and_marks_it_stopped() -> None:
    store, processes, _, executor = _setup()
    job = _backup(store)
    executor.round()
    store.request_stop(job)
    executor.round()
    assert processes.started[job].signals == ["TERM"]
    executor.round()
    found = store.get(job)
    assert found is not None
    assert (found.state, found.exit_code, executor.running) == (JobState.STOPPED, 130, ())


def test_a_job_over_its_time_limit_is_stopped_and_says_so(
    events: pytest.LogCaptureFixture,
) -> None:
    store, processes, clock, executor = _setup()
    job = _backup(store, time_limit=120)
    executor.round()
    clock.now = 119
    executor.round()
    assert processes.started[job].signals == []
    clock.now = 120
    executor.round()
    executor.round()
    found = store.get(job)
    assert found is not None
    assert found.state is JobState.STOPPED
    assert found.error == JobFailure("job_time_limit", {"minutes": 2}, 130)
    assert logged(events, Event.JOB_TIME_LIMIT) == {"job": job, "seconds": 120}


def test_a_job_that_ignores_sigterm_is_killed_after_the_grace_period() -> None:
    store, processes, clock, executor = _setup()
    processes.ends_on_term = False
    job = _backup(store)
    executor.round()
    store.request_stop(job)
    executor.round()
    clock.now = GRACE - 1
    executor.round()
    assert processes.started[job].signals == ["TERM"]
    clock.now = GRACE + 0.5
    executor.round()
    executor.round()
    assert processes.started[job].signals == ["TERM", "KILL"]
    assert store.summary(job).state is JobState.STOPPED  # type: ignore[union-attr]  # the test made it, so it is there


def test_the_shutdown_interrupts_every_job_and_kills_the_stubborn_ones(
    events: pytest.LogCaptureFixture,
) -> None:
    store, processes, clock, executor = _setup(cores=2)
    processes.ends_on_term = False
    first, second = _backup(store), _backup(store, n=1)
    executor.round()
    processes.started[first].terminate = lambda: processes.started[first].end(130)  # type: ignore[method-assign]  # the test replaces the method
    executor.shutdown()
    assert processes.started[second].signals == ["TERM", "KILL"]
    assert clock.now >= GRACE
    assert [store.summary(job).state for job in (first, second)] == [  # type: ignore[union-attr]  # the test made it, so it is there
        JobState.INTERRUPTED,
        JobState.INTERRUPTED,
    ]
    assert {r.__dict__["job"] for r in events.records if r.msg is Event.JOB_INTERRUPTED} == {
        first,
        second,
    }


def test_a_job_being_stopped_stays_stopped_at_the_shutdown() -> None:
    store, processes, _, executor = _setup()
    processes.ends_on_term = False
    job = _backup(store)
    executor.round()
    store.request_stop(job)
    executor.round()
    processes.started[job].end(130)
    executor.shutdown()
    assert store.summary(job).state is JobState.STOPPED  # type: ignore[union-attr]  # the test made it, so it is there


def test_a_process_that_never_ends_is_given_up(events: pytest.LogCaptureFixture) -> None:
    store, processes, _, executor = _setup()
    processes.ends_on_term = False
    job = _backup(store)
    executor.round()
    processes.started[job].kill = lambda: None  # type: ignore[method-assign]  # the test replaces the method
    executor.shutdown()
    assert executor.running == ()
    assert logged(events, Event.JOB_PROCESS_FAILED) == {
        "job": job,
        "exit_code": "",
        "reason": "kill",
    }


def test_a_crashed_job_process_leaves_the_job_interrupted(
    events: pytest.LogCaptureFixture,
) -> None:
    store, processes, _, executor = _setup()
    job = _backup(store)
    executor.round()
    processes.started[job].end(-11)
    executor.round()
    assert store.summary(job).state is JobState.INTERRUPTED  # type: ignore[union-attr]  # the test made it, so it is there
    assert logged(events, Event.JOB_PROCESS_FAILED) == {"job": job, "exit_code": -11}


def test_a_job_that_ended_on_its_own_is_left_as_its_process_stored_it() -> None:
    store, processes, _, executor = _setup()
    job = _backup(store)
    executor.round()
    store.complete(job, status="finished", exit_code=0, result="{}")
    processes.started[job].end(0)
    executor.round()
    assert store.summary(job).state is JobState.FINISHED  # type: ignore[union-attr]  # the test made it, so it is there


def test_interrupted_jobs_of_repeatable_commands_are_queued_again(
    events: pytest.LogCaptureFixture,
) -> None:
    store, _, _, executor = _setup()
    jobs = [
        store.enqueue(command, {}, task=None, actor=None, way="cli", time_limit=None).job
        for command in ("backup", "restore")
    ]
    for job in jobs:
        assert store.take(job) is not None
        store.release(job)
    assert executor.requeue_interrupted() == (jobs[0],)
    assert [store.summary(job).state for job in jobs] == [  # type: ignore[union-attr]  # the test made it, so it is there
        JobState.QUEUED,
        JobState.INTERRUPTED,
    ]
    assert logged(events, Event.JOB_REQUEUED) == {"job": jobs[0], "command": "backup"}


def test_a_started_job_stores_its_process_and_starter() -> None:
    store, processes, _, executor = _setup()
    job = _backup(store)
    executor.round()
    ((_, pid, parent),) = store.left_behind()
    assert (pid, parent) == (processes.started[job].pid, processes.started[job].parent)


def test_a_new_executor_ends_the_jobs_its_predecessor_left_and_queues_them_again(
    events: pytest.LogCaptureFixture,
) -> None:
    store, processes, clock, executor = _setup(cores=3)
    left, kept = _backup(store), _job(store, "restore")
    executor.round()
    assert executor.running == (left,)
    assert store.take(kept) is not None  # a CLI without `serve` runs this one
    store.started(kept, 2000 + kept, 4242)
    store.alive.add(kept)
    later = FakeProcesses(store)
    # Its worker process crashed, and PID 1 took the job process over.
    later.parents[processes.started[left].pid] = 1
    stop = threading.Event()
    stop.set()
    _executor(store, later, clock, cores=3).run(stop)
    assert later.ended_left == [processes.started[left].pid]
    assert store.summary(left).state is JobState.QUEUED  # type: ignore[union-attr]  # repeatable
    assert store.summary(kept).state is JobState.RUNNING  # type: ignore[union-attr]  # its CLI has it
    assert logged(events, Event.JOB_INTERRUPTED) == {"job": left, "exit_code": ""}


def test_a_failing_round_is_logged_and_the_next_one_runs(
    events: pytest.LogCaptureFixture,
) -> None:
    store, processes, _, executor = _setup()
    job = _backup(store)
    failures = iter([RuntimeError("database is locked")])
    heads = store.heads

    def flaky(now: object) -> object:
        failure = next(failures, None)
        if failure is not None:
            raise failure
        return heads(now)  # type: ignore[arg-type]  # `flaky` stands in for `heads`

    store.heads = flaky  # type: ignore[method-assign,assignment]  # the test replaces the method
    stop = threading.Event()
    rounds = iter([False, False, True])
    stop.is_set = lambda: next(rounds, True)  # type: ignore[method-assign]  # the test replaces the method
    stop.wait = lambda _timeout=None: True  # type: ignore[method-assign,assignment]  # the test replaces the method
    executor.run(stop)
    assert any(r.msg is Event.EXECUTOR_FAILED for r in events.records)
    assert processes.started[job].signals == ["TERM"]  # it started, then the shutdown ended it


def test_run_one_runs_only_its_own_job_and_stops_it_when_asked() -> None:
    store, processes, _, executor = _setup(cores=3)
    other, mine = _backup(store), _backup(store, n=1)
    asked = iter([False, True])
    assert executor.run_one(mine, lambda: next(asked, True))
    assert list(processes.started) == [mine]
    assert processes.started[mine].signals == ["TERM"]
    assert store.summary(mine).state is JobState.STOPPED  # type: ignore[union-attr]  # the test made it, so it is there
    assert store.summary(other).state is JobState.QUEUED  # type: ignore[union-attr]  # the test made it, so it is there
    assert not executor.run_one(mine, lambda: False)  # not waiting any more


def test_run_one_waits_for_a_job_that_ends_on_its_own() -> None:
    store, processes, clock, executor = _setup()
    job = _backup(store)
    original = clock.sleep

    def sleep(seconds: float) -> None:
        original(seconds)
        processes.started[job].end(0)

    executor = JobExecutor(
        store,
        processes,
        policies={},
        grace=GRACE,
        capacity=FakeCapacity(),
        paused=lambda: False,
        now=lambda: store.now,
        clock=clock,
        sleep=sleep,
    )
    assert executor.run_one(job, lambda: False)
    assert processes.started[job].signals == []


def test_a_job_that_ended_by_itself_hands_over_to_its_caller_and_a_stopped_one_does_not() -> None:
    """BAK-04: a restore's job hands its switch to the process that ran it, before it returns."""
    store, processes, clock, _ = _setup(cores=3)
    finished: list[int] = []
    original = clock.sleep
    job, stopped = _backup(store), _backup(store, n=1)

    def sleep(seconds: float) -> None:
        original(seconds)
        if job in processes.started:
            processes.started[job].end(0)

    executor = JobExecutor(
        store,
        processes,
        policies={},
        grace=GRACE,
        capacity=FakeCapacity(),
        paused=lambda: False,
        now=lambda: store.now,
        finished=finished.append,
        clock=clock,
        sleep=sleep,
    )
    assert executor.run_one(job, lambda: False)
    assert finished == [job]
    assert executor.run_one(stopped, lambda: True)
    assert finished == [job]  # stopped by its caller: nothing it handed over counts


def test_run_one_answers_the_number_a_restore_gave_its_job_in_the_restored_data() -> None:
    """BAK-04, DAT-10: the waiting command line looks there, never at another job of its number."""
    store, processes, clock, _ = _setup(cores=3)
    original = clock.sleep
    job = _backup(store)

    def sleep(seconds: float) -> None:
        original(seconds)
        if job in processes.started:
            processes.started[job].end(0)

    executor = JobExecutor(
        store,
        processes,
        policies={},
        grace=GRACE,
        capacity=FakeCapacity(),
        paused=lambda: False,
        now=lambda: store.now,
        finished=lambda _job: 7,
        clock=clock,
        sleep=sleep,
    )
    assert executor.run_one(job, lambda: False) == 7


def test_run_one_waits_for_the_next_attempt_of_a_retried_job() -> None:
    store, processes, clock, _ = _setup()
    job = _backup(store)
    attempts = []

    def sleep(seconds: float) -> None:
        clock.sleep(seconds)
        process = processes.started[job]
        if process.code is None:
            attempts.append(job)
            if len(attempts) == 1:  # the job process queues it again, as run_job does
                store.retry(job, JobFailure("tool_failed", {}, 4), store.now + timedelta(seconds=2))
            process.end(4 if len(attempts) == 1 else 0)
        else:
            store.now += timedelta(seconds=1)

    executor = JobExecutor(
        store,
        processes,
        policies=POLICIES,
        grace=GRACE,
        capacity=FakeCapacity(),
        paused=lambda: False,
        now=lambda: store.now,
        clock=clock,
        sleep=sleep,
    )
    assert executor.run_one(job, lambda: False)
    assert attempts == [job, job]
    assert store.get(job).attempt == 2  # type: ignore[union-attr]  # the test made it, so it is there


def test_run_one_takes_a_job_waiting_for_its_retry_out_when_stopped() -> None:
    store, processes, _, executor = _setup()
    job = _backup(store)
    stops = iter([False, False, True])
    original = processes.start

    def start(number: int, lock: int) -> FakeProcess:
        process = original(number, lock)
        store.retry(number, JobFailure("tool_failed", {}, 4), store.now + timedelta(hours=1))
        process.end(4)
        return process

    processes.start = start  # type: ignore[method-assign,assignment]  # the test replaces the method
    assert executor.run_one(job, lambda: next(stops, True))
    assert store.summary(job).state is JobState.STOPPED  # type: ignore[union-attr]  # the test made it, so it is there


def test_the_worker_loop_requeues_runs_and_shuts_down() -> None:
    store, processes, _, executor = _setup()
    interrupted = _backup(store)
    assert store.take(interrupted) is not None
    store.release(interrupted)
    stop = threading.Event()
    calls = 0

    def round_then_stop() -> None:
        nonlocal calls
        calls += 1
        JobExecutor.round(executor)
        stop.set()

    executor.round = round_then_stop  # type: ignore[method-assign]  # the test replaces the method
    executor.run(stop, tick=0)
    assert calls == 1
    assert processes.started[interrupted].signals == ["TERM"]
    assert store.summary(interrupted).state is JobState.INTERRUPTED  # type: ignore[union-attr]  # the test made it, so it is there


def test_run_one_requeues_an_interrupted_repeatable_job_when_restarted(
    events: pytest.LogCaptureFixture,
) -> None:
    """DAT-10, DAT-11: a CLI killed between take and Popen leaves the job interrupted."""
    store, processes, clock, _ = _setup()
    repeatable = _backup(store)
    non_repeatable = _job(store, "restore")
    for number in (repeatable, non_repeatable):
        assert store.take(number) is not None
        store.release(number)

    def sleep(seconds: float) -> None:
        clock.sleep(seconds)
        if repeatable in processes.started:
            processes.started[repeatable].end(0)

    executor = JobExecutor(
        store,
        processes,
        policies=POLICIES,
        grace=GRACE,
        capacity=FakeCapacity(),
        paused=lambda: False,
        now=lambda: store.now,
        clock=clock,
        sleep=sleep,
    )
    assert not executor.run_one(repeatable, lambda: False)
    assert store.summary(repeatable).state is JobState.INTERRUPTED  # type: ignore[union-attr]  # the test made it, so it is there
    assert not executor.run_one(non_repeatable, lambda: False, restarted=True)
    assert store.summary(non_repeatable).state is JobState.INTERRUPTED  # type: ignore[union-attr]  # the test made it, so it is there
    assert executor.run_one(repeatable, lambda: False, restarted=True)
    assert list(processes.started) == [repeatable]
    assert logged(events, Event.JOB_REQUEUED) == {"job": repeatable, "command": "backup"}


def test_run_one_yields_when_another_process_takes_an_interrupted_job() -> None:
    store, _, _, executor = _setup()
    job_id = _backup(store)
    assert store.take(job_id) is not None
    store.release(job_id)
    original_requeue = store.requeue

    def taken_meanwhile(job: int, *, retry: bool) -> int:
        store.alive.add(job)
        return original_requeue(job, retry=retry)

    store.requeue = taken_meanwhile  # type: ignore[method-assign]  # the test replaces the method
    assert not executor.run_one(job_id, lambda: False, restarted=True)


def _ask(store: InMemoryJobStore, processes: FakeProcesses, job: int) -> str:
    """The job's process asks for an approval and ends (DAT-10)."""
    request = ApprovalRequest.ask(
        "backup", {}, needs_input=False, now=store.now, valid_for=timedelta(hours=1)
    )
    assert store.wait(job, request)
    processes.started[job].used = (0.1, 1_000_000)
    processes.started[job].end(6)
    return request.id


def test_a_job_that_asks_leaves_its_slot_and_teaches_nothing() -> None:
    store, processes, _, executor = _setup()
    asking, other = _backup(store, n=1), _backup(store, n=2)
    executor.round()
    assert executor.running == (asking,)
    request = _ask(store, processes, asking)
    executor.round()
    assert executor.running == (other,)  # the waiting job holds no slot
    assert store.demands(["backup"]) == {}  # asking says nothing about what the work needs
    processes.started[other].end(0)
    store.complete(other, status="finished", exit_code=0)
    assert store.approve(asking, request, Approval("anna"))
    executor.round()
    assert executor.running == (asking,)


def test_a_question_nobody_answered_ends_the_job(events: pytest.LogCaptureFixture) -> None:
    store, processes, clock, executor = _setup()
    job = _backup(store)
    executor.round()
    _ask(store, processes, job)
    executor.round()
    store.now += timedelta(hours=2)
    executor.round()
    assert store.summary(job).approval is not None  # type: ignore[union-attr]  # looked for once a minute
    clock.now += executor_module.EXPIRE_SECONDS
    executor.round()
    expired = store.get(job)
    assert expired is not None
    assert (expired.state, expired.error) == (
        JobState.STOPPED,
        JobFailure("job_approval_expired", {}, 130),
    )
    entry = logged(events, Event.JOB_DECIDED)
    assert (entry["job"], entry["decision"]) == (job, "expired")


def test_a_command_line_without_serve_does_not_wait_for_an_approval() -> None:
    store, processes, clock, executor = _setup()
    job = _backup(store)

    def ask(_seconds: float) -> None:
        if job in processes.started and processes.started[job].code is None:
            _ask(store, processes, job)

    executor._sleep = ask
    assert executor.run_one(job, lambda: False) == job
    assert store.summary(job).approval is not None  # type: ignore[union-attr]  # the test made it, so it is there
    assert clock.now == 0
