"""Port to the queue (DAT-10): every long-running command is a job that waits its turn."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.kernel.approval import Approval
from app.modules.jobs.application.slots import Demand, Head
from app.modules.jobs.domain.job import (
    ApprovalRequest,
    ArgumentValue,
    JobAttempt,
    JobFailure,
    QueuedJob,
    Usage,
)


@dataclass(frozen=True, slots=True)
class Taken:
    """A job the executor took from the queue.

    Attributes:
        job: The job, now running.
        lock: The open file descriptor of the job's lock; the job process keeps it, so that the
            job counts as running exactly as long as that process lives (DAT-10).
    """

    job: QueuedJob
    lock: int


@dataclass(frozen=True, slots=True)
class Enqueued:
    """A job the queue holds for a call.

    Attributes:
        job: Its number.
        merged: An identical job of the same share was waiting already; the call got that one
           .
    """

    job: int
    merged: bool = False


class QueueStore(Protocol):
    """The queue in the job table; every method is one transaction."""

    def enqueue(  # noqa: PLR0913 - one value per column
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
        """Puts a job into the queue, or finds the identical one that waits already.

        A job is identical when its command and arguments are the same, it counts against the
        same share (account, terminal or schedules) and came through the same access, or none;
        it must still wait, not run.

        Args:
            command: The command's key.
            arguments: The use case's arguments.
            task: The task of an item job; `None` for other commands.
            actor: The account; `None` in a terminal.
            way: `cli`, `web`, `api`, `mcp` or `schedule`.
            time_limit: Seconds the job may run, `None` without a limit.
            priority: Higher runs sooner, -100 to 100.
            due: Not before this time; `None` at once.
            schedule: The schedule whose run it is.
            access: The access from outside it came through (UI-18).
        """
        ...

    def take(self, job: int | None = None) -> Taken | None:
        """Takes this waiting job, or the oldest that is due, atomically, and locks it (DAT-10).

        Returns:
            The job, now running, with its lock; `None` if none waits, or this one does not.
        """
        ...

    def heads(self, now: datetime) -> tuple[Head, ...]:
        """The first waiting job of each share that is due now, for `fair_order`.

        Within a share the first is the one of highest priority, then the oldest; each comes
        with the last start of a job of its share.
        """
        ...

    def demands(self, commands: Collection[str]) -> Mapping[str, Demand]:
        """What jobs of these commands needed in their recent runs."""
        ...

    def record_usage(self, job: int, usage: Usage) -> None:
        """Stores what the job's process used, for the demand of its command."""
        ...

    def record_load(self, job: int, cpu_percent: float, rss: int) -> None:
        """Stores what the running job uses now, for the job and status pages."""
        ...

    def retry(self, job: int, failure: JobFailure, due: datetime) -> bool:
        """Keeps the failed attempt and queues the job again for its next one.

        A job that `stop job` asked to stop meanwhile is stopped instead, with the failure.

        Returns:
            Whether it was queued again.
        """
        ...

    def attempts(self, job: int) -> tuple[JobAttempt, ...]:
        """The attempts of the job that failed and were retried, first first."""
        ...

    def get(self, job: int) -> QueuedJob | None:
        """Returns the job, `None` if it does not exist."""
        ...

    def running(self) -> tuple[int, ...]:
        """Returns the jobs whose process runs now, in this or another process."""
        ...

    def requeue(self, job: int, *, retry: bool) -> int:
        """Puts a job that ended back into the queue, its stored result cleared.

        Args:
            job: The job.
            retry: Set its failed items back to pending first (`retry job`).

        Returns:
            The number of items set back to pending.
        """
        ...

    def complete(
        self,
        job: int,
        *,
        status: str,
        exit_code: int,
        result: str | None = None,
        error: JobFailure | None = None,
    ) -> None:
        """Stores how the job process ended the job.

        Args:
            job: The job.
            status: `finished`, or `stopped` for an item job that stopped early.
            exit_code: The command's exit code.
            result: The result as JSON text.
            error: Why it failed as a whole.
        """
        ...

    def stop_requested(self, job: int) -> bool:
        """Tells whether `stop job` asked the job to stop."""
        ...

    def cancel(self, job: int) -> bool:
        """Marks a job stopped that waits, in the queue or for an approval.

        Returns:
            `False` if its process took it meanwhile.
        """
        ...

    def wait(self, job: int, approval: ApprovalRequest) -> bool:
        """Lets a running job wait for a person's approval; its process ends then.

        A job that `stop job` asked to stop meanwhile is stopped instead.

        Returns:
            Whether it waits.
        """
        ...

    def approve(self, job: int, request: str, approval: Approval) -> bool:
        """Puts a job that waits back into the queue, with the approval for its next run.

        One conditional change: the job still waits with this very question, and its time is not
        over. Of two decisions at once exactly one wins.

        Args:
            job: The job.
            request: The ID of the question the approval answers.
            approval: Who approved, and what they entered.

        Returns:
            Whether this call approved it.
        """
        ...

    def reject(self, job: int) -> bool:
        """Stops a job that waits for an approval; `False` if it no longer waits."""
        ...

    def take_approval(self, job: int) -> Approval | None:
        """Returns the approval the job's run goes on with, and forgets it.

        It counts for this one run: after a crash or a retry the job asks again.
        """
        ...

    def expire(self) -> tuple[int, ...]:
        """Stops the jobs whose question nobody answered in time.

        Returns:
            Their numbers.
        """
        ...

    def stopped(self, job: int, error: JobFailure | None = None) -> None:
        """Marks a job the executor stopped, unless its process finished it first."""
        ...

    def started(self, job: int, pid: int, parent: int) -> None:
        """Stores the process that runs the job and the one that started it."""
        ...

    def left_behind(self) -> tuple[tuple[QueuedJob, int, int], ...]:
        """Returns the running jobs whose process holds their lock, with it and its starter.

        A worker process that just started ends those whose starter is gone (DAT-10).
        """
        ...

    def interrupt(self, job: int) -> None:
        """Marks a job interrupted by a shutdown, unless its process finished it first."""
        ...

    def interrupted(self) -> tuple[QueuedJob, ...]:
        """Returns the jobs whose process ended without finishing or stopping them, oldest first."""
        ...

    def restored(self, job: QueuedJob, *, exit_code: int, result: str) -> int:
        """Enters a job again after it replaced the data with a backup.

        Every job the restored data has as waiting, also for an approval, or as running is marked
        stopped, so that
        nothing from the backup's time runs by itself; then the job is entered as finished, with
        its number if that is free.

        Returns:
            The job's number in the restored data.
        """
        ...
