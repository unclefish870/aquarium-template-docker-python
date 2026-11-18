"""Adapters: the maintenance flag on the config volume, and "no jobs" without the jobs block."""

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from app.platform import locks
from app.platform.config_files import ConfigFiles


class MaintenanceFlag:
    """The maintenance mode during a restore: the data's lock and a flag for the web (BAK-04).

    Args:
        locks: The writer of the lock folder, which a restore never touches.
        handed_over: Tells whether a prepared restore waits for its switch
            (platform/restore_handover.py); that is maintenance as well.
    """

    def __init__(self, locks: ConfigFiles, handed_over: Callable[[], bool] = lambda: False) -> None:
        self._files = locks
        self._locks = locks.root
        self._path = self._locks / "maintenance"
        self._handed_over = handed_over

    @contextmanager
    def active(self) -> Iterator[bool]:
        """Holds the data's lock exclusively and sets the flag while the block runs.

        Returns:
            A context that tells whether the data was free; `False` while a job holds it.
        """
        with locks.held(self._locks / locks.DATA, wait=False) as free:
            if not free:
                yield False
                return
            self._files.write("maintenance", f"{os.getpid()}\n".encode())
            try:
                yield True
            finally:
                self._files.remove("maintenance")

    def is_active(self) -> bool:
        """Tells whether a restore runs now.

        A flag that a killed process left behind does not count: a restore holds the data's lock,
        and the lock ends with its process. From the handover to the end of the switch, it runs
        as well.
        """
        flagged = self._path.exists() and locks.is_held(self._locks / locks.DATA)
        return flagged or self._handed_over()


class NoRunningJobs:
    """The running jobs of a program without the jobs block: none."""

    def running(self) -> tuple[int, ...]:
        """Returns no jobs."""
        return ()
