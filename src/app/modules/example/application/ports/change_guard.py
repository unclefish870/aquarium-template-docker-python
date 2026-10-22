"""Port to the data protection of the program (DAT-12)."""

from pathlib import Path
from typing import Protocol


class ChangeGuard(Protocol):
    """Makes a change to a user's file reversible before it happens."""

    def before_change(self, path: Path, *, job: int) -> None:
        """Keeps the file as it is now, so that `undo job` can bring it back.

        Args:
            path: The file about to be written; it may not exist yet.
            job: The job that changes it.
        """
        ...

    def after_change(self, path: Path, *, job: int) -> None:
        """Records what the change left, so that a later change is never undone by mistake.

        Args:
            path: The file just written.
            job: The job that changed it.
        """
        ...
