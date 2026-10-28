"""The settings that apply at once, in every process (ARC-01): read again when the file changed.

A setting changed through the web, the API or the CLI is written to the settings file. Each web
worker compares the file's identity before it answers, and reads the settings again only when it
changed; there is no copy in one process that the others would miss.
"""

import threading
from collections.abc import Callable, Mapping

from app.kernel.settings import Settings
from app.platform.user_settings import UserSettingsFile

type Stamp = tuple[int, int, int] | None
"""The file's inode, size and time of change; `None` while it is missing."""


class LiveSettings:
    """The effective settings, as the settings file says now.

    Args:
        file: The settings file.
        resolve: The effective settings from the stored values, with the environment and the
            command line before them as at the start.
        start: The settings the process started with.
    """

    def __init__(
        self,
        file: UserSettingsFile,
        resolve: Callable[[Mapping[str, str]], Settings],
        start: Settings,
    ) -> None:
        self._file = file
        self._resolve = resolve
        self._settings = start
        self._stamp = _stamp(file)
        self._lock = threading.Lock()

    def current(self) -> Settings:
        """The settings, read again if the file changed since the last look.

        A file that cannot be read keeps the settings of the last look; the health check reports
        the file.
        """
        stamp = _stamp(self._file)
        if stamp == self._stamp:
            return self._settings
        with self._lock:
            if stamp != self._stamp:
                stored = self._file.peek()
                if stored is not None:
                    self._settings = self._resolve(stored)
                self._stamp = stamp
        return self._settings


def _stamp(file: UserSettingsFile) -> Stamp:
    try:
        found = file.path.stat()
    except OSError:
        return None
    return found.st_ino, found.st_size, found.st_mtime_ns
