"""Sizes, times and counts as every renderer writes them."""

import math
from datetime import datetime

_UNITS = ("B", "KB", "MB", "GB", "TB")


def size_text(size: int) -> str:
    """Returns a size in decimal units, as file managers on NAS systems show them.

    Args:
        size: Bytes.

    Returns:
        For example `512 B` or `1.5 MB`.
    """
    exponent = min(int(math.log10(size)) // 3, len(_UNITS) - 1) if size >= 1000 else 0  # noqa: PLR2004
    return f"{size} B" if exponent == 0 else f"{size / 1000**exponent:.1f} {_UNITS[exponent]}"


def time_text(moment: datetime) -> str:
    """Returns a time to the minute, in local time (`TZ`), as users read clocks.

    Args:
        moment: The time, with time zone; times in UTC, as jobs and backups store them, are
            converted.

    Returns:
        For example `2026-10-22 14:30`.
    """
    return moment.astimezone().strftime("%Y-%m-%d %H:%M")
