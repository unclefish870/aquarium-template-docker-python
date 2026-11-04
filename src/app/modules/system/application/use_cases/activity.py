"""Measuring the program once a minute, and reading the last day back (UI-13)."""

from collections.abc import Callable
from datetime import datetime

from app.modules.system.application.ports.activity import ActivityStore, JobLoad
from app.modules.system.application.ports.probes import ServerProbe
from app.modules.system.domain.activity import ActivityList, Measurement, minute_of


class RecordActivity:
    """Stores what the worker process measures now, as the measurement of this minute.

    Args:
        server: Memory and the emergency mode, as `status` shows them.
        jobs: The jobs running and waiting.
        requests: The requests counted for `/metrics` so far.
        store: Where the minutes go.
        now: The current time, with time zone.
    """

    def __init__(
        self,
        server: ServerProbe,
        jobs: JobLoad,
        requests: Callable[[], int],
        store: ActivityStore,
        now: Callable[[], datetime],
    ) -> None:
        self._server = server
        self._jobs = jobs
        self._requests = requests
        self._store = store
        self._now = now

    def __call__(self) -> None:
        """Measures and stores; a second call in the same minute replaces the first."""
        server = self._server.server()
        running, waiting = self._jobs()
        measurement = Measurement(
            memory_used=server.memory_used,
            memory_limit=server.memory_limit,
            memory_pressure=server.memory_pressure,
            stage=server.stage,
            jobs_running=running,
            jobs_waiting=waiting,
            requests_total=self._requests(),
        )
        self._store.record(minute_of(self._now()), measurement)


class ShowActivity:
    """The measured minutes of the last day, after a given one (polled by the status page).

    Args:
        store: The measured minutes.
    """

    def __init__(self, store: ActivityStore) -> None:
        self._store = store

    def __call__(self, after: datetime | None = None) -> ActivityList:
        """Returns the minutes after `after`, all of the last day without it."""
        samples = self._store.samples(after)
        last = samples[-1].at if samples else after
        return ActivityList(samples, last)
