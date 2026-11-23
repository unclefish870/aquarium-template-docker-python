"""anyio's race on a cancelled wait for a socket is quieted, every other loop error is not."""

import asyncio
import logging

import pytest

from app.platform.event_loop import cancelled_wakeup, quiet_cancelled_wakeups


def _woken_after_cancel(loop: asyncio.AbstractEventLoop) -> None:
    """What anyio's `add_reader(sock, future.set_result, None)` does in the race."""
    future = loop.create_future()
    future.cancel()
    loop.call_soon(future.set_result, None)
    loop.run_until_complete(asyncio.sleep(0.01))


def test_the_race_is_logged_on_debug_only(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    loop = asyncio.new_event_loop()
    try:
        quiet_cancelled_wakeups(loop)
        _woken_after_cancel(loop)
    finally:
        loop.close()
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert [r for r in caplog.records if "cancelled wait" in r.getMessage()]


def test_without_the_handler_asyncio_logs_the_race_as_an_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    loop = asyncio.new_event_loop()
    try:
        _woken_after_cancel(loop)
    finally:
        loop.close()
    assert [r for r in caplog.records if r.levelno >= logging.ERROR]


def test_every_other_error_goes_on_to_the_handler_before() -> None:
    loop = asyncio.new_event_loop()
    seen: list[object] = []
    loop.set_exception_handler(lambda _loop, context: seen.append(context["exception"]))
    try:
        quiet_cancelled_wakeups(loop)
        future = loop.create_future()
        loop.call_soon(future.set_result, None)
        loop.call_soon(future.set_result, None)  # set twice, not cancelled: a real fault
        loop.run_until_complete(asyncio.sleep(0.01))
    finally:
        loop.close()
    assert len(seen) == 1
    assert isinstance(seen[0], asyncio.InvalidStateError)


def test_only_set_result_on_a_cancelled_future_is_the_race() -> None:
    loop = asyncio.new_event_loop()
    try:
        future = loop.create_future()
        handle = loop.call_soon(future.set_result, None)
        error = asyncio.InvalidStateError()
        assert not cancelled_wakeup({"exception": error, "handle": handle})
        future.cancel()
        assert cancelled_wakeup({"exception": error, "handle": handle})
        assert not cancelled_wakeup({"exception": ValueError(), "handle": handle})
        assert not cancelled_wakeup({"exception": error})
        handle.cancel()
    finally:
        loop.close()
