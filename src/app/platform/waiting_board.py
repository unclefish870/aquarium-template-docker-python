"""The waiting board of a web worker: how many of its threads wait outside the program now.

Every call outside the program goes through a gateway: HTTP to another service, or the program's
own database outside the container (ARC-14, DAT-13). A thread that waits there needs no
CPU and does not hold the GIL, so the steward does not count its request among the short ones a
worker gets at most (`SHORT_REQUESTS`): a worker whose requests wait for another service takes
further ones, up to its threads, instead of the regulator starting workers only to wait
(entrypoints/web/steward.py, platform/regulator.py).

Each web worker has one board: a file of one byte in the folder of the sockets, named after its
Granian's process ID, which the steward knows. The worker writes it through `mmap`, the steward
reads it the same way; one byte is written whole, so no reader sees half of it. The board is never
shortened while it may be mapped: a worker that Granian starts again sets it back to 0. `serve`
removes it once the Granian ended and empties the folder at its start.

Only a web worker opens its board (`open_board`); in every other process, the jobs, the command
line and MCP, `outside()` does nothing. A wait that does not go through a gateway, a `time.sleep`
of its own, is not seen: its request counts as short, the careful side.
"""

import contextlib
import mmap
import os
import threading
from collections.abc import Iterator
from pathlib import Path

# The suffix of a board beside the sockets.
SUFFIX = ".board"
# The most a board shows: one byte.
MOST = 255
_MODE = 0o660


def board_path(sockets: Path, granian: int) -> Path:
    """The board of the web worker whose Granian has this process ID."""
    return sockets / f"{granian}{SUFFIX}"


class _Board:
    """The board a web worker writes: the threads waiting outside, counted under a lock."""

    def __init__(self, path: Path) -> None:
        fd = os.open(path, os.O_RDWR | os.O_CREAT, _MODE)
        try:
            if os.fstat(fd).st_size < 1:
                os.ftruncate(fd, 1)
            self._map = mmap.mmap(fd, 1)
        finally:
            os.close(fd)
        self._map[0] = 0
        self._lock = threading.Lock()
        self._count = 0
        self._depth = threading.local()  # a gateway inside another counts once

    def enter(self) -> None:
        depth = getattr(self._depth, "value", 0)
        self._depth.value = depth + 1
        if depth == 0:
            self._add(1)

    def leave(self) -> None:
        depth = getattr(self._depth, "value", 0)
        if depth <= 0:
            return  # left without entering: nothing to take back
        self._depth.value = depth - 1
        if depth == 1:
            self._add(-1)

    def _add(self, step: int) -> None:
        with self._lock:
            self._count = max(0, self._count + step)
            self._map[0] = min(self._count, MOST)


_board: _Board | None = None
_request_worker = False


def mark_request_worker() -> None:
    """Marks this process as a web or MCP request worker (DAT-10)."""
    global _request_worker  # noqa: PLW0603 - one process is one worker kind
    _request_worker = True


def is_request_worker() -> bool:
    """Whether this process serves web or MCP requests rather than a job or CLI call."""
    return _request_worker or _board is not None


def open_board(sockets: Path) -> None:
    """Opens the board of this web worker, once, at its start: its Granian is its parent."""
    global _board  # noqa: PLW0603 - one board per process, as one process is one worker
    _board = _Board(board_path(sockets, os.getppid()))


def entered() -> None:
    """This thread waits outside from now; nothing outside a web worker."""
    if _board is not None:
        _board.enter()


def left() -> None:
    """This thread waits outside no more; nothing when it did not enter."""
    if _board is not None:
        _board.leave()


@contextlib.contextmanager
def outside() -> Iterator[None]:
    """The thread waits outside the program, for another service, while inside."""
    entered()
    try:
        yield
    finally:
        left()


class BoardView:
    """The steward's view of one worker's board; 0 until the worker has opened it.

    Args:
        path: The board's file.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._map: mmap.mmap | None = None

    def waiting(self) -> int:
        """The threads of the worker that wait outside now."""
        return 0 if self._map is None else self._map[0]

    def look(self) -> None:
        """Maps the board once the worker made it; the steward asks whenever it reads `serve`."""
        if self._map is not None:
            return
        try:
            fd = os.open(self._path, os.O_RDONLY)
        except OSError:
            return
        try:
            if os.fstat(fd).st_size >= 1:
                self._map = mmap.mmap(fd, 1, prot=mmap.PROT_READ)
        finally:
            os.close(fd)

    def close(self) -> None:
        """Unmaps the board."""
        if self._map is not None:
            self._map.close()
            self._map = None
