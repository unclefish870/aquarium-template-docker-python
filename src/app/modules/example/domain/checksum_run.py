"""Runs of `run checksum` as the external database keeps them (DAT-13).

They are the reference for a module's own table in the external database: pure data here; the
table, its revision and the adapter lie in `adapters/sql_*.py` and the revisions of the
relational database gateway. Without an external database no run is kept, and `run checksum` works
as before.
"""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class ChecksumRun:
    """One run of `run checksum` whose files are all through.

    Attributes:
        id: Its number, which the database gives; 0 before it is stored.
        job: The job that ran it.
        folder: The folder of the run.
        files: The files it went through.
        changed: The checksum files it wrote.
        failed: The files that failed.
        started: When it started.
        ended: When its last file was through.
        account: The account that started it, only its name: accounts live in the core database,
            and no relation crosses the databases (DAT-03); `None` for the terminal.
    """

    id: int
    job: int
    folder: str
    files: int
    changed: int
    failed: int
    started: datetime
    ended: datetime
    account: str | None


@dataclass(frozen=True, slots=True)
class ChecksumRunList:
    """The runs `dir checksum-run` shows, newest first.

    Attributes:
        runs: The runs of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    runs: tuple[ChecksumRun, ...]
    next: str | None = None
