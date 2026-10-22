"""The built-in scheduler of web containers: one backup a day (BAK-06).

`serve` runs it in a thread; CLI containers use the host's scheduler instead, with the snippets in
deploy/. A failed backup is logged as `backup_failed` and does not stop the scheduler.
"""

import logging
import threading
from collections.abc import Callable
from datetime import datetime, time

from app.kernel.errors import AppError
from app.kernel.events import Event
from app.modules.backup.domain.schedule import next_run

logger = logging.getLogger(__name__)


class BackupScheduler:
    """Calls the backup every day at a local time until stopped.

    Args:
        backup: Makes one backup; called with `reason="scheduled"`.
        at: The time of day (`backup.schedule.time`).
        now: The current local time, with time zone.
    """

    def __init__(
        self, backup: Callable[..., object], at: time, now: Callable[[], datetime]
    ) -> None:
        self._backup = backup
        self._at = at
        self._now = now

    def run(self, stop: threading.Event) -> None:
        """Runs until `stop` is set; meant for a thread of its own."""
        while not stop.is_set():
            due = next_run(self._now(), self._at)
            if stop.wait((due - self._now()).total_seconds()):
                return
            self.run_once()

    def run_once(self) -> None:
        """Makes the scheduled backup; an error is logged, never raised."""
        try:
            self._backup(reason="scheduled")
        except AppError:
            pass  # CreateBackup logged backup_failed
        except Exception:
            logger.exception(Event.BACKUP_FAILED, extra={"reason": "scheduled"})
