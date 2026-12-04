"""Sizes, times and counts as every renderer writes them."""

from datetime import datetime

from app.platform.sizes import size_text

__all__ = ["size_text", "time_text"]


def cores_number(cores: float) -> int | float:
    """A number of cores as people write it: `4`, `1.5`."""
    return int(cores) if cores.is_integer() else round(cores, 2)


def time_text(moment: datetime) -> str:
    """Returns a time to the minute, in local time (`TZ`), as users read clocks.

    Args:
        moment: The time, with time zone; times in UTC, as jobs and backups store them, are
            converted.

    Returns:
        For example `2026-10-22 14:30`.
    """
    return moment.astimezone().strftime("%Y-%m-%d %H:%M")
