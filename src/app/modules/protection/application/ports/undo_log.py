"""Ports of the protection module: the undo log, the copies of originals, the jobs (DAT-12)."""

from contextlib import AbstractContextManager
from pathlib import Path
from typing import Protocol

from app.modules.protection.domain.change import Change


class UndoLog(Protocol):
    """The recorded changes, in the program database."""

    def record(self, job: int, path: Path, original: Path | None) -> None:
        """Records a change before it happens."""
        ...

    def record_result(self, job: int, path: Path, digest: str | None) -> None:
        """Records what the newest change of the file left, after it happened."""
        ...

    def changes(self, job: int) -> tuple[Change, ...]:
        """Returns the job's changes that are not undone yet."""
        ...

    def mark_undone(self, changes: tuple[Change, ...]) -> None:
        """Records that the changes were undone."""
        ...


class Originals(Protocol):
    """Copies of files before a change, on the volume `protection.originals` names."""

    def keep(self, path: Path, job: int) -> Path | None:
        """Copies the file and returns the copy; `None` if the file does not exist."""
        ...

    def restore(self, original: Path, path: Path) -> None:
        """Puts the copy back in place of the file, atomically."""
        ...

    def remove(self, path: Path) -> None:
        """Removes a file the job created; a missing file is no error."""
        ...

    def digest(self, path: Path) -> str | None:
        """Returns the SHA-256 of a file now, `None` if it does not exist."""
        ...


class JobHolder(Protocol):
    """Holds a job, so that it cannot run while its changes are undone."""

    def hold(self, job: int) -> AbstractContextManager[bool]:
        """Holds the job while the block runs; `False` if a process runs it now."""
        ...
