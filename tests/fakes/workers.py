"""Functions for worker processes in tests (DAT-11): a process imports them by module name."""

import logging
import os
import time

from app.kernel.events import Event

logger = logging.getLogger("app.fakes.workers")


def square(number: int) -> int:
    """Squares, after a short sleep that lets results finish out of order."""
    time.sleep(0.001 * (number % 3))
    return number * number


def log_and_square(number: int) -> int:
    """Logs an event from the worker process, then squares."""
    logger.warning(Event.JOB_ITEM_FAILED, extra={"item": str(number), "pid": os.getpid()})
    return number * number


def slow_square(number: int) -> int:
    """Squares after a pause, so that a signal arrives while items are in flight."""
    time.sleep(0.05)
    return number * number
