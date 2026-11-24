"""`perform`: every way records its changing commands in the audit log (LOG-14)."""

import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.catalog.model import Argument, Command, Kind, Level
from app.entrypoints.application import Application, perform
from app.kernel.changes import Change
from app.kernel.errors import DomainError
from app.kernel.events import Event
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import LogSettings
from app.platform.audit import AuditEntry, AuditLog, Way
from app.platform.i18n import Translator
from app.platform.log import MASK
from app.platform.secrets import SecretRegistry, SecretsReader
from app.platform.shipped import CommandRow, mirror_catalog
from conftest import logged, settings_with, shipped_definition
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


def test_an_unwritable_audit_log_never_fails_the_command(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    empty_database(tmp_path / "empty.sqlite")  # no tables
    broken = AuditLog(lambda: NOW)
    assert (
        perform(_app(broken), EDIT, lambda: "done", way=Way.CLI, actor=None, arguments={}) == "done"
    )
    assert logged(events, Event.AUDIT_FAILED)["command"] == "edit_password"
    assert events.records[-1].levelno == logging.WARNING
