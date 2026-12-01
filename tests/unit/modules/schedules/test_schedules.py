"""The schedule commands and the clock loop against fakes (DAT-16)."""

from datetime import timedelta
from itertools import pairwise

import pytest

from app.kernel.changes import Change
from app.kernel.errors import ChangedMeanwhileError, InvocationError, NotAllowedError
from app.kernel.events import Event
from app.kernel.requester import TERMINAL, Requester
from app.modules.schedules import (
    ChangeSchedule,
    CreateSchedule,
    DeleteSchedule,
    HoldSchedule,
    ListSchedules,
    RunSchedule,
    ScheduleClock,
    ScheduleExistsError,
    ScheduleNotFoundError,
    Timing,
    timing,
)
from app.modules.schedules.domain.schedule import UPCOMING_DAYS, UPCOMING_MOST
from conftest import logged
from fakes.schedules import (
    MEMBER,
    MOMENT,
    FakeCron,
    FakeLines,
    FakeOwners,
    FakeRuns,
    InMemoryScheduleStore,
)

ANNA = Requester("anna", "operate", MEMBER)
BEN = Requester("ben", "operate", MEMBER)
ROOT = Requester("root", "admin")


class Parts:
    """A schedule store, its ports and a clock that moves when a test moves it."""

    def __init__(self) -> None:
        self.store = InMemoryScheduleStore()
        self.cron = FakeCron()
        self.lines = FakeLines()
        self.runs = FakeRuns()
        self.owners = FakeOwners({"anna": False, "root": True})
        self.now = MOMENT

    def create(self) -> CreateSchedule:
        return CreateSchedule(self.store, self.cron, self.lines, self.runs, lambda: self.now)

    def change(self) -> ChangeSchedule:
        return ChangeSchedule(self.store, self.cron, self.lines, self.runs, lambda: self.now)

    def hold(self, *, held: bool = True) -> HoldSchedule:
        return HoldSchedule(self.store, self.cron, self.runs, lambda: self.now, held=held)

    def clock(self) -> ScheduleClock:
        return ScheduleClock(
            self.store, self.cron, self.lines, self.runs, owners=self.owners, now=lambda: self.now
        )


@pytest.fixture
def parts() -> Parts:
    return Parts()


def test_a_new_schedule_runs_next_at_its_time_and_belongs_to_its_account(
    parts: Parts, events: pytest.LogCaptureFixture
) -> None:
    report = parts.create()("nightly", "@daily", "dump", requester=ANNA)
    assert report.changed
    schedule = report.schedule
    assert (schedule.when, schedule.line, schedule.owner, schedule.held, schedule.version) == (
        "0 0 * * *",
        "dump",
        "anna",
        False,
        1,
    )
    assert schedule.next_run == (MOMENT + timedelta(days=1)).replace(hour=0)
    assert logged(events, Event.SCHEDULE_CHANGED) == {"schedule": "nightly", "change": "new"}


def test_a_new_schedule_checks_name_time_command_and_rights(parts: Parts) -> None:
    create = parts.create()
    with pytest.raises(InvocationError, match="schedule_name_invalid"):
        create("Nightly!", "@daily", "dump", requester=ANNA)
    with pytest.raises(InvocationError, match="schedule_when_invalid"):
        create("nightly", "bad", "dump", requester=ANNA)
    with pytest.raises(InvocationError, match="schedule_command_invalid"):
        create("nightly", "@daily", "serve", requester=ANNA)
    with pytest.raises(NotAllowedError) as raised:
        create("nightly", "@daily", "backup", requester=ANNA)  # an administrator's command
    assert raised.value.message_key == "command_not_granted"
    assert create("nightly", "@daily", "backup", requester=ROOT).changed
    with pytest.raises(ScheduleExistsError):
        create("nightly", "@daily", "dump", requester=ROOT)
    assert create("terminal", "@daily", "backup", requester=TERMINAL).schedule.owner is None


def test_a_deleting_command_shows_its_dry_run_before_the_schedule_is_made(parts: Parts) -> None:
    preview = parts.create()("clean", "@daily", "clean /data/tmp", requester=ANNA, dry_run=True)
    assert (preview.changed, preview.preview) == (False, ("would delete below /data/tmp",))
    assert parts.store.get("clean") is None
    quiet = parts.create()("dump", "@daily", "dump", requester=ANNA, dry_run=True)
    assert (quiet.preview, parts.lines.previews) == ((), 1)


def test_an_account_changes_its_own_schedules_an_administrator_every_one(parts: Parts) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    change = parts.change()
    with pytest.raises(NotAllowedError):
        change("nightly", requester=BEN, when="@hourly")
    report = change("nightly", requester=ROOT, when="@hourly", version=1)
    assert (report.schedule.when, report.schedule.owner, report.schedule.version) == (
        "0 * * * *",
        "anna",
        2,
    )
    with pytest.raises(ChangedMeanwhileError):
        change("nightly", requester=ANNA, when="@weekly", version=1)
    with pytest.raises(NotAllowedError):
        change("nightly", requester=ANNA, command="backup")  # not hers to run
    with pytest.raises(ScheduleNotFoundError):
        change("missing", requester=ROOT)


def test_hold_clears_the_next_time_and_unhold_counts_it_from_now(
    parts: Parts, events: pytest.LogCaptureFixture
) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    events.clear()
    held = parts.hold()("nightly", requester=ANNA)
    assert (held.changed, held.schedule.held, held.schedule.next_run) == (True, True, None)
    assert logged(events, Event.SCHEDULE_CHANGED) == {"schedule": "nightly", "change": "hold"}
    events.clear()
    parts.now = MOMENT + timedelta(days=3)  # the times missed meanwhile are not made up
    on = parts.hold(held=False)("nightly", requester=ANNA)
    assert (on.schedule.held, on.schedule.next_run) == (
        False,
        (parts.now + timedelta(days=1)).replace(hour=0),
    )
    assert logged(events, Event.SCHEDULE_CHANGED) == {"schedule": "nightly", "change": "unhold"}
    same = parts.change()("nightly", requester=ANNA, command="dump")
    assert same.schedule.next_run == on.schedule.next_run  # the time stays as it was
    again = parts.hold(held=False)("nightly", requester=ANNA)  # unheld already: stays so
    assert (again.schedule.held, again.schedule.next_run) == (False, on.schedule.next_run)


def test_a_held_schedule_keeps_its_time_and_command_and_runs_only_on_request(
    parts: Parts,
) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    parts.hold()("nightly", requester=ANNA)
    moved = parts.change()("nightly", requester=ANNA, when="@hourly")
    assert (moved.schedule.when, moved.schedule.held, moved.schedule.next_run) == (
        "0 * * * *",
        True,
        None,
    )
    twice = parts.hold()("nightly", requester=ANNA)  # held already: stays so
    assert (twice.schedule.held, twice.schedule.next_run) == (True, None)
    parts.now = MOMENT + timedelta(days=3)
    assert parts.clock().tick() == ()
    ran = RunSchedule(parts.store, parts.lines, parts.runs)("nightly", requester=ANNA)
    assert (ran.job, ran.schedule.held) == (1, True)


def test_hold_and_unhold_check_rights_version_and_name(parts: Parts) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    with pytest.raises(NotAllowedError):
        parts.hold()("nightly", requester=BEN)
    with pytest.raises(ChangedMeanwhileError):
        parts.hold()("nightly", requester=ANNA, version=2)
    with pytest.raises(ScheduleNotFoundError):
        parts.hold(held=False)("missing", requester=ROOT)
    preview = parts.hold()("nightly", requester=ANNA, dry_run=True)
    assert (preview.changed, preview.schedule.held) == (False, True)
    assert parts.store.get("nightly").held is False  # type: ignore[union-attr]  # the test made it, so it is there
    report = parts.hold()("nightly", requester=ROOT, version=1)
    assert (report.schedule.owner, report.schedule.version) == ("anna", 2)


def test_new_edit_hold_and_del_name_what_they_changed_for_the_audit_log(parts: Parts) -> None:
    made = parts.create()("nightly", "@daily", "dump", requester=ANNA)
    assert made.audit_changes() == (
        Change("schedule nightly when", None, "0 0 * * *"),
        Change("schedule nightly command", None, "dump"),
        Change("schedule nightly held", None, "no"),
    )
    changed = parts.change()("nightly", requester=ANNA, when="@hourly")
    assert changed.audit_changes() == (Change("schedule nightly when", "0 0 * * *", "0 * * * *"),)
    held = parts.hold()("nightly", requester=ANNA)
    assert held.audit_changes() == (Change("schedule nightly held", "no", "yes"),)
    preview = parts.change()("nightly", requester=ANNA, command="clean /x", dry_run=True)
    assert preview.audit_changes() == ()
    ran = RunSchedule(parts.store, parts.lines, parts.runs)("nightly", requester=ANNA)
    assert ran.audit_changes() == ()
    deleted = DeleteSchedule(parts.store, parts.runs)("nightly", requester=ANNA)
    assert deleted.audit_changes() == (
        Change("schedule nightly when", "0 * * * *", None),
        Change("schedule nightly command", "dump", None),
        Change("schedule nightly held", "yes", None),
    )


def test_a_new_deleting_command_of_a_schedule_shows_its_dry_run(parts: Parts) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    report = parts.change()("nightly", requester=ANNA, command="clean /x", dry_run=True)
    assert report.preview == ("would delete below /x",)
    assert parts.store.get("nightly").line == "dump"  # type: ignore[union-attr]  # the test made it, so it is there


def test_a_schedule_is_deleted_by_its_account_or_an_administrator(parts: Parts) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    delete = DeleteSchedule(parts.store, parts.runs)
    with pytest.raises(NotAllowedError):
        delete("nightly", requester=BEN)
    assert not delete("nightly", requester=ANNA, dry_run=True).removed
    with pytest.raises(ChangedMeanwhileError):
        delete("nightly", requester=ANNA, version=2)
    assert delete("nightly", requester=ANNA, version=1).removed
    assert parts.store.get("nightly") is None


def test_run_schedule_queues_one_run_now_for_whoever_asks(parts: Parts) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    report = RunSchedule(parts.store, parts.lines, parts.runs)("nightly", requester=ANNA)
    assert report.job == 1
    assert parts.runs.submitted == [("nightly", "dump", "anna", "web")]
    assert report.schedule.last_run is not None
    assert report.schedule.next_run == (MOMENT + timedelta(days=1)).replace(hour=0)
    RunSchedule(parts.store, parts.lines, parts.runs)("nightly", requester=TERMINAL)
    assert parts.runs.submitted[-1] == ("nightly", "dump", None, "cli")


def test_the_dry_run_of_run_schedule_queues_nothing(parts: Parts) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    report = RunSchedule(parts.store, parts.lines, parts.runs)(
        "nightly", requester=ANNA, dry_run=True
    )
    assert (report.job, report.changed, parts.runs.submitted) == (None, False, [])


def test_dir_schedule_lists_by_name_in_pages_with_the_last_run(parts: Parts) -> None:
    for name in ("c", "a", "b"):
        parts.create()(name, "@daily", "dump", requester=ANNA)
    RunSchedule(parts.store, parts.lines, parts.runs)("b", requester=ANNA)
    listing = ListSchedules(parts.store, parts.runs, parts.cron, lambda: parts.now)
    first = listing(limit=2)
    assert [s.name for s in first.schedules] == ["a", "b"]
    assert first.schedules[1].last_run is not None
    assert first.next is not None
    rest = listing(limit=2, after=first.next)
    assert ([s.name for s in rest.schedules], rest.next) == (["c"], None)
    assert (listing(limit=0).schedules, listing(limit=0).next) == ((), None)  # an empty page


def test_dir_schedule_names_the_runs_of_the_next_week_at_most_upcoming_most(parts: Parts) -> None:
    """DAT-16: the week view of the schedules page; a held schedule has none."""
    parts.create()("daily", "@daily", "dump", requester=ANNA)
    parts.create()("often", "*/5 * * * *", "dump", requester=ANNA)
    parts.create()("held", "@daily", "dump", requester=ANNA)
    parts.hold()("held", requester=ANNA)
    listed = {
        s.name: s.upcoming
        for s in ListSchedules(parts.store, parts.runs, parts.cron, lambda: parts.now)().schedules
    }
    assert len(listed["daily"]) == UPCOMING_DAYS
    assert listed["daily"][0] > parts.now
    assert all(b - a == timedelta(days=1) for a, b in pairwise(listed["daily"]))
    assert len(listed["often"]) == UPCOMING_MOST
    assert listed["held"] == ()


def test_the_clock_queues_due_schedules_and_counts_the_next_time_from_now(
    parts: Parts, events: pytest.LogCaptureFixture
) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    clock = parts.clock()
    assert clock.tick() == ()
    parts.now = MOMENT + timedelta(days=3)  # the program was down for two of its times
    assert clock.tick() == (1,)  # the missed times run once
    assert parts.runs.submitted == [("nightly", "dump", "anna", "schedule")]
    assert parts.store.get("nightly").due == (parts.now + timedelta(days=1)).replace(hour=0)  # type: ignore[union-attr]  # the test made it, so it is there
    assert logged(events, Event.SCHEDULE_QUEUED) == {"schedule": "nightly", "job": 1}
    assert clock.tick() == ()


def test_a_schedule_never_overlaps_itself(parts: Parts, events: pytest.LogCaptureFixture) -> None:
    parts.create()("often", "@hourly", "dump", requester=ANNA)
    clock = parts.clock()
    parts.now += timedelta(hours=1)
    assert clock.tick() == (1,)
    parts.now += timedelta(hours=1)
    assert clock.tick() == ()  # job 1 still waits
    assert logged(events, Event.SCHEDULE_SKIPPED) == {"schedule": "often", "job": 1}
    parts.runs.end(1, "finished", exit_code=0)
    parts.now += timedelta(hours=1)
    assert clock.tick() == (2,)


def test_a_schedule_whose_run_cannot_be_queued_keeps_no_other_from_running(
    parts: Parts, events: pytest.LogCaptureFixture
) -> None:
    parts.create()("a_first", "@hourly", "dump", requester=ANNA)
    parts.create()("b_second", "@hourly", "dump", requester=ANNA)
    parts.runs.refusing["a_first"] = InvocationError("file_missing", path="/data/fotos")
    clock = parts.clock()
    parts.now += timedelta(hours=1)
    assert clock.tick() == (1,)
    assert parts.runs.submitted == [("b_second", "dump", "anna", "schedule")]
    assert logged(events, Event.SCHEDULE_REFUSED) == {
        "schedule": "a_first",
        "reason": "file_missing",
    }
    assert parts.store.get("a_first").due > parts.now  # type: ignore[union-attr, operator]  # the test made it, with its time
    events.clear()
    assert clock.tick() == ()
    assert not [r for r in events.records if r.msg is Event.SCHEDULE_REFUSED]


def test_an_error_nobody_expected_names_its_schedule_and_moves_it_on(
    parts: Parts, events: pytest.LogCaptureFixture
) -> None:
    parts.create()("a_first", "@hourly", "dump", requester=ANNA)
    parts.create()("b_second", "@hourly", "dump", requester=ANNA)
    parts.runs.refusing["a_first"] = RuntimeError("broken")  # type: ignore[assignment]  # an error outside the hierarchy, on purpose
    clock = parts.clock()
    parts.now += timedelta(hours=1)
    assert clock.tick() == (1,)
    assert logged(events, Event.SCHEDULE_REFUSED) == {"schedule": "a_first", "reason": "clock"}
    assert parts.store.get("a_first").due > parts.now  # type: ignore[union-attr, operator]  # the test made it, with its time


def test_a_run_queued_just_before_the_process_ended_is_recorded_not_queued_again(
    parts: Parts,
) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    parts.now += timedelta(days=1)
    parts.runs.now = parts.now
    due = parts.store.get("nightly")
    parts.runs.submit("nightly", parts.lines.parse("dump"), actor="anna", way="schedule")
    assert parts.store.get("nightly") == due  # the process ended before `planned`
    assert parts.clock().tick() == (1,)
    assert len(parts.runs.submitted) == 1
    assert parts.store.get("nightly").last_job == 1  # type: ignore[union-attr]  # the test made it, so it is there
    assert parts.store.get("nightly").due > parts.now  # type: ignore[union-attr, operator]  # the test made it, with its time


def test_a_schedule_whose_owner_is_gone_is_held_and_refused_once(
    parts: Parts, events: pytest.LogCaptureFixture
) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    parts.owners.accounts.pop("anna")
    clock = parts.clock()
    parts.now += timedelta(days=1)
    assert clock.tick() == ()
    assert logged(events, Event.SCHEDULE_REFUSED) == {
        "schedule": "nightly",
        "reason": "schedule_owner_missing",
    }
    assert parts.store.get("nightly").held  # type: ignore[union-attr]  # the test made it, so it is there
    events.clear()
    parts.now += timedelta(days=1)
    assert clock.tick() == ()
    assert not [r for r in events.records if r.msg is Event.SCHEDULE_REFUSED]


@pytest.mark.parametrize(
    ("change", "reason"),
    [(lambda p: p.lines.gone.add("dump"), "schedule_command_invalid")],
)
def test_the_clock_refuses_what_the_catalog_no_longer_allows(
    parts: Parts, events: pytest.LogCaptureFixture, change: object, reason: str
) -> None:
    parts.create()("nightly", "@daily", "dump", requester=ANNA)
    change(parts)  # type: ignore[operator]  # a parametrized function
    parts.now += timedelta(days=1)
    assert parts.clock().tick() == ()
    assert logged(events, Event.SCHEDULE_REFUSED) == {"schedule": "nightly", "reason": reason}
    assert parts.store.get("nightly").due > parts.now  # type: ignore[union-attr, operator]  # the test made it, with its time


def test_an_administrator_command_runs_only_while_its_owner_is_one(
    parts: Parts, events: pytest.LogCaptureFixture
) -> None:
    parts.owners.accounts["carl"] = True
    parts.create()("backup", "@daily", "backup", requester=Requester("carl", "admin"))
    parts.owners.accounts["carl"] = False  # no longer an administrator
    parts.now += timedelta(days=1)
    assert parts.clock().tick() == ()
    assert logged(events, Event.SCHEDULE_REFUSED)["reason"] == "schedule_not_granted"


def test_a_failed_run_is_reported_once_and_a_good_one_not_at_all(
    parts: Parts, events: pytest.LogCaptureFixture
) -> None:
    parts.create()("a", "@daily", "dump", requester=ANNA)
    parts.create()("b", "@daily", "dump", requester=ANNA)
    clock = parts.clock()
    parts.now += timedelta(days=1)
    assert clock.tick() == (1, 2)
    parts.runs.end(1, "failed", exit_code=4, error="tool_failed", error_id="E-1A2B")
    parts.runs.end(2, "finished", exit_code=0)
    clock.tick()
    failed = [r for r in events.records if r.msg is Event.SCHEDULE_FAILED]
    assert [vars(r)["schedule"] for r in failed] == ["a"]
    assert vars(failed[0])["error_id"] == "E-1A2B"
    events.clear()
    clock.tick()
    assert not [r for r in events.records if r.msg is Event.SCHEDULE_FAILED]


def test_a_run_stopped_by_its_time_limit_counts_as_failed(
    parts: Parts, events: pytest.LogCaptureFixture
) -> None:
    parts.create()("a", "@daily", "dump", requester=ANNA)
    clock = parts.clock()
    parts.now += timedelta(days=1)
    clock.tick()
    parts.runs.end(1, "stopped", exit_code=130, error="job_time_limit")
    clock.tick()
    assert logged(events, Event.SCHEDULE_FAILED)["state"] == "stopped"


def test_the_clock_loop_ticks_until_stopped_and_survives_an_error(
    parts: Parts, events: pytest.LogCaptureFixture
) -> None:
    import threading  # noqa: PLC0415 - only this test

    clock = parts.clock()
    stop = threading.Event()
    calls = 0

    def tick() -> tuple[int, ...]:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("broken")
        stop.set()
        return ()

    clock.tick = tick  # type: ignore[method-assign]  # the test replaces the method
    clock.run(stop, tick=0)
    assert calls == 2
    assert logged(events, Event.SCHEDULE_REFUSED)["reason"] == "clock"


def test_during_a_restore_the_clock_loop_leaves_the_database_alone(parts: Parts) -> None:
    """BAK-04: the loop goes on, but no round reads or writes while the data is replaced."""
    import threading  # noqa: PLC0415 - only this test

    rounds = 0
    stop = threading.Event()

    def paused() -> bool:
        nonlocal rounds
        rounds += 1
        if rounds == 3:
            stop.set()
        return True

    clock = ScheduleClock(
        parts.store, parts.cron, parts.lines, parts.runs,
        owners=parts.owners, now=lambda: parts.now, paused=paused,
    )  # fmt: skip
    clock.tick = lambda: pytest.fail("a round ran during the restore")  # type: ignore[method-assign]  # the test replaces the method
    clock.run(stop, tick=0)
    assert rounds == 3


@pytest.mark.parametrize(
    ("cron", "expected"),
    [
        ("* * * * *", Timing("minutes", count=1)),
        ("*/15 * * * *", Timing("minutes", count=15)),
        ("0 * * * *", Timing("hours", count=1, minute=0)),
        ("5 */6 * * *", Timing("hours", count=6, minute=5)),
        ("30 2 * * *", Timing("day", minute=30, hour=2)),
        ("0 3 * * 1", Timing("week", minute=0, hour=3, weekday=1)),
        ("0 3 * * 7", Timing("week", minute=0, hour=3, weekday=0)),  # 7 is Sunday too
        ("15 4 31 * *", Timing("month", minute=15, hour=4, day=31)),
        # What the fields cannot say stays cron.
        ("*/7 * * * *", Timing("custom")),  # 7 does not divide the hour
        ("0 */5 * * *", Timing("custom")),
        ("0 3 * * 1-5", Timing("custom")),
        ("0 3 1,15 * *", Timing("custom")),
        ("0 3 1 * 1", Timing("custom")),
        ("0 3 * 6 *", Timing("custom")),
        ("0 24 * * *", Timing("custom")),
        ("*/15 3 * * *", Timing("custom")),
        ("0 3 * *", Timing("custom")),
    ],
)
def test_a_cron_string_is_read_as_the_selection_fields_say_it(cron: str, expected: Timing) -> None:
    """DAT-16: one reading in the backend; the CLI and the Vue app show the same words."""
    assert timing(cron) == expected
