"""The settings that apply at once, in every process (ARC-01): read again when their version moved.

A setting changed through the web, the API or the CLI is stored in the program database, which
raises the version of the settings in the same transaction. Each web worker compares the version
before it answers, and reads the settings again only when it changed; there is no copy in one
process that the others would miss.
"""

import threading
from collections.abc import Callable

from app.kernel.errors import AppError
from app.kernel.settings import Settings


class LiveSettings:
    """The effective settings, as the program database says now.

    Args:
        version: The version of the stored settings; -1 while they cannot be read.
        resolve: The effective settings from the stored values, with the environment and the
            command line before them as at the start.
        start: The settings the process started with.
        known: The version `start` was read at.
    """

    def __init__(
        self,
        version: Callable[[], int],
        resolve: Callable[[], Settings],
        start: Settings,
        known: int,
    ) -> None:
        self._version = version
        self._resolve = resolve
        self._settings = start
        self._known = known
        self._lock = threading.Lock()

    def current(self) -> Settings:
        """The settings, read again if their version moved since the last look.

        Settings that cannot be read keep those of the last look; the health check reports the
        database.
        """
        try:
            version = self._version()
        except AppError:  # the database cannot be read: the last settings stay
            return self._settings
        if version == self._known:
            return self._settings
        with self._lock:
            if version != self._known:
                try:
                    self._settings = self._resolve()
                except AppError:
                    return self._settings
                self._known = version
        return self._settings
