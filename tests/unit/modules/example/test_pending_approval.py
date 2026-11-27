"""The rules of a request that waits for a decision (DAT-10, example module)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.kernel.errors import DomainError
from app.modules.example import (
    ApprovalExpiredError,
    ApprovalNotWaitingError,
    ApprovalState,
    PendingApproval,
)
from app.modules.example.domain.pending_approval import ENDED

NOW = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)
VALID = timedelta(hours=1)
LATE = NOW + VALID  # the moment it expires: from then on it is too late
KEEP = timedelta(days=7)


def _waiting() -> PendingApproval:
    return PendingApproval.submit("pay 12.50 EUR to Anna", NOW, VALID)


def test_a_new_request_waits_with_a_random_id_and_a_time_limit() -> None:
    request = _waiting()
    assert request.state is ApprovalState.WAITING
    assert (request.created, request.expires) == (NOW, LATE)
    assert len(request.id) >= 22  # at least 128 bits, no counter
    assert len({_waiting().id for _ in range(200)}) == 200
    for bad in (timedelta(0), timedelta(seconds=-1)):
        with pytest.raises(ValueError, match="valid_for"):
            PendingApproval.submit("x", NOW, bad)


def test_approving_moves_to_sending_and_leaves_the_old_value_alone() -> None:
    request = _waiting()
    approved = request.approve(NOW)
    assert approved.state is ApprovalState.SENDING
    assert request.state is ApprovalState.WAITING  # frozen: a second caller starts from the same


def test_a_second_approval_finds_the_request_sending_and_is_refused() -> None:
    approved = _waiting().approve(NOW)
    with pytest.raises(ApprovalNotWaitingError):
        approved.approve(NOW)
    with pytest.raises(ApprovalNotWaitingError):
        approved.reject(NOW)


def test_a_request_cannot_be_decided_once_its_time_is_over() -> None:
    request = _waiting()
    assert request.approve(LATE - timedelta(seconds=1)).state is ApprovalState.SENDING
    with pytest.raises(ApprovalExpiredError):
        request.approve(LATE)
    with pytest.raises(ApprovalExpiredError):
        request.reject(LATE)


def test_both_refusals_are_domain_errors_with_the_id_for_the_message() -> None:
    request = _waiting().approve(NOW)
    with pytest.raises(DomainError) as refused:
        request.approve(NOW)
    assert refused.value.message_key == "approval_not_waiting"
    assert refused.value.params == {"approval": request.id}


def test_a_rejected_request_ends_there() -> None:
    rejected = _waiting().reject(NOW)
    assert rejected.state is ApprovalState.REJECTED
    with pytest.raises(ApprovalNotWaitingError):
        rejected.approve(NOW)


def test_a_sending_request_ends_as_sent_or_failed_and_only_from_sending() -> None:
    sending = _waiting().approve(NOW)
    assert sending.sent().state is ApprovalState.SENT
    assert sending.failed().state is ApprovalState.FAILED
    for wrong in (_waiting(), sending.sent(), sending.failed(), _waiting().reject(NOW)):
        with pytest.raises(ValueError, match="not sending"):
            wrong.sent()
        with pytest.raises(ValueError, match="not sending"):
            wrong.failed()


def test_only_a_waiting_request_lapses_and_a_sending_one_never_does() -> None:
    waiting, sending = _waiting(), _waiting().approve(NOW)
    assert waiting.lapse(LATE - timedelta(seconds=1)) is waiting
    assert waiting.lapse(LATE).state is ApprovalState.EXPIRED
    assert sending.lapse(LATE + KEEP * 10) is sending  # a crash during sending is never decided


def test_the_clean_up_removes_only_ended_requests_and_only_after_the_keeping_time() -> None:
    forget = NOW + VALID + KEEP
    assert not _waiting().forgettable(forget, KEEP)
    assert not _waiting().approve(NOW).forgettable(forget + KEEP * 10, KEEP)  # never `sending`
    for state in ENDED:
        ended = PendingApproval("x", "s", NOW, LATE, state)
        assert not ended.forgettable(forget - timedelta(seconds=1), KEEP)
        assert ended.forgettable(forget, KEEP)


def test_every_move_the_methods_allow_is_listed_and_no_other_exists() -> None:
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
            return request.approve(NOW).state
        if method == "reject":
            return request.reject(NOW).state
        if method == "sent":
            return request.sent().state
        if method == "failed":
            return request.failed().state
        return request.lapse(LATE).state
    except DomainError, ValueError:
        return None
