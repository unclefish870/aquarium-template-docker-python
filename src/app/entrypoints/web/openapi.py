"""The OpenAPI document of the HTTP API, generated from the catalog (UI-18).

One catalog entry gives the endpoint, its parameters or body, its result and its errors; the
endpoints that are no command (confirmation, events, texts, this document) are described here
next to them. The document is served at `/api/openapi.json` behind the login and kept in the
repository as `docs/openapi.json`, where a structural test compares it (drift). Its texts are
English: the API is code, like the CLI's names.

Every operation carries `x-aquarium` with what the catalog knows beyond OpenAPI (level,
confirmation, version, pages); the generator of the browser's types reads it.
"""

from http import HTTPStatus

from app.catalog.model import Argument, Command, ErrorOutput, ErrorReport, Kind, Level
from app.catalog.schema import JsonSchema, json_schema, object_schema
from app.entrypoints.web.api_calls import (
    CONFIRM,
    DRY_RUN,
    PAGE_DEFAULT,
    PAGE_MAXIMUM,
    accepted,
    api_commands,
    method,
    methods,
    path,
)
from app.kernel.exit_codes import ExitCode
from app.kernel.program import ProgramInfo
from app.modules.accounts import Theme
from app.modules.jobs import JobSummary
from app.platform.i18n import ENGLISH, Translator

OPENAPI_VERSION = "3.1.0"
DOCUMENT_PATH = "/api/openapi.json"
CONFIRMATION_PATH = "/api/v1/confirmation"
EVENTS_PATH = "/api/v1/events"
TEXTS_PATH = "/api/v1/texts"
SESSION_PATH = "/api/v1/session"
JOBS_PATH = "/api/v1/jobs/{job}"
# The endpoints that are no command; no command may take their addresses.
EXTRA_PATHS = (
    DOCUMENT_PATH,
    CONFIRMATION_PATH,
    EVENTS_PATH,
    TEXTS_PATH,
    SESSION_PATH,
    JOBS_PATH,
)

_ERROR = {"$ref": "#/components/schemas/ErrorOutput"}
_JSON = "application/json"
# What each status means, for the description of the answer.
_MEANING = {
    HTTPStatus.BAD_REQUEST: "The call does not fit the command (exit code 2), or a setting it "
    "names is unknown or invalid.",
    HTTPStatus.UNAUTHORIZED: "Not signed in.",
    HTTPStatus.FORBIDDEN: "Not allowed: an administrator command, another account's record, or "
    "a fresh password confirmation is needed (`/api/v1/confirmation`).",
    HTTPStatus.NOT_FOUND: "The object the call names does not exist.",
    HTTPStatus.CONFLICT: "The command cannot run now, or the data is from a newer version "
    "(exit codes 6, 7, 130).",
    HTTPStatus.PRECONDITION_FAILED: "The record changed since it was read: `If-Match` names an "
    "older version.",
    HTTPStatus.UNPROCESSABLE_CONTENT: "The input is refused by a rule of the program "
    "(exit code 5).",
    HTTPStatus.PRECONDITION_REQUIRED: "`If-Match` with the version of the record is missing.",
    HTTPStatus.TOO_MANY_REQUESTS: "Too many calls of this command; `Retry-After` says when to try "
    "again.",
    HTTPStatus.INTERNAL_SERVER_ERROR: "An unexpected error; `error_id` names it in the log.",
    HTTPStatus.BAD_GATEWAY: "An external tool or another system boundary failed (exit code 4).",
    HTTPStatus.SERVICE_UNAVAILABLE: "A restore runs; `Retry-After` says when to try again.",
}


def document(program: ProgramInfo, commands: tuple[Command, ...], t: Translator) -> JsonSchema:
    """Returns the OpenAPI document of the program.

    Args:
        program: Name and version.
        commands: The catalog.
        t: The texts; the document uses their English version.

    Returns:
        The document as JSON.

    Raises:
        ValueError: Two result types share a name, or a command takes the address of an
            endpoint that is no command.
    """
    english = t.with_language(ENGLISH)
    schemas: dict[str, JsonSchema] = {"ErrorOutput": json_schema(ErrorOutput)}
    paths: dict[str, dict[str, JsonSchema]] = {}
    for command in api_commands(commands):
        address = path(command)
        if address in EXTRA_PATHS:
            raise ValueError(f"{command.name} takes the address {address}")
        operations = paths.setdefault(address, {})
        if command.result is not None:
            _add_schema(schemas, command.result.__name__, json_schema(command.result))
        for used in methods(command):
            operations[used.lower()] = _operation(command, used, english)
    paths |= _extra_paths()
    schemas |= _extra_schemas()
    return {
        "openapi": OPENAPI_VERSION,
        "info": {
            "title": program.name,
            "version": program.version,
            "description": f"The HTTP API of {program.name}: every command of its catalog. "
            "Sign in at `/login` first; changing calls send the CSRF token of the cookie "
            f"`{program.name}_csrf` as `X-CSRFToken`.",
        },
        "paths": dict(sorted(paths.items())),
        "components": {
            "schemas": dict(sorted(schemas.items())),
            "securitySchemes": {
                "session": {"type": "apiKey", "in": "cookie", "name": f"{program.name}_session"},
                "csrf": {"type": "apiKey", "in": "header", "name": "X-CSRFToken"},
            },
        },
        "security": [{"session": []}],
    }


def _operation(command: Command, used: str, t: Translator) -> JsonSchema:
    key = command.key
    full = used == method(command)
    operation: JsonSchema = {
        "operationId": key if full else f"{key}_read",
        "summary": t.text(f"command.{key}.summary"),
        "description": t.text(f"command.{key}.description"),
        "tags": [command.object or command.verb],
    }
    arguments = accepted(command, used)
    extra = []
    if full and command.dry_run:
        extra.append(_flag(DRY_RUN, "Only show what would happen; change nothing."))
    if full and command.confirm:
        extra.append(_flag(CONFIRM, "Carry out a command that asks first (CLI-07)."))
    elif full and command.confirm_target:
        extra.append(
            _flag(
                CONFIRM,
                f"Needed when the command line in `{command.confirm_target}` deletes data; "
                "`dry_run` shows its preview first.",
            )
        )
    if used == "POST":
        operation["requestBody"] = _body(command, arguments, extra, t)
    else:
        parameters = [_parameter(command, argument, t) for argument in arguments]
        operation["parameters"] = parameters + [{**flag, "in": "query"} for flag in extra]
    if full and command.versioned:
        operation.setdefault("parameters", []).append(
            {
                "name": "If-Match",
                "in": "header",
                "required": False,
                "description": "The version of the record as its `ETag` gave it; needed unless "
                "`dry_run`.",
                "schema": {"type": "string"},
            }
        )
    operation["responses"] = _responses(command, full=full)
    operation["x-aquarium"] = {
        "command": command.name,
        "level": command.level.value,
        "changes_data": command.changes_data and full,
        "deletes_data": command.deletes_data and full,
        "confirm": command.confirm and full,
        "confirm_target": command.confirm_target if full else None,
        "reauthenticate": command.reauthenticate and full,
        "versioned": command.versioned,
        "paged": command.paged,
        "calls_per_minute": command.calls_per_minute,
        "queued": command.queued and full,
        "exit_codes": [code.value for code in command.exit_codes],
    }
    if not full or not (command.changes_data or command.deletes_data or command.queued):
        operation["security"] = [{"session": []}]
    else:
        operation["security"] = [{"session": [], "csrf": []}]
    return operation


def _parameter(command: Command, argument: Argument, t: Translator) -> JsonSchema:
    return {
        "name": argument.parameter,
        "in": "query",
        "required": argument.required,
        "description": t.text(f"command.{command.key}.arguments.{argument.name}"),
        "schema": _argument_schema(command, argument),
    }


def _body(
    command: Command, arguments: tuple[Argument, ...], extra: list[JsonSchema], t: Translator
) -> JsonSchema:
    properties: dict[str, JsonSchema] = {}
    for argument in arguments:
        schema = _argument_schema(command, argument)
        schema["description"] = t.text(f"command.{command.key}.arguments.{argument.name}")
        properties[argument.parameter] = schema
    for flag in extra:
        properties[flag["name"]] = {**flag["schema"], "description": flag["description"]}
    body: JsonSchema = {"type": "object", "properties": properties, "additionalProperties": False}
    required = [a.parameter for a in arguments if a.required]
    if required:
        body["required"] = required
    return {"required": bool(required), "content": {_JSON: {"schema": body}}}


def _argument_schema(command: Command, argument: Argument) -> JsonSchema:
    schemas: dict[Kind, JsonSchema] = {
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


def _flag(name: str, description: str) -> JsonSchema:
    return {
        "name": name,
        "required": False,
        "description": description,
        "schema": {"type": "boolean", "default": False},
    }


def _responses(command: Command, *, full: bool) -> JsonSchema:
    result = command.result.__name__ if command.result else None
    queued = full and command.queued
    ok: JsonSchema = {"description": "The result, as `--json` writes it."}
    if queued:
        ok["description"] = "The result of the dry run, as `--json` writes it."
    if result is not None:
        ok["content"] = {_JSON: {"schema": {"$ref": f"#/components/schemas/{result}"}}}
    if command.versioned:
        ok["headers"] = {
            "ETag": {"description": "The version of the record.", "schema": {"type": "string"}}
        }
    responses: JsonSchema = {"200": ok} if not queued or command.dry_run else {}
    if queued:
        responses["202"] = {
            "description": "The command runs as a job (DAT-10); `Location` names it, "
            f"`GET {JOBS_PATH}` tells its state and, once it ended, its result.",
            "headers": {"Location": {"description": "The job.", "schema": {"type": "string"}}},
            "content": {_JSON: {"schema": {"$ref": "#/components/schemas/JobQueued"}}},
        }
    if not full or method(command) == "GET":
        responses["304"] = {"description": "Unchanged since the `ETag` of `If-None-Match`."}
    for status in sorted(_errors(command, full=full)):
        responses[str(status.value)] = {
            "description": _MEANING[status],
            "content": {_JSON: {"schema": _ERROR}},
        }
    return responses


def _errors(command: Command, *, full: bool) -> set[HTTPStatus]:
    found = {
        HTTPStatus.BAD_REQUEST,
        HTTPStatus.UNAUTHORIZED,
        HTTPStatus.INTERNAL_SERVER_ERROR,
        HTTPStatus.SERVICE_UNAVAILABLE,
    }
    codes = set(command.exit_codes)
    if command.level is Level.ADMIN or command.requester or (full and command.reauthenticate):
        found.add(HTTPStatus.FORBIDDEN)
    if ExitCode.INPUT in codes:
        found |= {HTTPStatus.UNPROCESSABLE_CONTENT, HTTPStatus.NOT_FOUND}
    if ExitCode.TOOL in codes:
        found.add(HTTPStatus.BAD_GATEWAY)
    if codes & {ExitCode.VERSION, ExitCode.BLOCKED, ExitCode.ABORTED}:
        found.add(HTTPStatus.CONFLICT)
    if full and command.versioned:
        found |= {HTTPStatus.PRECONDITION_FAILED, HTTPStatus.PRECONDITION_REQUIRED}
    if command.calls_per_minute is not None:
        found.add(HTTPStatus.TOO_MANY_REQUESTS)
    return found


def _add_schema(schemas: dict[str, JsonSchema], name: str, schema: JsonSchema) -> None:
    if name in schemas and schemas[name] != schema:
        raise ValueError(f"two result types are named {name}")
    schemas[name] = schema


def _extra_schemas() -> dict[str, JsonSchema]:
    scalar = {"type": ["string", "number", "integer", "boolean", "null"]}
    event = {
        "type": "object",
        "properties": {
            "id": {"type": "integer"},
            "at": {"type": "string", "format": "date-time"},
            "level": {
                "type": "string",
                "enum": ["debug", "info", "warning", "error", "critical"],
            },
            "event": {"type": "string"},
            "error_id": {"type": ["string", "null"]},
            "fields": {"type": "object", "additionalProperties": scalar},
        },
        "required": ["id", "at", "level", "event", "error_id", "fields"],
        "additionalProperties": False,
    }
    error = object_schema(ErrorReport)
    return {
        "JobQueued": {
            "type": "object",
            "properties": {"schema_version": {"type": "integer"}, "job": {"type": "integer"}},
            "required": ["schema_version", "job"],
            "additionalProperties": False,
        },
        "JobStatus": {
            "type": "object",
            "properties": {
                "schema_version": {"type": "integer"},
                "job": object_schema(JobSummary),
                "result": {
                    "description": "The command's result as `--json` writes it, once the job "
                    "ended with one; else `null`.",
                },
                "error": {"anyOf": [error, {"type": "null"}]},
            },
            "required": ["schema_version", "job", "result", "error"],
            "additionalProperties": False,
        },
        "EventList": {
            "type": "object",
            "properties": {
                "schema_version": {"type": "integer"},
                "events": {"type": "array", "items": event},
                "last": {"type": "integer"},
            },
            "required": ["schema_version", "events", "last"],
            "additionalProperties": False,
        },
        "Texts": {
            "type": "object",
            "properties": {
                "schema_version": {"type": "integer"},
                "language": {"type": "string"},
                "texts": {"type": "object", "additionalProperties": {"type": "string"}},
            },
            "required": ["schema_version", "language", "texts"],
            "additionalProperties": False,
        },
        "Session": {
            "type": "object",
            "properties": {
                "schema_version": {"type": "integer"},
                "account": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "admin": {"type": "boolean"},
                        "theme": {"type": "string", "enum": [theme.value for theme in Theme]},
                    },
                    "required": ["name", "admin", "theme"],
                    "additionalProperties": False,
                },
                "program": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}, "version": {"type": "string"}},
                    "required": ["name", "version"],
                    "additionalProperties": False,
                },
                "development": {"type": "boolean"},
            },
            "required": ["schema_version", "account", "program", "development"],
            "additionalProperties": False,
        },
    }


def _answer(status: HTTPStatus) -> JsonSchema:
    return {"description": _MEANING[status], "content": {_JSON: {"schema": _ERROR}}}


def _ok(schema: str | None, description: str) -> JsonSchema:
    if schema is None:
        return {"description": description, "content": {_JSON: {"schema": {"type": "object"}}}}
    ref = {"$ref": f"#/components/schemas/{schema}"}
    return {"description": description, "content": {_JSON: {"schema": ref}}}


def _extra_paths() -> dict[str, dict[str, JsonSchema]]:
    unchanged = {"description": "Unchanged since the `ETag` of `If-None-Match`."}
    common = {
        "401": _answer(HTTPStatus.UNAUTHORIZED),
        "503": _answer(HTTPStatus.SERVICE_UNAVAILABLE),
    }
    count: JsonSchema = {"type": "integer", "minimum": 0}
    return {
        CONFIRMATION_PATH: {
            "post": {
                "operationId": "confirmation",
                "summary": "confirm the own password",
                "description": "Confirms the signed-in account's own password; commands marked "
                "`reauthenticate` then run for five minutes in this session. Wrong "
                "passwords count in the sign-in throttle.",
                "tags": ["session"],
                "requestBody": {
                    "required": True,
                    "content": {
                        _JSON: {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "password": {
                                        "type": "string",
                                        "format": "password",
                                        "writeOnly": True,
                                    }
                                },
                                "required": ["password"],
                                "additionalProperties": False,
                            }
                        }
                    },
                },
                "responses": {
                    "204": {"description": "Confirmed."},
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    "403": {
                        "description": "The password is wrong.",
                        "content": {_JSON: {"schema": _ERROR}},
                    },
                    "429": _answer(HTTPStatus.TOO_MANY_REQUESTS),
                    **common,
                },
                "security": [{"session": [], "csrf": []}],
            }
        },
        EVENTS_PATH: {
            "get": {
                "operationId": "events",
                "summary": "events for polling",
                "description": "The event table (LOG-09), oldest first: the newest `limit` "
                "entries, or those after `after`. Pass `last` as `after` of the next call. "
                "Administrators only.",
                "tags": ["session"],
                "parameters": [
                    {
                        "name": "after",
                        "in": "query",
                        "required": False,
                        "description": "Only events with a higher ID.",
                        "schema": count,
                    },
                    {
                        "name": "limit",
                        "in": "query",
                        "required": False,
                        "description": "At most this many.",
                        "schema": {**count, "maximum": PAGE_MAXIMUM, "default": PAGE_DEFAULT},
                    },
                ],
                "responses": {
                    "200": _ok("EventList", "The events."),
                    "304": unchanged,
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    "403": _answer(HTTPStatus.FORBIDDEN),
                    **common,
                },
            }
        },
        JOBS_PATH: {
            "get": {
                "operationId": "job",
                "summary": "a job and its result",
                "description": "The state of a job (DAT-10); once it ended, the result of its "
                "command or why it failed. Poll it after a `202` with `If-None-Match`.",
                "tags": ["job"],
                "parameters": [
                    {
                        "name": "job",
                        "in": "path",
                        "required": True,
                        "description": "The job number.",
                        "schema": count,
                    }
                ],
                "responses": {
                    "200": _ok("JobStatus", "The job."),
                    "304": unchanged,
                    "404": _answer(HTTPStatus.NOT_FOUND),
                    **common,
                },
            }
        },
        TEXTS_PATH: {
            "get": {
                "operationId": "texts",
                "summary": "the texts of the interface",
                "description": "Every text of the interface's language with its placeholders "
                "(UI-15).",
                "tags": ["session"],
                "responses": {"200": _ok("Texts", "The texts."), "304": unchanged, **common},
            }
        },
        SESSION_PATH: {
            "get": {
                "operationId": "session",
                "summary": "the signed-in account and the program",
                "description": "Who is signed in and with which role, the program's name and "
                "version, and whether it runs in development mode; the Vue app reads it at its "
                "start (UI-05).",
                "tags": ["session"],
                "responses": {"200": _ok("Session", "The session."), "304": unchanged, **common},
            }
        },
        DOCUMENT_PATH: {
            "get": {
                "operationId": "openapi",
                "summary": "this document",
                "description": "The OpenAPI document of the program.",
                "tags": ["session"],
                "responses": {"200": _ok(None, "The document."), "304": unchanged, **common},
            }
        },
    }
