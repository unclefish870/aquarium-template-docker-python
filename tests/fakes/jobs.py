"""Fakes for the ports of the jobs module (QUA-09); the contract tests keep the store honest."""

import itertools
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from app.kernel.errors import DomainError
from app.modules.jobs import (
    ArgumentValue,
    Counts,
    ItemContext,
    ItemFailure,
    JobState,
    JobSummary,
)
from app.modules.jobs.domain.job import ItemResult, ItemState, state_of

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
    task: str
    arguments: dict[str, ArgumentValue]
    status: str = "running"
    listed: bool = False
    stop: bool = False
    items: dict[str, _Item] = field(default_factory=dict)


class InMemoryJobStore:
    """Jobs in memory; `alive` lists jobs another process holds."""

    def __init__(self) -> None:
        self._jobs: dict[int, _Job] = {}
        self._held: set[int] = set()
        self.alive: set[int] = set()
        self._seq = itertools.count(1)

    def create(self, task: str, arguments: Mapping[str, ArgumentValue]) -> int:
        job = len(self._jobs) + 1
        self._jobs[job] = _Job(job, task, dict(arguments))
        return job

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

    def add_items(self, job: int, items: Iterable[str], batch: int) -> int:  # noqa: ARG002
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

    def reset_failed(self, job: int) -> int:
        failed = [i for i in self._jobs[job].items.values() if i.state is ItemState.FAILED]
        for item in failed:
            item.state, item.result = ItemState.PENDING, None
        return len(failed)

    def set_status(self, job: int, status: str) -> None:
        self._jobs[job].status, self._jobs[job].stop = status, False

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
        state = state_of(found.status, alive=alive, failed=counts.failed)
        return JobSummary(job, found.task, state, MOMENT, MOMENT, counts)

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

    def jobs(self, state: JobState | None, limit: int | None) -> tuple[JobSummary, ...]:
        summaries = [self.summary(job) for job in sorted(self._jobs, reverse=True)]
        found = [s for s in summaries if s is not None and (state is None or s.state is state)]
        return tuple(found[:limit])

    def running(self) -> tuple[int, ...]:
        return tuple(job.id for job in self.jobs(JobState.RUNNING, None))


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
