"""Which backups the clean-up keeps (`backup.keep`, BAK-01, BAK-06)."""

from collections.abc import Iterable
from datetime import datetime

# Fewer would leave no older backup beside the newest, which a restore may need (BAK-01).
MINIMUM = 2


def kept(backups: Iterable[tuple[str, datetime]], keep: int) -> set[str]:
    """Returns the names of the backups that stay: the newest `keep`, never fewer than two.

    Args:
        backups: Name and creation time of every backup.
        keep: How many stay (`backup.keep`).

    Returns:
        The names that stay; every other backup is removed.
    """
    newest_first = sorted(backups, key=lambda backup: (backup[1], backup[0]), reverse=True)
    return {name for name, _ in newest_first[: max(keep, MINIMUM)]}
