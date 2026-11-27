"""The kept runs of `run checksum`: recorded at the end of a job, listed by `dir checksum-run`.

They are the reference for a module's own data in the external database (DAT-13): the use cases
speak to a port, the adapter keeps the rows through SQLAlchemy, and the catalog offers the list to
the CLI, the API, the MCP server and the web interface. Without an external database `run
checksum` keeps no run and `dir checksum-run` says that none is set up.
"""

import os
from collections.abc import Mapping
from datetime import datetime
from typing import Protocol

from app.kernel.paging import cut, position
from app.modules.example.application.ports.run_history import RunHistory
from app.modules.example.domain.checksum_run import ChecksumRun, ChecksumRunList


class JobCounts(Protocol):
    """How many items of the job ended how; matched by shape, without importing the jobs module."""

    @property
    def done(self) -> int:
        """Items that changed something."""
        ...

    @property
    def failed(self) -> int:
        """Items that failed."""
        ...

    @property
    def total(self) -> int:
        """All items."""
        ...


class EndedJob(Protocol):
    """What the jobs module hands over once every item of a job is through."""

    @property
    def job(self) -> int:
        """The job."""
        ...

    @property
    def arguments(self) -> Mapping[str, object]:
        """The arguments of `run checksum`."""
        ...

    @property
    def actor(self) -> str | None:
        """The account that started it; `None` for the terminal."""
        ...

    @property
    def started(self) -> datetime:
        """When it started."""
        ...

    @property
    def ended(self) -> datetime:
        """When its last item was through."""
        ...

    @property
    def counts(self) -> JobCounts:
        """Its items per state."""
        ...


class RecordChecksumRun:
    """Keeps a finished run of `run checksum`; bootstrap.py hands it to the jobs module.

    Args:
        history: The kept runs.
    """

    def __init__(self, history: RunHistory) -> None:
        self._history = history

    def __call__(self, run: EndedJob) -> None:
        """Keeps the run; without an external database nothing.

        Raises:
            AppError: The database cannot be reached; the job stays finished.
        """
        self._history.record(
            ChecksumRun(
                id=0,
                job=run.job,
                folder=os.path.normpath(str(run.arguments["folder"])),
                files=run.counts.total,
                changed=run.counts.done,
                failed=run.counts.failed,
                started=run.started,
                ended=run.ended,
                account=run.actor,
            )
        )


class ListChecksumRuns:
    """`dir checksum-run`: the kept runs, newest first.

    Args:
        history: The kept runs.
    """

    def __init__(self, history: RunHistory) -> None:
        self._history = history

    def __call__(self, *, limit: int | None = None, after: str | None = None) -> ChecksumRunList:
        """Runs `dir checksum-run`.

        Raises:
            InvocationError: The cursor is not valid.
            ConfigError: No external database is set up (exit code 3).
            AdapterError: It cannot be reached (exit code 4).
        """
        start = position(after, int)
        found = self._history.page(
            None if limit is None else limit + 1, None if start is None else int(start[0])
        )
        return ChecksumRunList(*cut(found, limit, lambda run: (run.id,)))


class ForgetAccountRuns:
    """Clears `account` on kept checksum runs of a deleted account (DAT-03, DAT-13).

    Args:
        history: The kept runs.
    """

    name = "example.checksum_runs"

    def __init__(self, history: RunHistory) -> None:
        self._history = history

    def forget_account(self, name: str) -> int:
        """Clears the account of every kept run for `name`; returns how many changed."""
        return self._history.forget_account(name)
