"""Job states and exit codes (jobs module, DAT-10, ARC-11)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.exit_codes import ExitCode
from app.modules.jobs import Counts, JobReport, JobState
from app.modules.jobs.domain.job import failure_exit_code, state_of


@pytest.mark.parametrize(
    ("stored", "alive", "failed", "state"),
    [
        ("running", True, 0, JobState.RUNNING),
        ("running", False, 0, JobState.INTERRUPTED),
        ("stopped", False, 3, JobState.STOPPED),
        ("finished", False, 0, JobState.FINISHED),
        ("finished", False, 1, JobState.FAILED),
    ],
)
def test_the_state_follows_status_lock_and_failures(
    stored: str, alive: bool, failed: int, state: JobState
) -> None:
    assert state_of(stored, alive=alive, failed=failed) is state


def test_the_worst_failure_decides_the_exit_code() -> None:
    assert failure_exit_code([5, 4]) == ExitCode.TOOL
    assert failure_exit_code([5, 1, 4]) == ExitCode.UNEXPECTED
    assert failure_exit_code([5]) == ExitCode.INPUT
    assert failure_exit_code([]) == ExitCode.UNEXPECTED


@given(st.lists(st.sampled_from([1, 3, 4, 5, 6, 7]), min_size=1))
def test_the_exit_code_is_always_one_of_the_failures(codes: list[int]) -> None:
    assert failure_exit_code(codes) in codes


@pytest.mark.parametrize(
    ("report", "code"),
    [
        (JobReport(1, "t", JobState.FINISHED, Counts(done=2)), ExitCode.SUCCESS),
        (JobReport(1, "t", JobState.STOPPED, Counts(pending=2)), ExitCode.ABORTED),
        (JobReport(1, "t", JobState.FINISHED, Counts(done=2), signal=True), ExitCode.ABORTED),
        (
            JobReport(1, "t", JobState.FAILED, Counts(failed=1), failure_codes=(4, 5)),
            ExitCode.TOOL,
        ),
        (JobReport(None, "t", None, Counts(done=1, failed=1)), ExitCode.UNEXPECTED),
    ],
)
def test_a_report_decides_the_exit_code(report: JobReport, code: ExitCode) -> None:
    assert report.exit_status() == code


def test_a_report_counts_its_items_for_run_finished() -> None:
    assert JobReport(1, "t", None, Counts(1, 2, 3, 4)).item_counts() == (2, 3, 4)
    assert Counts(1, 2, 3, 4).total == 10


def test_handled_items_are_done_skipped_or_failed_but_not_pending() -> None:
    counts = Counts(pending=8, done=1, skipped=2, failed=4)
    assert (counts.handled, counts.total) == (7, 15)
