"""Adapters: the maintenance flag on the data volume, and "no jobs" without the jobs block."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.platform import locks


class MaintenanceFlag:
    """The maintenance mode during a restore: the data's lock and a flag for the web (BAK-04).

    Args:
        locks: The lock folder, which a restore never touches.
    """

    def __init__(self, locks: Path) -> None:
        self._locks = locks
        self._path = locks / "maintenance"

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
            self._path.write_text(f"{os.getpid()}\n", encoding="utf-8")
            try:
                yield True
            finally:
                self._path.unlink(missing_ok=True)

    def is_active(self) -> bool:
        """Tells whether a restore runs now.

        A flag that a killed process left behind does not count: a restore holds the data's lock,
        and the lock ends with its process.
        """
        return self._path.exists() and locks.is_held(self._locks / locks.DATA)


class NoRunningJobs:
    """The running jobs of a program without the jobs block: none."""

    def running(self) -> tuple[int, ...]:
        """Returns no jobs."""
        return ()
