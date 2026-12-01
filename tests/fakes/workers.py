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


def django_database(_number: int) -> str:
    """The database the worker process's Django is set up for; empty without Django."""
    import sys  # noqa: PLC0415 - a worker process imports this module by name

    if "django.conf" not in sys.modules:
        return ""
    from django.conf import settings  # noqa: PLC0415 - only when Django is loaded

    return str(settings.DATABASES["default"]["NAME"]) if settings.configured else ""
