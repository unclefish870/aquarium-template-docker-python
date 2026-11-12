"""What business modules provide to run their work as a job (DAT-10)."""

from collections.abc import Iterable, Mapping
from typing import Protocol

from app.modules.jobs.domain.job import ArgumentValue, EndedRun, ItemContext, ItemOutcome


class Task(Protocol):
    """A defined piece of batch work, started with `run <name>` (CLI-04).

    A business module implements it in its own application layer; it needs no import of the jobs
    module, because the protocol matches by shape. With processes as workers (DAT-11) the task
    object must be picklable.
    """

    @property
    def name(self) -> str:
        """The task's name, the object of its `run` command, for example `checksum`."""
        ...

    def items(self, arguments: Mapping[str, ArgumentValue]) -> Iterable[str]:
        """Lists the items of a new job, one at a time, so that a large input is streamed (DAT-08).

        Raises:
            AppError: The arguments do not fit, for example a missing folder; no job is created.
        """
        ...

    def process(self, item: str, context: ItemContext) -> ItemOutcome:
        """Processes one item; atomic and idempotent, so that it can be repeated after a stop.

        Raises:
            AppError: The item failed; the job goes on with the next one.
        """
        ...


class JobStart(Protocol):
    """What must hold before a job of a task starts, for example that its external program is there.

    bootstrap.py hands it to `SubmitJob` and `RunItems` by the task's name: the task itself never
    knows what stands behind its ports (SEC-02). It runs when the job is queued, so that no job
    waits for a start that cannot work, and again in the job process before the first item, also
    for `resume job`, `retry job` and a run of a schedule.
    """

    def __call__(self) -> None:
        """Checks it.

        Raises:
            AppError: It does not hold; no job is queued, and a queued job fails with this error.
        """
        ...


class JobEnding(Protocol):
    """What a task does once every item of a job is through, for example a record of the run.

    A business module provides it beside its task; bootstrap.py hands it to `RunItems` by the
    task's name. It runs in the job process after the job finished, also with failed items, and
    not for a stopped or interrupted job, whose `resume job` calls it at its end. It is not
    picklable work: it never goes to the workers. When it fails, the job stays finished and the
    log says `job_end_not_recorded`.
    """

    def __call__(self, run: EndedRun, /) -> None:
        """Records the end of the run.

        Raises:
            AppError: It could not, for example because its database is away.
        """
        ...
