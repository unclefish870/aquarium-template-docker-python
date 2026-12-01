"""The settings that apply at once, in every process (ARC-01): read again when their version moved.

A use case gets its module's settings as `SettingsOf(live, <Module>Settings)`, a callable that
also goes into a worker process of the pool (platform/parallel.py).

A setting changed through the web, the API or the CLI is stored in the core database, which
raises the version of the settings in the same transaction. Each web worker compares the version
before it answers, and reads the settings again only when it changed; there is no copy in one
process that the others would miss.
"""

import threading
from collections.abc import Callable

# Any (QUA-02): the pickled state of a dataclass.
from typing import Any

from app.kernel.errors import AppError
from app.kernel.settings import Settings


class LiveSettings:
    """The effective settings, as the core database says now.

    Args:
        version: The version of the stored settings; -1 while they cannot be read.
        resolve: The effective settings from the stored values, with the environment and the
            command line before them as at the start.
        start: The settings the process started with.
        known: The version `start` was read at.
        pending: Whether this thread reads inside a transaction, whose reads may still be rolled
            back: settings read there are never kept for the process (platform/versions.py).
    """

    def __init__(
        self,
        version: Callable[[], int],
        resolve: Callable[[], Settings],
        start: Settings,
        known: int,
        pending: Callable[[], bool] = lambda: False,
    ) -> None:
        self._version = version
        self._pending = pending
        self._resolve = resolve
        self._settings = start
        self._known = known
        self._lock = threading.Lock()

    def current(self) -> Settings:
        """The settings, read again if their version moved since the last look.

        Settings that cannot be read keep those of the last look; the health check reports the
        database. Inside a transaction other settings than those kept are read for it alone.
        """
        try:
            version = self._version()
        except AppError:  # the database cannot be read: the last settings stay
            return self._settings
        if version == self._known:
            return self._settings
        if self._pending():
            # The transaction may have changed the settings itself and roll back: read for it
            # alone. The settings kept above are committed, and the same at their version.
            try:
                return self._resolve()
            except AppError:
                return self._settings
        with self._lock:
            if version != self._known:
                try:
                    self._settings = self._resolve()
                except AppError:
                    return self._settings
                self._known = version
        return self._settings


class SettingsOf[T]:
    """The settings of one module as they apply now, for a use case: `Callable[[], T]`.

    A task handed to a worker process of the pool is pickled; it takes the values of that
    moment along, so that a job runs with the settings it started with.

    Args:
        live: The settings of the process.
        kind: The module's settings dataclass, as registered in bootstrap.py.
    """

    def __init__(self, live: LiveSettings, kind: type[T]) -> None:
        self._live: LiveSettings | None = live
        self._kind = kind
        self._fixed: T | None = None

    def __call__(self) -> T:
        """The module's settings: now, or in a worker process as they were when it got them."""
        if self._live is None:
            return self._fixed  # type: ignore[return-value]  # set by __setstate__
        return self._live.current().modules.of(self._kind)

    def __getstate__(self) -> dict[str, Any]:
        """What a worker process gets: the kind and the values of this moment, not the lock."""
        return {"kind": self._kind, "fixed": self()}

    def __setstate__(self, state: dict[str, Any]) -> None:
        """Rebuilt in a worker process, with the values it was handed."""
        self._live = None
        self._kind = state["kind"]
        self._fixed = state["fixed"]
