"""A request waiting for a decision: the state machine for "a job waits for approval" (DAT-10).

A job ends; it has no state "waiting for a person". Work that needs a decision first (a payment the
bank wants confirmed with a TAN, a mail someone releases) is modelled as data of the program in two
commands: `submit <object>` stores a `PendingApproval` and answers with its ID, `approve <object>
<id>` (or `reject`) decides it, and only the approval queues the work as a job. This file is the
reference for the rules of such a request, pure and without storage:

- the state moves only through the methods below, never from an argument: no command can set it;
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

ID_BYTES = 16  # 128 bits of randomness, 22 characters


class ApprovalState(StrEnum):
    """Where a request stands."""

    WAITING = "waiting"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    REJECTED = "rejected"
    EXPIRED = "expired"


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
        return cls(secrets.token_urlsafe(ID_BYTES), subject, now, now + valid_for)

    def approve(self, now: datetime) -> PendingApproval:
        """Moves a waiting request to `sending`: the caller that gets this one sends.

        Raises:
            ApprovalNotWaitingError: It is no longer waiting.
            ApprovalExpiredError: Its time is over.
        """
        self._must_wait(now)
        return replace(self, state=ApprovalState.SENDING)

    def reject(self, now: datetime) -> PendingApproval:
        """Moves a waiting request to `rejected`.

        Raises:
            ApprovalNotWaitingError: It is no longer waiting.
            ApprovalExpiredError: Its time is over.
        """
        self._must_wait(now)
        return replace(self, state=ApprovalState.REJECTED)

    def sent(self) -> PendingApproval:
        """Records that the call went out; only a request in `sending` can have sent it."""
        return self._ended_from_sending(ApprovalState.SENT)

    def failed(self) -> PendingApproval:
        """Records that the call failed for good; only a request in `sending` can have failed."""
        return self._ended_from_sending(ApprovalState.FAILED)

    def lapse(self, now: datetime) -> PendingApproval:
        """Marks a waiting request whose time is over as expired; any other stays as it is."""
        if self.state is ApprovalState.WAITING and now >= self.expires:
            return replace(self, state=ApprovalState.EXPIRED)
        return self

    def forgettable(self, now: datetime, keep: timedelta) -> bool:
        """Tells whether the clean-up may remove it: ended, and `keep` after its time was over."""
        return self.state in ENDED and now >= self.expires + keep

    def _must_wait(self, now: datetime) -> None:
        if self.state is not ApprovalState.WAITING:
            raise ApprovalNotWaitingError("approval_not_waiting", approval=self.id)
        if now >= self.expires:
            raise ApprovalExpiredError("approval_expired", approval=self.id)

    def _ended_from_sending(self, state: ApprovalState) -> PendingApproval:
        if self.state is not ApprovalState.SENDING:
            raise ValueError(f"approval {self.id} is {self.state}, not sending")
        return replace(self, state=state)
