"""The port for large intermediate data (DAT-08): a temporary SQLite database a use case fills.

Data that grows with the input and must be sorted, joined or looked up goes into a temporary
SQLite database instead of a list. A use case gets `ScratchDatabases` at its wiring and calls
`filled` with an estimate of the size and the function that fills it; it reads the database inside
the `with`, and the database is gone after it. Where it lies, and what happens when a place runs
full, is the platform's (platform/scratch.py).
"""

import sqlite3
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Protocol

from app.kernel.errors import AdapterError


class ScratchFullError(AdapterError):
    """No place has room for the intermediate data, or they ran full in their place."""


class ScratchDatabases(Protocol):
    """Temporary SQLite databases for large intermediate data."""

    def filled(
        self, estimate: int, fill: Callable[[sqlite3.Connection], None]
    ) -> AbstractContextManager[sqlite3.Connection]:
        """A temporary database of about `estimate` bytes, filled by `fill`, for the `with`.

        Raises:
            ScratchFullError: No place has room for it (`scratch_full`), or it ran full
                (`scratch_ran_full`): while it was filled in the last place with room for it (at
                most two are tried), or while the `with` reads it.
        """
        ...
