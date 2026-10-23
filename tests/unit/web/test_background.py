"""Long operations outside the request (UI-02)."""

import threading

import pytest

from app.entrypoints.web.background import Background, Outcome
from app.kernel.errors import DomainError


def _report(error: Exception) -> str:
    return f"reported {error!r}"


def test_an_operation_runs_and_leaves_its_result() -> None:
    background = Background(_report)
    release = threading.Event()
    assert background.start("slot", "backup", lambda: release.wait(5) and 42)
    assert background.running("slot") == "backup"
    assert background.outcome("slot") is None
    assert not background.start("slot", "verify", lambda: 0)  # busy
    release.set()
    background.stop(5)
    assert background.running("slot") is None
    assert background.outcome("slot") == Outcome("backup", result=42)


def test_slots_are_independent_and_a_new_start_clears_the_outcome() -> None:
    background = Background(_report)
    background.start("a", "one", lambda: 1)
    background.start("b", "two", lambda: 2)
    background.stop(5)
    assert background.outcome("a") == Outcome("one", result=1)
    assert background.outcome("b") == Outcome("two", result=2)
    release = threading.Event()
    background.start("a", "three", release.wait)
    assert background.outcome("a") is None
    release.set()
    background.stop(5)


def test_an_error_becomes_the_reported_message() -> None:
    background = Background(_report)

    def fail() -> None:
        raise DomainError("job_not_found", job=3)

    background.start("slot", "resume", fail)
    background.stop(5)
    outcome = background.outcome("slot")
    assert outcome is not None
    assert outcome.result is None
    assert outcome.error is not None
    assert outcome.error.startswith("reported DomainError")


def test_stop_asks_each_operation_to_end_and_waits() -> None:
    background = Background(_report)
    ended = threading.Event()
    background.start("job-1", "resume", lambda: ended.wait(5), stop=ended.set)
    background.start("backup", "backup", lambda: 1)
    background.stop(5)
    assert ended.is_set()
    assert background.running("job-1") is None


def test_a_failing_stop_is_reported_and_the_others_still_stop() -> None:
    reported: list[Exception] = []

    def report(error: Exception) -> str:
        reported.append(error)
        return "reported"

    background = Background(report)
    ended = threading.Event()

    def refuse() -> None:
        raise DomainError("job_not_running", job=1)

    background.start("job-1", "resume", lambda: ended.wait(5), stop=refuse)
    background.start("job-2", "resume", lambda: ended.wait(5), stop=ended.set)
    background.stop(5)
    assert [type(error) for error in reported] == [DomainError]
    assert ended.is_set()


def test_stop_gives_up_after_its_timeout() -> None:
    background = Background(_report)
    release = threading.Event()
    background.start("slot", "backup", release.wait)
    background.stop(0.05)
    assert background.running("slot") == "backup"
    release.set()
    background.stop(5)


@pytest.mark.parametrize("value", [None, 0, "", ()])
def test_falsy_results_are_results(value: object) -> None:
    background = Background(_report)
    background.start("slot", "kind", lambda: value)
    background.stop(5)
    assert background.outcome("slot") == Outcome("kind", result=value)
