"""Originals kept before a change, the undo log and `undo job` (protection module, DAT-12)."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.kernel.errors import AdapterError
from app.kernel.events import Event
from app.modules.protection import JobStillRunningError, ProtectChange, UndoJob
from app.modules.protection.adapters.django_undo_log import DjangoUndoLog
from app.modules.protection.adapters.local_originals import LocalOriginals
from app.modules.protection.domain.change import Change, undo_order
from app.platform.gateways.file_gateway import LocalArea
from conftest import logged
from databases import core_database, written


class Jobs:
    """Jobs of which `running` ones are held by another process."""

    def __init__(self, *running: int) -> None:
        self._running = running

    @contextmanager
    def hold(self, job: int) -> Iterator[bool]:
        yield job not in self._running


@pytest.fixture
def protection(tmp_path: Path) -> tuple[DjangoUndoLog, LocalOriginals]:
    database = core_database(tmp_path / "core.sqlite", tmp_path)
    with written(database) as connection:
        connection.execute(
            "INSERT INTO job (id, command, task, arguments, way, status, created, updated) "
            "VALUES (1, 'run_t', 't', '{}', 'cli', 'finished', '', '')"
        )
    now = lambda: datetime(2026, 10, 22, tzinfo=UTC)  # noqa: E731 - a clock in one line
    return DjangoUndoLog(now), _originals(tmp_path)


def test_undo_brings_back_the_state_before_the_job(
    protection: tuple[DjangoUndoLog, LocalOriginals],
    tmp_path: Path,
    events: pytest.LogCaptureFixture,
) -> None:
    log, originals = protection
    changed, created = tmp_path / "a.txt.sha256", tmp_path / "b.txt.sha256"
    changed.write_text("old\n", encoding="utf-8")
    os.utime(changed, (1_000_000, 1_000_000))
    guard = ProtectChange(log, originals)
    for text in ("first\n", "second\n"):  # the item ran twice, for example after a `cont job`
        guard.before_change(changed, job=1)
        changed.write_text(text, encoding="utf-8")
        guard.after_change(changed, job=1)
    guard.before_change(created, job=1)
    created.write_text("new\n", encoding="utf-8")
    guard.after_change(created, job=1)
    preview = UndoJob(log, originals, Jobs())(1, dry_run=True)
    assert (preview.restored, preview.removed, preview.skipped, preview.undone) == (
        (changed,),
        (created,),
        (),
        False,
    )
    assert changed.read_text(encoding="utf-8") == "second\n"
    report = UndoJob(log, originals, Jobs())(1)
    assert report.undone
    assert changed.read_text(encoding="utf-8") == "old\n"
    assert changed.stat().st_mtime == 1_000_000
    assert not created.exists()
    assert Event.JOB_UNDONE in [r.msg for r in events.records]
    again = UndoJob(log, originals, Jobs())(1)
    assert (again.restored, again.removed) == ((), ())


def test_a_running_job_is_never_undone(protection: tuple[DjangoUndoLog, LocalOriginals]) -> None:
    log, originals = protection
    with pytest.raises(JobStillRunningError):
        UndoJob(log, originals, Jobs(1))(1)


def test_a_file_changed_since_the_job_is_left_alone(
    protection: tuple[DjangoUndoLog, LocalOriginals], tmp_path: Path
) -> None:
    log, originals = protection
    edited, untouched = tmp_path / "edited", tmp_path / "untouched"
    for path in (edited, untouched):
        path.write_text("before", encoding="utf-8")
    guard = ProtectChange(log, originals)
    for path in (edited, untouched):
        guard.before_change(path, job=1)
        path.write_text("by the job", encoding="utf-8")
        guard.after_change(path, job=1)
    edited.write_text("by the user, later", encoding="utf-8")
    preview = UndoJob(log, originals, Jobs())(1, dry_run=True)
    assert (preview.restored, preview.skipped) == ((untouched,), (edited,))
    report = UndoJob(log, originals, Jobs())(1)
    assert (report.restored, report.skipped) == ((untouched,), (edited,))
    assert edited.read_text(encoding="utf-8") == "by the user, later"
    assert untouched.read_text(encoding="utf-8") == "before"


def test_a_change_without_a_recorded_result_is_undone(
    protection: tuple[DjangoUndoLog, LocalOriginals], tmp_path: Path
) -> None:
    """The process stopped between the change and recording it: the job's content is assumed."""
    log, originals = protection
    file = tmp_path / "f"
    file.write_text("before", encoding="utf-8")
    ProtectChange(log, originals).before_change(file, job=1)
    file.write_text("by the job", encoding="utf-8")
    assert UndoJob(log, originals, Jobs())(1).restored == (file,)
    assert file.read_text(encoding="utf-8") == "before"


def test_the_newest_change_is_undone_first() -> None:
    changes = tuple(Change(i, 1, Path(f"/f{i}"), None) for i in (2, 7, 4))
    assert [c.id for c in undo_order(changes)] == [7, 4, 2]


def test_a_missing_file_has_no_original(tmp_path: Path) -> None:
    assert _originals(tmp_path).keep(tmp_path / "missing", 1) is None


def test_undo_is_logged_with_its_counts(
    protection: tuple[DjangoUndoLog, LocalOriginals],
    tmp_path: Path,
    events: pytest.LogCaptureFixture,
) -> None:
    log, originals = protection
    changed, created = tmp_path / "a", tmp_path / "b"
    changed.write_text("old", encoding="utf-8")
    guard = ProtectChange(log, originals)
    for path in (changed, changed, created):
        guard.before_change(path, job=1)
    assert [change.job for change in log.changes(1)] == [1, 1, 1]
    UndoJob(log, originals, Jobs())(1)
    assert logged(events, Event.JOB_UNDONE) == {
        "job": 1,
        "restored": 1,
        "removed": 1,
        "skipped": 0,
    }
    with pytest.raises(JobStillRunningError) as raised:
        UndoJob(log, originals, Jobs(1))(1)
    assert (raised.value.message_key, raised.value.params) == ("job_running", {"job": 1})


def test_the_original_is_kept_per_job(tmp_path: Path) -> None:
    file = tmp_path / "a.txt"
    file.write_text("x", encoding="utf-8")
    copy = _originals(tmp_path).keep(file, 7)
    assert copy is not None
    assert copy.parent == tmp_path / "originals" / "job-7"
    assert copy.read_text(encoding="utf-8") == "x"


def test_the_copies_go_with_their_removed_job(tmp_path: Path) -> None:
    """DAT-17: undo is possible as long as the job is kept (`jobs.keep_days`)."""
    file = tmp_path / "photo.jpg"
    file.write_bytes(b"original")
    originals = _originals(tmp_path)
    kept = originals.keep(file, 7)
    gone = originals.keep(file, 8)
    assert kept is not None
    assert gone is not None
    originals.forget([8, 9])  # job 9 never kept a copy
    assert kept.exists()
    assert not gone.parent.exists()


def test_a_copy_in_an_external_folder_is_removed_file_by_file(tmp_path: Path) -> None:
    """An external path is never cleaned up as a tree: the copies go, the job folder stays."""
    (tmp_path / "data").mkdir()
    (tmp_path / "external").mkdir()
    file = tmp_path / "data" / "photo.jpg"
    file.write_bytes(b"original")
    areas = {
        tmp_path / "data": LocalArea("data", tmp_path / "data", own=True, writable=True),
        tmp_path / "external": LocalArea(
            "external:keep", tmp_path / "external", own=False, writable=True
        ),
    }
    originals = LocalOriginals(areas, tmp_path / "external" / "originals")
    kept = originals.keep(file, 3)
    assert kept is not None
    assert kept.parent == tmp_path / "external" / "originals" / "job-3"
    originals.forget([3])
    assert not kept.exists()
    assert kept.parent.is_dir()


def test_a_folder_of_copies_in_no_area_names_the_folder(tmp_path: Path) -> None:
    """The change is refused with the folder of the copies, not as a path of the job's own."""
    (tmp_path / "data").mkdir()
    file = tmp_path / "data" / "photo.jpg"
    file.write_bytes(b"original")
    areas = {tmp_path / "data": LocalArea("data", tmp_path / "data", own=True, writable=True)}
    originals = LocalOriginals(areas, tmp_path / "elsewhere")
    with pytest.raises(AdapterError) as raised:
        originals.keep(file, 4)
    assert (raised.value.message_key, raised.value.params) == (
        "original_not_kept",
        {"path": str(file), "folder": str(tmp_path / "elsewhere" / "job-4")},
    )
    originals.forget([4])  # nothing was written there, nothing to remove


def test_a_link_is_never_kept_nor_restored_through(tmp_path: Path) -> None:
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "secret").write_bytes(b"secret")
    (tmp_path / "link").symlink_to(tmp_path / "outside" / "secret")
    assert _originals(tmp_path).keep(tmp_path / "link", 1) is None


def _originals(root: Path) -> LocalOriginals:
    """The copies in `<root>/originals`, the files changed anywhere below `root`."""
    return LocalOriginals(
        {root: LocalArea("data", root, own=True, writable=True)}, root / "originals"
    )
