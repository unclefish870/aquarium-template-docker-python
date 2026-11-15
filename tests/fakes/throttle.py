"""The sign-in throttle's state in memory; the program keeps it in its database."""

import threading
from collections.abc import Callable

from app.entrypoints.web.protection import Failures


class MemoryThrottleStore:
    """A `ThrottleStore` that keeps the entries in a dictionary."""

    def __init__(self) -> None:
        self._entries: dict[str, Failures] = {}
        self._lock = threading.Lock()

    def change[T](
        self, address: str, change: Callable[[Failures | None], tuple[Failures | None, T]]
    ) -> T:
        """Changes one entry under a lock."""
        with self._lock:
            entry, result = change(self._entries.get(address))
            if entry is None:
                self._entries.pop(address, None)
            else:
                self._entries[address] = entry
            return result

    # aquarium:begin block external-access
    def get(self, address: str) -> Failures | None:
        """Reads one entry."""
        with self._lock:
            return self._entries.get(address)

    # aquarium:end block external-access

    def forget(self, before: float) -> None:
        """Removes old entries."""
        with self._lock:
            for address, entry in list(self._entries.items()):
                if max(entry.last, entry.until, entry.checking) < before:
                    del self._entries[address]
