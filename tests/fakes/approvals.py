"""Requests that wait for a decision, in memory (QUA-09); the contract test keeps it honest."""

from datetime import datetime

from app.modules.example import ApprovalState, PendingApproval
from app.modules.example.domain.pending_approval import ENDED


class InMemoryApprovalStore:
    """The requests by ID."""

    def __init__(self) -> None:
        self.rows: dict[str, PendingApproval] = {}

    def add(self, approval: PendingApproval) -> None:
        self.rows[approval.id] = approval

    def get(self, approval_id: str) -> PendingApproval | None:
        return self.rows.get(approval_id)

    def change(self, approval: PendingApproval, *, was: ApprovalState) -> bool:
        current = self.rows.get(approval.id)
        if current is None or current.state is not was:
            return False
        self.rows[approval.id] = approval
        return True

    def expire_waiting(self, now: datetime) -> int:
        lapsed = {k: a.lapse(now) for k, a in self.rows.items() if a.state is ApprovalState.WAITING}
        expired = {k: a for k, a in lapsed.items() if a.state is ApprovalState.EXPIRED}
        self.rows.update(expired)
        return len(expired)

    def forget_ended(self, before: datetime) -> int:
        gone = [k for k, a in self.rows.items() if a.state in ENDED and a.expires < before]
        for key in gone:
            del self.rows[key]
        return len(gone)
