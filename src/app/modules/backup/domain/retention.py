"""Which backups the clean-up keeps (`backup.keep`, BAK-01, BAK-06)."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Keep:
    """How many backups stay: the newest `last`, and the newest of each recent day, week, month."""

    last: int
    daily: int
    weekly: int
    monthly: int


_PERIODS: tuple[tuple[str, Callable[[datetime], tuple[int, ...]]], ...] = (
    ("daily", lambda moment: (moment.year, moment.month, moment.day)),
    ("weekly", lambda moment: tuple(moment.isocalendar())[:2]),
    ("monthly", lambda moment: (moment.year, moment.month)),
)


def kept(backups: Iterable[tuple[str, datetime]], keep: Keep) -> set[str]:
    """Returns the names of the backups that stay.

    Each rule keeps the newest backup in each of its most recent periods that have one, as
    restic and borg do; a backup kept by one rule counts for the others too. The newest backup
    always stays.

    Args:
        backups: Name and creation time of every backup.
        keep: The rules.

    Returns:
        The names that stay; every other backup is removed.
    """
    newest_first = sorted(backups, key=lambda backup: (backup[1], backup[0]), reverse=True)
    stays = {name for name, _ in newest_first[: max(keep.last, 1)]}
    for rule, period in _PERIODS:
        seen: list[tuple[int, ...]] = []
        for name, moment in newest_first:
            key = period(moment)
            if key in seen:
                continue
            if len(seen) == getattr(keep, rule):
                break
            seen.append(key)
            stays.add(name)
    return stays
