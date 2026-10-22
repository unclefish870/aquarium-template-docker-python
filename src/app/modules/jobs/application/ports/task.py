"""What business modules provide to run their work as a job (DAT-10)."""

from collections.abc import Iterable, Mapping
from typing import Protocol

from app.modules.jobs.domain.job import ArgumentValue, ItemContext, ItemOutcome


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
