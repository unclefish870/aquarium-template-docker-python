"""Sizes as people read them (CLI-12): decimal units, never raw bytes."""

import math

_UNITS = ("B", "KB", "MB", "GB", "TB")


def size_text(size: int) -> str:
    """Returns a size in decimal units, as file managers on NAS systems show them.

    Args:
        size: Bytes.

    Returns:
        For example `512 B` or `1.5 MB`.
    """
    exponent = min(int(math.log10(size)) // 3, len(_UNITS) - 1) if size >= 1000 else 0  # noqa: PLR2004 - a thousand per unit
    return f"{size} B" if exponent == 0 else f"{size / 1000**exponent:.1f} {_UNITS[exponent]}"
