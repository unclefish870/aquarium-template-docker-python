"""Use cases `dir event` and `type error`: diagnosis from outside (LOG-05, LOG-09)."""

from collections.abc import Callable
from datetime import datetime

from app.kernel.errors import NotFoundError
from app.kernel.paging import cut, position
from app.modules.system.application.ports.event_log import EventLog
from app.modules.system.domain.events import (
    ErrorDetails,
    EventLevel,
    EventList,
    at_least,
    moment,
)


class ShowEvents:
    """`dir event`: the event table, newest first, in pages.

    Args:
        log: The event table.
        now: The clock that `--since 12h` counts back from.
    """

    def __init__(self, log: EventLog, now: Callable[[], datetime]) -> None:
        self._log = log
        self._now = now

    def __call__(  # noqa: PLR0913 - one per filter
        self,
        *,
        level: EventLevel | None = None,
        event: str | None = None,
        error_id: str | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int | None = None,
        after: str | None = None,
    ) -> EventList:
        """Returns one page of entries.

        Args:
            level: Only entries of this level and above.
            event: Only this event, by its name.
            error_id: Only this error ID, whatever its case.
            since: Only entries from this time on: a time, or a span back such as `12h`.
            until: Only entries before this time, written like `since`.
            limit: At most this many.
            after: The cursor of the page before.

        Raises:
            InvocationError: The cursor or a time is not valid.
        """
        start = position(after, int)
        now = self._now()
        entries = self._log.entries(
            limit=None if limit is None else limit + 1,  # one more tells whether a next page exists
            before=None if start is None else int(start[0]),
            levels=None if level is None else at_least(level),
            event=event,
            error_id=None if error_id is None else error_id.strip(),
            since=None if since is None else moment(since, now, "since"),
            until=None if until is None else moment(until, now, "until"),
        )
        page, following = cut(entries, limit, lambda entry: (entry.id,))
        return EventList(page, following)


class ShowError:
    """`type error <error-id>`: the event of one error, its fields and its traceback.

    Args:
        log: The event table.
    """

    def __init__(self, log: EventLog) -> None:
        self._log = log

    def __call__(self, error_id: str) -> ErrorDetails:
        """Returns the error with this ID, the newest if two share it.

        Args:
            error_id: The error ID a message or the log named, such as `E-3F9A`, in any case.

        Raises:
            NotFoundError: No entry has the ID, or the table no longer keeps it (HTTP 404).
        """
        found = self._log.error(error_id.strip())
        if found is None:
            raise NotFoundError("error_unknown", given=error_id)
        return found
