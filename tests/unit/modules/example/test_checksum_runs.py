"""The kept runs of `run checksum`: recorded at a job's end, listed in pages (example, DAT-13)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.entrypoints.cli import render_project as render
from app.kernel.errors import InvocationError
from app.modules.example import ChecksumRun, ChecksumRunList, ListChecksumRuns, RecordChecksumRun
from app.platform.i18n import Translator, load_texts
from fakes.external_tables import InMemoryRunHistory

ROOT = Path(__file__).resolve().parents[4]
T = Translator(load_texts(ROOT / "config" / "frontend" / "i18n"), "en")
START = datetime(2026, 11, 9, 8, 0, tzinfo=UTC)
END = datetime(2026, 11, 9, 8, 5, tzinfo=UTC)


@dataclass(frozen=True)
class Counts:
    done: int = 3
    skipped: int = 1
    failed: int = 1

    @property
    def total(self) -> int:
        return self.done + self.skipped + self.failed


@dataclass(frozen=True)
class Ended:
    """What the jobs module hands over, by shape."""

    job: int = 7
    arguments: dict[str, object] = field(default_factory=lambda: {"folder": "/data/files/./a/"})
    actor: str | None = "anna"
    started: datetime = START
    ended: datetime = END
    counts: Counts = field(default_factory=Counts)


def test_a_finished_job_is_kept_with_its_folder_counts_and_account() -> None:
    history = InMemoryRunHistory()
    RecordChecksumRun(history)(Ended())
    assert history.page(None) == (ChecksumRun(1, 7, "/data/files/a", 5, 3, 1, START, END, "anna"),)


def test_the_runs_are_listed_newest_first_in_pages() -> None:
    history = InMemoryRunHistory()
    record = RecordChecksumRun(history)
    for job in (1, 2, 3):
        record(Ended(job=job, actor=None))
    listing = ListChecksumRuns(history)
    first = listing(limit=2)
    assert [run.job for run in first.runs] == [3, 2]
    assert first.next is not None
    second = listing(limit=2, after=first.next)
    assert ([run.job for run in second.runs], second.next) == ([1], None)
    assert [run.job for run in listing().runs] == [3, 2, 1]
    assert (listing(limit=0).runs, listing(limit=0).next) == ((), None)  # an empty page
    with pytest.raises(InvocationError):
        listing(after="not-a-cursor")


def test_the_output_names_each_run_and_says_when_there_is_none() -> None:
    assert render.render_checksum_run_list(ChecksumRunList(()), T) == [
        "No run of run checksum is kept yet."
    ]
    runs = ChecksumRunList(
        (
            ChecksumRun(2, 8, "/data/files/a", 5, 3, 1, START, END, None),
            ChecksumRun(1, 7, "/data/files/b", 1, 1, 0, START, END, "anna"),
        )
    )
    lines = render.render_checksum_run_list(runs, T)
    assert len(lines) == 2
    assert "/data/files/a  5 files, 3 written, 1 failed, by the terminal (job 8)" in lines[0]
    assert lines[1].endswith("by anna (job 7)")
