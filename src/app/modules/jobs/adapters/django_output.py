"""Adapter: the output of the job processes in the table `job_output` (DAT-10, DAT-17).

The executor adds the lines while a job runs; a job keeps its newest `OUTPUT_KEPT_LINES` and counts
the older ones it dropped. The clean-up removes the output of jobs that ended long enough ago and
marks them, so that the interface can tell "gone" from "the job wrote nothing".
"""

from collections.abc import Sequence
from datetime import datetime
from itertools import batched
from typing import Any

from app.modules.jobs.application.ports.output_store import Stream
from app.modules.jobs.domain.job import (
    OUTPUT_KEPT_LINES,
    JobNotFoundError,
    JobOutput,
    OutputLine,
)
from app.platform.orm import retried, retrying, translated

# Django is imported inside the methods, once it is set up in this process.
# ruff: noqa: PLC0415

# Jobs whose output one statement removes.
_REMOVED = 500


class DjangoJobOutput:
    """Lines in the table `job_output`.

    Args:
        kept: The newest lines a job keeps.
    """

    def __init__(self, kept: int = OUTPUT_KEPT_LINES) -> None:
        self._kept = kept

    def append(self, job: int, lines: Sequence[tuple[Stream, str]]) -> None:
        """Adds lines of a job; only its newest lines stay, the others are counted as dropped."""
        from django.db.models import F

        from app.modules.jobs.adapters.models import JobOutput as Row

        if not lines:
            return

        def added() -> None:
            if not _jobs().filter(id=job).exists():
                return  # a restore replaced the job table meanwhile
            Row.objects.bulk_create(Row(job_id=job, stream=s, text=text) for s, text in lines)
            excess = Row.objects.filter(job_id=job).count() - self._kept
            if excess > 0:
                oldest = (
                    Row.objects.filter(job_id=job)
                    .order_by("id")
                    .values_list("id", flat=True)[:excess]
                )
                Row.objects.filter(id__in=list(oldest)).delete()
                _jobs().filter(id=job).update(output_dropped=F("output_dropped") + excess)

        with translated():
            retried(added)

    def output(self, job: int, after: int = 0, limit: int | None = None) -> JobOutput:
        """Returns the job's lines after line `after`, oldest first, at most `limit`.

        Raises:
            JobNotFoundError: There is no such job.
        """
        from app.modules.jobs.adapters.models import JobOutput as Row

        with translated():
            found = _jobs().filter(id=job).values_list("output_dropped", "output_removed").first()
            if found is None:
                raise JobNotFoundError("job_not_found", job=job)
            rows = (
                Row.objects.filter(job_id=job, id__gt=after)
                .order_by("id")
                .values_list("id", "stream", "text")
            )
            lines = tuple(
                OutputLine(number, stream, text)
                for number, stream, text in (rows if limit is None else rows[:limit])
            )
        dropped, removed = found
        return JobOutput(lines, lines[-1].id if lines else after, dropped, bool(removed))

    def prune(self, before: datetime) -> int:
        """Removes the output of the jobs that ended before `before` and marks them.

        Args:
            before: Jobs that ended earlier lose their output (`jobs.output_keep_days`).

        Returns:
            How many jobs lost their output.
        """
        from django.db.models import Exists, OuterRef
        from django.db.models.functions import Coalesce

        from app.modules.jobs.adapters.models import JobOutput as Row

        with translated():
            jobs = list(
                _jobs()
                .annotate(at=Coalesce("ended", "updated"))
                .filter(
                    Exists(Row.objects.filter(job_id=OuterRef("id"))),
                    status__in=("finished", "stopped"),
                    at__lt=before.replace(microsecond=0),
                    output_removed=False,
                )
                .order_by("id")
                .values_list("id", flat=True)
            )
        if not jobs:
            return 0
        for attempt in retrying():
            with translated(), attempt:
                for part in batched(jobs, _REMOVED, strict=False):
                    Row.objects.filter(job_id__in=part).delete()
                    _jobs().filter(id__in=part).update(output_removed=True)
        return len(jobs)


def _jobs() -> Any:  # Any (QUA-02): Django's manager, known once Django is set up
    from app.modules.jobs.adapters.models import Job

    return Job.objects
