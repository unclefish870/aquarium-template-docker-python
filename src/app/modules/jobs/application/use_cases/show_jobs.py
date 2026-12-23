"""Use cases `dir job` and `type job` (CLI-04), and reading a job's output."""

from collections.abc import Callable
from datetime import datetime

from app.kernel.errors import InvocationError, NotAllowedError
from app.kernel.json_value import JsonValue
from app.kernel.paging import cut, position
from app.kernel.requester import Requester
from app.modules.jobs.application.ports.job_store import JobStore
from app.modules.jobs.application.ports.output_store import OutputStore
from app.modules.jobs.application.ports.queue_store import QueueStore
from app.modules.jobs.domain.job import (
    FAILURES_SHOWN,
    WAITING,
    JobDetails,
    JobList,
    JobNotFoundError,
    JobOutput,
    JobState,
    ShownState,
)


class ListJobs:
    """Lists the jobs, newest first.

    Args:
        store: The job table.
    """

    def __init__(self, store: JobStore) -> None:
        self._store = store

    def __call__(  # noqa: PLR0913 - the options of `dir job`
        self,
        status: str | None = None,
        *,
        reverse: bool = False,
        limit: int | None = None,
        after: str | None = None,
        schedule: str | None = None,
        ended_after: str | None = None,
        ended_before: str | None = None,
    ) -> JobList:
        """Runs `dir job`.

        Args:
            status: Only jobs in this state; `waiting` for those that wait for an approval.
            schedule: Only the runs of this schedule, its history.
            reverse: Oldest first.
            limit: At most this many jobs.
            after: The cursor of the page before.
            ended_after: Only jobs that ended at or after this time, ISO 8601; without a time
                zone in the program's local time.
            ended_before: Only jobs that ended before this time.

        Returns:
            The jobs, and the cursor of the next page if there is one.

        Raises:
            InvocationError: The cursor or a time is not valid.
        """
        state: ShownState | None = None
        if status:
            state = WAITING if status == WAITING else JobState(status)
        start = position(after, int)
        jobs = self._store.jobs(
            state,
            None if limit is None else limit + 1,  # one more tells whether a next page exists
            after=None if start is None else int(start[0]),
            oldest_first=reverse,
            schedule=schedule,
            ended=(_moment(ended_after), _moment(ended_before)),
        )
        page, following = cut(jobs, limit, lambda job: (job.id,))
        if any(job.ended is not None for job in page):
            # A job whose process still holds it shows as running (DAT-10).
            running = set(self._store.running())
            page = tuple(
                job.as_running() if job.ended is not None and job.id in running else job
                for job in page
            )
        return JobList(page, following)


def _moment(text: str | None) -> datetime | None:
    """A time as `--ended-after` takes it: ISO 8601, local time when it names no zone."""
    if text is None:
        return None
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        raise InvocationError("time_invalid", time=text) from None
    return moment if moment.tzinfo is not None else moment.astimezone()


class ShowJob:
    """Shows one job with its arguments, failed items, error and the attempts before.

    Args:
        store: The job table.
        queue: The queue, which keeps a job's error and result.
        output: What the job processes wrote.
        parse: Reads the result the job process stored as JSON text.
    """

    def __init__(
        self,
        store: JobStore,
        queue: QueueStore,
        output: OutputStore,
        parse: Callable[[str], JsonValue],
    ) -> None:
        self._store = store
        self._queue = queue
        self._output = ReadOutput(store, output)
        self._parse = parse

    def __call__(self, job: int, *, requester: Requester, output: bool = False) -> JobDetails:
        """Runs `type job <id> [--output]`.

        Args:
            job: The job.
            requester: Who asks; the output is only for the job's account and administrators.
            output: Also return the kept output of its process.

        Raises:
            JobNotFoundError: There is no such job.
            NotAllowedError: The output of another account's job, or of the terminal's.
        """
        summary = self._store.summary(job)
        if summary is None:
            raise JobNotFoundError("job_not_found", job=job)
        queued = self._queue.get(job)
        if summary.ended is not None and job in self._queue.running():
            # Its process stored the end and still holds the job: no ending to show yet (DAT-10).
            summary = summary.as_running()
            queued = queued.as_running() if queued is not None else None
        return JobDetails(
            summary,
            self._store.arguments(job),
            self._store.failures(job, FAILURES_SHOWN),
            queued.error if queued else None,
            self._queue.attempts(job),
            self._output(job, requester=requester) if output else None,
            None if queued is None or queued.result is None else self._parse(queued.result),
        )


class ReadOutput:
    """The kept output of one job, for its account and administrators.

    The output is closer to the log than to the job list: it may name files and items of the
    account's work, so only the account that queued the job sees it, and administrators.

    Args:
        store: The job table.
        output: What the job processes wrote.
    """

    def __init__(self, store: JobStore, output: OutputStore) -> None:
        self._store = store
        self._output = output

    def __call__(
        self, job: int, *, requester: Requester, after: int = 0, limit: int | None = None
    ) -> JobOutput:
        """Returns the job's lines after line `after`, at most `limit`.

        Raises:
            JobNotFoundError: There is no such job.
            NotAllowedError: Another account's job, or the terminal's.
        """
        summary = self._store.summary(job)
        if summary is None:
            raise JobNotFoundError("job_not_found", job=job)
        if not requester.admin and summary.actor != requester.account:
            raise NotAllowedError("not_allowed")
        return self._output.output(job, after, limit)
