"""A request waiting for a decision, as data of the program with a state machine (DAT-10).

One job that needs a person's approval asks through the platform (`archive_file.py`). A request that
is itself something the program works with (several people decide, it is listed or changed while it
waits, it waits for weeks) is modeled as data of the program in two commands: `submit <object>`
stores a `PendingApproval` and answers with its ID, `approve <object> <id>` (or `reject`) decides
it, and only the approval queues the work as a job. This file is the reference for the rules of such
a request, pure and without storage:

- the state moves only through the methods below, never from an argument: no command can set it;
- which move leads from which state to which is data, not code (DAT-15): the rows of the table
  `approval_move` of the reference database, from `reference/seed/approval_move.csv`. The store
  answers the one general question ("where does this move lead from this state?",
  `ApprovalStore.target`), and a method moves only where a row leads;
- the ID is long and random, never a counter, so that nobody guesses another one;
- a request expires: a late `approve` is refused, and `lapse` marks it so for the clean-up;
- `approve` is the one move into `sending`. The store makes it one conditional `UPDATE` (DAT-11),
  so that of two `approve` calls exactly one wins and only the winner sends (`ApprovalStore`,
  `DecideApproval`, `adapters/django_approvals.py`);
- `sending` never ends by itself: after a crash the other side may have got the call, so the
  request stays visible as `sending` until a person decides, and the clean-up never removes it.
"""

import secrets
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from app.kernel.errors import DomainError

ID_BYTES = 16  # 128 bits of randomness, 32 characters


class ApprovalState(StrEnum):
    """Where a request stands."""

    WAITING = "waiting"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ApprovalMove(StrEnum):
    """The moves of a request; the rows of `approval_move` say from which state each leads where."""

    APPROVE = "approve"
    REJECT = "reject"
    SENT = "sent"
    FAILED = "failed"
    LAPSE = "lapse"


# What the clean-up may remove once it is old enough: every end, never `waiting` or `sending`.
ENDED = frozenset(
    {ApprovalState.SENT, ApprovalState.FAILED, ApprovalState.REJECTED, ApprovalState.EXPIRED}
)
# How long an ended request stays after its time was over, before the clean-up removes it.
ENDED_KEEP = timedelta(days=7)


class ApprovalNotWaitingError(DomainError):
    """The request was decided, sent or has expired; it waits for nothing."""


class ApprovalExpiredError(DomainError):
    """The request waited too long; it is to be submitted again."""


class ApprovalNotFoundError(DomainError):
    """No request has this ID."""


@dataclass(frozen=True, slots=True)
class PendingApproval:
    """A request that waits for a decision.

    Attributes:
        id: Its ID, random and unique; what `approve` and `reject` take.
        subject: What it is about, for the person who decides.
        created: When it was submitted, UTC.
        expires: Until when it may be approved, UTC.
        state: Where it stands.
    """

    id: str
    subject: str
    created: datetime
    expires: datetime
    state: ApprovalState = ApprovalState.WAITING

    @classmethod
    def submit(cls, subject: str, now: datetime, valid_for: timedelta) -> PendingApproval:
        """Makes a waiting request with a new ID."""
        if valid_for <= timedelta(0):
            raise ValueError(f"valid_for must be positive: {valid_for!r}")
        # Hexadecimal: a person types it into a command, where a leading `-` would be an option.
        return cls(secrets.token_hex(ID_BYTES), subject, now, now + valid_for)

    def approve(self, now: datetime, to: ApprovalState | None) -> PendingApproval:
        """Moves the request where `approve` leads from its state (`sending`): its caller sends.

        Args:
            now: The current time, UTC.
            to: Where the row of `approve` from its state leads; `None` when no row does.

        Raises:
            ApprovalNotWaitingError: No row leads on from its state: it waits no longer.
            ApprovalExpiredError: Its time is over.
        """
        return self._decided(now, to)

    def reject(self, now: datetime, to: ApprovalState | None) -> PendingApproval:
        """Moves the request where `reject` leads from its state (`rejected`).

        Args:
            now: The current time, UTC.
            to: Where the row of `reject` from its state leads; `None` when no row does.

        Raises:
            ApprovalNotWaitingError: No row leads on from its state: it waits no longer.
            ApprovalExpiredError: Its time is over.
        """
        return self._decided(now, to)

    def sent(self, to: ApprovalState | None) -> PendingApproval:
        """Records that the call went out, where the row of `sent` leads (from `sending`)."""
        return self._ended(ApprovalMove.SENT, to)

    def failed(self, to: ApprovalState | None) -> PendingApproval:
        """Records that the call failed for good, where the row of `failed` leads."""
        return self._ended(ApprovalMove.FAILED, to)

    def lapse(self, now: datetime, to: ApprovalState | None) -> PendingApproval:
        """Marks it expired where the row of `lapse` leads and its time is over; else unchanged."""
        if to is not None and now >= self.expires:
            return replace(self, state=to)
        return self

    def forgettable(self, now: datetime, keep: timedelta) -> bool:
        """Tells whether the clean-up may remove it: ended, and `keep` after its time was over."""
        return self.state in ENDED and now >= self.expires + keep

    def _decided(self, now: datetime, to: ApprovalState | None) -> PendingApproval:
        if to is None:
            raise ApprovalNotWaitingError("approval_not_waiting", approval=self.id)
        if now >= self.expires:
            raise ApprovalExpiredError("approval_expired", approval=self.id)
        return replace(self, state=to)

    def _ended(self, move: ApprovalMove, to: ApprovalState | None) -> PendingApproval:
        if to is None:
            raise ValueError(f"approval {self.id} is {self.state}: no row of {move} leads on")
        return replace(self, state=to)
