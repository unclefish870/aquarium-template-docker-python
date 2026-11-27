"""Counters for `/metrics` (LOG-13), shared by every process through the core database.

Each process counts what it measures, the requests of a web worker and the write transactions of
SQLite with their time to the commit and their lost tries, in a `Meter` in its memory, and a
`Flusher` adds the counts to the table `metric` every few seconds and when the process ends. So
no request waits for a write of its own, and `/metrics` shows the sum over all web workers, the
worker process and the job processes. Counts the database refuses go back into the meter and
are written with the next ones; the warning `metrics_failed` comes once until a write succeeds
again. What a process counted in its last seconds is lost when it is killed; the numbers are
measurements, not records (ARC-01 keeps records in the database at once).

A series is a name and its labels, for example `request` with
`route="api/v1/status",method="GET",status="200"`; each has a count, the sum and the largest
duration in milliseconds.
"""

import logging
from collections.abc import Callable, Iterator, Mapping

from app.kernel.background import Periodic
from app.kernel.events import Event
from app.platform.database import DatabaseError
from app.platform.meter import Meter, Series, Tally, unmeasured
from app.platform.orm import retrying, translated

logger = logging.getLogger(__name__)

# How often a process writes what it counted.
FLUSH_SECONDS = 5.0


class MetricStore:
    """The table `metric` in the core database.

    Adding is Spezial-SQL on Django's connection: the ORM has no upsert that adds to the stored
    counts (`count = count + excluded.count`). Reading goes through the ORM.
    """

    def add(self, tallies: Mapping[Series, Tally]) -> None:
        """Adds counts to the stored ones, in one transaction.

        Raises:
            DatabaseError: SQLite fails, or the table is missing (an older database).
        """
        from django.db import connection  # noqa: PLC0415 - Django is set up

        if not tallies:
            return
        rows = [
            (name, series_labels, t.count, t.total_ms, t.max_ms)
            for (name, series_labels), t in tallies.items()
        ]
        # Not measured itself: the flush would otherwise always have something to write.
        for attempt in retrying():
            with translated(), unmeasured(), attempt, connection.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO metric (name, labels, count, total_ms, max_ms)"
                    " VALUES (%s, %s, %s, %s, %s)"
                    " ON CONFLICT (name, labels) DO UPDATE SET count = count + excluded.count,"
                    " total_ms = total_ms + excluded.total_ms,"
                    " max_ms = max(max_ms, excluded.max_ms)",
                    rows,
                )

    def read(self) -> Iterator[tuple[Series, Tally]]:
        """Every stored series, sorted by name and labels.

        Raises:
            DatabaseError: SQLite fails, or the table is missing.
        """
        from app.platform.models import Metric  # noqa: PLC0415 - Django is set up

        with translated():
            rows = list(
                Metric.objects.order_by("name", "labels").values_list(
                    "name", "labels", "count", "total_ms", "max_ms"
                )
            )
        for name, series_labels, count, total_ms, max_ms in rows:
            yield (name, series_labels), Tally(count, total_ms, max_ms)


class Flusher:
    """Writes a meter into the store every `FLUSH_SECONDS`, in a thread of its own (DAT-14).

    Args:
        meter: What the process counts.
        store: Where the counts go.
        seconds: The time between two writes.
        paused: Tells whether a restore runs; meanwhile the counts stay in the meter (BAK-04).
    """

    def __init__(
        self,
        meter: Meter,
        store: MetricStore,
        seconds: float = FLUSH_SECONDS,
        paused: Callable[[], bool] = lambda: False,
    ) -> None:
        self.meter = meter
        self.store = store
        self._failing = False
        self._periodic = Periodic("metrics", self._write, seconds=seconds, paused=paused)

    def start(self) -> None:
        """Starts the thread, once; it ends with the process (daemon) or with `stop`."""
        self._periodic.start()

    def stop(self) -> None:
        """Ends the thread and writes what is left."""
        self._periodic.stop()

    def flush(self) -> None:
        """Writes what was counted; on an error the counts wait in the meter for the next write.

        During a restore nothing is written: the counts wait for the restored database.
        """
        self._periodic.step()

    def _write(self) -> None:
        taken = self.meter.take()
        try:
            self.store.add(taken)
        except DatabaseError as error:
            self.meter.give_back(taken)
            if not self._failing:  # once until a write succeeds again
                self._failing = True
                logger.warning(Event.METRICS_FAILED, extra={"detail": str(error)})
            return
        self._failing = False
