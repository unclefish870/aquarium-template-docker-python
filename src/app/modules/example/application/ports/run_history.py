"""Port to the kept runs of `run checksum`: a table in the external database (DAT-13)."""

from typing import Protocol

from app.modules.example.domain.checksum_run import ChecksumRun


class RunHistory(Protocol):
    """The runs of `run checksum`; every method is one transaction."""

    def record(self, run: ChecksumRun) -> ChecksumRun:
        """Keeps a run and returns it with its number; without a database it keeps nothing.

        Raises:
            AppError: The database cannot be reached or lacks migrations.
        """
        ...

    def page(self, limit: int | None, before: int | None = None) -> tuple[ChecksumRun, ...]:
        """The runs, newest first, those older than run `before` only, at most `limit`.

        Raises:
            AppError: No external database is set up, or it cannot be reached.
        """
        ...

    def forget_account(self, account: str) -> int:
        """Clears `account` on every run of a deleted account; returns 0 without a database.

        Raises:
            AppError: The database cannot be reached or lacks migrations.
        """
        ...
