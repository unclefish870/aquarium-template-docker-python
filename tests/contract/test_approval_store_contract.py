"""The fake and the Django store of requests behave the same (QUA-09, DAT-10, DAT-11)."""

import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.kernel.threads import ProgramThread
from app.modules.example import (
    ApprovalNotFoundError,
    ApprovalNotWaitingError,
    ApprovalState,
    ApprovalStore,
    DecideApproval,
    PendingApproval,
)
from app.modules.example.adapters.django_approvals import DjangoApprovalStore
from databases import core_database
from fakes.approvals import InMemoryApprovalStore

NOW = datetime(2026, 11, 27, 12, tzinfo=UTC)


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> ApprovalStore:
    if request.param == "fake":
        return InMemoryApprovalStore()
    core_database(tmp_path / "core.sqlite", tmp_path)
    return DjangoApprovalStore()


def _waiting() -> PendingApproval:
    return PendingApproval.submit("pay 12.50 EUR to Anna", NOW, timedelta(minutes=5))


def test_a_request_is_stored_as_given(store: ApprovalStore) -> None:
    waiting = _waiting()
    store.add(waiting)
    assert store.get(waiting.id) == waiting
    assert store.get("missing") is None


def test_a_decision_changes_a_request_only_from_the_state_it_was_read_in(
    store: ApprovalStore,
) -> None:
    waiting = _waiting()
    store.add(waiting)
    approved = waiting.approve(NOW)
    assert store.change(approved, was=ApprovalState.WAITING)
    assert not store.change(approved, was=ApprovalState.WAITING)  # the second call lost
    assert not store.change(waiting.reject(NOW), was=ApprovalState.WAITING)
    assert store.get(waiting.id) == approved
    assert store.change(approved.sent(), was=ApprovalState.SENDING)
    assert store.get(waiting.id).state is ApprovalState.SENT  # type: ignore[union-attr]  # the test made it, so it is there


def test_of_two_approvals_at_once_exactly_one_wins(store: ApprovalStore) -> None:
    waiting = _waiting()
    store.add(waiting)
    decide = DecideApproval(store, lambda: NOW)
    barrier = threading.Barrier(2)
    won: list[PendingApproval] = []
    lost: list[Exception] = []

    def approve() -> None:
        barrier.wait()
        try:
            won.append(decide.approve(waiting.id))
        except ApprovalNotWaitingError as error:
            lost.append(error)

    callers = [ProgramThread(target=approve) for _ in range(2)]  # each closes its connections
    for caller in callers:
        caller.start()
    for caller in callers:
        caller.join(10)
    assert (len(won), len(lost)) == (1, 1)
    with pytest.raises(ApprovalNotFoundError):
        decide.reject("missing")


def test_only_ended_requests_whose_time_is_over_are_forgotten(store: ApprovalStore) -> None:
    waiting, sending, rejected = _waiting(), _waiting(), _waiting()
    for approval in (waiting, sending, rejected):
        store.add(approval)
    assert store.change(sending.approve(NOW), was=ApprovalState.WAITING)
    assert store.change(rejected.reject(NOW), was=ApprovalState.WAITING)
    later = NOW + timedelta(days=1)
    assert store.forget_ended(NOW) == 0  # not yet over
    assert store.forget_ended(later) == 1
    assert store.get(rejected.id) is None
    assert store.get(waiting.id) is not None  # waiting: the clean-up marks it expired first
    assert store.get(sending.id) is not None  # never removed by itself


def test_waiting_requests_whose_time_is_over_expire_and_only_they(store: ApprovalStore) -> None:
    waiting, sending, rejected = _waiting(), _waiting(), _waiting()
    for approval in (waiting, sending, rejected):
        store.add(approval)
    assert store.change(sending.approve(NOW), was=ApprovalState.WAITING)
    assert store.change(rejected.reject(NOW), was=ApprovalState.WAITING)
    assert store.expire_waiting(waiting.expires - timedelta(seconds=1)) == 0
    assert store.expire_waiting(waiting.expires) == 1
    assert store.get(waiting.id) == waiting.lapse(waiting.expires)
    assert store.get(sending.id).state is ApprovalState.SENDING  # type: ignore[union-attr]  # the test made it, so it is there
    assert store.get(rejected.id).state is ApprovalState.REJECTED  # type: ignore[union-attr]  # the test made it, so it is there
    assert store.expire_waiting(waiting.expires + timedelta(days=30)) == 0
    # Once expired, it is an ended request like any other and goes after its time.
    assert store.forget_ended(waiting.expires + timedelta(seconds=1)) == 2
    assert store.get(sending.id) is not None
