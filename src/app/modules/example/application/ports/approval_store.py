"""Port to the requests that wait for a decision (DAT-10, DAT-11)."""

from datetime import datetime
from typing import Protocol

from app.modules.example.domain.pending_approval import ApprovalState, PendingApproval


class ApprovalStore(Protocol):
    """The requests by ID; a decision is one conditional change, so that only one call wins."""

    def add(self, approval: PendingApproval) -> None:
        """Stores a new request."""
        ...

    def get(self, approval_id: str) -> PendingApproval | None:
        """The request, `None` if none has this ID."""
        ...

    def change(self, approval: PendingApproval, *, was: ApprovalState) -> bool:
        """Stores the request's new state only while it still stands at `was`.

        Returns:
            Whether this call changed it; of two calls from the same state one only does.
        """
        ...

    def expire_waiting(self, now: datetime) -> int:
        """Marks the waiting requests whose time is over as expired (`lapse`, DAT-10).

        One conditional change, like a decision: a request decided at the same time stays decided.

        Returns:
            How many it marked.
        """
        ...

    def forget_ended(self, before: datetime) -> int:
        """Removes the ended requests whose time was over before `before` (DAT-10, DAT-17).

        A waiting request and one in `sending` stay.

        Returns:
            How many it removed.
        """
        ...
