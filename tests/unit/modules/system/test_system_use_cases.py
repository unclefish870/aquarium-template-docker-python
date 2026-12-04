"""`health`, `status` and `set` against fakes (system module)."""

import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path

# Any (QUA-02): settings as JSON holds them, and use cases called with any arguments.
from typing import Any

import pytest

from app.kernel.changes import Change
from app.kernel.errors import (
    AdapterError,
    ChangedMeanwhileError,
    NotAllowedError,
    SettingsError,
)
from app.kernel.events import Event
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.requester import TERMINAL, Requester
from app.kernel.settings import ExternalPath, LogSettings, Source
from app.modules.system import (
    ActivityList,
    CheckHealth,
    CheckResult,
    CleanupDue,
    ConnectionStatus,
    DataPart,
    JobHour,
    ManageSettings,
    Measurement,
    RecordActivity,
    SettingEntry,
    ShowActivity,
    ShowStatus,
    SystemProfile,
    ToolDirectory,
    ToolEntry,
    ToolState,
    VolumeStatus,
)
from conftest import settings_with
from fakes.system import (
    LOCAL_FOLDER,
    FakeProbe,
    FakeServer,
    FakeSettingsRepository,
    FakeVolumes,
    InMemoryActivity,
)


def test_check_health_runs_every_probe_in_order() -> None:
    report = CheckHealth(
        [FakeProbe("config_volume", healthy=True), FakeProbe("settings", healthy=False)]
    )()
    assert report.checks == (
        CheckResult("config_volume", healthy=True),
        CheckResult("settings", healthy=False),
    )


def test_check_health_marks_the_optional_probes() -> None:
    report = CheckHealth(
        [FakeProbe("config_volume", healthy=True)],
        optional=[FakeProbe("external:photos", healthy=False)],
    )()
    assert report.checks[1] == CheckResult("external:photos", healthy=False, required=False)
    assert report.healthy


SERVER = FakeServer()


def test_show_status_collects_program_settings_and_volumes() -> None:
    paths = AppPaths(Path("/app"), Path("/config"), Path("/data"), Path("/run/secrets"))
    language = "en"
    language = "de"  # aquarium:language de
    settings = settings_with(
        LogSettings("info", True, 1, 1, 30, 365, 100_000, 1_000_000),
        language,  # type: ignore[arg-type]  # a language of the program as a plain `str`
    )
    volumes = FakeVolumes({Path("/config"): 1234}, writable={Path("/config")})
    report = ShowStatus(
        ProgramInfo("myprog", "1.2.3", "3.14.8", "aarch64"),
        lambda: settings,
        paths,
        volumes,
        SERVER,
        **_history(InMemoryActivity()),
    )()
    assert (report.program, report.version, report.python, report.architecture) == (
        "myprog",
        "1.2.3",
        "3.14.8",
        "aarch64",
    )
    assert report.language == language
    assert report.log_files is True
    assert report.volumes == (
        VolumeStatus("config", Path("/config"), 1234, writable=True),  # no area of the gateway
        VolumeStatus("data", Path("/data"), None, writable=False, files=LOCAL_FOLDER),
    )
    assert report.same_device is False
    assert report.server == SERVER.server()
    assert report.data == (DataPart("core.sqlite", 3000), DataPart("logs", 1000))
    assert report.backup_key == "3f2a 91bc"
    shared = FakeVolumes({}, writable=set(), same_device=True)
    program = ProgramInfo("myprog", "1.2.3", "3.14.8", "aarch64")
    shown = ShowStatus(program, lambda: settings, paths, shared, SERVER, **_history())
    assert shown().same_device is True


def test_show_status_lists_the_external_paths_after_the_volumes() -> None:
    external = {
        "photos": ExternalPath(Path("/mnt/photos"), read_only=False, purpose="photos to sort"),
        "archive": ExternalPath(Path("/mnt/archive"), read_only=True, purpose="old scans"),
    }
    paths = AppPaths(Path("/app"), Path("/config"), Path("/data"), Path("/run/secrets"), external)
    settings = settings_with(LogSettings("info", True, 1, 1, 30, 365, 100_000, 1_000_000), "en")
    volumes = FakeVolumes(
        {Path("/mnt/photos"): 500, Path("/mnt/archive"): 700},
        writable={Path("/mnt/photos"), Path("/mnt/archive")},
    )
    program = ProgramInfo("myprog", "1.2.3", "3.14.8", "aarch64")
    report = ShowStatus(program, lambda: settings, paths, volumes, SERVER, **_history())()
    assert report.volumes[2:] == (
        VolumeStatus("photos", Path("/mnt/photos"), 500, writable=True, files=LOCAL_FOLDER),
        # The mount allows writing, but the setting forbids it.
        VolumeStatus("archive", Path("/mnt/archive"), 700, writable=False, files=LOCAL_FOLDER),
    )


def test_show_status_shows_the_tool_directory_the_start_recorded() -> None:
    """DAT-07: the record is read at each call; one that cannot be read leaves the rest."""
    paths = AppPaths(Path("/app"), Path("/config"), Path("/data"), Path("/run/secrets"))
    settings = settings_with(LogSettings("info", True, 1, 1, 30, 365, 100_000, 1_000_000), "en")
    program = ProgramInfo("myprog", "1.2.3", "3.14.8", "aarch64")
    volumes = FakeVolumes({}, writable=set())
    system = SystemProfile("aarch64", 4, None, None, "3.14.8", "6.0", "2.5", "")
    tool = ToolEntry("exiftool", Path("/opt/tools/exiftool/exiftool"), ToolState.OK, "13.25", "ab")
    records: list[ToolDirectory | None] = [None, ToolDirectory(system, (tool,))]

    def directory() -> ToolDirectory | None:
        if not records:
            raise AdapterError("documents_damaged", file="system.tinydb")
        return records.pop(0)

    show = ShowStatus(
        program, lambda: settings, paths, volumes, SERVER, directory=directory, **_history()
    )
    assert (show().system, show().tools) == (None, (tool,))
    records.append(ToolDirectory(system, (tool,)))
    assert show().system == system
    unreadable = show()
    assert (unreadable.system, unreadable.tools, unreadable.program) == (None, (), "myprog")
    without = ShowStatus(program, lambda: settings, paths, volumes, SERVER, **_history())()
    assert (without.system, without.tools) == (None, ())


class _Connection:
    def __init__(self, status: ConnectionStatus) -> None:
        self._status = status
        self.asked = 0

    def status(self) -> ConnectionStatus:
        self.asked += 1
        return self._status


class _ConnectionGroup:
    def __init__(self, *items: ConnectionStatus) -> None:
        self._items = items

    def statuses(self) -> tuple[ConnectionStatus, ...]:
        return self._items


def test_show_status_probes_each_connection_once() -> None:
    paths = AppPaths(Path("/app"), Path("/config"), Path("/data"), Path("/run/secrets"))
    settings = settings_with(LogSettings("info", True, 1, 1, 30, 365, 100_000, 1_000_000), "en")
    mail = _Connection(ConnectionStatus("mail", "smtp:25", True, reachable=True, seconds=0.01))
    queue = _Connection(ConnectionStatus("queue", None, False, reachable=None, seconds=None))
    stations = _ConnectionGroup(
        ConnectionStatus(
            "station_c",
            "https://station-c.lan/",
            True,
            reachable=True,
            seconds=0.02,
            need="weather",
        ),
        ConnectionStatus(
            "station_b",
            "https://station-b.lan/",
            True,
            reachable=False,
            seconds=None,
            need="weather",
        ),
    )
    program = ProgramInfo("myprog", "1.2.3", "3.14.8", "aarch64")
    volumes = FakeVolumes({}, writable=set())
    show = ShowStatus(
        program,
        lambda: settings,
        paths,
        volumes,
        SERVER,
        connections=(mail, queue, stations),
        **_history(),
    )
    report = show()
    assert report.connections == (mail.status(), queue.status(), *stations.statuses())
    assert (mail.asked, queue.asked) == (2, 2)  # once by the status, once by this test
    none = ShowStatus(program, lambda: settings, paths, volumes, SERVER, **_history())
    assert none().connections == ()
    # Every role reads the status, from outside too; where a connection goes and the names an
    # administrator chose, admin alone.
    reader = Requester(account="ben", role="read", commands=frozenset({"status"}))
    shown = show(requester=reader).connections
    assert [(c.name, c.target, c.reachable) for c in shown] == [
        ("mail", None, True),
        ("queue", None, None),
        ("weather_1", None, True),
        ("weather_2", None, False),
    ]


def test_the_status_names_the_deleted_users_with_cleanups_due_to_administrators_alone() -> None:
    """DAT-03: a cleanup still due stays in the status; its user name, administrators alone."""
    paths = AppPaths(Path("/app"), Path("/config"), Path("/data"), Path("/run/secrets"))
    settings = settings_with(LogSettings("info", True, 1, 1, 30, 365, 100_000, 1_000_000), "en")
    program = ProgramInfo("myprog", "1.2.3", "3.14.8", "aarch64")
    volumes = FakeVolumes({}, writable=set())
    due = (CleanupDue("ben", ("example.exclusions",)), CleanupDue("cara", ("a", "b")))
    show = ShowStatus(
        program, lambda: settings, paths, volumes, SERVER, cleanups_due=lambda: due, **_history()
    )
    assert show().cleanups_due == due
    reader = Requester(account="ben", role="read", commands=frozenset({"status"}))
    assert show(requester=reader).cleanups_due == (
        CleanupDue(None, ("example.exclusions",)),
        CleanupDue(None, ("a", "b")),
    )
    assert (
        ShowStatus(program, lambda: settings, paths, volumes, SERVER, **_history())().cleanups_due
        == ()
    )

    def unreadable() -> tuple[CleanupDue, ...]:
        raise AdapterError("documents_damaged", file="core.sqlite")

    broken = ShowStatus(
        program, lambda: settings, paths, volumes, SERVER, cleanups_due=unreadable, **_history()
    )
    assert broken().cleanups_due == ()  # the overview stays usable


NOW = datetime(2026, 10, 29, 12, 30, tzinfo=UTC)


def _history(
    activity: InMemoryActivity | None = None, ended: Sequence[JobHour] = ()
) -> dict[str, Any]:
    """The last day's parts of `ShowStatus`: the measured minutes and the ended jobs."""
    return {
        "activity": activity or InMemoryActivity(),
        "ended_jobs": lambda _since: ended,
        "now": lambda: NOW,
        "backup_key": lambda: "3f2a 91bc",
    }


def test_the_status_sums_up_the_last_day() -> None:
    activity = InMemoryActivity()
    record = RecordActivity(SERVER, lambda: (3, 4), iter([10, 25]).__next__, activity, lambda: NOW)
    record()
    activity.record(NOW - timedelta(minutes=1), Measurement(900, 1000, None, 2, 1, 0, 0))
    record()  # the same minute again: replaced
    asked: list[datetime] = []
    eleven = datetime(2026, 10, 29, 11, tzinfo=UTC)

    def ended(since: datetime) -> Sequence[JobHour]:
        asked.append(since)
        return (JobHour(eleven, finished=4, failed=1),)

    paths = AppPaths(Path("/app"), Path("/config"), Path("/data"), Path("/run/secrets"))
    settings = settings_with(LogSettings("info", True, 1, 1, 30, 365, 100_000, 1_000_000), "en")
    day = ShowStatus(
        ProgramInfo("myprog", "1.2.3", "3.14.8", "aarch64"),
        lambda: settings,
        paths,
        FakeVolumes({}, writable=set()),
        SERVER,
        backup_key=lambda: "3f2a 91bc",
        activity=activity,
        ended_jobs=ended,
        now=lambda: NOW,
    )().last_day
    # 24 hours with the current one, oldest first; hours without a job are zero.
    assert asked == [datetime(2026, 10, 28, 13, tzinfo=UTC)]
    assert [hour.hour for hour in day.jobs] == [
        datetime(2026, 10, 28, 13, tzinfo=UTC) + timedelta(hours=n) for n in range(24)
    ]
    assert day.jobs[-2] == JobHour(eleven, finished=4, failed=1)
    assert day.jobs[-1] == JobHour(datetime(2026, 10, 29, 12, tzinfo=UTC))
    assert (day.minutes, day.memory_peak, day.stage_peak, day.jobs_peak) == (2, 90.0, 2, 3)
    assert day.requests == 25  # the minute before had 0, the first measurement none
    minutes = ShowActivity(activity)()
    assert [sample.jobs_waiting for sample in minutes.samples] == [0, 4]
    assert minutes.last == datetime(2026, 10, 29, 12, 30, tzinfo=UTC)
    assert ShowActivity(activity)(minutes.last) == ActivityList((), minutes.last)


def _set(repository: FakeSettingsRepository, requester: Requester = TERMINAL) -> Callable[..., Any]:
    """`set` as the terminal calls it, or as `requester` does."""
    return partial(ManageSettings(repository), requester=requester)


@pytest.fixture
def repository() -> FakeSettingsRepository:
    return FakeSettingsRepository(
        {"log.level": "info", "ui.language": "en", "ui.theme": "system"},
        allowed={"log.level": {"debug", "info"}},
        overrides={},
    )


def test_set_without_key_shows_every_setting(repository: FakeSettingsRepository) -> None:
    view = _set(repository)()
    assert [entry.key for entry in view.entries] == ["log.level", "ui.language", "ui.theme"]
    assert view.changed is False


def test_set_with_key_shows_one_setting(repository: FakeSettingsRepository) -> None:
    view = _set(repository)("ui.language")
    assert view.entries == (SettingEntry("ui.language", "en", "en", Source.DEFAULT),)
    assert view.changed is False


def test_set_with_value_stores_it(
    repository: FakeSettingsRepository, events: pytest.LogCaptureFixture
) -> None:
    view = _set(repository)("log.level", "debug")
    assert repository.stored == {"log.level": "debug"}
    assert view.entries == (SettingEntry("log.level", "debug", "info", Source.SYSTEM),)
    assert view.changed is True
    record = next(r for r in events.records if r.msg is Event.SETTINGS_CHANGED)
    assert (record.levelno, vars(record)["key"], vars(record)["value"], vars(record)["reset"]) == (
        logging.INFO,
        "log.level",
        "debug",
        False,
    )


def test_set_with_reset_removes_the_stored_value(repository: FakeSettingsRepository) -> None:
    repository.store("log.level", "debug")
    view = _set(repository)("log.level", reset=True)
    assert repository.stored == {}
    assert view.entries == (SettingEntry("log.level", "info", "info", Source.DEFAULT),)
    assert view.changed is True


def test_a_change_names_the_value_before_for_the_audit_log(
    repository: FakeSettingsRepository,
) -> None:
    view = _set(repository)("log.level", "debug")
    assert view.before == (SettingEntry("log.level", "info", "info", Source.DEFAULT),)
    assert view.audit_changes() == (Change("log.level", "info", "debug"),)
    again = _set(repository)("log.level", "debug")
    assert again.changed is True
    assert again.audit_changes() == ()  # stored again, but the value in effect stayed
    shown = _set(repository)("log.level")
    preview = _set(repository)("log.level", "info", dry_run=True)
    assert shown.audit_changes() == preview.audit_changes() == ()


def test_dry_run_shows_the_outcome_and_stores_nothing(repository: FakeSettingsRepository) -> None:
    view = _set(repository)("log.level", "debug", dry_run=True)
    assert repository.stored == {}
    assert view.entries == (SettingEntry("log.level", "debug", "info", Source.SYSTEM),)
    assert view.changed is False


def test_dry_run_of_a_reset_stores_nothing(repository: FakeSettingsRepository) -> None:
    repository.store("log.level", "debug")
    view = _set(repository)("log.level", reset=True, dry_run=True)
    assert repository.stored == {"log.level": "debug"}
    assert view.entries == (SettingEntry("log.level", "info", "info", Source.DEFAULT),)


def test_an_invalid_value_is_rejected_and_nothing_stored(
    repository: FakeSettingsRepository,
) -> None:
    with pytest.raises(SettingsError) as raised:
        _set(repository)("log.level", "loud")
    assert raised.value.message_key == "setting_invalid"
    assert repository.stored == {}


def test_a_key_that_cannot_be_changed_is_rejected(repository: FakeSettingsRepository) -> None:
    with pytest.raises(SettingsError) as raised:
        _set(repository)("log.file_count")
    assert raised.value.message_key == "setting_not_changeable"
    assert raised.value.params == {"key": "log.file_count"}


def test_value_and_reset_together_are_rejected(repository: FakeSettingsRepository) -> None:
    with pytest.raises(SettingsError) as raised:
        _set(repository)("log.level", "debug", reset=True)
    assert raised.value.message_key == "setting_value_and_reset"
    assert raised.value.params == {"key": "log.level"}
    assert repository.stored == {}


def test_reset_without_key_is_rejected(repository: FakeSettingsRepository) -> None:
    with pytest.raises(SettingsError) as raised:
        _set(repository)(reset=True)
    assert raised.value.message_key == "setting_key_missing"


def test_an_environment_override_stays_in_effect_after_storing() -> None:
    repository = FakeSettingsRepository(
        {"log.level": "info"}, overrides={"log.level": ("error", Source.ENVIRONMENT)}
    )
    view = _set(repository)("log.level", "debug")
    assert repository.stored == {"log.level": "debug"}
    assert view.entries == (SettingEntry("log.level", "error", "info", Source.ENVIRONMENT),)


def test_an_unknown_key_is_named_as_unknown(repository: FakeSettingsRepository) -> None:
    with pytest.raises(SettingsError) as raised:
        _set(repository)("log.levl", "debug")
    assert (raised.value.message_key, raised.value.params) == (
        "setting_unknown",
        {"key": "log.levl"},
    )
    assert repository.stored == {}


def test_every_view_names_the_version_and_a_change_raises_it(
    repository: FakeSettingsRepository,
) -> None:
    manage = _set(repository)
    assert manage().version == 0
    assert manage("log.level", "debug", version=0).version == 1
    assert manage("log.level", dry_run=True, reset=True).version == 1


def test_a_change_from_an_old_version_is_refused(repository: FakeSettingsRepository) -> None:
    manage = _set(repository)
    manage("log.level", "debug")
    with pytest.raises(ChangedMeanwhileError):
        manage("log.level", "info", version=0)
    with pytest.raises(ChangedMeanwhileError):
        manage("log.level", reset=True, version=0)
    assert repository.stored == {"log.level": "debug"}


def test_set_for_a_role_or_an_account_stores_it_there(repository: FakeSettingsRepository) -> None:
    _set(repository)("ui.theme", "dark", role="operate")
    view = _set(repository)("ui.theme", user="anna")
    assert view.entries == (SettingEntry("ui.theme", "dark", "system", Source.ROLE),)
    _set(repository)("ui.theme", "light", user="anna")
    assert repository.values[("user", "anna")] == {"ui.theme": "light"}
    assert repository.stored == {}


def test_set_takes_either_a_role_or_an_account(repository: FakeSettingsRepository) -> None:
    with pytest.raises(SettingsError) as raised:
        _set(repository)("ui.theme", user="anna", role="operate")
    assert raised.value.message_key == "setting_user_and_role"


ANNA = Requester("anna", "operate", frozenset(), session="s-anna")


def test_an_account_changes_its_own_preferences_with_set(
    repository: FakeSettingsRepository,
) -> None:
    own = _set(repository, ANNA)
    assert [entry.key for entry in own(user="anna").entries] == ["ui.language", "ui.theme"]
    view = own("ui.theme", "dark", user="anna")
    assert (view.changed, view.entries[0].source) == (True, Source.USER)
    assert repository.values[("user", "anna")] == {"ui.theme": "dark"}
    own("ui.theme", reset=True, user="anna")
    assert repository.values[("user", "anna")] == {}


@pytest.mark.parametrize(
    "call",
    [
        {"key": "ui.theme", "value": "dark"},  # the program's value
        {"key": "ui.theme", "value": "dark", "role": "operate"},
        {"key": "ui.theme", "value": "dark", "user": "admin"},  # another account
        {"key": "log.level", "value": "debug", "user": "anna"},  # no preference
        {"key": "log.level", "user": "anna"},  # not even to read it
        {},  # every setting of the program
    ],
)
def test_an_account_that_is_no_administrator_changes_nothing_else(
    repository: FakeSettingsRepository, call: dict[str, str]
) -> None:
    with pytest.raises(NotAllowedError):
        _set(repository, ANNA)(**call)
    assert repository.values == {}


def test_an_administrator_changes_another_accounts_preferences(
    repository: FakeSettingsRepository,
) -> None:
    admin = Requester("admin", "admin")
    _set(repository, admin)("ui.theme", "light", user="anna")
    assert repository.values[("user", "anna")] == {"ui.theme": "light"}


def test_values_of_a_module_that_do_not_fit_together_are_refused() -> None:
    repository = FakeSettingsRepository(
        {"demo.low": "1", "demo.high": "5"}, refused={("demo.low", "9"): "demo_low_above_high"}
    )
    with pytest.raises(SettingsError) as refused:
        _set(repository)("demo.low", "9")
    assert refused.value.message_key == "demo_low_above_high"
    with pytest.raises(SettingsError):
        _set(repository)("demo.low", "9", dry_run=True)  # a dry run tells it too
    assert repository.stored == {}


def test_an_agent_never_changes_a_setting_kept_for_people() -> None:
    """`change="person"` (MCP-02): an AI agent reads it, an administrator in person changes it."""
    kept = FakeSettingsRepository(
        {"demo.kept": "false", "log.level": "info"},
        people=frozenset({"demo.kept"}),
    )
    agent = Requester(None, "admin", agent=True)
    assert _set(kept, agent)("demo.kept").entries[0].value == "false"
    for change in ({"value": "true"}, {"reset": True}, {"value": "true", "dry_run": True}):
        with pytest.raises(NotAllowedError) as refused:
            _set(kept, agent)("demo.kept", **change)
        assert refused.value.message_key == "setting_not_for_agents"
    assert _set(kept, agent)("log.level", "info").changed
    assert _set(kept)("demo.kept", "true").changed  # the terminal itself
