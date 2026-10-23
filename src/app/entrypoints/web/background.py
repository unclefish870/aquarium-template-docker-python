"""Long operations outside the request (UI-02): a backup, a restore, a resumed job.

A request starts the work in a thread and returns at once; the page asks for its state with htmx
polling. Each slot runs one operation at a time.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Outcome:
    """The end of an operation.

    Attributes:
        kind: What ran, for example `backup` or `restore`.
        result: The use case's result, `None` after an error.
        error: The message of the error, with its error ID if it has one.
    """

    kind: str
    result: object = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class _Running:
    kind: str
    thread: threading.Thread
    stop: Callable[[], object] | None


class Background:
    """The operations of one web interface, shared by the server's threads.

    Args:
        report: Logs an error and returns its message for the page.
    """

    def __init__(self, report: Callable[[Exception], str]) -> None:
        self._report = report
        self._running: dict[str, _Running] = {}
        self._outcomes: dict[str, Outcome] = {}
        self._lock = threading.Lock()

    def start(
        self,
        slot: str,
        kind: str,
        work: Callable[[], object],
        stop: Callable[[], object] | None = None,
        *,
        keep: bool = True,
    ) -> bool:
        """Starts the work unless the slot is busy.

        Args:
            slot: The slot, for example `backup` or `job-3`.
            kind: What runs, shown on the page.
            work: The operation; its result or error becomes the slot's outcome.
            stop: Asks the work to end early when the server stops, for example `stop job`.
            keep: Keep the outcome for the page; `False` for work whose page shows the result
                another way, such as a job, so that outcomes do not pile up.

        Returns:
            Whether it started; `False` while the slot runs another operation.
        """
        with self._lock:
            if slot in self._running:
                return False
            thread = threading.Thread(
                target=self._run, args=(slot, kind, work, keep), name=f"web-{slot}", daemon=True
            )
            self._running[slot] = _Running(kind, thread, stop)
            self._outcomes.pop(slot, None)
        thread.start()
        return True

    def running(self, slot: str) -> str | None:
        """Returns what runs in the slot now, `None` if nothing does."""
        with self._lock:
            entry = self._running.get(slot)
            return entry.kind if entry else None

    def outcome(self, slot: str) -> Outcome | None:
        """Returns how the slot's last operation ended, `None` if none ended yet."""
        with self._lock:
            return self._outcomes.get(slot)

    def stop(self, timeout: float) -> None:
        """Asks every operation that can end early to do so and waits for all, at most `timeout`.

        A thread still running then is left behind; it is a daemon and ends with the process.
        """
        with self._lock:
            running = list(self._running.values())
        for entry in running:
            if entry.stop is None:
                continue
            try:
                entry.stop()
            except Exception as error:  # for example a job that ended in the meantime
                self._report(error)
        deadline = time.monotonic() + timeout
        for entry in running:
            entry.thread.join(max(0.0, deadline - time.monotonic()))

    def _run(self, slot: str, kind: str, work: Callable[[], object], keep: bool) -> None:
        outcome = None
        try:
            outcome = Outcome(kind, result=work())
        except Exception as error:  # ARC-10: every error reaches the page with its message
            outcome = Outcome(kind, error=self._report(error))
        finally:  # also after SystemExit, so that the slot never stays busy
            with self._lock:
                del self._running[slot]
                if keep and outcome is not None:
                    self._outcomes[slot] = outcome
