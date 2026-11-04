"""Port to the kept output of the job processes (DAT-10, DAT-17)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Literal, Protocol

from app.modules.jobs.domain.job import JobOutput

type Stream = Literal["stdout", "stderr"]


class OutputStore(Protocol):
    """The lines the job processes wrote; every method is one transaction."""

    def append(self, job: int, lines: Sequence[tuple[Stream, str]]) -> None:
        """Adds lines of a job, in the order given; only the newest `OUTPUT_KEPT_LINES` stay.

        Lines of a job that is gone, for example after a restore, are dropped.
        """
        ...

    def output(self, job: int, after: int = 0, limit: int | None = None) -> JobOutput:
        """Returns the job's lines after line `after`, oldest first, at most `limit`.

        Raises:
            JobNotFoundError: There is no such job.
        """
        ...

    def prune(self, before: datetime) -> int:
        """Removes the output of the jobs that ended before `before` (`jobs.output_keep_days`).

        Returns:
            How many jobs lost their output.
        """
        ...
