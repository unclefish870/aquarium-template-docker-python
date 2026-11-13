"""Port to the accounts that own schedules."""

from typing import Protocol

from app.kernel.requester import Requester


class Owners(Protocol):
    """Who an owner is now."""

    def requester(self, account: str) -> Requester | None:
        """The account with what its role grants now; `None` if it no longer exists."""
        ...
