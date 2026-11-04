"""Ports to the last day of the program (UI-13)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from app.modules.system.domain.activity import ActivitySample, JobHour, Measurement


class ActivityStore(Protocol):
    """The measured minutes of the last day; every method is one transaction."""

    def record(self, at: datetime, measurement: Measurement) -> None:
        """Stores the measurement of the minute `at` and removes those older than a day.

        A second measurement of the same minute, for example after a restart, replaces the first.
        The requests of the minute are the difference to the minute before, if there is one.
        """
        ...

    def samples(self, after: datetime | None = None) -> tuple[ActivitySample, ...]:
        """Returns the minutes after `after`, oldest first; all of the last day without it."""
        ...


class JobHistory(Protocol):
    """How many jobs ended per hour, from the job table."""

    def __call__(self, since: datetime) -> Sequence[JobHour]:
        """Returns the hours since `since` in which jobs ended; hours without one are left out."""
        ...


class JobLoad(Protocol):
    """The jobs running and waiting now."""

    def __call__(self) -> tuple[int, int]:
        """Returns the jobs whose process runs, and the jobs in the queue."""
        ...
