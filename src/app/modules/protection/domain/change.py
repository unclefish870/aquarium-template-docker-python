"""Changes to user files, recorded before they happen, and their undo (DAT-12)."""

from dataclasses import dataclass
from pathlib import Path

from app.kernel.errors import BlockedError


@dataclass(frozen=True, slots=True)
class Change:
    """One file a job is about to change.

    Attributes:
        id: The change's number; later changes have higher numbers.
        job: The job that changes the file.
        path: The file.
        original: The copy of the file as it was; `None` if it did not exist, so that undoing the
            change removes it.
        result: The SHA-256 of the file as the job left it; `None` if the job removed it or
            stopped before the change was recorded.
    """

    id: int
    job: int
    path: Path
    original: Path | None
    result: str | None = None


@dataclass(frozen=True, slots=True)
class UndoReport:
    """What `undo job` restored and removed, or would in a dry run.

    Attributes:
        job: The job.
        restored: Files brought back to their earlier content.
        removed: Files the job had created.
        skipped: Files changed again since the job, left as they are.
        undone: Whether the files were changed; `False` for a dry run.
    """

    job: int
    restored: tuple[Path, ...]
    removed: tuple[Path, ...]
    skipped: tuple[Path, ...]
    undone: bool


def undo_order(changes: tuple[Change, ...]) -> tuple[Change, ...]:
    """Returns the changes newest first, so that the oldest copy of a file is restored last.

    A file changed twice by a repeated item keeps the copy of its first state: undoing both
    brings back the state before the job.
    """
    return tuple(sorted(changes, key=lambda change: change.id, reverse=True))


@dataclass(frozen=True, slots=True)
class UndoPlan:
    """The changes to undo, newest first, and the files left alone."""

    steps: tuple[Change, ...]
    skipped: tuple[Path, ...]


def plan_undo(changes: tuple[Change, ...], current: dict[Path, str | None]) -> UndoPlan:
    """Decides which changes to undo: a file changed again since the job is left as it is.

    Args:
        changes: The job's changes not undone yet.
        current: The SHA-256 of every changed file now, `None` for a missing file.

    Returns:
        The steps, newest first, and the files skipped with all their older changes.
    """
    steps: list[Change] = []
    skipped: list[Path] = []
    checked: set[Path] = set()
    for change in undo_order(changes):
        if change.path in skipped:
            continue
        # Only the newest change of a file can meet a later edit; the older ones the job made
        # itself, one after the other.
        if change.path not in checked:
            checked.add(change.path)
            if change.result is not None and current.get(change.path) != change.result:
                skipped.append(change.path)
                continue
        steps.append(change)
    return UndoPlan(tuple(steps), tuple(skipped))


class JobStillRunningError(BlockedError):
    """`undo job` while the job runs."""
