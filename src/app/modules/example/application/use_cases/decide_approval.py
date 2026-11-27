"""Use case: `approve` or `reject` a request that waits for a decision (DAT-10, DAT-11).

The reference for the decision: the domain checks that the request waits and has not expired,
and the store changes it only while it still waits (one conditional `UPDATE`), so that of two
`approve` calls at the same time exactly one wins. Only the winner queues the work.
"""

from collections.abc import Callable
from datetime import datetime

from app.modules.example.application.ports.approval_store import ApprovalStore
from app.modules.example.domain.pending_approval import (
    ApprovalNotFoundError,
    ApprovalNotWaitingError,
    ApprovalState,
    PendingApproval,
)


class DecideApproval:
    """Approves or rejects one request.

    Args:
        store: The requests.
        now: The current time, UTC.
    """

    def __init__(self, store: ApprovalStore, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def approve(self, approval_id: str) -> PendingApproval:
        """Moves the request to `sending`; the caller that gets it back sends, and none other.

        Raises:
            ApprovalNotFoundError: No request has this ID.
            ApprovalNotWaitingError: It no longer waits, also when another call won just now.
            ApprovalExpiredError: Its time is over.
        """
        return self._decided(approval_id, approve=True)

    def reject(self, approval_id: str) -> PendingApproval:
        """Moves the request to `rejected`.

        Raises:
            ApprovalNotFoundError: No request has this ID.
            ApprovalNotWaitingError: It no longer waits, also when another call won just now.
            ApprovalExpiredError: Its time is over.
        """
        return self._decided(approval_id, approve=False)

    def _decided(self, approval_id: str, *, approve: bool) -> PendingApproval:
        current = self._store.get(approval_id)
        if current is None:
            raise ApprovalNotFoundError("approval_not_found", approval=approval_id)
        now = self._now()
        decided = current.approve(now) if approve else current.reject(now)
        if not self._store.change(decided, was=ApprovalState.WAITING):
            raise ApprovalNotWaitingError("approval_not_waiting", approval=approval_id)
        return decided
