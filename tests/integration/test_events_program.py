"""Diagnosis through the wired program: `dir event`, `export event`, `type error` (LOG-05, LOG-09).

A real error of the program lands in the event table with its masked traceback; CLI and API read
it back for the roles `operate` and `admin`, never for `read`, and never show a secret value.
"""

import csv
import io
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

# Any (QUA-02): JSON answers.
from typing import TYPE_CHECKING, Any

import pytest

from app.kernel.exit_codes import ExitCode
from app.kernel.requester import TERMINAL
from app.modules.accounts import AccountReport
from app.platform.event_table import EventTable, StoredEvent
from conftest import Run
from web_client import Web, WebFactory

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as Response

type Cli = Callable[..., Run]

SECRET = "hunter2-very-secret"  # a known value the filter must mask


def _get(browser: Web, address: str, **query: str | int) -> Response:
    return browser.client.get(address, query)


def _flush() -> None:
    for handler in logging.getLogger().handlers:
        handler.flush()  # the event table writes in a thread of its own


def _broken(browser: Web, monkeypatch: pytest.MonkeyPatch) -> str:
    """Lets `status` fail with an exception that names a secret; returns the error ID."""
    browser.site.parts.registry.add(SECRET)

    def broken(**_arguments: object) -> object:
        raise RuntimeError(f"the disk with {SECRET} is gone")

    monkeypatch.setitem(browser.site.app.actions, "status", broken)
    failed = _get(browser, "/api/v1/status")
    assert failed.status_code == 500
    monkeypatch.undo()
    _flush()
    error_id: str = failed.json()["error"]["error_id"]
    return error_id


def test_an_error_of_the_program_is_read_back_with_its_masked_traceback(
    web: WebFactory, monkeypatch: pytest.MonkeyPatch, cli: Cli
) -> None:
    browser = web(accounts=("anna", "ben"))
    browser.sign_in("ben")  # the role operate
    error_id = _broken(browser, monkeypatch)
    listed = _get(browser, "/api/v1/dir/event", level="error", since="1h")
    assert listed.status_code == 200
    (entry,) = [e for e in listed.json()["events"] if e["error_id"] == error_id]
    assert entry["level"] in {"error", "critical"}
    assert entry["fields"]["exc_type"] == "RuntimeError"
    assert "traceback" not in entry["fields"]
    shown = _get(browser, "/api/v1/type/error", error_id=error_id.lower())
    assert shown.status_code == 200
    details = shown.json()
    assert details["error_id"] == error_id
    assert details["traceback"].endswith("RuntimeError: the disk with *** is gone")
    by_id = _get(browser, "/api/v1/dir/event", error_id=error_id).json()["events"]
    assert [e["error_id"] for e in by_id] == [error_id]
    terminal = cli("type", "error", error_id)
    assert terminal.code == ExitCode.SUCCESS
    assert "Traceback:" in terminal.stdout
    assert "    RuntimeError: the disk with *** is gone" in terminal.stdout.splitlines()
    exported = cli("export", "event", "--level", "error")
    assert exported.code == ExitCode.SUCCESS
    rows = list(csv.DictReader(io.StringIO(exported.stdout.lstrip("﻿"))))
    assert error_id in [row["error_id"] for row in rows]
    for text in (listed.content.decode(), shown.content.decode(), terminal.stdout, exported.stdout):
        assert SECRET not in text


def test_read_never_sees_the_events_operate_and_admin_do(web: WebFactory) -> None:
    browser = web(accounts=("anna", "ben", "cleo"))
    browser.site.call(
        AccountReport, "edit_user", "cleo", role="read", requester=TERMINAL, confirmed=True
    )
    for name, allowed in (("cleo", False), ("ben", True), ("anna", True)):
        browser.sign_in(name)
        listed = _get(browser, "/api/v1/dir/event")
        unknown = _get(browser, "/api/v1/type/error", error_id="E-FFFF")
        if allowed:
            assert (listed.status_code, unknown.status_code) == (200, 404), name
            assert unknown.json()["error"]["exit_code"] == ExitCode.INPUT
        else:
            assert (listed.status_code, unknown.status_code) == (403, 403), name
        commands = browser.client.get("/api/v1/session").json()["account"]["commands"]
        if commands is not None:  # an administrator's are all
            assert ("dir_event" in commands, "type_error" in commands) == (allowed, allowed)


def test_dir_event_filters_and_pages_through_the_api(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    now = datetime.now(UTC)
    EventTable().add(
        [
            StoredEvent(0, now - timedelta(days=3), "warning", "x_old", None, {"n": 1}),
            StoredEvent(0, now - timedelta(hours=2), "warning", "x_new", None, {"n": 2}),
            StoredEvent(0, now - timedelta(hours=1), "info", "x_new", None, {"n": 3}),
        ]
    )

    def listed(**query: str | int) -> dict[str, Any]:
        answer = _get(browser, "/api/v1/dir/event", **query)
        assert answer.status_code == 200, answer.content
        body: dict[str, Any] = answer.json()
        return body

    first = listed(event="x_new", limit=1)
    assert [e["fields"] for e in first["events"]] == [{"n": 3}]
    second = listed(event="x_new", limit=1, after=first["next"])
    assert ([e["fields"] for e in second["events"]], second["next"]) == ([{"n": 2}], None)
    assert [e["event"] for e in listed(level="warning", since="1d")["events"]] == ["x_new"]
    old = listed(level="warning", until="2d")["events"]
    assert [e["event"] for e in old] == ["x_old"]
    wrong = _get(browser, "/api/v1/dir/event", since="yesterday")
    assert wrong.status_code == 400
    assert "--since" in wrong.json()["error"]["message"]


def test_the_terminal_lists_events_and_refuses_a_wrong_time(cli: Cli) -> None:
    listed = cli("dir", "event", "--json")
    assert listed.code == ExitCode.SUCCESS
    assert json.loads(listed.stdout)["schema_version"] == 1
    wrong = cli("dir", "event", "--until", "soon")
    assert wrong.code == ExitCode.USAGE
    assert "soon is no time for --until" in wrong.stderr
    unknown = cli("type", "error", "E-FFFF")
    assert unknown.code == ExitCode.INPUT
    assert "No error has the ID E-FFFF" in unknown.stderr
