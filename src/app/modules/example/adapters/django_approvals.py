"""Adapter: the requests that wait for a decision, in the program database (DAT-10, DAT-11).

The reference for a decision only one call may win: `change` is one `UPDATE … WHERE state = …`
in a write transaction, run again whole after a conflict; the row count tells who won.
"""

from datetime import datetime
from typing import Any

from app.modules.example.domain.pending_approval import ENDED, ApprovalState, PendingApproval
from app.platform.orm import retrying, translated
from app.platform.routers import PROGRAM

# Django is imported inside the functions, once it is set up in this process.
# ruff: noqa: PLC0415


class DjangoApprovalStore:
    """Requests in the table `pending_approval`."""

    def add(self, approval: PendingApproval) -> None:
        """Stores a new request."""
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                _rows().create(
                    id=approval.id,
                    subject=approval.subject,
                    created=approval.created,
                    expires=approval.expires,
                    state=approval.state.value,
                )

    def get(self, approval_id: str) -> PendingApproval | None:
        """The request, `None` if none has this ID."""
        with translated(PROGRAM):
            row = _rows().filter(id=approval_id).first()
        return None if row is None else _approval(row)

    def change(self, approval: PendingApproval, *, was: ApprovalState) -> bool:
        """Stores the new state only while the row still stands at `was`; whether this call did."""
        changed = 0
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                changed = int(
                    _rows()
                    .filter(id=approval.id, state=was.value)
                    .update(state=approval.state.value)
                )
        return changed == 1

    def expire_waiting(self, now: datetime) -> int:
        """Marks the waiting requests whose time is over as expired; how many."""
        expired = 0
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                expired = int(
                    _rows()
                    .filter(state=ApprovalState.WAITING.value, expires__lte=now)
                    .update(state=ApprovalState.EXPIRED.value)
                )
        return expired

    def forget_ended(self, before: datetime) -> int:
        """Removes the ended requests whose time was over before `before`; how many."""
        removed = 0
        ended = [state.value for state in ENDED]
        for attempt in retrying(PROGRAM):
            with translated(PROGRAM), attempt:
                removed, _ = _rows().filter(state__in=ended, expires__lt=before).delete()
        return int(removed)


def _rows() -> Any:  # Any (QUA-02): Django's manager, known once Django is set up
    from app.modules.example.adapters.models import ApprovalRow

    return ApprovalRow.objects


def _approval(row: Any) -> PendingApproval:  # Any (QUA-02): Django's model
    return PendingApproval(row.id, row.subject, row.created, row.expires, ApprovalState(row.state))
