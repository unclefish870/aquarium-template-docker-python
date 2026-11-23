"""The HTTP API from the catalog (UI-18): method, address, arguments and status of each command.

This module knows no Django, so the rules can be tested alone; api.py answers the requests with
it, openapi.py describes the same rules, and the MCP tools take their arguments by them as well
(MCP-01). Every catalog command except the sessions is an
endpoint below `/api/v1/`, named by its verb and object:

- a reading command is `GET`, `del` is `DELETE`, every other changing command `POST`; a
  command that only reads without some of its arguments (`set`) is `GET` as well;
- `GET` and `DELETE` take the arguments in the query, `POST` as a JSON object; a secret argument
  only in the body of a `POST`;
- the arguments have the names of the use case's parameters (`dry_run`, `limit`);
- an error is an `ErrorReport` with the status its exit code or its kind gives.
"""

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

from app.catalog.commands import COMMANDS
from app.catalog.model import MAX_INTEGER, Argument, Command, Kind, asks_first
from app.kernel.errors import (
    AppError,
    ChangedMeanwhileError,
    NotAllowedError,
    NotFoundError,
)
from app.kernel.exit_codes import ExitCode
from app.platform.database import DatabaseBusyError

PREFIX = "/api/v1/"
# Lists in pages: the size of a page when the call names none, and the most it may name.
PAGE_DEFAULT = 100
PAGE_MAXIMUM = 1000
# What a browser reports of the Core Web Vitals (LOG-13): the metrics of the `web-vitals` package
# and its ratings; a fixed list, so that no client adds series of its own to /metrics.
VITALS = ("CLS", "FCP", "INP", "LCP", "TTFB")
RATINGS = ("good", "needs-improvement", "poor")
# At most this many values per call: one page view reports each metric once or a few times.
VITALS_PER_CALL = 20
# The largest value counted: an hour in milliseconds; a layout shift score stays far below it.
VITAL_MAXIMUM = 3_600_000.0
# The arguments of the call itself, besides the command's own.
DRY_RUN = "dry_run"
CONFIRM = "confirm"

_STATUS = {
    ExitCode.UNEXPECTED: HTTPStatus.INTERNAL_SERVER_ERROR,
    ExitCode.USAGE: HTTPStatus.BAD_REQUEST,
    ExitCode.CONFIGURATION: HTTPStatus.INTERNAL_SERVER_ERROR,
    ExitCode.TOOL: HTTPStatus.BAD_GATEWAY,
    ExitCode.INPUT: HTTPStatus.UNPROCESSABLE_CONTENT,
    ExitCode.VERSION: HTTPStatus.CONFLICT,
    ExitCode.BLOCKED: HTTPStatus.CONFLICT,
    ExitCode.ABORTED: HTTPStatus.CONFLICT,
}
# The exit code an answer of the HTTP layer names, when no command ran: a wrong call is a wrong
# invocation, a maintenance or a throttle means "not now".
_EXIT = {
    HTTPStatus.PRECONDITION_FAILED: ExitCode.INPUT,
    HTTPStatus.TOO_MANY_REQUESTS: ExitCode.BLOCKED,
    HTTPStatus.SERVICE_UNAVAILABLE: ExitCode.BLOCKED,
    HTTPStatus.INTERNAL_SERVER_ERROR: ExitCode.UNEXPECTED,
}
# `If-Match`: the version alone, or the whole `ETag` with the mark of the content behind it.
_VERSION = re.compile(r'"(\d{1,18})(?:\.[0-9a-f]{16})?"')


class RequestError(Exception):
    """The request does not fit the command, before its use case runs.

    Args:
        status: The HTTP status.
        message_key: The message below `error.`.
        argument: The argument it is about, if one.
        **params: The values of the message.
    """

    def __init__(
        self,
        status: HTTPStatus,
        message_key: str,
        /,
        argument: str | None = None,
        **params: object,
    ) -> None:
        super().__init__(message_key, params)
        self.status = status
        self.message_key = message_key
        self.argument = argument
        self.params = params


@dataclass(frozen=True, slots=True)
class Call:
    """What a request asks of a command.

    Attributes:
        arguments: The use case's keyword arguments, `dry_run` included where the command has it.
        confirm: The caller confirmed a command that asks first (CLI-07).
    """

    arguments: dict[str, object]
    confirm: bool

    @property
    def dry_run(self) -> bool:
        """Whether the call only shows what would happen."""
        return self.arguments.get(DRY_RUN) is True


def api_commands(commands: tuple[Command, ...]) -> tuple[Command, ...]:
    """The commands that are endpoints: all but the sessions (`serve`, `shell`, `manage`)."""
    return tuple(command for command in commands if not command.session)


def path(command: Command) -> str:
    """The address of a command, for example `/api/v1/dir/job`."""
    return PREFIX + command.verb + (f"/{command.object}" if command.object else "")


def method(command: Command) -> str:
    """The method of a command's full form; a queued command creates a job, so `POST`."""
    if not (command.changes_data or command.deletes_data or command.queued):
        return "GET"
    return "DELETE" if command.verb == "del" else "POST"


def methods(command: Command) -> tuple[str, ...]:
    """Every method a command answers: its own, and `GET` for its reading form."""
    own = method(command)
    return (own, "GET") if command.reads_without and own != "GET" else (own,)


def reading(used: str) -> bool:
    """Whether a request with this method only reads."""
    return used in {"GET", "HEAD"}


def accepted(command: Command, used: str) -> tuple[Argument, ...]:
    """The arguments a request with this method may name.

    The reading form of a command leaves out the arguments that change; `GET` and `DELETE` never
    take a secret one, which would end up in logs and the browser's history (SEC-09).
    """
    found = command.arguments
    if reading(used) and method(command) != "GET":
        found = tuple(a for a in found if a.name not in command.reads_without)
    if used != "POST":
        found = tuple(a for a in found if a.kind is not Kind.SECRET)
    return tuple(a for a in found if a.kind is not Kind.REST)


def parse_call(command: Command, used: str, values: Mapping[str, object]) -> Call:
    """Reads and checks the arguments of a request.

    Args:
        command: The catalog entry.
        used: The request's method.
        values: The query (texts) for `GET` and `DELETE`, the JSON object for `POST`.

    Returns:
        The use case's arguments.

    Raises:
        RequestError: An argument is unknown, missing, of the wrong type or not allowed (400).
    """
    from_query = used != "POST"
    allowed = {a.parameter: a for a in accepted(command, used)}
    own = set(allowed)
    full = not reading(used) or method(command) == "GET"
    if full and command.dry_run:
        own.add(DRY_RUN)
    if full and (command.confirm or command.confirm_target):
        own.add(CONFIRM)
    for name, value in values.items():
        if name not in own:
            raise RequestError(HTTPStatus.BAD_REQUEST, "api_argument_unknown", name, name=name)
        if value is None:  # JSON `null`: an argument not given is left out, as the document says
            raise _invalid(name)
    arguments = {
        name: _value(argument, values.get(name), from_query=from_query)
        for name, argument in allowed.items()
    }
    if command.paged:
        arguments["limit"] = _page_size(arguments.get("limit"))
    flags = {
        name: _value(Argument(name, Kind.FLAG), values.get(name), from_query=from_query)
        for name in (DRY_RUN, CONFIRM)
        if name in own
    }
    if DRY_RUN in flags:
        arguments[DRY_RUN] = flags[DRY_RUN]
    call = Call(arguments, confirm=flags.get(CONFIRM) is True)
    needed = asks_first(command, arguments, COMMANDS)
    if full and needed and not (call.dry_run or call.confirm):
        raise RequestError(HTTPStatus.BAD_REQUEST, "api_confirmation_needed", CONFIRM)
    return call


def argument_schema(command: Command, argument: Argument) -> dict[str, object]:
    """The JSON Schema of one argument, as the OpenAPI document and the MCP tools give it."""
    schemas: dict[Kind, dict[str, object]] = {
        Kind.TEXT: {"type": "string"},
        Kind.PATH: {"type": "string"},
        Kind.CHOICE: {"type": "string", "enum": list(argument.choices)},
        Kind.INTEGER: {"type": "integer", "minimum": 0},
        Kind.FLAG: {"type": "boolean", "default": False},
        Kind.SECRET: {"type": "string", "format": "password", "writeOnly": True},
    }
    schema = dict(schemas[argument.kind])
    if argument.default is not None:
        schema["default"] = argument.default
    if command.paged and argument.name == "limit":
        schema |= {"maximum": PAGE_MAXIMUM, "default": PAGE_DEFAULT}
    return schema


def version_of(header: str | None, command: Command, call: Call, used: str) -> int | None:
    """The version from `If-Match` of a call that changes a versioned record.

    Args:
        header: The `If-Match` header, `None` if missing.
        command: The catalog entry.
        call: The parsed call.
        used: The request's method.

    Returns:
        The version the caller read; `None` where no change of a versioned record is asked for.

    Raises:
        RequestError: The header is missing (428) or is no version this program gave out (412).
    """
    if not command.versioned or reading(used) or call.dry_run:
        return None
    if header is None:
        raise RequestError(HTTPStatus.PRECONDITION_REQUIRED, "api_version_needed")
    match = _VERSION.fullmatch(header.strip())
    if match is None:
        raise RequestError(HTTPStatus.PRECONDITION_FAILED, "api_version_invalid")
    return int(match.group(1))


def etag(version: int, content: bytes) -> str:
    """The `ETag` of a record with a version: the version, then a mark of the answer's content.

    The version says whether the record itself changed; the answer may show more than it, such
    as the values an account inherits from its role, so that `If-None-Match` must see the
    content too and never answers `304` for a change of those. `If-Match` reads the version.
    """
    return f'"{version}.{hashlib.sha256(content).hexdigest()[:16]}"'


def status_of(error: AppError) -> HTTPStatus:
    """The HTTP status of an error a use case raised (UI-18)."""
    if isinstance(error, NotFoundError):
        return HTTPStatus.NOT_FOUND
    if isinstance(error, NotAllowedError):
        return HTTPStatus.FORBIDDEN
    if isinstance(error, ChangedMeanwhileError):
        return HTTPStatus.PRECONDITION_FAILED
    if isinstance(error, DatabaseBusyError):
        return HTTPStatus.SERVICE_UNAVAILABLE  # lost against other writers: send it again
    if error.exit_code is ExitCode.CONFIGURATION and error.caused_by_input:
        return HTTPStatus.BAD_REQUEST  # a setting the call named is unknown or its value invalid
    return _STATUS.get(error.exit_code, HTTPStatus.INTERNAL_SERVER_ERROR)


def exit_code_of(status: HTTPStatus) -> ExitCode:
    """The exit code an error of the HTTP layer names in its `ErrorReport`."""
    return _EXIT.get(status, ExitCode.USAGE)


def _page_size(limit: object) -> int:
    if not isinstance(limit, int):
        return PAGE_DEFAULT
    if limit > PAGE_MAXIMUM:
        raise RequestError(
            HTTPStatus.BAD_REQUEST, "api_limit_too_large", "limit", maximum=PAGE_MAXIMUM
        )
    return limit


def _value(argument: Argument, value: object, *, from_query: bool) -> object:
    """Checks one argument and returns it as the use case takes it."""
    name = argument.parameter
    # An empty value in the query is no value, as a form sends it; a choice has none empty.
    if value is None or (from_query and value == "" and argument.kind is not Kind.CHOICE):
        if argument.required:
            raise RequestError(HTTPStatus.BAD_REQUEST, "api_argument_missing", name, name=name)
        return False if argument.kind is Kind.FLAG else argument.default
    if argument.kind is Kind.FLAG:
        return _flag(name, value, from_query=from_query)
    if argument.kind is Kind.INTEGER:
        return _integer(name, value, from_query=from_query)
    if not isinstance(value, str):
        raise _invalid(name)
    if argument.kind is Kind.CHOICE and value not in argument.choices:
        raise RequestError(
            HTTPStatus.BAD_REQUEST,
            "api_argument_choice",
            name,
            name=name,
            choices=", ".join(argument.choices),
        )
    if argument.kind is Kind.PATH:
        return Path(value)
    return value


def _flag(name: str, value: object, *, from_query: bool) -> bool:
    if from_query and value in {"true", "false"}:
        return value == "true"
    if not from_query and isinstance(value, bool):
        return value
    raise _invalid(name)


def _integer(name: str, value: object, *, from_query: bool) -> int:
    if from_query and isinstance(value, str) and value.isascii() and value.isdecimal():
        value = int(value)
    elif from_query or not isinstance(value, int) or isinstance(value, bool):
        raise _invalid(name)
    if not 0 <= value <= MAX_INTEGER:
        raise _invalid(name)
    return value


def _invalid(name: str) -> RequestError:
    return RequestError(HTTPStatus.BAD_REQUEST, "api_argument_invalid", name, name=name)
