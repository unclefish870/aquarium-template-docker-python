"""What one process measured for `/metrics` (LOG-13), until platform/metrics.py writes it.

Kept apart from the store, so that platform/database.py can count SQLite's write transactions
without importing the store that writes into it.
"""

import re
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

_UNMEASURED: ContextVar[bool] = ContextVar("unmeasured", default=False)


@contextmanager
def unmeasured() -> Iterator[None]:
    """The transactions of the block are not counted, for writing the counts themselves."""
    token = _UNMEASURED.set(True)
    try:
        yield
    finally:
        _UNMEASURED.reset(token)


def measured() -> bool:
    """Whether this thread's transactions count now."""
    return not _UNMEASURED.get()


@dataclass(slots=True)
class Tally:
    """Count, sum and largest of one series' durations.

    Attributes:
        count: How often it was measured.
        total_ms: The sum of the durations.
        max_ms: The largest duration.
    """

    count: int = 0
    total_ms: float = 0.0
    max_ms: float = 0.0

    def add(self, ms: float) -> None:
        """Counts one duration."""
        self.count += 1
        self.total_ms += ms
        self.max_ms = max(self.max_ms, ms)


type Series = tuple[str, str]
"""A series: its name and its labels in the text format, for example `method="GET"`."""


def labels(**values: str) -> str:
    """The labels of a series in the text format of `/metrics`, in the given order."""
    escaped = (
        (name, value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n"))
        for name, value in values.items()
    )
    return ",".join(f'{name}="{value}"' for name, value in escaped)


# One label in the text format: a name, `=`, and a quoted value with backslash escapes.
_LABEL = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)="((?:[^"\\]|\\.)*)"')


def parsed_labels(text: str) -> dict[str, str]:
    """The labels of a series again as names and values, the reverse of `labels`."""
    found: dict[str, str] = {}
    for match in _LABEL.finditer(text):
        value = re.sub(r"\\(.)", lambda m: "\n" if m[1] == "n" else m[1], match[2])
        found[match[1]] = value
    return found


class Meter:
    """What this process measured since the last flush; any thread may add to it.

    Handed to a worker process of the item pool, it arrives empty and counts on its own: what
    that process measures stays there, as nothing writes its counts (DAT-11).
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tallies: dict[Series, Tally] = {}

    def __reduce__(self) -> tuple[type[Meter], tuple[()]]:
        """A copy for another process: empty, with a lock of its own."""
        return Meter, ()

    def add(self, name: str, series_labels: str, ms: float) -> None:
        """Counts one duration of a series."""
        with self._lock:
            self._tallies.setdefault((name, series_labels), Tally()).add(ms)

    def take(self) -> dict[Series, Tally]:
        """Hands over what was counted and starts again from nothing."""
        with self._lock:
            taken, self._tallies = self._tallies, {}
        return taken

    def give_back(self, taken: Mapping[Series, Tally]) -> None:
        """Adds counts that could not be written back to what was counted since."""
        with self._lock:
            for series, tally in taken.items():
                mine = self._tallies.setdefault(series, Tally())
                mine.count += tally.count
                mine.total_ms += tally.total_ms
                mine.max_ms = max(mine.max_ms, tally.max_ms)
