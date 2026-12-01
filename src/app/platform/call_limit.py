"""How often one account may call an expensive command through the API (UI-18).

The calls are counted per account, command and minute in the cache every process of the
container shares (platform/cache_backend.py): every Granian worker sees the same count at once, and
no call waits for a write to the core database. A thread writes the counts each process
changed into the table `api_call` every few seconds and when the process ends (DAT-14), and the
start of the container loads those of the current minute back, so that a restart keeps them. A
command opts in with `calls_per_minute` in the catalog.

The count is not part of the request's transaction: a request the steward sends again after a
commit that lost, or runs twice, has the same request ID (platform/once.py), and counts once.

The program counts in the cache or not at all: when the cache fails, the call fails (DAT-18).
"""

import logging
import threading
from collections.abc import Callable
from datetime import datetime
from typing import Any

from app.kernel.background import Periodic
from app.kernel.events import Event
from app.platform import once
from app.platform.cache_store import COUNT
from app.platform.database import DatabaseError
from app.platform.orm import retrying, translated

logger = logging.getLogger(__name__)

_MINUTE = 60
# How often a process writes the counts it changed.
SAVE_SECONDS = 5.0
# How long the cache keeps a count: its minute and the next, for a late write.
_KEEP_SECONDS = 2 * _MINUTE

type Counted = tuple[str, str, int]
"""An account, a command key and a minute (Unix time divided by 60)."""


class CallLimit:
    """Counts the API calls in the rack cache, and keeps them in the table `api_call`.

    Args:
        now: The current time, with time zone.
        paused: Tells whether a restore runs; meanwhile the counts are not written.
    """

    def __init__(
        self, now: Callable[[], datetime], paused: Callable[[], bool] = lambda: False
    ) -> None:
        self._now = now
        self._changed: set[Counted] = set()
        self._lock = threading.Lock()
        self._failing = False
        self._saving = Periodic("call-limit", self.save, seconds=SAVE_SECONDS, paused=paused)

    def take(self, account: str, command: str, per_minute: int) -> int:
        """Counts one call and tells how long the account must wait if it was one too many.

        Args:
            account: The signed-in account.
            command: The command key.
            per_minute: The calls allowed per minute.

        Returns:
            Seconds until the next minute begins if the limit is reached, else 0.

        Raises:
            CacheError: The rack cache failed.
            DatabaseError: The saved count of a new minute cannot be read.
        """
        from app.platform.cache_backend import counted  # noqa: PLC0415 - Django is set up

        seconds = int(self._now().timestamp())
        this = (account, command, seconds // _MINUTE)
        request = once.request()
        if request is not None and not _cache().add(
            f"{COUNT}call:{request}:{command}:{account}", 1, _KEEP_SECONDS
        ):  # another try of a request that was counted: judged by the count as it is
            calls = _cache().get(_name(this))
            calls = _saved(this) if calls is None else int(calls)
        else:  # new, or the cache made room: it starts from the saved count
            calls = counted(_name(this), _KEEP_SECONDS, lambda: _saved(this))
        with self._lock:
            self._changed.add(this)
        return 0 if calls <= per_minute else _MINUTE - seconds % _MINUTE

    @property
    def waiting(self) -> int:
        """How many counts wait to be written."""
        with self._lock:
            return len(self._changed)

    def start(self) -> None:
        """Starts writing the counts every few seconds, in a thread of its own."""
        self._saving.start()

    def stop(self) -> None:
        """Stops the thread and writes what is left."""
        self._saving.stop()

    def flush(self) -> None:
        """Writes the counts now, unless a restore runs; at the end of a process."""
        self._saving.step()

    def save(self) -> None:
        """Writes the counts this process changed into `api_call`; drops the older minutes.

        A count is never lowered: another process may have written a higher one. On an error the
        counts stay for the next try; the error is logged once until a write succeeds again.
        """
        from django.db import connection  # noqa: PLC0415 - Django is set up

        from app.platform.models import ApiCall  # noqa: PLC0415 - the model needs Django set up

        with self._lock:
            changed, self._changed = self._changed, set()
        cache = _cache()
        rows = [(*c, calls) for c in sorted(changed) if (calls := cache.get(_name(c))) is not None]
        if not rows:  # nothing to write: no transaction
            return
        minute = int(self._now().timestamp()) // _MINUTE
        try:
            for attempt in retrying():
                with translated(), attempt, connection.cursor() as cursor:
                    ApiCall.objects.filter(minute__lt=minute - 1).delete()
                    # Raw SQL: the ORM cannot keep the larger of two counts in one upsert.
                    cursor.executemany(
                        "INSERT INTO api_call (account, command, minute, calls)"
                        " VALUES (%s, %s, %s, %s) ON CONFLICT (account, command, minute)"
                        " DO UPDATE SET calls = max(calls, excluded.calls)",
                        rows,
                    )
        except DatabaseError as error:
            with self._lock:  # only those the cache still counts: the set never grows unbounded
                self._changed |= {
                    (account, command, minute) for account, command, minute, _ in rows
                }
            if not self._failing:
                self._failing = True
                logger.warning(Event.CALL_COUNTS_FAILED, extra={"detail": str(error)})
            return
        self._failing = False

    def load(self) -> int:
        """Puts the counts of the current minute from `api_call` into the cache, at the start.

        Returns:
            How many counts it loaded.
        """
        from app.platform.models import ApiCall  # noqa: PLC0415 - Django is set up

        minute = int(self._now().timestamp()) // _MINUTE
        with translated():
            rows = list(
                ApiCall.objects.filter(minute__gte=minute).values_list(
                    "account", "command", "minute", "calls"
                )
            )
        cache = _cache()
        for account, command, at, calls in rows:
            cache.set(_name((account, command, at)), int(calls), _KEEP_SECONDS)
        return len(rows)


def _name(counted: Counted) -> str:
    account, command, minute = counted
    return f"{COUNT}calls:{minute}:{command}:{account}"


def _cache() -> Any:  # Any (QUA-02): Django's cache, known once it is set up
    from django.core.cache import caches  # noqa: PLC0415 - Django is set up

    return caches["default"]


def _saved(counted: Counted) -> int:
    """The count `api_call` holds, for a count the cache does not have (any more)."""
    from app.platform.models import ApiCall  # noqa: PLC0415 - Django is set up

    account, command, minute = counted
    with translated():
        found = (
            ApiCall.objects.filter(account=account, command_id=command, minute=minute)
            .values_list("calls", flat=True)
            .first()
        )
    return int(found or 0)
