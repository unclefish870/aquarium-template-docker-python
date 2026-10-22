"""Adapter: Ctrl+C and SIGTERM during a job (DAT-10)."""

import signal
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import FrameType


class SignalInterruption:
    """While a job runs, the first Ctrl+C or SIGTERM only sets a flag; a second Ctrl+C aborts.

    The job then finishes its current items and saves its state, within the container's stop
    timeout (`stop_grace_period` in compose.yaml). Only the main thread can install handlers; in
    another thread, for example a web request, the flag stays unset and `stop job` stops the job.
    """

    @contextmanager
    def watch(self) -> Iterator[Callable[[], bool]]:
        """Installs the handlers while the block runs and restores the previous ones after it."""
        flag = threading.Event()
        if threading.current_thread() is not threading.main_thread():
            yield flag.is_set
            return

        def handler(signum: int, _frame: FrameType | None) -> None:
            if flag.is_set() and signum == signal.SIGINT:
                raise KeyboardInterrupt
            flag.set()

        previous = {
            number: signal.signal(number, handler) for number in (signal.SIGINT, signal.SIGTERM)
        }
        try:
            yield flag.is_set
        finally:
            for number, old in previous.items():
                signal.signal(number, old)
