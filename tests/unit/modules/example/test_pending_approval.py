"""The rules of a request that waits for a decision (DAT-10, DAT-15, example module).

Where a move leads comes from the rows of `approval_move`, here from its seed through the fake.
"""

import re
from datetime import UTC, datetime, timedelta

import pytest

from app.kernel.errors import DomainError
from app.modules.example import (
    ApprovalExpiredError,
    ApprovalMove,
    ApprovalNotWaitingError,
    ApprovalState,
    PendingApproval,
)
from app.modules.example.domain.pending_approval import ENDED
from fakes.approvals import InMemoryApprovalStore

NOW = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)
VALID = timedelta(hours=1)
LATE = NOW + VALID  # the moment it expires: from then on it is too late
KEEP = timedelta(days=7)


MOVES = InMemoryApprovalStore()


def _waiting() -> PendingApproval:
    return PendingApproval.submit("pay 12.50 EUR to Anna", NOW, VALID)


def _approve(request: PendingApproval, now: datetime = NOW) -> PendingApproval:
    return request.approve(now, MOVES.target(request.state, ApprovalMove.APPROVE))


def _reject(request: PendingApproval, now: datetime = NOW) -> PendingApproval:
    return request.reject(now, MOVES.target(request.state, ApprovalMove.REJECT))


def _sent(request: PendingApproval) -> PendingApproval:
    return request.sent(MOVES.target(request.state, ApprovalMove.SENT))


def _failed(request: PendingApproval) -> PendingApproval:
    return request.failed(MOVES.target(request.state, ApprovalMove.FAILED))


def _lapse(request: PendingApproval, now: datetime) -> PendingApproval:
    return request.lapse(now, MOVES.target(request.state, ApprovalMove.LAPSE))


def test_a_new_request_waits_with_a_random_id_and_a_time_limit() -> None:
    request = _waiting()
    assert request.state is ApprovalState.WAITING
    assert (request.created, request.expires) == (NOW, LATE)
    # 128 bits, no counter; never a leading `-`, which a command would read as an option.
    assert re.fullmatch(r"[0-9a-f]{32}", request.id)
    assert len({_waiting().id for _ in range(200)}) == 200
    for bad in (timedelta(0), timedelta(seconds=-1)):
        with pytest.raises(ValueError, match="valid_for"):
            PendingApproval.submit("x", NOW, bad)


def test_approving_moves_to_sending_and_leaves_the_old_value_alone() -> None:
    request = _waiting()
    approved = _approve(request)
    assert approved.state is ApprovalState.SENDING
    assert request.state is ApprovalState.WAITING  # frozen: a second caller starts from the same


def test_a_second_approval_finds_the_request_sending_and_is_refused() -> None:
    approved = _approve(_waiting())
    with pytest.raises(ApprovalNotWaitingError):
        _approve(approved)
    with pytest.raises(ApprovalNotWaitingError):
        _reject(approved)


def test_a_request_cannot_be_decided_once_its_time_is_over() -> None:
    request = _waiting()
    assert _approve(request, LATE - timedelta(seconds=1)).state is ApprovalState.SENDING
    with pytest.raises(ApprovalExpiredError):
        _approve(request, LATE)
    with pytest.raises(ApprovalExpiredError):
        _reject(request, LATE)


def test_both_refusals_are_domain_errors_with_the_id_for_the_message() -> None:
    request = _approve(_waiting())
    with pytest.raises(DomainError) as refused:
        _approve(request)
    assert refused.value.message_key == "approval_not_waiting"
    assert refused.value.params == {"approval": request.id}


def test_a_rejected_request_ends_there() -> None:
    rejected = _reject(_waiting())
    assert rejected.state is ApprovalState.REJECTED
    with pytest.raises(ApprovalNotWaitingError):
        _approve(rejected)


def test_a_sending_request_ends_as_sent_or_failed_and_only_from_sending() -> None:
    sending = _approve(_waiting())
    assert _sent(sending).state is ApprovalState.SENT
    assert _failed(sending).state is ApprovalState.FAILED
    for wrong in (_waiting(), _sent(sending), _failed(sending), _reject(_waiting())):
        with pytest.raises(ValueError, match="no row of sent leads on"):
            _sent(wrong)
        with pytest.raises(ValueError, match="no row of failed leads on"):
            _failed(wrong)


def test_only_a_waiting_request_lapses_and_a_sending_one_never_does() -> None:
    waiting, sending = _waiting(), _approve(_waiting())
    assert _lapse(waiting, LATE - timedelta(seconds=1)) is waiting
    assert _lapse(waiting, LATE).state is ApprovalState.EXPIRED
    assert _lapse(sending, LATE + KEEP * 10) is sending  # a crash during sending is never decided


def test_the_clean_up_removes_only_ended_requests_and_only_after_the_keeping_time() -> None:
    forget = NOW + VALID + KEEP
    assert not _waiting().forgettable(forget, KEEP)
    assert not _approve(_waiting()).forgettable(forget + KEEP * 10, KEEP)  # never `sending`
    for state in ENDED:
        ended = PendingApproval("x", "s", NOW, LATE, state)
        assert not ended.forgettable(forget - timedelta(seconds=1), KEEP)
        assert ended.forgettable(forget, KEEP)


def test_a_move_goes_only_where_a_row_leads() -> None:
    """Without a row the request does not move: which moves exist is data (DAT-15)."""
    request = _waiting()
    with pytest.raises(ApprovalNotWaitingError):
        request.approve(NOW, None)
    assert request.approve(NOW, ApprovalState.REJECTED).state is ApprovalState.REJECTED
    assert request.lapse(LATE, None) is request


def test_every_move_the_rows_allow_is_listed_and_no_other_exists() -> None:
    """The whole machine: waiting → sending, rejected, expired; sending → sent, failed."""
    moves = {
        (state, method): _try(state, method)
        for state in ApprovalState
        for method in ("approve", "reject", "sent", "failed", "lapse")
    }
    reached = {
        (state, new)
        for (state, _method), new in moves.items()
        if new is not None and new is not state
    }
    assert reached == {
        (ApprovalState.WAITING, ApprovalState.SENDING),
        (ApprovalState.WAITING, ApprovalState.REJECTED),
        (ApprovalState.WAITING, ApprovalState.EXPIRED),
        (ApprovalState.SENDING, ApprovalState.SENT),
        (ApprovalState.SENDING, ApprovalState.FAILED),
    }


def _try(state: ApprovalState, method: str) -> ApprovalState | None:
    request = PendingApproval("x", "s", NOW, LATE, state)
    # `lapse` is asked at the moment it is too late; the others while there is time left
    try:
        if method == "approve":
            return _approve(request).state
        if method == "reject":
            return _reject(request).state
        if method == "sent":
            return _sent(request).state
        if method == "failed":
            return _failed(request).state
        return _lapse(request, LATE).state
    except DomainError, ValueError:
        return None
