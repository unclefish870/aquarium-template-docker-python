"""The fake and the SQLite schedule store behave the same (QUA-09, DAT-16)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.kernel.errors import ChangedMeanwhileError
from app.modules.schedules import (
    Schedule,
    ScheduleExistsError,
    ScheduleNotFoundError,
    ScheduleStore,
)
from app.modules.schedules.adapters.django_schedules import DjangoScheduleStore
from databases import core_database
from fakes.schedules import InMemoryScheduleStore

NOW = datetime(2026, 10, 28, 12, tzinfo=UTC)


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> ScheduleStore:
    if request.param == "fake":
        return InMemoryScheduleStore()
    core_database(tmp_path / "core.sqlite", tmp_path)
    real = DjangoScheduleStore(lambda: NOW)
    real.remove("backup", version=None)  # the preset entry; its own test below
    return real


def _schedule(name: str = "nightly", **changes: object) -> Schedule:
    base = Schedule(name, "0 0 * * *", "dump", "dump", {}, "anna", False, due=NOW)
    return replace(base, **changes)  # type: ignore[arg-type]  # keyword arguments from a dict


def test_a_new_schedule_is_stored_at_version_one(store: ScheduleStore) -> None:
    added = store.add(_schedule(arguments={"path": "/data/x", "flag": True}))
    assert added == _schedule(arguments={"path": "/data/x", "flag": True}, version=1)
    assert store.get("nightly") == added
    assert store.get("missing") is None
    with pytest.raises(ScheduleExistsError):
        store.add(_schedule())


def test_the_schedules_are_listed_by_name_in_pages(store: ScheduleStore) -> None:
    for name in ("c", "a", "b"):
        store.add(_schedule(name))
    assert [s.name for s in store.page(None)] == ["a", "b", "c"]
    assert [s.name for s in store.page(2)] == ["a", "b"]
    assert [s.name for s in store.page(2, "b")] == ["c"]


def test_a_change_needs_the_version_read_and_counts_up(store: ScheduleStore) -> None:
    store.add(_schedule())
    changed = store.replace(_schedule(when="0 4 * * *", held=True, due=None), version=1)
    assert (changed.when, changed.held, changed.due, changed.version) == (
        "0 4 * * *",
        True,
        None,
        2,
    )
    with pytest.raises(ChangedMeanwhileError):
        store.replace(_schedule(), version=1)
    assert store.replace(_schedule(), version=None).version == 3  # the terminal reads no version
    with pytest.raises(ScheduleNotFoundError):
        store.replace(_schedule("missing"), version=None)


def test_a_delete_needs_the_version_read(store: ScheduleStore) -> None:
    store.add(_schedule())
    with pytest.raises(ChangedMeanwhileError):
        store.remove("nightly", version=5)
    store.remove("nightly", version=1)
    assert store.get("nightly") is None
    with pytest.raises(ScheduleNotFoundError):
        store.remove("nightly", version=None)


def test_due_schedules_come_earliest_first_and_never_when_held(store: ScheduleStore) -> None:
    store.add(_schedule("late", due=NOW))
    store.add(_schedule("early", due=NOW - timedelta(hours=1)))
    store.add(_schedule("future", due=NOW + timedelta(seconds=1)))
    store.add(_schedule("held", held=True, due=NOW - timedelta(days=1)))
    assert [s.name for s in store.due(NOW)] == ["early", "late"]


def test_the_clocks_bookkeeping_keeps_the_version(store: ScheduleStore) -> None:
    store.add(_schedule())
    store.planned("nightly", due=NOW + timedelta(days=1), last_job=7)
    found = store.get("nightly")
    assert found is not None
    assert (found.due, found.last_job, found.version) == (NOW + timedelta(days=1), 7, 1)
    assert store.replace(_schedule(when="0 1 * * *"), version=1).last_job == 7


def test_a_change_of_the_command_alone_keeps_the_time_the_clock_set(store: ScheduleStore) -> None:
    """The clock may move the next time on between reading and changing a schedule."""
    store.add(_schedule())
    read = store.get("nightly")
    assert read is not None
    later = NOW + timedelta(days=1)
    store.planned("nightly", due=later, last_job=7)  # meanwhile the clock queued a run
    changed = store.replace(replace(read, line="backup", command="backup"), version=None)
    assert (changed.line, changed.due) == ("backup", later)
    moved = store.replace(replace(changed, when="0 6 * * *", due=NOW), version=None)
    assert moved.due == NOW  # a new time decides the next one


def test_a_run_now_keeps_the_next_time(store: ScheduleStore) -> None:
    store.add(_schedule(due=NOW + timedelta(days=1)))
    store.ran("nightly", 9)
    found = store.get("nightly")
    assert found is not None
    assert (found.due, found.last_job, found.version) == (NOW + timedelta(days=1), 9, 1)


def test_each_run_is_reported_once(store: ScheduleStore) -> None:
    store.add(_schedule("a"))
    store.add(_schedule("b"))
    assert store.unreported() == ()
    store.planned("a", due=NOW, last_job=3)
    assert [s.name for s in store.unreported()] == ["a"]
    store.reported("a", 3)
    assert store.unreported() == ()
    store.planned("a", due=NOW, last_job=4)
    assert [s.last_job for s in store.unreported()] == [4]


def test_the_backup_schedule_is_a_preset_entry_held_at_first(tmp_path: Path) -> None:
    core_database(tmp_path / "core.sqlite", tmp_path)
    preset = DjangoScheduleStore(lambda: NOW).get("backup")
    assert preset is not None
    assert (preset.when, preset.line, preset.command, preset.owner, preset.held, preset.preset) == (
        "0 3 * * *",
        "backup",
        "backup",
        None,
        True,
        True,
    )


def test_the_mark_of_a_preset_entry_is_kept(store: ScheduleStore) -> None:
    """A preset entry and one made at the terminal both have no owner; the mark tells them apart."""
    store.add(_schedule("made", owner=None))
    store.add(_schedule("preset", owner=None, preset=True))
    assert (store.get("made").preset, store.get("preset").preset) == (False, True)  # type: ignore[union-attr]  # added above
    changed = store.replace(_schedule("preset", owner=None, preset=True, held=True), version=1)
    assert changed.preset
