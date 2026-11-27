"""Adapter: the exclusions in the program database, through Django's ORM (DAT-03).

The reference for an adapter of a program app: every write in `retrying(PROGRAM)`, run again
whole after a conflict (DAT-11), every error translated with the program database's name.
"""

from typing import Any

from app.modules.example.domain.exclusion import (
    Exclusion,
    ExclusionExistsError,
    ExclusionNotFoundError,
)
from app.platform.orm import retrying, translated
from app.platform.routers import PROGRAM

# Django is imported inside the functions, once it is set up in this process.
# ruff: noqa: PLC0415


class DjangoExclusionStore:
    """Exclusions in the table `exclude_pattern`."""

    def page(self, limit: int | None, after: str | None = None) -> tuple[Exclusion, ...]:
        """The exclusions by name, after a name, at most `limit`."""
        rows = _rows().filter(name__gt=after or "").order_by("name")
        with translated(PROGRAM):
            return tuple(map(_exclusion, rows if limit is None else rows[:limit]))

    def get(self, name: str) -> Exclusion | None:
        """The exclusion, `None` if there is none of this name."""
        with translated(PROGRAM):
            row = _rows().filter(name=name).first()
        return None if row is None else _exclusion(row)

    def add(self, exclusion: Exclusion) -> Exclusion:
        """Stores a new exclusion."""
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                if _rows().filter(name=exclusion.name).exists():
                    raise ExclusionExistsError("exclusion_exists", exclusion=exclusion.name)
                row = _rows().create(
                    name=exclusion.name,
                    pattern=exclusion.pattern,
                    owner=exclusion.owner,
                    created=exclusion.created,
                )
        return _exclusion(row)

    def remove(self, name: str) -> None:
        """Deletes the exclusion."""
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                deleted, _ = _rows().filter(name=name).delete()
        if not deleted:
            raise ExclusionNotFoundError("exclusion_not_found", exclusion=name)

    def patterns(self) -> tuple[str, ...]:
        """The patterns of every exclusion, by name."""
        with translated(PROGRAM):
            return tuple(_rows().order_by("name").values_list("pattern", flat=True))

    def forget_owner(self, owner: str) -> int:
        """Clears `owner` on every exclusion of a deleted account (DAT-03)."""
        changed = 0
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                changed = int(_rows().filter(owner=owner).update(owner=None))
        return changed


def _rows() -> Any:  # Any (QUA-02): Django's manager, known once Django is set up
    from app.modules.example.adapters.models import ExcludePattern

    return ExcludePattern.objects


def _exclusion(row: Any) -> Exclusion:  # Any (QUA-02): Django's model
    return Exclusion(name=row.name, pattern=row.pattern, owner=row.owner, created=row.created)
