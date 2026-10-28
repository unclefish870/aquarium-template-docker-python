"""Port to the accounts that own schedules."""

from typing import Protocol


class Owners(Protocol):
    """Who an owner is now."""

    def admin(self, account: str) -> bool | None:
        """Whether the account is an administrator; `None` if it no longer exists."""
        ...
