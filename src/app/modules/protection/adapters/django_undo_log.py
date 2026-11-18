"""Adapter: the undo log in the core database, through Django's ORM (DAT-12).

The adapter holds only its clock, so that the item pool hands it to its worker processes; each
of them has Django set up for the core database (DAT-11).
"""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from app.modules.protection.domain.change import Change
from app.platform.orm import retrying, translated

# Django is imported inside the methods, once it is set up in this process.
# ruff: noqa: PLC0415


class DjangoUndoLog:
    """Changes in the table `undo_change`.

    Args:
        now: The current time, with time zone.
    """

    def __init__(self, now: Callable[[], datetime]) -> None:
        self._now = now

    def record(self, job: int, path: Path, original: Path | None) -> None:
        """Records a change before it happens; its own transaction, committed at once."""
        from app.modules.protection.adapters.models import UndoChange

        for attempt in retrying():
            with translated(), attempt:
                UndoChange.objects.create(
                    job_id=job,
                    path=str(path),
                    original=None if original is None else str(original),
                    created=self._now().replace(microsecond=0),
                )

    def record_result(self, job: int, path: Path, digest: str | None) -> None:
        """Records what the newest change of the file left."""
        from app.modules.protection.adapters.models import UndoChange

        for attempt in retrying():
            with translated(), attempt:
                newest = UndoChange.objects.filter(job_id=job, path=str(path)).order_by("-id")
                UndoChange.objects.filter(id__in=newest.values("id")[:1]).update(result=digest)

    def changes(self, job: int) -> tuple[Change, ...]:
        """Returns the job's changes that are not undone yet."""
        from app.modules.protection.adapters.models import UndoChange

        rows = UndoChange.objects.filter(job_id=job, undone__isnull=True).order_by("id")
        with translated():
            return tuple(
                Change(row.id, job, Path(row.path), _path(row.original), row.result) for row in rows
            )

    def mark_undone(self, changes: tuple[Change, ...]) -> None:
        """Records that the changes were undone."""
        from app.modules.protection.adapters.models import UndoChange

        now = self._now().replace(microsecond=0)
        for attempt in retrying():
            with translated(), attempt:
                UndoChange.objects.filter(id__in=[change.id for change in changes]).update(
                    undone=now
                )


def _path(text: str | None) -> Path | None:
    return None if text is None else Path(text)
