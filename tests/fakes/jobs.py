"""Fakes for the ports of the jobs module (QUA-09); the contract tests keep the store honest."""

import itertools
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from app.kernel.approval import Approval
from app.kernel.errors import DomainError
from app.modules.jobs import (
    ApprovalRequest,
    ArgumentValue,
    Counts,
    Demand,
    Enqueued,
    ItemContext,
    ItemFailure,
    JobAttempt,
    JobFailure,
    JobNotFoundError,
    JobOutput,
    JobState,
    JobSummary,
    OutputLine,
    QueuedJob,
    Supply,
    Taken,
    Usage,
)
from app.modules.jobs.application.ports.output_store import Stream
from app.modules.jobs.application.slots import Head, learned
from app.modules.jobs.domain.job import (
    OUTPUT_KEPT_LINES,
    ItemResult,
    ItemState,
    JobRunningError,
    ShownState,
    average_cpu,
    share_of,
    state_of,
)

MOMENT = datetime(2026, 10, 22, 9, 30, tzinfo=UTC)


@dataclass
class _Item:
    seq: int
    item: str
    state: ItemState = ItemState.PENDING
    result: ItemResult | None = None


@dataclass
class _Job:
    id: int
    command: str
    task: str | None
    arguments: dict[str, ArgumentValue]
    actor: str | None = None
    way: str = "cli"
    status: str = "queued"
    time_limit: int | None = None
    listed: bool = False
    stop: bool = False
    items: dict[str, _Item] = field(default_factory=dict)
    exit_code: int | None = None
    result: str | None = None
    error: JobFailure | None = None
    priority: int = 0
    attempt: int = 1
    due: datetime | None = None
    created: datetime = MOMENT
    started: datetime | None = None
    ended: datetime | None = None
    usage: Usage | None = None
    load: tuple[float, int] | None = None
    attempts: list[JobAttempt] = field(default_factory=list)
    schedule: str | None = None
    access: str | None = None
    pid: int | None = None
    parent: int | None = None
    asked: ApprovalRequest | None = None
    approval: Approval | None = None


class InMemoryJobStore:
    """Jobs and the queue in memory; `alive` lists jobs whose process runs (it holds the lock).

    `take` puts the job into `alive`; `release` is the job process ending. `now` is the time
    the store compares due jobs with and stamps starts with.
    """

    def __init__(self) -> None:
        self._jobs: dict[int, _Job] = {}
        self._held: set[int] = set()
        self.alive: set[int] = set()
        self._seq = itertools.count(1)
        self.shared = 0
        self.now = MOMENT

    def new(self, task: str = "fake", arguments: Mapping[str, ArgumentValue] | None = None) -> int:
        """A waiting item job, as `SubmitJob` queues it."""
        return self.enqueue(
            f"run_{task}", arguments or {}, task=task, actor=None, way="cli", time_limit=None
        ).job

    def release(self, job: int) -> None:
        """The job's process ended: its lock is free."""
        self.alive.discard(job)

    @contextmanager
    def hold(self, job: int) -> Iterator[bool]:
        if job in self._held or job in self.alive:
            yield False
            return
        self._held.add(job)
        try:
            yield True
        finally:
            self._held.discard(job)

    @contextmanager
    def share_data(self) -> Iterator[None]:
        self.shared += 1
        try:
            yield
        finally:
            self.shared -= 1

    def add_items(self, job: int, items: Iterable[str], batch: int) -> int:  # noqa: ARG002 - the port's signature
        added = 0
        for item in items:
            if item not in self._jobs[job].items:
                self._jobs[job].items[item] = _Item(next(self._seq), item)
                added += 1
        return added

    def status(self, job: int) -> str:
        """The stored status, as the job table holds it."""
        return self._jobs[job].status

    def mark_listed(self, job: int) -> None:
        self._jobs[job].listed = True

    def listed(self, job: int) -> bool:
        return self._jobs[job].listed

    def pending(self, job: int, limit: int, after: int = 0) -> list[tuple[int, str]]:
        found = [
            (i.seq, i.item)
            for i in self._jobs[job].items.values()
            if i.state is ItemState.PENDING and i.seq > after
        ]
        return sorted(found)[:limit]

    def record(self, job: int, results: Sequence[ItemResult]) -> None:
        by_seq = {i.seq: i for i in self._jobs[job].items.values()}
        for result in results:
            if result.state is not None:
                by_seq[result.seq].state = result.state
                by_seq[result.seq].result = result

    def _reset_failed(self, job: int) -> int:
        failed = [i for i in self._jobs[job].items.values() if i.state is ItemState.FAILED]
        for item in failed:
            item.state, item.result = ItemState.PENDING, None
        return len(failed)

    def set_status(self, job: int, status: str) -> None:
        found = self._jobs[job]
        found.status, found.stop = status, False
        if status in {"finished", "stopped"}:  # the real table falls back to `updated`
            found.ended = found.ended or self.now

    def request_stop(self, job: int) -> None:
        self._jobs[job].stop = True

    def stop_requested(self, job: int) -> bool:
        return self._jobs[job].stop

    def summary(self, job: int) -> JobSummary | None:
        if job not in self._jobs:
            return None
        found = self._jobs[job]
        counts = Counts(
            **{
                state.value: sum(1 for i in found.items.values() if i.state is state)
                for state in ItemState
            }
        )
        alive = job in self._held or job in self.alive
        state = state_of(found.status, alive=alive, failed=counts.failed, exit_code=found.exit_code)
        used = found.usage
        cpu, memory = found.load or (None, None)
        if used is not None:
            cpu, memory = average_cpu(used.cpu_seconds, used.seconds), used.max_rss
        return JobSummary(
            job, found.command, found.task, state, MOMENT, MOMENT, counts, found.exit_code,
            found.actor, found.attempt, found.schedule, cpu, memory, found.started, found.ended,
            found.asked,
        )  # fmt: skip

    def arguments(self, job: int) -> Mapping[str, ArgumentValue]:
        return self._jobs[job].arguments

    def failures(self, job: int, limit: int) -> tuple[ItemFailure, ...]:
        failed = sorted(
            (i for i in self._jobs[job].items.values() if i.state is ItemState.FAILED),
            key=lambda i: i.seq,
        )
        return tuple(
            ItemFailure(
                i.item,
                (i.result and i.result.error) or "item_unexpected",
                dict(i.result.params) if i.result else {},
                i.result.error_id if i.result else None,
            )
            for i in failed[:limit]
        )

    def failure_codes(self, job: int) -> tuple[int, ...]:
        return tuple(
            sorted(
                {
                    i.result.exit_code
                    for i in self._jobs[job].items.values()
                    if i.state is ItemState.FAILED and i.result and i.result.exit_code is not None
                }
            )
        )

    def jobs(  # noqa: PLR0913 - the options of `dir job`
        self,
        state: ShownState | None,
        limit: int | None,
        *,
        after: int | None = None,
        oldest_first: bool = False,
        schedule: str | None = None,
        ended: tuple[datetime | None, datetime | None] = (None, None),
    ) -> tuple[JobSummary, ...]:
        numbers = sorted(self._jobs, reverse=not oldest_first)
        if schedule is not None:
            numbers = [n for n in numbers if self._jobs[n].schedule == schedule]
        since, before = ended
        if since is not None or before is not None:
            numbers = [
                n
                for n in numbers
                if (at := self._jobs[n].ended) is not None
                and (since is None or at >= since)
                and (before is None or at < before)
            ]
        if after is not None:
            numbers = [n for n in numbers if (n > after if oldest_first else n < after)]
        summaries = [self.summary(job) for job in numbers]
        found = [
            s for s in summaries if s is not None and (state is None or s.shown_state == state)
        ]
        return tuple(found[:limit])

    def running(self) -> tuple[int, ...]:
        return tuple(sorted(self.alive | self._held))

    # The queue (QueueStore).

    def enqueue(  # noqa: PLR0913 - as the port
        self,
        command: str,
        arguments: Mapping[str, ArgumentValue],
        *,
        task: str | None,
        actor: str | None,
        way: str,
        time_limit: int | None,
        priority: int = 0,
        due: datetime | None = None,
        schedule: str | None = None,
        access: str | None = None,
    ) -> Enqueued:
        share = share_of(actor, way)
        for found in sorted(self._jobs.values(), key=lambda j: j.id):
            same = (found.command, found.arguments, share_of(found.actor, found.way), found.access)
            if (
                found.status == "queued"
                and not found.stop
                and same == (command, arguments, share, access)
            ):
                return Enqueued(found.id, merged=True)
        job = max(self._jobs, default=0) + 1
        self._jobs[job] = _Job(
            job, command, task, dict(arguments), actor, way, time_limit=time_limit,
            priority=priority, due=due, created=self.now, schedule=schedule, access=access,
        )  # fmt: skip
        return Enqueued(job)

    def take(self, job: int | None = None) -> Taken | None:
        waiting = sorted(n for n, j in self._jobs.items() if j.status == "queued" and self._due(j))
        for candidate in waiting:
            if (job is not None and candidate != job) or candidate in self._held:
                continue
            self._jobs[candidate].status = "running"
            self._jobs[candidate].started = self.now
            self.alive.add(candidate)
            found = self.get(candidate)
            assert found is not None
            return Taken(found, -1)
        return None

    def heads(self, now: datetime) -> tuple[Head, ...]:
        firsts: dict[str, _Job] = {}
        for found in sorted(self._jobs.values(), key=lambda j: (-j.priority, j.id)):
            if found.status == "queued" and (found.due is None or found.due <= now):
                firsts.setdefault(share_of(found.actor, found.way), found)
        heads = []
        for share, found in firsts.items():
            starts = [
                j.started
                for j in self._jobs.values()
                if j.started is not None and share_of(j.actor, j.way) == share
            ]
            queued = self.get(found.id)
            assert queued is not None
            heads.append(Head(queued, max(starts, default=None)))
        return tuple(heads)

    def demands(self, commands: Collection[str]) -> Mapping[str, Demand]:
        found: dict[str, Demand] = {}
        for command in commands:
            runs = [
                (j.usage.cpu_seconds, j.usage.max_rss, j.usage.seconds)
                for j in sorted(self._jobs.values(), key=lambda j: -j.id)
                if j.command == command and j.usage is not None
            ][:5]
            if runs:
                found[command] = learned(runs)
        return found

    def record_usage(self, job: int, usage: Usage) -> None:
        self._jobs[job].usage = usage

    def record_load(self, job: int, cpu_percent: float, rss: int) -> None:
        if self._jobs[job].status == "running":
            self._jobs[job].load = (cpu_percent, rss)

    def retry(self, job: int, failure: JobFailure, due: datetime) -> bool:
        found = self._jobs[job]
        if found.stop:
            found.status, found.stop = "stopped", False
            found.exit_code, found.error = failure.exit_code, failure
            return False
        found.attempts.append(JobAttempt(found.attempt, self.now, failure))
        found.status, found.stop, found.attempt, found.due = "queued", False, found.attempt + 1, due
        found.exit_code, found.result, found.error = None, None, None
        return True

    def attempts(self, job: int) -> tuple[JobAttempt, ...]:
        return tuple(self._jobs[job].attempts)

    def _due(self, job: _Job) -> bool:
        return job.due is None or job.due <= self.now

    def get(self, job: int) -> QueuedJob | None:
        found = self._jobs.get(job)
        summary = self.summary(job)
        if found is None or summary is None:
            return None
        # Marked finished or stopped by the runner, its end not stored yet: it still runs.
        finishing = found.status in {"finished", "stopped"} and found.exit_code is None
        alive = job in self._held or job in self.alive
        state = JobState.RUNNING if finishing and alive else summary.state
        return QueuedJob(
            found.id, found.command, found.task, dict(found.arguments), found.actor, found.way,
            state, found.time_limit, found.exit_code, found.result, found.error,
            found.priority, found.attempt, found.created, found.started, access=found.access,
            approval=found.asked,
        )  # fmt: skip

    def requeue(self, job: int, *, retry: bool) -> int:
        found = self._jobs[job]
        waits = found.status in {"queued", "waiting"}
        if waits or (found.status == "running" and job in self.alive):
            raise JobRunningError(f"job_{found.status}", job=job)
        reset = self._reset_failed(job) if retry else 0
        found.status, found.stop, found.exit_code, found.result, found.error = (
            "queued", False, None, None, None
        )  # fmt: skip
        found.attempt, found.due, found.approval = 1, None, None
        return reset

    def complete(
        self,
        job: int,
        *,
        status: str,
        exit_code: int,
        result: str | None = None,
        error: JobFailure | None = None,
    ) -> None:
        found = self._jobs[job]
        found.status, found.stop, found.ended = status, False, self.now
        found.exit_code, found.result, found.error = exit_code, result, error

    def cancel(self, job: int) -> bool:
        found = self._jobs[job]
        if found.status not in {"queued", "waiting"}:
            return False
        self._ended_unrun(found, None)
        return True

    def _ended_unrun(self, found: _Job, error: JobFailure | None) -> None:
        found.status, found.stop, found.exit_code = "stopped", False, 130
        found.ended, found.error, found.asked, found.approval = self.now, error, None, None

    def wait(self, job: int, approval: ApprovalRequest) -> bool:
        found = self._jobs[job]
        if found.stop:
            self.stopped(job)
            return False
        found.status, found.asked = "waiting", approval
        return True

    def approve(self, job: int, request: str, approval: Approval) -> bool:
        found = self._jobs[job]
        asked = found.asked
        if asked is None or asked.id != request or asked.expires <= self.now or found.stop:
            return False
        found.status, found.asked, found.approval, found.due = "queued", None, approval, None
        return True

    def reject(self, job: int) -> bool:
        found = self._jobs[job]
        if found.asked is None:
            return False
        self._ended_unrun(found, JobFailure("job_rejected", {}, 130))
        return True

    def take_approval(self, job: int) -> Approval | None:
        found = self._jobs[job]
        approval, found.approval = found.approval, None
        return approval

    def expire(self) -> tuple[int, ...]:
        late = [j for j in self._jobs.values() if j.asked and j.asked.expires <= self.now]
        for found in late:
            self._ended_unrun(found, JobFailure("job_approval_expired", {}, 130))
        return tuple(sorted(found.id for found in late))

    def stopped(self, job: int, error: JobFailure | None = None) -> None:
        found = self._jobs[job]
        if found.status == "finished":
            return
        found.status, found.stop, found.ended = "stopped", False, self.now
        found.asked, found.approval = None, None
        found.exit_code = error.exit_code if error else (found.exit_code or 130)
        found.error = error or found.error

    def started(self, job: int, pid: int, parent: int) -> None:
        self._jobs[job].pid, self._jobs[job].parent = pid, parent

    def left_behind(self) -> tuple[tuple[QueuedJob, int, int], ...]:
        return tuple(
            (queued, found.pid, found.parent)
            for job, found in sorted(self._jobs.items())
            if found.status == "running"
            and found.pid is not None
            and found.parent is not None
            and job in self.alive
            and (queued := self.get(job)) is not None
        )

    def interrupt(self, job: int) -> None:
        found = self._jobs[job]
        if found.status not in {"finished", "queued", "waiting"}:
            found.status, found.stop = "running", False

    def interrupted(self) -> tuple[QueuedJob, ...]:
        found = (self.get(job) for job in sorted(self._jobs))
        return tuple(j for j in found if j is not None and j.state is JobState.INTERRUPTED)

    def restored(self, job: QueuedJob, *, exit_code: int, result: str) -> int:
        for found in self._jobs.values():
            if found.status in {"queued", "waiting", "running"}:
                found.status, found.exit_code, found.asked = "stopped", 130, None
                found.error = JobFailure("job_restored", {}, 130)
        number = job.id if job.id not in self._jobs else max(self._jobs) + 1
        self._jobs[number] = _Job(
            number, job.command, job.task, dict(job.arguments), job.actor, job.way, "finished",
            job.time_limit, exit_code=exit_code, result=result,
        )  # fmt: skip
        return number


class InMemoryJobOutput:
    """The output of the job processes in memory, beside an `InMemoryJobStore`.

    `prune` removes the output of ended jobs whatever their age; the contract tests cover the
    time on the real store only, since the fake keeps no end times.
    """

    def __init__(self, store: InMemoryJobStore, kept: int = OUTPUT_KEPT_LINES) -> None:
        self._store = store
        self._kept = kept
        self._lines: dict[int, list[OutputLine]] = {}
        self._dropped: dict[int, int] = {}
        self._removed: set[int] = set()
        self._seq = itertools.count(1)

    def append(self, job: int, lines: Sequence[tuple[Stream, str]]) -> None:
        if self._store.get(job) is None:
            return
        kept = self._lines.setdefault(job, [])
        kept += [OutputLine(next(self._seq), stream, text) for stream, text in lines]
        excess = len(kept) - self._kept
        if excess > 0:
            del kept[:excess]
            self._dropped[job] = self._dropped.get(job, 0) + excess

    def output(self, job: int, after: int = 0, limit: int | None = None) -> JobOutput:
        if self._store.get(job) is None:
            raise JobNotFoundError("job_not_found", job=job)
        lines = tuple(line for line in self._lines.get(job, []) if line.id > after)[:limit]
        last = lines[-1].id if lines else after
        return JobOutput(lines, last, self._dropped.get(job, 0), job in self._removed)

    def prune(self, before: datetime) -> int:  # noqa: ARG002 - see the class
        ended = {JobState.FINISHED, JobState.FAILED, JobState.STOPPED}
        gone = [
            job
            for job, lines in self._lines.items()
            if lines and (found := self._store.get(job)) is not None and found.state in ended
        ]
        for job in gone:
            del self._lines[job]
            self._removed.add(job)
        return len(gone)


class FakeTask:
    """A task over fixed items; `fail` and `skip` decide their outcome, `seen` records calls."""

    name = "fake"

    def __init__(
        self,
        items: Iterable[str],
        *,
        fail: Mapping[str, BaseException] | None = None,
        skip: Iterable[str] = (),
        during: Callable[[str], None] | None = None,
    ) -> None:
        self._items = list(items)
        self._fail = dict(fail or {})
        self._skip = set(skip)
        self._during = during
        self.seen: list[tuple[str, ItemContext]] = []

    def items(self, arguments: Mapping[str, ArgumentValue]) -> Iterator[str]:
        if arguments.get("refuse"):
            raise DomainError("folder_missing", path="/data/x")
        yield from self._items

    def process(self, item: str, context: ItemContext) -> Literal["done", "skipped"]:
        self.seen.append((item, context))
        if self._during is not None:
            self._during(item)
        if item in self._fail:
            raise self._fail[item]
        return "skipped" if item in self._skip else "done"


class FakeInterruption:
    """A signal that arrives when `fire` is called, for example from a task's `during` hook."""

    def __init__(self) -> None:
        self._fired = False

    def fire(self, _item: str = "") -> None:
        self._fired = True

    @contextmanager
    def watch(self) -> Iterator[Callable[[], bool]]:
        yield lambda: self._fired


class FakeProcess:
    """A job process that ends when the test or a signal says so; it records the signals."""

    def __init__(self, store: InMemoryJobStore, job: int, *, ends_on_term: bool) -> None:
        self._store = store
        self.job = job
        self.code: int | None = None
        self.signals: list[str] = []
        self._ends_on_term = ends_on_term
        self.used: tuple[float, int] | None = None
        self.using: tuple[float, int] | None = None
        self.pid = 1000 + job
        self.parent = 7  # the worker process that started it

    def poll(self) -> int | None:
        return self.code

    def terminate(self) -> None:
        self.signals.append("TERM")
        if self._ends_on_term:
            self.end(130)

    def kill(self) -> None:
        self.signals.append("KILL")
        self.end(-9)

    def usage(self) -> tuple[float, int] | None:
        return self.used if self.code is not None else None

    def load(self) -> tuple[float, int] | None:
        """What the test set as `using`, while the process runs."""
        return self.using if self.code is None else None

    def end(self, code: int = 0) -> None:
        """The process exits; its lock is free."""
        if self.code is None:
            self.code = code
            self._store.release(self.job)


class FakeProcesses:
    """Starts fake job processes; `ends_on_term` decides whether SIGTERM ends them."""

    def __init__(self, store: InMemoryJobStore, *, ends_on_term: bool = True) -> None:
        self._store = store
        self.ends_on_term = ends_on_term
        self.started: dict[int, FakeProcess] = {}
        self.parents: dict[int, int] = {}
        """The current parent of each process another executor started; missing: its starter."""
        self.ended_left: list[int] = []

    def end_left(self, pid: int, parent: int, grace: float) -> bool:  # noqa: ARG002 - the port's signature
        if self.parents.get(pid, parent) == parent:
            return False
        self.ended_left.append(pid)
        self._store.release(pid - 1000)
        return True

    def start(self, job: int, lock: int) -> FakeProcess:  # noqa: ARG002 - the port's signature
        process = FakeProcess(self._store, job, ends_on_term=self.ends_on_term)
        self.started[job] = process
        return process


class FakeCapacity:
    """What the container offers, as the test sets it in `offer`."""

    def __init__(self, cores: int = 4) -> None:
        self.offer = Supply(cores)

    def supply(self) -> Supply:
        return self.offer


class Clock:
    """Monotonic seconds that only move when a test moves them."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class SequentialWorkers:
    """Workers that process one item after another, in the test's own thread."""

    def map[T, R](
        self, function: Callable[[T], R], items: Iterable[T], stop: Callable[[], bool]
    ) -> Iterator[R]:
        """Applies the function to each item until `stop` is true."""
        for item in items:
            if stop():
                return
            yield function(item)
