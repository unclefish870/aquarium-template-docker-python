"""Use case `undo job`: bring back the files a job changed (DAT-12)."""

import logging

from app.kernel.events import Event
from app.modules.protection.application.ports.undo_log import JobHolder, Originals, UndoLog
from app.modules.protection.domain.change import JobStillRunningError, UndoReport, plan_undo

logger = logging.getLogger(__name__)


class UndoJob:
    """Restores every file a job changed, and removes those it created.

    Args:
        log: The undo log.
        originals: The copies of originals.
        jobs: Holds the job during the undo; a running job is never undone.
    """

    def __init__(self, log: UndoLog, originals: Originals, jobs: JobHolder) -> None:
        self._log = log
        self._originals = originals
        self._jobs = jobs

    def __call__(self, job: int, *, dry_run: bool = False) -> UndoReport:
        """Runs `undo job <id>`.

        Args:
            job: The job number.
            dry_run: Show what would be restored and removed.

        Returns:
            The files restored, removed and left alone; empty if the job changed nothing or was
            undone already.

        Raises:
            JobStillRunningError: The job runs now.
        """
        with self._jobs.hold(job) as held:
            if not held:
                raise JobStillRunningError("job_running", job=job)
            changes = self._log.changes(job)
            plan = plan_undo(changes, {c.path: self._originals.digest(c.path) for c in changes})
            restored = _unique(tuple(c.path for c in plan.steps if c.original is not None))
            removed = _unique(tuple(c.path for c in plan.steps if c.original is None))
            if dry_run:
                return UndoReport(job, restored, removed, plan.skipped, undone=False)
            for change in plan.steps:
                if change.original is None:
                    self._originals.remove(change.path)
                else:
                    self._originals.restore(change.original, change.path)
            self._log.mark_undone(plan.steps)
        logger.info(
            Event.JOB_UNDONE,
            extra={
                "job": job,
                "restored": len(restored),
                "removed": len(removed),
                "skipped": len(plan.skipped),
            },
        )
        return UndoReport(job, restored, removed, plan.skipped, undone=True)


def _unique[T](paths: tuple[T, ...]) -> tuple[T, ...]:
    return tuple(dict.fromkeys(paths))
