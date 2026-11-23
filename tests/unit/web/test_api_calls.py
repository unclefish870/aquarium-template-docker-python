"""Methods, arguments and statuses of the HTTP API, from the catalog (UI-18)."""

from http import HTTPStatus
from pathlib import Path  # aquarium:block example

import pytest

from app.catalog.commands import (
    COMMANDS,
    DEL_USER,
    DIR_FILE,  # aquarium:block example
    DIR_JOB,
    EDIT_PASSWORD,
    RESTORE,
    SET,
    STATUS,
)
from app.catalog.model import Command, Kind
from app.entrypoints.web.api_calls import (
    PAGE_DEFAULT,
    RequestError,
    accepted,
    api_commands,
    etag,
    exit_code_of,
    method,
    methods,
    parse_call,
    path,
    status_of,
    version_of,
)
from app.kernel.errors import (
    AdapterError,
    AppError,
    BlockedError,
    ChangedMeanwhileError,
    ConfigError,
    DomainError,
    InvocationError,
    NotAllowedError,
    NotFoundError,
    SettingsError,
    UnsupportedVersionError,
)
from app.kernel.exit_codes import ExitCode


def _refused(command: Command, used: str, values: dict[str, object]) -> RequestError:
    with pytest.raises(RequestError) as refused:
        parse_call(command, used, values)
    return refused.value


def test_every_command_but_the_sessions_is_an_endpoint() -> None:
    names = {command.name for command in COMMANDS} - {c.name for c in api_commands(COMMANDS)}
    sessions = {"serve", "shell", "manage"}
    sessions.add("mcp")  # aquarium:block external-access
    assert names == sessions
    assert path(DIR_JOB) == "/api/v1/dir/job"
    assert path(STATUS) == "/api/v1/status"


@pytest.mark.parametrize("command", api_commands(COMMANDS), ids=lambda command: command.key)
def test_reading_is_get_del_is_delete_and_every_other_change_post(command: Command) -> None:
    if not (command.changes_data or command.deletes_data or command.queued):
        assert method(command) == "GET"
    elif command.verb == "del":
        assert method(command) == "DELETE"
    else:
        assert method(command) == "POST"  # a queued command creates a job, also `verify`


@pytest.mark.parametrize("command", api_commands(COMMANDS), ids=lambda command: command.key)
def test_only_the_reading_verbs_answer_get(command: Command) -> None:
    """A `GET` needs no CSRF token: a command that starts or changes anything must never be one."""
    reading = command.verb in {"dir", "type", "status", "health"}
    assert (method(command) == "GET") is reading


def test_set_reads_with_get_without_value_and_reset() -> None:
    assert methods(SET) == ("POST", "GET")
    assert {a.name for a in accepted(SET, "GET")} == {"key", "user", "role"}
    assert {a.name for a in accepted(SET, "POST")} == {"key", "value", "reset", "user", "role"}


def test_a_secret_is_taken_only_in_the_body_of_a_post() -> None:
    assert any(a.kind is Kind.SECRET for a in accepted(EDIT_PASSWORD, "POST"))
    assert not any(a.kind is Kind.SECRET for a in accepted(EDIT_PASSWORD, "GET"))


def test_query_values_are_converted_by_their_kind() -> None:
    call = parse_call(DIR_JOB, "GET", {"status": "failed", "reverse": "true", "limit": "5"})
    assert call.arguments == {
        "status": "failed",
        "schedule": None,
        "reverse": True,
        "limit": 5,
        "after": None,
        "ended_after": None,
        "ended_before": None,
    }


def test_a_list_gets_the_default_page_size() -> None:
    assert parse_call(DIR_JOB, "GET", {}).arguments["limit"] == PAGE_DEFAULT


def test_json_values_must_have_their_json_type() -> None:
    assert _refused(SET, "POST", {"key": 3}).argument == "key"
    call = parse_call(SET, "POST", {"key": "log.level", "reset": True, "dry_run": True})
    assert call.arguments == {
        "key": "log.level",
        "value": None,
        "reset": True,
        "user": None,
        "role": None,
        "dry_run": True,
    }
    assert call.dry_run


@pytest.mark.parametrize(
    ("values", "key", "argument"),
    [
        ({"colour": "red"}, "api_argument_unknown", "colour"),
        ({"limit": "-1"}, "api_argument_invalid", "limit"),
        ({"limit": "1001"}, "api_limit_too_large", "limit"),
        ({"reverse": "yes"}, "api_argument_invalid", "reverse"),
        ({"status": "asleep"}, "api_argument_choice", "status"),
        ({"status": ""}, "api_argument_choice", "status"),  # an empty choice is none of them
        ({"dry_run": "true"}, "api_argument_unknown", "dry_run"),
    ],
)
def test_a_wrong_argument_is_named(values: dict[str, object], key: str, argument: str) -> None:
    refused = _refused(DIR_JOB, "GET", values)
    assert (refused.status, refused.message_key, refused.argument) == (400, key, argument)


def test_an_empty_text_in_the_query_is_no_value() -> None:
    assert parse_call(DIR_JOB, "GET", {"schedule": "", "limit": ""}).arguments["schedule"] is None


@pytest.mark.parametrize("name", ["key", "user", "dry_run"])
def test_null_in_the_body_is_refused_an_argument_not_given_is_left_out(name: str) -> None:
    refused = _refused(SET, "POST", {"key": "log.level", name: None})
    assert (refused.message_key, refused.argument) == ("api_argument_invalid", name)


def test_a_required_argument_must_be_given() -> None:
    refused = _refused(DEL_USER, "DELETE", {"dry_run": "true"})
    assert (refused.message_key, refused.argument) == ("api_argument_missing", "name")


def test_a_command_that_asks_first_needs_dry_run_or_confirm() -> None:
    refused = _refused(RESTORE, "POST", {"name": "x.tar.gz"})
    assert (refused.message_key, refused.argument) == ("api_confirmation_needed", "confirm")
    assert parse_call(RESTORE, "POST", {"name": "x.tar.gz", "confirm": True}).confirm
    preview = parse_call(DEL_USER, "DELETE", {"name": "anna", "dry_run": "true"})
    assert preview.arguments == {"name": "anna", "dry_run": True}
    assert parse_call(RESTORE, "POST", {"name": "x", "dry_run": True}).arguments["name"] == "x"


# aquarium:begin block example
def test_paths_become_paths() -> None:
    assert parse_call(DIR_FILE, "GET", {"path": "/data"}).arguments["path"] == Path("/data")


# aquarium:end block example


def test_a_change_of_a_versioned_record_needs_if_match() -> None:
    change = parse_call(SET, "POST", {"key": "log.level", "value": "debug"})
    assert version_of('"7"', SET, change, "POST") == 7
    assert version_of(None, SET, parse_call(SET, "GET", {}), "GET") is None
    dry = parse_call(SET, "POST", {"key": "log.level", "value": "debug", "dry_run": True})
    assert version_of(None, SET, dry, "POST") is None
    with pytest.raises(RequestError) as missing:
        version_of(None, SET, change, "POST")
    assert missing.value.status == HTTPStatus.PRECONDITION_REQUIRED
    for header in ('W/"7"', "7", '"x"', "*", '"7.abc"', '"7.0123456789ABCDEF"'):
        with pytest.raises(RequestError) as invalid:
            version_of(header, SET, change, "POST")
        assert invalid.value.status == HTTPStatus.PRECONDITION_FAILED
    tag = etag(7, b'{"version": 7}')
    assert tag.startswith('"7.') and len(tag) == len('"7.0123456789abcdef"')
    assert version_of(tag, SET, change, "POST") == 7  # the whole ETag, or the version alone
    # The same version with other content, such as a value inherited from the role: another tag.
    assert etag(7, b'{"version": 7, "x": 1}') != tag


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (NotFoundError("x"), 404),
        (NotAllowedError("x"), 403),
        (ChangedMeanwhileError("x"), 412),
        (DomainError("x"), 422),
        (InvocationError("x"), 400),
        (SettingsError("x"), 400),
        (ConfigError("x"), 500),
        (AdapterError("x"), 502),
        (UnsupportedVersionError("x"), 409),
        (BlockedError("x"), 409),
    ],
)
def test_an_error_has_the_status_of_its_kind_or_exit_code(error: AppError, status: int) -> None:
    assert status_of(error) == status


def test_an_answer_of_the_http_layer_names_an_exit_code() -> None:
    assert exit_code_of(HTTPStatus.UNAUTHORIZED) is ExitCode.USAGE
    assert exit_code_of(HTTPStatus.TOO_MANY_REQUESTS) is ExitCode.BLOCKED
    assert exit_code_of(HTTPStatus.SERVICE_UNAVAILABLE) is ExitCode.BLOCKED
    assert exit_code_of(HTTPStatus.INTERNAL_SERVER_ERROR) is ExitCode.UNEXPECTED
