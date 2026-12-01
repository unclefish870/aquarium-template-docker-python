"""`perform`: every way records its changing commands in the audit log (LOG-14)."""

import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.catalog.model import Argument, Command, Kind, Level
from app.entrypoints.application import Application, perform
from app.kernel.changes import Change
from app.kernel.errors import AdapterError, DomainError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import LogSettings
from app.platform import audit as audit_module
from app.platform import once
from app.platform.audit import AuditEntry, AuditLog, Way
from app.platform.database import DatabaseError
from app.platform.i18n import Translator
from app.platform.log import MASK
from app.platform.once_run import Shape, run_once
from app.platform.request_ids import Answer, new_key
from app.platform.routers import CORE, PROGRAM
from app.platform.secrets import SecretRegistry, SecretsReader
from app.platform.shipped import CommandRow, mirror_catalog
from conftest import settings_with, shipped_definition
from databases import core_database, empty_database

NOW = datetime(2026, 10, 26, 12, tzinfo=UTC)
EDIT = Command(
    verb="edit",
    object="password",
    arguments=(Argument("user", Kind.TEXT, positional=True), Argument("password", Kind.SECRET)),
    examples=("edit password anna",),
    result=None,
    exit_codes=(ExitCode.SUCCESS, ExitCode.INPUT),
    level=Level.ADMIN,
    changes_data=True,
)
LIST = replace(EDIT, verb="dir", object="user", arguments=(), changes_data=False)


@dataclass(frozen=True)
class Partial:
    """A result with an exit status of its own, like a job with failed items (exit code 5)."""

    def exit_status(self) -> ExitCode:
        return ExitCode.INPUT


@dataclass(frozen=True)
class Changed:
    """A result that names the values it changed, like `set`."""

    def audit_changes(self) -> tuple[Change, ...]:
        return (
            Change("log.level", "info", "debug"),
            Change("schedule nightly when", None, "5 2 * * *"),
        )


@pytest.fixture
def audit(tmp_path: Path) -> AuditLog:
    database = core_database(tmp_path / "core.sqlite", tmp_path)
    rows = [CommandRow(c.key, c.name, "admin", c.changes_data, False, ()) for c in (EDIT, LIST)]
    mirror_catalog(database.migration_lock, rows, NOW)
    return AuditLog(lambda: NOW)


def _app(audit: AuditLog | None) -> Application:
    return Application(
        program=ProgramInfo("myprog", "1.2.3", "3.14.8", "x86_64"),
        paths=AppPaths.container(),
        settings=settings_with(LogSettings("info", False, 1, 1, 30, 365, 100_000, 1_000_000), "en"),
        translator=Translator({"en": {}}, "en"),
        commands=(EDIT, LIST),
        actions={},
        sessions={},
        config_sources=(),
        definition=shipped_definition(),
        secrets=SecretsReader(Path("/run/secrets"), {}, SecretRegistry()),
        audit=audit,
    )


def _entries(audit: AuditLog) -> list[tuple[object, ...]]:
    return [_row(e) for e in reversed(audit.latest(10))]


def _row(entry: AuditEntry) -> tuple[object, ...]:
    return (entry.actor, entry.way, entry.command, entry.arguments, entry.exit_code, entry.error)


def test_secret_arguments_are_masked_and_the_way_is_kept(audit: AuditLog) -> None:
    arguments = {"user": "anna", "password": "hunter2"}
    assert (
        perform(_app(audit), EDIT, lambda: "done", way=Way.API, actor="ben", arguments=arguments)
        == "done"
    )
    assert _entries(audit) == [
        ("ben", Way.API, "edit_password", {"user": "anna", "password": MASK}, 0, None)
    ]


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        ("https://hooks.example/services/T1/B2/s3cr3t", f"https://hooks.example/{MASK}"),
        ("https://user:pw@n8n.lan:5678/webhook/abc", f"https://n8n.lan:5678/{MASK}"),
        ("http://ha.lan:8123/", "http://ha.lan:8123/"),
        ("not an address", MASK),
    ],
)
def test_an_address_is_recorded_without_its_path(audit: AuditLog, url: str, shown: str) -> None:
    """LOG-11: a webhook's address often holds its secret in the path."""
    hook = replace(EDIT, arguments=(Argument("url", Kind.TEXT),))  # a command the table knows
    perform(_app(audit), hook, lambda: None, way=Way.CLI, actor=None, arguments={"url": url})
    assert _entries(audit)[0][3] == {"url": shown}


def test_a_failed_command_is_recorded_with_its_exit_code_and_error(audit: AuditLog) -> None:
    def refuse() -> None:
        raise DomainError("account_unknown", user="cara")

    with pytest.raises(DomainError):
        perform(_app(audit), EDIT, refuse, way=Way.WEB, actor="ben", arguments={"user": "cara"})
    assert _entries(audit) == [
        ("ben", Way.WEB, "edit_password", {"user": "cara"}, int(ExitCode.INPUT), "account_unknown")
    ]


def test_an_unexpected_failure_and_a_partial_result_keep_their_codes(audit: AuditLog) -> None:
    with pytest.raises(ZeroDivisionError):
        perform(_app(audit), EDIT, lambda: 1 / 0, way=Way.MCP, actor=None, arguments={})
    perform(_app(audit), EDIT, Partial, way=Way.SCHEDULE, actor=None, arguments={})
    assert [(e[1], e[4]) for e in _entries(audit)] == [
        (Way.MCP, int(ExitCode.UNEXPECTED)),
        (Way.SCHEDULE, int(ExitCode.INPUT)),
    ]


def test_reading_commands_and_dry_runs_are_not_recorded(audit: AuditLog) -> None:
    perform(_app(audit), LIST, lambda: [], way=Way.CLI, actor=None, arguments={})
    perform(_app(audit), EDIT, lambda: None, way=Way.CLI, actor=None, arguments={"dry_run": True})
    assert _entries(audit) == []
    assert perform(_app(None), EDIT, lambda: 7, way=Way.CLI, actor=None, arguments={}) == 7


def test_the_values_a_result_changed_are_recorded_before_and_after(audit: AuditLog) -> None:
    perform(_app(audit), EDIT, Changed, way=Way.WEB, actor="ben", arguments={})
    perform(_app(audit), EDIT, lambda: "done", way=Way.WEB, actor="ben", arguments={})
    older, newer = audit.latest(2)[::-1]
    assert older.changes == Changed().audit_changes()
    assert newer.changes == ()


def test_the_audit_log_filters_and_pages_newest_first(audit: AuditLog) -> None:
    calls = [(Way.WEB, "anna"), (Way.API, "ben"), (Way.CLI, None), (Way.API, "anna")]
    for way, actor in calls:
        perform(_app(audit), EDIT, lambda: None, way=way, actor=actor, arguments={})
    newest = audit.latest(10)
    assert [(e.way, e.actor) for e in newest] == calls[::-1]
    assert [e.way for e in audit.latest(10, actor="anna")] == [Way.API, Way.WEB]
    assert [e.actor for e in audit.latest(10, way=Way.API)] == ["anna", "ben"]
    assert [e.id for e in audit.latest(2, before=newest[1].id)] == [e.id for e in newest[2:]]
    assert audit.latest(10, command="del_user") == []
    assert len(audit.latest(10, command="edit_password")) == len(calls)


def _logged(events: pytest.LogCaptureFixture, event: Event) -> list[logging.LogRecord]:
    return [record for record in events.records if record.msg is event]


def test_an_entry_refused_after_the_commit_is_kept_and_written_to_the_log_at_the_end(
    tmp_path: Path, events: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(audit_module, "KEPT_MOST", 2)
    empty_database(tmp_path / "empty.sqlite")  # no tables
    broken = AuditLog(lambda: NOW)
    for actor in ("anna", "ben", "cara"):  # the command line: its change is committed already
        done = perform(_app(broken), EDIT, lambda: "done", way=Way.CLI, actor=actor, arguments={})
        assert done == "done"
    (failed,) = _logged(events, Event.AUDIT_FAILED)  # once until the entries are written
    assert failed.levelno == logging.ERROR
    assert [r.__dict__["actor"] for r in _logged(events, Event.AUDIT_LOST)] == ["anna"]
    assert broken.kept == 2  # the most it keeps here
    broken.close()
    lost = _logged(events, Event.AUDIT_LOST)
    assert [r.__dict__["actor"] for r in lost] == ["anna", "ben", "cara"]
    assert {r.levelno for r in lost} == {logging.ERROR}
    assert lost[-1].__dict__["command"] == "edit_password"
    assert lost[-1].__dict__["at"] == NOW.isoformat()
    assert broken.kept == 0


def test_an_entry_refused_in_the_transaction_of_its_change_fails_the_change(
    tmp_path: Path,
) -> None:
    empty_database(tmp_path / "empty.sqlite")
    broken = AuditLog(lambda: NOW)
    with once.scope(), pytest.raises(DatabaseError):  # a request that changed the core database
        once.wrote(CORE, "thing")
        perform(_app(broken), EDIT, lambda: "done", way=Way.WEB, actor="ben", arguments={})
    assert broken.kept == 0


def test_the_entry_of_a_failed_call_or_of_a_change_outside_the_databases_is_kept(
    tmp_path: Path,
) -> None:
    empty_database(tmp_path / "empty.sqlite")
    broken = AuditLog(lambda: NOW)

    def refuse() -> None:
        raise DomainError("account_unknown", user="cara")

    with once.scope() as current:
        with pytest.raises(DomainError):  # its own error counts
            perform(_app(broken), EDIT, refuse, way=Way.WEB, actor="ben", arguments={})
        # A change of a document or a file: the request wrote neither database, and its call
        # does not fail when the entry is refused.
        assert (
            perform(_app(broken), EDIT, lambda: "done", way=Way.WEB, actor=None, arguments={})
            == "done"
        )
        assert broken.kept == 0  # both wait for the end of the request
        once.end(current)
    assert broken.kept == 2
    broken.close()


def _failing_shape(what: str) -> Shape[str]:
    return Shape[str](
        answer_of=lambda result: Answer(int(result), (), b""),
        replayed=lambda answer: str(answer.status),
        failed=lambda result: int(result) >= 500,
        goes_out=lambda _result: True,
        what=what,
    )


def _missing() -> object:
    raise KeyError("nothing")  # an unexpected error of the program


def test_the_entry_of_a_call_that_failed_stays_when_its_request_rolls_back(
    audit: AuditLog,
) -> None:
    def broken_tool() -> None:
        raise AdapterError("tool_failed", tool="rsync")

    def view() -> str:  # as the web answers an adapter's failure: 502, which rolls back
        try:
            perform(_app(audit), EDIT, broken_tool, way=Way.API, actor="ben", arguments={})
        except AdapterError:
            return "502"
        return "200"

    def unexpected() -> str:
        perform(_app(audit), EDIT, _missing, way=Way.CLI, actor=None, arguments={})
        return "200"

    assert run_once(new_key(), view, _failing_shape("POST /api"), development=True) == "502"
    with pytest.raises(KeyError):
        run_once(new_key(), unexpected, _failing_shape("cli edit"), development=True)
    assert [(e.actor, e.exit_code, e.error) for e in audit.latest(10)] == [
        (None, int(ExitCode.UNEXPECTED), None),
        ("ben", int(ExitCode.TOOL), "tool_failed"),
    ]


def test_the_entry_of_a_change_of_the_program_database_survives_an_end_before_it_moved(
    audit: AuditLog,
) -> None:
    from django.db import transaction  # noqa: PLC0415 - Django is set up by the fixture

    with once.scope(), transaction.atomic(using=PROGRAM):  # the process ends after the commit
        once.wrote(PROGRAM, "thing")
        perform(_app(audit), EDIT, lambda: "done", way=Way.WEB, actor="ben", arguments={})
    assert audit.latest(10) == []
    with pytest.raises(RuntimeError), once.scope(), transaction.atomic(using=PROGRAM):
        once.wrote(PROGRAM, "thing")
        perform(_app(audit), EDIT, lambda: "done", way=Way.WEB, actor="cara", arguments={})
        raise RuntimeError  # the change rolls back, and its entry with it
    assert audit.move_staged(older=0) == 1  # any process moves it, the worker's clean-up too
    assert [(e.actor, e.way) for e in audit.latest(10)] == [("ben", Way.WEB)]
    assert audit.move_staged(older=0) == 0
    audit.close()


def test_a_staged_entry_the_core_database_refuses_warns_once_however_often_it_is_tried(
    audit: AuditLog, events: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    from django.db import transaction  # noqa: PLC0415 - Django is set up by the fixture

    with once.scope(), transaction.atomic(using=PROGRAM):
        once.wrote(PROGRAM, "thing")
        perform(_app(audit), EDIT, lambda: "done", way=Way.WEB, actor="ben", arguments={})
    write = audit.write

    def refused(*_args: object, **_kwargs: object) -> None:
        raise DatabaseError("database_failed", detail="database is locked")

    monkeypatch.setattr(audit, "write", refused)
    monkeypatch.setattr(audit_module, "AGAIN_SECONDS", 0)
    for _ in range(3):
        audit.write_kept()
    assert len(_logged(events, Event.AUDIT_FAILED)) == 1  # once in a stretch of refusals
    monkeypatch.setattr(audit, "write", write)
    audit.write_kept()
    assert [e.actor for e in audit.latest(10)] == ["ben"]
    audit.close()


def test_a_staged_entry_that_cannot_be_read_is_logged_and_holds_back_none_behind_it(
    audit: AuditLog, events: pytest.LogCaptureFixture
) -> None:
    from django.db import transaction  # noqa: PLC0415 - Django is set up by the fixture

    from app.platform.answers.models import StagedAudit  # noqa: PLC0415 - Django is set up

    StagedAudit.objects.using(PROGRAM).create(key=1, at=NOW, entry='{"way": "x"}')
    with once.scope(), transaction.atomic(using=PROGRAM):
        once.wrote(PROGRAM, "thing")
        perform(_app(audit), EDIT, lambda: "done", way=Way.WEB, actor="ben", arguments={})
    assert audit.move_staged(older=0) == 1
    (lost,) = _logged(events, Event.AUDIT_LOST)
    assert (lost.entry, lost.detail) == ('{"way": "x"}', "unreadable")  # type: ignore[attr-defined]  # a field the log event adds
    assert [e.actor for e in audit.latest(10)] == ["ben"]
    assert not StagedAudit.objects.using(PROGRAM).exists()
    audit.close()


def test_a_staged_entry_arrives_once_however_often_it_is_moved(audit: AuditLog) -> None:
    from django.db import transaction  # noqa: PLC0415 - Django is set up by the fixture

    entry = audit.entry(
        actor="ben", way=Way.WEB, command="edit_password", arguments={}, exit_code=0
    )
    with transaction.atomic(using=PROGRAM):
        key = audit.stage(entry)
    audit.write(entry, origin=key)  # another process moved it, and ended before removing it
    assert audit.move(key, entry)
    assert audit.move(key, entry)
    assert len(audit.latest(10)) == 1
    audit.close()


def test_an_entry_the_database_refuses_for_itself_holds_back_none_behind_it(
    audit: AuditLog, events: pytest.LogCaptureFixture
) -> None:
    locked = DatabaseError("database_failed", detail="database is locked")
    unknown = audit.entry(
        actor="ann", way=Way.WEB, command="no_such_command", arguments={}, exit_code=0
    )
    known = audit.entry(
        actor="ben", way=Way.WEB, command="edit_password", arguments={}, exit_code=0
    )
    audit.keep(unknown, locked)  # kept while the database refuses everything
    audit.keep(known, locked)
    audit.write_kept()  # the database takes writes again, but never the unknown command
    assert [e.actor for e in audit.latest(10)] == ["ben"]
    assert [r.__dict__["actor"] for r in _logged(events, Event.AUDIT_LOST)] == ["ann"]
    assert audit.kept == 0
    try:
        audit.write(unknown)
    except DatabaseError as refused:
        audit.keep(unknown, refused)  # refused for itself: to the log at once, never kept
    assert audit.kept == 0
    assert len(_logged(events, Event.AUDIT_LOST)) == 2
    audit.close()


def test_the_entry_being_written_is_never_the_one_dropped_beyond_the_most(
    audit: AuditLog, events: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(audit_module, "KEPT_MOST", 2)
    locked = DatabaseError("database_failed", detail="database is locked")
    first, second, third = (
        audit.entry(actor=a, way=Way.CLI, command="edit_password", arguments={}, exit_code=0)
        for a in ("anna", "ben", "cara")
    )
    audit.keep(first, locked)
    audit.keep(second, locked)
    written: list[str | None] = []
    write = audit.write

    def overflowing(entry: audit_module.Unwritten, origin: int | None = None) -> None:
        if entry is first:
            audit.keep(third, locked)  # another thread, while the first is being written
        written.append(entry.actor)
        write(entry, origin)

    monkeypatch.setattr(audit, "write", overflowing)
    audit.write_kept()
    assert written == ["anna", "cara"]
    assert [r.__dict__["actor"] for r in _logged(events, Event.AUDIT_LOST)] == ["ben"]
    audit.close()


def test_audit_failed_warns_again_once_the_entries_were_written(
    audit: AuditLog, events: pytest.LogCaptureFixture
) -> None:
    locked = DatabaseError("database_failed", detail="database is locked")
    for actor in ("anna", "ben"):
        audit.keep(
            audit.entry(
                actor=actor, way=Way.CLI, command="edit_password", arguments={}, exit_code=0
            ),
            locked,
        )
    assert len(_logged(events, Event.AUDIT_FAILED)) == 1  # once in a stretch of refusals
    audit.write_kept()
    audit.keep(
        audit.entry(actor="cara", way=Way.CLI, command="edit_password", arguments={}, exit_code=0),
        locked,
    )
    assert len(_logged(events, Event.AUDIT_FAILED)) == 2  # a new stretch
    audit.close()


def test_kept_entries_are_written_with_their_own_time_once_the_database_takes_them(
    audit: AuditLog, events: pytest.LogCaptureFixture
) -> None:
    entry = audit.entry(
        actor="ben", way=Way.WEB, command="edit_password", arguments={}, exit_code=0
    )
    audit.keep(entry, DatabaseError("database_failed", detail="database is locked"))
    audit.close()  # its last try
    assert audit.kept == 0
    assert [(e.actor, e.at) for e in audit.latest(10)] == [("ben", NOW)]
    assert _logged(events, Event.AUDIT_LOST) == []
