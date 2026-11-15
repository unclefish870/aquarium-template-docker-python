"""Port to the event table, for reading (LOG-09); the log handler writes it."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from app.modules.system.domain.events import ErrorDetails, EventEntry


class EventLog(Protocol):
    """The entries of the event table."""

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
        """Returns the newest entries that pass the filters, newest first.

        Args:
            limit: At most this many; `None` returns all.
            before: Only entries with a smaller ID, for the next page.
            levels: Only entries of these levels.
            event: Only this event.
            error_id: Only this error ID, whatever its case.
            since: Only entries from this time on.
            until: Only entries before this time.
        """
        ...

    def error(self, error_id: str) -> ErrorDetails | None:
        """Returns the newest entry with this error ID, whatever its case; `None` if none has."""
        ...
