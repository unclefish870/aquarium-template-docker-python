"""Counters for `/metrics` (LOG-13), shared by every process through the program database.

Each process counts what it measures, the requests of a web worker and the time a transaction
waited for SQLite's write lock, in a `Meter` in its memory, and a `Flusher` adds the counts to the
table `metric` every few seconds and when the process ends. So no request waits for a write of its
own, and `/metrics` shows the sum over all web workers, the worker process and the job processes.
What a process counted in its last seconds is lost when it is killed; the numbers are measurements,
not records (ARC-01 keeps records in the database at once).

A series is a name and its labels, for example `request` with
`route="api/v1/status",method="GET",status="200"`; each has a count, the sum and the largest
duration in milliseconds.
"""

import logging
import threading
from collections.abc import Iterator, Mapping

from app.kernel.events import Event
from app.platform.database import Database, DatabaseError
from app.platform.meter import Meter, Series, Tally

logger = logging.getLogger(__name__)

# How often a process writes what it counted.
FLUSH_SECONDS = 5.0


class MetricStore:
    """The table `metric` in the program database (migration 0010).

    Args:
        database: The program database.
    """

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, tallies: Mapping[Series, Tally]) -> None:
        """Adds counts to the stored ones, in one transaction.

        Raises:
            DatabaseError: SQLite fails, or the table is missing (an older database).
        """
        if not tallies:
            return
        rows = [
            (name, series_labels, t.count, t.total_ms, t.max_ms)
            for (name, series_labels), t in tallies.items()
        ]
        # Not measured itself: the flush would otherwise always have something to write.
        with self._database.transaction(measured=False) as connection:
            connection.executemany(
                "INSERT INTO metric (name, labels, count, total_ms, max_ms) VALUES (?, ?, ?, ?, ?)"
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
        with self._database.connect() as connection:
            rows = connection.execute(
                "SELECT name, labels, count, total_ms, max_ms FROM metric ORDER BY name, labels"
            ).fetchall()
        for name, series_labels, count, total_ms, max_ms in rows:
            yield (name, series_labels), Tally(count, total_ms, max_ms)


class Flusher:
    """Writes a meter into the store every `FLUSH_SECONDS`, in a thread of its own.

    Args:
        meter: What the process counts.
        store: Where the counts go.
        seconds: The time between two writes.
    """

    def __init__(self, meter: Meter, store: MetricStore, seconds: float = FLUSH_SECONDS) -> None:
        self.meter = meter
        self.store = store
        self._seconds = seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Starts the thread, once; it ends with the process (daemon) or with `stop`."""
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="metrics", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        """Ends the thread and writes what is left."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        self.flush()

    def flush(self) -> None:
        """Writes what was counted; on an error the counts are lost and the error is logged."""
        taken = self.meter.take()
        try:
            self.store.add(taken)
        except DatabaseError as error:
            logger.warning(Event.METRICS_FAILED, extra={"detail": str(error)})

    def _run(self) -> None:
        while not self._stop.wait(self._seconds):
            self.flush()
