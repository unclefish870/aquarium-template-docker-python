"""Port to the stored schedules (DAT-16): a table in the program database."""

from datetime import datetime
from typing import Protocol

from app.modules.schedules.domain.schedule import Schedule


class ScheduleStore(Protocol):
    """The schedules; every method is one transaction."""

    def page(self, limit: int | None, after: str | None = None) -> tuple[Schedule, ...]:
        """The schedules by name, those after `after` only, at most `limit`."""
        ...

    def get(self, name: str) -> Schedule | None:
        """The schedule, `None` if there is none of this name."""
        ...

    def add(self, schedule: Schedule) -> Schedule:
        """Stores a new schedule at version 1.

        Raises:
            ScheduleExistsError: The name is taken.
        """
        ...

    def replace(self, schedule: Schedule, *, version: int | None) -> Schedule:
        """Stores a changed schedule, if it is still at `version`; its version counts up.

        The next time is taken from `schedule` only when the time or the switch changed; else the
        stored one stays, which the clock may have moved on meanwhile.

        Raises:
            ScheduleNotFoundError: It was deleted meanwhile.
            ChangedMeanwhileError: It is no longer at `version`.
        """
        ...

    def remove(self, name: str, *, version: int | None) -> None:
        """Deletes the schedule, if it is still at `version`.

        Raises:
            ScheduleNotFoundError: There is none of this name.
            ChangedMeanwhileError: It is no longer at `version`.
        """
        ...

    def due(self, now: datetime) -> tuple[Schedule, ...]:
        """The enabled schedules whose time has come, earliest first."""
        ...

    def planned(self, name: str, *, due: datetime | None, last_job: int | None) -> None:
        """Stores the clock's bookkeeping: the next time and the last run; no new version."""
        ...

    def ran(self, name: str, job: int) -> None:
        """Stores a run queued now, outside the clock; the next time stays as it is."""
        ...

    def unreported(self) -> tuple[Schedule, ...]:
        """The schedules whose last run was not looked at since it was queued."""
        ...

    def reported(self, name: str, job: int) -> None:
        """Records that the outcome of this run was looked at, so that it is reported once."""
        ...
