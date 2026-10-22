"""Before a job changes a file: keep the original and record the change (DAT-12)."""

from pathlib import Path

from app.modules.protection.application.ports.undo_log import Originals, UndoLog


class ProtectChange:
    """Makes a change reversible; tasks call it through their own `ChangeGuard` port.

    Args:
        log: The undo log.
        originals: The copies of originals.
    """

    def __init__(self, log: UndoLog, originals: Originals) -> None:
        self._log = log
        self._originals = originals

    def before_change(self, path: Path, *, job: int) -> None:
        """Copies the file if it exists and records the change.

        Args:
            path: The file about to be written or deleted.
            job: The job that changes it.
        """
        self._log.record(job, path, self._originals.keep(path, job))

    def after_change(self, path: Path, *, job: int) -> None:
        """Records what the change left, so that `undo job` notices later changes (DAT-12).

        Args:
            path: The file just written or deleted.
            job: The job that changed it.
        """
        self._log.record_result(job, path, self._originals.digest(path))
