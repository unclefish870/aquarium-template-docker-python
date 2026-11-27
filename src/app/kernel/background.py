"""Writing in the background (DAT-18): one helper for everything a process writes at intervals.

What a process measures or collects, it writes from a thread of its own, so that no request and no
job waits for the database: the counts of `/metrics` and of the API calls, the event table, the
output and the item results of a job, the activity of each minute.

- `Batches` collects items any thread adds. Its thread writes what has gathered every `seconds`,
  or at once after each add (`at_once`); the rest when it stops. A full batch (`size`) is written
  in the thread that adds, so that a flood waits for the database instead of filling the memory.
  While a restore pauses it nothing is written, so a writer of items it may lose (`most`) keeps
  the first `most` and counts the rest (`take_dropped`) instead of filling the memory then.
- `Periodic` does one step every `seconds`, or when `due` says, and once more when it stops.

Both write nothing while `paused` says so, during a restore (BAK-04): the items wait and are
written into the restored database. Meanwhile their thread closes its connections, so that the
switch finds no database open in this process (DAT-11). A write that fails keeps its items for
the next try; a writer that would rather lose them catches its own error. Both run their thread
as a `ProgramThread`: `unit()` before each write, the connections closed at its end (DAT-11).
"""

import threading
import time
import weakref
from collections.abc import Callable, Sequence
from typing import Any

from app.kernel.threads import ProgramThread, ending, unit

# How often a paused writer looks whether the restore has ended.
PAUSE_SECONDS = 0.5
# How long `flush` and `stop` wait for the thread.
WAIT_SECONDS = 30.0

# Every writer of this process with a thread, for `nudge`.
_BATCHES: weakref.WeakSet[Batches[Any]] = weakref.WeakSet()  # Any (QUA-02): any item type


def nudge() -> None:
    """Wakes every writer of this process: one paused for a restore closes its connections now.

    The switch of a restore calls it before it waits for the databases to be closed (BAK-04).
    """
    for batches in list(_BATCHES):
        batches.nudge()


class Batches[T]:
    """Collects items and writes them in batches from a thread of its own.

    Args:
        name: The thread's name.
        write: Stores a batch; when it raises, the batch is kept for the next try.
        seconds: The time between two writes; with `at_once`, the most an add waits.
        size: The most items one write takes; this many waiting are written by the adding thread.
        paused: Tells whether a restore runs; meanwhile nothing is written.
        at_once: Writes right after each add, never in the adding thread: for a log handler,
            which may be called inside a transaction of its own thread.
        most: The most items that wait at once; an item that finds no room is dropped and
            counted, the older ones stay. `None` for a writer that must lose nothing.
        wakes_when_full: A full batch wakes the thread instead of being written by the adding
            thread: for one that must never block on the database, such as the reader of a job's
            pipes.
        gap: Makes the item that stands where items were dropped (`most`): once there is room
            again it is added before the next item, with their number, and nothing is counted
            for `take_dropped`.
        While writes fail, a full batch never wakes the thread: it tries again after
            `seconds`, never once per item.
    """

    def __init__(  # noqa: PLR0913 - the parts of a writer
        self,
        name: str,
        write: Callable[[list[T]], None],
        *,
        seconds: float,
        size: int,
        paused: Callable[[], bool] = lambda: False,
        at_once: bool = False,
        most: int | None = None,
        wakes_when_full: bool = False,
        gap: Callable[[int], T] | None = None,
    ) -> None:
        self._name = name
        self._write = write
        self._seconds = seconds
        self._size = size
        self._paused = paused
        self._at_once = at_once
        self._most = most
        self._wakes_when_full = wakes_when_full
        self._gap = gap
        self._failing = False  # the last write failed
        self._dropped = 0
        self._items: list[T] = []
        self._lock = threading.Lock()  # the items
        self._writing = threading.Lock()  # one write at a time, in order
        self._wake = threading.Condition(threading.Lock())
        self._added = 0  # items added so far, to tell when a flush is done
        self._written = 0
        self._stopping = False
        self._thread: threading.Thread | None = None

    def start(self) -> Batches[T]:
        """Starts the thread, once; it ends with the process (daemon) or with `stop`."""
        if self._thread is None:
            self._thread = ProgramThread(target=self._run, name=self._name, daemon=True)
            self._thread.start()
            _BATCHES.add(self)
        return self

    def nudge(self) -> None:
        """Wakes the thread, which closes its connections while paused."""
        with self._wake:
            self._wake.notify()

    def add(self, *items: T) -> None:
        """Adds items; a full batch is written now, in this thread, unless the thread does it.

        The thread writes it with `at_once` and `wakes_when_full`.
        """
        with self._lock:
            if self._gap is not None and self._dropped and len(self._items) < (self._most or 0):
                items = (self._gap(self._dropped), *items)
                self._dropped = 0
            if self._most is not None and len(self._items) + len(items) > self._most:
                room = max(0, self._most - len(self._items))
                self._dropped += len(items) - room
                items = items[:room]
            self._items.extend(items)
            self._added += len(items)
            full = len(self._items) >= self._size
        if self._at_once or (full and self._wakes_when_full and not self._failing):
            with self._wake:
                self._wake.notify()
        elif full and not self._wakes_when_full:
            self.write_now()

    def write_now(self) -> None:
        """Writes everything waiting, in this thread; the write's error reaches the caller.

        During a restore nothing is written.
        """
        with self._writing:
            while not self._paused():
                with self._lock:
                    batch = self._items[: self._size]
                if not batch:
                    return
                self._write(batch)
                with self._lock:
                    del self._items[: len(batch)]
                    self._written += len(batch)

    def flush(self, timeout: float = WAIT_SECONDS) -> None:
        """Waits until the thread has written what was added so far, or `timeout` passed."""
        if self._thread is None or not self._thread.is_alive():
            return
        with self._lock:
            target = self._added
        deadline = time.monotonic() + timeout
        while self._written < target and time.monotonic() < deadline:
            with self._wake:
                self._wake.notify()
            time.sleep(0.005)

    def stop(self, timeout: float = WAIT_SECONDS) -> None:
        """Ends the thread after it wrote the rest; a failed write keeps its items."""
        self._stopping = True
        with self._wake:
            self._wake.notify()
        if self._thread is not None:
            self._thread.join(timeout)

    def take_dropped(self) -> int:
        """How many items found no room since the last call (`most`)."""
        with self._lock:
            dropped, self._dropped = self._dropped, 0
        return dropped

    def waiting(self) -> Sequence[T]:
        """The items not written yet."""
        with self._lock:
            return tuple(self._items)

    def _run(self) -> None:
        failed = False
        while True:
            with self._wake:  # an add notifies under this lock: none is missed
                ready = self._ready() and not failed
                if not self._stopping and not ready:
                    self._wake.wait(PAUSE_SECONDS if self._paused() else self._seconds)
            stopping = self._stopping
            if self._paused():
                ending()  # the restore's switch waits for every connection of this process
            if stopping and self._items and self._paused():
                time.sleep(PAUSE_SECONDS)  # the rest waits for the end of the restore
            unit()
            try:
                self.write_now()
            except Exception:  # kept; the next round waits first, never a loop at full speed
                if stopping:
                    return
                failed = self._failing = True
                continue
            failed = self._failing = False
            if stopping and (not self._items or not self._paused()):
                return

    def _ready(self) -> bool:
        """Whether the thread writes now, without waiting: items an add asked it to write."""
        if self._paused() or not self._items:
            return False
        return self._at_once or (self._wakes_when_full and len(self._items) >= self._size)


class Periodic:
    """Does a step in a thread of its own, every `seconds`, and once more when it stops.

    Args:
        name: The thread's name.
        step: The work; it handles its own errors, else the thread ends.
        seconds: The time between two steps.
        paused: Tells whether a restore runs; meanwhile the step is left out.
        due: The seconds until the next step instead of `seconds`, for example the start of the
            next minute.
        first: Does the first step at once, not after the first wait.
        final: Does one more step when it stops.
    """

    def __init__(  # noqa: PLR0913 - the parts of a step
        self,
        name: str,
        step: Callable[[], object],
        *,
        seconds: float = 0.0,
        paused: Callable[[], bool] = lambda: False,
        due: Callable[[], float] | None = None,
        first: bool = False,
        final: bool = True,
    ) -> None:
        self._name = name
        self._step = step
        self._due = due or (lambda: seconds)
        self._paused = paused
        self._first = first
        self._final = final
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> Periodic:
        """Starts the thread, once; it ends with the process (daemon) or with `stop`."""
        if self._thread is None:
            self._thread = ProgramThread(target=self.run, args=(self._stop,), name=self._name)
            self._thread.daemon = True
            self._thread.start()
        return self

    def stop(self) -> None:
        """Ends the thread, then does the last step in this thread."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        if self._final:
            self.step()

    def step(self) -> None:
        """Does the step now, in this thread, unless a restore runs; then closes its connections."""
        if self._paused():
            ending()  # the restore's switch waits for every connection of this process
            return
        self._step()

    def run(self, stop: threading.Event) -> None:
        """The loop, in the calling thread, until `stop` is set; `start` runs it in a thread."""
        if self._first:
            unit()
            self.step()
        while not stop.wait(self._due()):
            unit()
            self.step()
