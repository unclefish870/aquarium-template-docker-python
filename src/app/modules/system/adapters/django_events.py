"""Adapter: the event table in the core database, for reading (LOG-05, LOG-09)."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

from app.modules.system.domain.events import ErrorDetails, EventEntry, EventValue
from app.platform.event_table import EventTable, StoredEvent


class DjangoEventLog:
    """The table `event` through the program's own `EventTable`, on Django's ORM.

    Args:
        table: The event table the log handler writes.
    """

    def __init__(self, table: EventTable) -> None:
        self._table = table

    def entries(  # noqa: PLR0913 - one per filter
        self,
        *,
        limit: int | None,
        before: int | None = None,
        levels: tuple[str, ...] | None = None,
        event: str | None = None,
        error_id: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> Sequence[EventEntry]:
        """Returns the newest entries that pass the filters, newest first."""
        found = self._table.page(
            limit=limit,
            before=before,
            levels=levels,
            event=event,
            error_id=error_id,
            since=since,
            until=until,
        )
        return [
            EventEntry(e.id, e.at.astimezone(UTC), e.level, e.event, e.error_id, _fields(e))
            for e in found
        ]

    def error(self, error_id: str) -> ErrorDetails | None:
        """Returns the newest entry with this error ID, whatever its case; `None` if none has."""
        found = self._table.error(error_id)
        if found is None or found.error_id is None:
            return None
        return ErrorDetails(
            found.id,
            found.at.astimezone(UTC),
            found.level,
            found.event,
            found.error_id,
            _fields(found),
            found.traceback,
        )


def _fields(entry: StoredEvent) -> Mapping[str, EventValue]:
    """The fields as text and numbers; any other value, such as a list, as its text."""
    return {
        name: value if isinstance(value, bool | int | float | str | None) else str(value)
        for name, value in entry.fields.items()
    }
