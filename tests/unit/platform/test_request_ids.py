"""Request IDs: the answer of a change is stored with it, a request sent again finds it (DAT-11)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.platform import request_ids
from app.platform.orm import retried, retrying
from app.platform.request_ids import Answer
from app.platform.routers import PROGRAM
from databases import core_database

NOW = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)
ANSWER = Answer(
    200,
    (("Content-Type", "application/json"), ("Set-Cookie", "sessionid=abc; HttpOnly; Path=/")),
    b'{"done": true}',
)


@pytest.fixture(autouse=True)
def database(tmp_path: Path) -> None:
    core_database(tmp_path / "core.sqlite")


def _handle(key: int, changes: list[int]) -> Answer:
    """A request that changes data, as a use case runs it: once per ID, the answer kept."""

    def handled() -> Answer:
        known = request_ids.answered(key)
        if known is not None:
            return known
        changes.append(key)
        request_ids.record(key, ANSWER, NOW)
        return ANSWER

    return retried(handled)


def test_a_request_sent_again_gets_its_answer_and_changes_nothing_twice() -> None:
    key = request_ids.new_key()
    changes: list[int] = []
    assert _handle(key, changes) == ANSWER
    assert _handle(key, changes) == ANSWER
    assert changes == [key]


def test_the_answer_is_part_of_the_change_and_goes_with_its_rollback() -> None:
    key = request_ids.new_key()
    with pytest.raises(RuntimeError, match="later"):
        for attempt in retrying():
            with attempt:
                request_ids.record(key, ANSWER, NOW)
                raise RuntimeError("the change failed later")
    assert request_ids.answered(key) is None


def test_an_answer_outside_a_transaction_is_refused() -> None:
    with pytest.raises(RuntimeError, match="belongs in the change's transaction"):
        request_ids.record(request_ids.new_key(), ANSWER, NOW)


def test_old_answers_go_after_the_time_they_are_kept() -> None:
    old, recent = request_ids.new_key(), request_ids.new_key()
    for attempt in retrying():
        with attempt:
            request_ids.record(old, ANSWER, NOW - request_ids.KEEP - timedelta(seconds=1))
            request_ids.record(recent, ANSWER, NOW)
    assert request_ids.forget(NOW - request_ids.KEEP) == 1
    assert request_ids.answered(old) is None
    assert request_ids.answered(recent) == ANSWER


def test_the_program_database_keeps_the_answers_of_its_changes() -> None:
    key = request_ids.new_key()
    for attempt in retrying(PROGRAM):
        with attempt:
            request_ids.record(key, ANSWER, NOW, PROGRAM)
    assert request_ids.answered(key, PROGRAM) == ANSWER
    assert request_ids.answered(key) is None  # not in the core database
    assert request_ids.forget(NOW + timedelta(seconds=1)) == 1


@pytest.mark.parametrize("key", [1, 2**63 - 1, 0x0123456789ABCDEF])
def test_a_key_comes_back_from_its_text(key: int) -> None:
    assert request_ids.key_of(request_ids.text(key)) == key


@pytest.mark.parametrize(
    "sent",
    [None, "", "0" * 16, "f" * 16, "8000000000000000", "ABCDEF0123456789", "1" * 15, "1" * 17],
)
def test_a_key_the_steward_never_makes_is_none(sent: str | None) -> None:
    assert request_ids.key_of(sent) is None


def test_new_keys_differ_and_fit_in_63_bits() -> None:
    keys = {request_ids.new_key() for _ in range(1000)}
    assert len(keys) == 1000
    assert all(1 <= key < 2**63 for key in keys)
