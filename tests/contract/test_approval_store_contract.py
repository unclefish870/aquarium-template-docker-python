"""The fake and the Django store of requests behave the same (QUA-09, DAT-10, DAT-11)."""

import shutil
import sqlite3
import threading
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.kernel.threads import ProgramThread
from app.modules.example import (
    ApprovalMove,
    ApprovalNotFoundError,
    ApprovalNotWaitingError,
    ApprovalState,
    ApprovalStore,
    DecideApproval,
    PendingApproval,
)
from app.modules.example.adapters.django_approvals import DjangoApprovalStore
from conftest import ROOT
from databases import core_database
from fakes.approvals import SEED, InMemoryApprovalStore

NOW = datetime(2026, 11, 27, 12, tzinfo=UTC)


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> ApprovalStore:
    if request.param == "fake":
        return InMemoryApprovalStore()
    core_database(tmp_path / "core.sqlite", tmp_path)
    return DjangoApprovalStore()


def _waiting() -> PendingApproval:
    return PendingApproval.submit("pay 12.50 EUR to Anna", NOW, timedelta(minutes=5))


def _moved(store: ApprovalStore, request: PendingApproval, move: ApprovalMove) -> PendingApproval:
    to = store.target(request.state, move)
    if move is ApprovalMove.SENT:
        return request.sent(to)
    return request.approve(NOW, to) if move is ApprovalMove.APPROVE else request.reject(NOW, to)


def test_both_stores_know_the_same_moves(store: ApprovalStore) -> None:
    """The rows of `approval_move` in the reference database, the fake's from the same seed."""
    reached = {
        (state, move, store.target(state, move)) for state in ApprovalState for move in ApprovalMove
    }
    assert {(was, move, to) for was, move, to in reached if to is not None} == {
        (ApprovalState.WAITING, ApprovalMove.APPROVE, ApprovalState.SENDING),
        (ApprovalState.WAITING, ApprovalMove.REJECT, ApprovalState.REJECTED),
        (ApprovalState.WAITING, ApprovalMove.LAPSE, ApprovalState.EXPIRED),
        (ApprovalState.SENDING, ApprovalMove.SENT, ApprovalState.SENT),
        (ApprovalState.SENDING, ApprovalMove.FAILED, ApprovalState.FAILED),
    }


# One more row: `reject` leaves from `sending` as well, to a state of its own.
_ANOTHER_START = ("reject", "sending", "failed")
_INSERT = "INSERT INTO approval_move (move, from_state, to_state) VALUES (?, ?, ?)"


@pytest.fixture(params=["fake", "real"])
def wider_store(request: pytest.FixtureRequest, tmp_path: Path) -> ApprovalStore:
    """Both stores with the seed's moves and `_ANOTHER_START`."""
    if request.param == "fake":
        seed = tmp_path / SEED.name
        seed.write_text(SEED.read_text("utf-8") + ",".join(_ANOTHER_START) + "\n", "utf-8")
        return InMemoryApprovalStore(seed)
    moves = tmp_path / "reference.sqlite"
    shutil.copyfile(ROOT / "reference" / "reference.sqlite", moves)
    with closing(sqlite3.connect(moves)) as database, database:
        database.execute(_INSERT, _ANOTHER_START)
        # The move and the state it leaves are the key: one move leads once from each state.
        with pytest.raises(sqlite3.IntegrityError):
            database.execute(_INSERT, _ANOTHER_START)
    core_database(tmp_path / "core.sqlite", tmp_path, reference_file=moves)
    return DjangoApprovalStore()


def test_a_move_may_leave_from_several_states(wider_store: ApprovalStore) -> None:
    """DAT-15: each row says where the move leads from its state, the same move from others."""
    assert wider_store.target(ApprovalState.WAITING, ApprovalMove.REJECT) is ApprovalState.REJECTED
    assert wider_store.target(ApprovalState.SENDING, ApprovalMove.REJECT) is ApprovalState.FAILED
    assert wider_store.target(ApprovalState.SENT, ApprovalMove.REJECT) is None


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
    approved = _moved(store, waiting, ApprovalMove.APPROVE)
    assert store.change(approved, was=ApprovalState.WAITING)
    assert not store.change(approved, was=ApprovalState.WAITING)  # the second call lost
    assert not store.change(_moved(store, waiting, ApprovalMove.REJECT), was=ApprovalState.WAITING)
    assert store.get(waiting.id) == approved
    assert store.change(_moved(store, approved, ApprovalMove.SENT), was=ApprovalState.SENDING)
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
    assert store.change(_moved(store, sending, ApprovalMove.APPROVE), was=ApprovalState.WAITING)
    assert store.change(_moved(store, rejected, ApprovalMove.REJECT), was=ApprovalState.WAITING)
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
    assert store.change(_moved(store, sending, ApprovalMove.APPROVE), was=ApprovalState.WAITING)
    assert store.change(_moved(store, rejected, ApprovalMove.REJECT), was=ApprovalState.WAITING)
    assert store.expire_waiting(waiting.expires - timedelta(seconds=1)) == 0
    assert store.expire_waiting(waiting.expires) == 1
    lapsed = waiting.lapse(waiting.expires, store.target(waiting.state, ApprovalMove.LAPSE))
    assert store.get(waiting.id) == lapsed
    assert store.get(sending.id).state is ApprovalState.SENDING  # type: ignore[union-attr]  # the test made it, so it is there
    assert store.get(rejected.id).state is ApprovalState.REJECTED  # type: ignore[union-attr]  # the test made it, so it is there
    assert store.expire_waiting(waiting.expires + timedelta(days=30)) == 0
    # Once expired, it is an ended request like any other and goes after its time.
    assert store.forget_ended(waiting.expires + timedelta(seconds=1)) == 2
    assert store.get(sending.id) is not None
