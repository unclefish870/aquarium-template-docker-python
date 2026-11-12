"""Retries on the way out: logged the program's way, never with what the call was given (STK-02)."""

import logging

import pytest
import stamina

from app.kernel.events import Event
from app.platform import retries
from app.platform.log import context_fields
from conftest import logged


class _AwayError(Exception):
    """The other side does not answer for a moment."""


def test_a_retry_is_one_event_at_info_without_the_arguments_of_the_call(
    events: pytest.LogCaptureFixture,
) -> None:
    tries: list[str] = []

    @retries.retry(on=_AwayError, attempts=3, timeout=None)
    def connect(address: str) -> str:
        tries.append(address)
        if len(tries) < 3:
            raise _AwayError(address)
        return "connected"

    with stamina.set_testing(True, attempts=3, cap=True):
        assert connect("db://user:secret@host") == "connected"
    scheduled = [record for record in events.records if record.msg == Event.RETRY_SCHEDULED]
    assert [record.levelno for record in scheduled] == [logging.INFO, logging.INFO]
    first, second = (context_fields(record) for record in scheduled)
    assert (first["attempt"], second["attempt"]) == (1, 2)
    assert first["cause"] == "_AwayError"
    assert str(first["call"]).endswith("connect")
    assert isinstance(first["seconds"], float)
    # Nothing of stamina's own, and nowhere what the call was given.
    assert not [record for record in events.records if record.name.startswith("stamina")]
    assert "secret" not in "".join(str(vars(record)) for record in events.records)


def _second_try_works() -> int:
    tries = 0
    for attempt in retries.retry_context(on=_AwayError, attempts=2, timeout=None):
        with attempt:
            tries += 1
            if tries == 1:
                raise _AwayError
    return tries


def test_a_block_that_is_tried_again_is_logged_the_same_way(
    events: pytest.LogCaptureFixture,
) -> None:
    with stamina.set_testing(True, attempts=2, cap=True):
        assert _second_try_works() == 2
    assert logged(events, Event.RETRY_SCHEDULED)["attempt"] == 1
