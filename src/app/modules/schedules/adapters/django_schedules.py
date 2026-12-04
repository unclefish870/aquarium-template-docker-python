"""Adapter: the schedules in the core database, through Django's ORM (DAT-16)."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from app.kernel.errors import ChangedMeanwhileError
from app.modules.schedules.domain.schedule import (
    Schedule,
    ScheduleExistsError,
    ScheduleNotFoundError,
)
from app.platform.orm import json_value, retrying, translated

# Django is imported inside the methods, once it is set up in this process.
# ruff: noqa: PLC0415


class DjangoScheduleStore:
    """Schedules in the table `schedule`.

    Args:
        now: The current time, with time zone.
    """

    def __init__(self, now: Callable[[], datetime]) -> None:
        self._now = now

    def page(self, limit: int | None, after: str | None = None) -> tuple[Schedule, ...]:
        """The schedules by name, after a name, at most `limit`."""
        rows = _rows().filter(name__gt=after or "").order_by("name")
        with translated():
            return tuple(map(_schedule, rows if limit is None else rows[:limit]))

    def get(self, name: str) -> Schedule | None:
        """The schedule, `None` if there is none of this name."""
        with translated():
            row = _rows().filter(name=name).first()
        return None if row is None else _schedule(row)

    def add(self, schedule: Schedule) -> Schedule:
        """Stores a new schedule at version 1."""
        now = _second(self._now())
        for attempt in retrying():
            with translated(), attempt:
                if _rows().filter(name=schedule.name).exists():
                    raise ScheduleExistsError("schedule_exists", schedule=schedule.name)
                _rows().create(**_values(schedule), version=1, created=now, updated=now)
        stored = self.get(schedule.name)
        assert stored is not None  # noqa: S101 - stored in this call
        return stored

    def replace(self, schedule: Schedule, *, version: int | None) -> Schedule:
        """Stores a changed schedule, if it is still at `version` (compare and swap).

        The stored next time stays unless the time or the state changed: the clock may have
        moved it on since the caller read the schedule.
        """
        from django.db.models import F

        for attempt in retrying():
            with translated(), attempt:
                stored = _rows().filter(name=schedule.name).first()
                if stored is None:
                    raise ScheduleNotFoundError("schedule_not_found", schedule=schedule.name)
                if version is not None and stored.version != version:
                    raise ChangedMeanwhileError(
                        "changed_meanwhile", version=version, current=stored.version
                    )
                values = _values(schedule)
                if stored.cron == schedule.when and stored.held == schedule.held:
                    values["due"] = stored.due
                _rows().filter(name=schedule.name).update(
                    **values, version=F("version") + 1, updated=_second(self._now())
                )
        changed = self.get(schedule.name)
        assert changed is not None  # noqa: S101 - changed in this call
        return changed

    def remove(self, name: str, *, version: int | None) -> None:
        """Deletes the schedule, if it is still at `version`; the jobs of its runs stay."""
        for attempt in retrying():
            with translated(), attempt:
                current = _rows().filter(name=name).values_list("version", flat=True).first()
                if current is None:
                    raise ScheduleNotFoundError("schedule_not_found", schedule=name)
                if version is not None and current != version:
                    raise ChangedMeanwhileError(
                        "changed_meanwhile", version=version, current=current
                    )
                _rows().filter(name=name).delete()

    def due(self, now: datetime) -> tuple[Schedule, ...]:
        """The schedules not held whose time has come, earliest first."""
        rows = _rows().filter(held=False, due__isnull=False, due__lte=now).order_by("due", "name")
        with translated():
            return tuple(map(_schedule, rows))

    def planned(self, name: str, *, due: datetime | None, last_job: int | None) -> None:
        """Stores the clock's bookkeeping; the version stays, so that no `If-Match` breaks."""
        with translated():
            _rows().filter(name=name).update(
                due=None if due is None else _second(due), last_job=last_job
            )

    def ran(self, name: str, job: int) -> None:
        """Stores a run queued now, outside the clock; the version and the next time stay."""
        with translated():
            _rows().filter(name=name).update(last_job=job)

    def unreported(self) -> tuple[Schedule, ...]:
        """The schedules whose last run was not looked at since it was queued."""
        from django.db.models import F, Q

        rows = (
            _rows()
            .filter(last_job__isnull=False)
            .filter(Q(reported_job__isnull=True) | ~Q(reported_job=F("last_job")))
            .order_by("name")
        )
        with translated():
            return tuple(map(_schedule, rows))

    def reported(self, name: str, job: int) -> None:
        """Records that this run's outcome was looked at."""
        with translated():
            _rows().filter(name=name).update(reported_job=job)


def _rows() -> Any:  # Any (QUA-02): Django's manager, known once Django is set up
    from app.modules.schedules.adapters.models import Schedule as Row

    return Row.objects


def _second(moment: datetime) -> datetime:
    """Times to the second, as the schedules count them."""
    return moment.replace(microsecond=0)


def _values(schedule: Schedule) -> dict[str, object]:
    return {
        "name": schedule.name,
        "cron": schedule.when,
        "line": schedule.line,
        "command": schedule.command,
        "arguments": json_value(dict(schedule.arguments)),
        "owner": schedule.owner,
        "held": schedule.held,
        "preset": schedule.preset,
        "due": None if schedule.due is None else _second(schedule.due),
    }


def _schedule(row: Any) -> Schedule:  # Any (QUA-02): Django's model
    return Schedule(
        name=row.name,
        when=row.cron,
        line=row.line,
        command=row.command,
        arguments=dict(row.arguments),
        owner=row.owner,
        held=row.held,
        version=row.version,
        due=row.due,
        last_job=row.last_job,
        preset=row.preset,
    )
