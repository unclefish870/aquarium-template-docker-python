"""What only a person at a terminal gets (CLI-12): marks, footers, warnings, progress, hints."""

import io
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.entrypoints.cli.output import Output
from app.entrypoints.cli.render import FOOTERS, WARNINGS
from app.entrypoints.cli.render_jobs import render_job_report
from app.entrypoints.cli.run import _watching
from app.entrypoints.cli.styled import FAIL_MARK, OK_MARK, Styled
from app.modules.jobs import Counts, JobReport, JobState
from app.platform.i18n import Translator, load_texts
from conftest import Answer

ROOT = Path(__file__).resolve().parents[4]
TEXTS = load_texts(ROOT / "config" / "frontend" / "i18n")
T = Translator(TEXTS, "en")


@pytest.fixture(autouse=True)
def _plain_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_COLOR", "1")


def _output(stderr: io.StringIO, *, quiet: bool = False) -> Output:
    return Output(io.StringIO(), stderr, T, no_color=False, quiet=quiet)


def test_the_marks_of_a_row_are_left_out_for_a_pipe_and_kept_for_a_terminal() -> None:
    row = Styled(("mark_ok", OK_MARK), "web  ", ("ok", "ONLINE"))
    pipe, terminal, quiet = io.StringIO(), Answer(), Answer()
    _output(pipe).notes([row])
    _output(terminal).notes([row])
    _output(quiet, quiet=True).notes([row])
    assert pipe.getvalue() == "web  ONLINE\n"
    assert terminal.getvalue() == f"{OK_MARK}web  ONLINE\n"
    assert quiet.getvalue() == "web  ONLINE\n"
    assert str(row) == f"{OK_MARK}web  ONLINE"
    assert FAIL_MARK != OK_MARK


def test_a_footer_is_for_a_terminal_only() -> None:
    pipe, terminal = io.StringIO(), Answer()
    _output(pipe).footer("2 jobs")
    _output(terminal).footer("2 jobs")
    assert (pipe.getvalue(), terminal.getvalue()) == ("", "2 jobs\n")


def test_the_footers_count_what_a_list_holds() -> None:
    jobs = SimpleNamespace(jobs=(1, 2))
    assert FOOTERS["dir_job"](jobs, T) == "2 jobs"
    assert FOOTERS["dir_job"](SimpleNamespace(jobs=()), T) is None
    backups = SimpleNamespace(
        backups=(SimpleNamespace(size=1_000_000), SimpleNamespace(size=500_000))
    )
    assert FOOTERS["dir_backup"](backups, T) == "2 backups \N{MIDDLE DOT} 1.5 MB"


def test_the_warnings_take_their_number_from_the_preview() -> None:
    restore = SimpleNamespace(replaced=tuple(range(17)))
    assert WARNINGS["restore"](restore) == ("warning.restore", 17)
    undo = SimpleNamespace(restored=(1, 2), removed=(3,))
    assert WARNINGS["undo_job"](undo) == ("warning.undo_job", 3)
    assert T.text("warning.restore", count=17) == "17 files on /config will be replaced or removed!"


def test_the_question_asks_in_capitals_in_both_languages() -> None:
    """Y and N, J and N: both written in capitals (CLI-12)."""
    assert T.text("cli.confirm") == "Are you sure (Y/N)?"
    assert {"y", "yes"} <= set(T.text("cli.confirm_yes").split(","))
    # aquarium:begin language de
    german = Translator(TEXTS, "de")
    assert german.text("cli.confirm") == "Sind Sie sicher (J/N)?"
    assert {"j", "ja"} <= set(german.text("cli.confirm_yes").split(","))
    # aquarium:end language de


def test_a_job_that_did_not_go_through_names_retry_cont_and_undo() -> None:
    report = JobReport(7, "checksum", JobState.FAILED, Counts(pending=2, done=3, failed=1))
    lines = render_job_report(report, T)
    assert lines[-3:] == [
        "Hint: cont job 7 continues with the pending items.",
        "Hint: retry job 7 repeats the failed items.",
        "Hint: undo job 7 takes the changes back.",
    ]
    clean = render_job_report(JobReport(8, "checksum", JobState.FINISHED, Counts(done=3)), T)
    assert not any("Hint:" in line for line in clean)
    untouched = render_job_report(JobReport(9, "checksum", JobState.FAILED, Counts(failed=2)), T)
    assert [line for line in untouched if "Hint:" in line] == [
        "Hint: retry job 9 repeats the failed items."
    ]


def test_the_progress_bar_writes_percent_completed_at_a_terminal() -> None:
    stderr = Answer()
    output = _output(stderr)
    with output.progress("Job 61") as bar:
        assert bar is not None
        bar(1_532, 2_391)
        output.message("cli.job_waiting", job=61)  # a message goes above the bar, not into it
    shown = stderr.getvalue()
    assert "64 percent completed  1,532/2,391" in shown
    assert "Job 61 waits in the queue" in shown


def test_there_is_no_bar_for_a_pipe_or_with_quiet() -> None:
    with _output(io.StringIO()).progress("Job 1") as bar:
        assert bar is None
    with _output(Answer(), quiet=True).progress("Job 1") as bar:
        assert bar is None


def test_the_wait_shows_the_items_it_sees_and_still_answers_ctrl_c() -> None:
    seen: list[tuple[int, int]] = []
    counts: list[Any] = [None, Counts(), Counts(pending=1, done=3)]
    queue = SimpleNamespace(progress=lambda _job: counts.pop(0))
    watch = _watching(queue, 5, lambda handled, total: seen.append((handled, total)), lambda: True)  # type: ignore[arg-type]
    assert [watch(), watch(), watch()] == [True, True, True]
    assert seen == [(3, 4)]  # no job and no items show nothing
