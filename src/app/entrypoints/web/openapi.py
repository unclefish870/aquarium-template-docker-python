"""The OpenAPI document of the HTTP API, generated from the catalog (UI-18).

One catalog entry gives the endpoint, its parameters or body, its result and its errors; the
endpoints that are no command (confirmation, events, texts, this document) are described here
next to them. The document is served at `/api/openapi.json` behind the login and kept in the
repository as `docs/openapi.json`, where a structural test compares it (drift). Its texts are
English: the API is code, like the CLI's names.

Every operation carries `x-aquarium` with what the catalog knows beyond OpenAPI (level,
confirmation, version, pages); the generator of the browser's types reads it. With the block
`external-access` every operation also says there whether an access from outside may call it
(`outside`), and names the bearer token and OAuth 2 among its security (UI-18).
"""

import typing
from http import HTTPStatus

from app.catalog.model import Argument, Command, ErrorOutput, ErrorReport, Kind, Level
from app.catalog.rights import reachable_from_outside  # aquarium:block external-access
from app.catalog.schema import JsonSchema, json_schema, object_schema
from app.entrypoints.web import browser_errors
from app.entrypoints.web.api_calls import (
    CONFIRM,
    DRY_RUN,
    PAGE_DEFAULT,
    PAGE_MAXIMUM,
    RATINGS,
    VITAL_MAXIMUM,
    VITALS,
    VITALS_PER_CALL,
    accepted,
    api_commands,
    argument_schema,
    method,
    methods,
    path,
)
from app.kernel.exit_codes import ExitCode
from app.kernel.program import ProgramInfo
from app.kernel.settings import Language
from app.modules.accounts import SignOut, Theme
from app.modules.jobs import JobOutput, JobSummary
from app.modules.system import ActivityList
from app.platform.i18n import ENGLISH, Translator
from app.platform.settings_definition import DefinitionForm

OPENAPI_VERSION = "3.1.0"
DOCUMENT_PATH = "/api/openapi.json"
CONFIRMATION_PATH = "/api/v1/confirmation"
EVENTS_PATH = "/api/v1/events"
TEXTS_PATH = "/api/v1/texts"
SESSION_PATH = "/api/v1/session"
JOBS_PATH = "/api/v1/jobs/{job}"
OUTPUT_PATH = "/api/v1/jobs/{job}/output"
ACTIVITY_PATH = "/api/v1/activity"
DEFINITION_PATH = "/api/v1/settings/definition"
VITALS_PATH = "/api/v1/vitals"
ERRORS_PATH = "/api/v1/errors"
ABOUT_PATH = "/api/v1/about"
# Only in development mode (UI-12); elsewhere 404.
WORKBENCH_PATH = "/api/v1/workbench"
# The sign-in islands' calls (UI-03), without a session.
SIGN_IN_PATH = "/api/v1/sign-in"
SIGN_IN_CODE_PATH = "/api/v1/sign-in/code"  # aquarium:block two-factor
SIGN_IN_ENROLL_PATH = "/api/v1/sign-in/enroll"  # aquarium:block two-factor
SETUP_PATH = "/api/v1/setup"
SETUP_CODE_PATH = "/api/v1/setup/code"
SETUP_CHECK_PATH = "/api/v1/setup/check"
SETUP_RESTORE_PATH = "/api/v1/setup/restore"
SETUP_PREVIEW_PATH = "/api/v1/setup/preview"
SETUP_RESTORED_PATH = "/api/v1/setup/restore/{job}"
# Uploads and downloads (module `transfer`); the tus protocol, not JSON, except the result.
UPLOADS_PATH = "/api/v1/uploads"
UPLOAD_PATH = "/api/v1/uploads/{upload}"
SETUP_UPLOADS_PATH = "/api/v1/setup/uploads"
SETUP_UPLOAD_PATH = "/api/v1/setup/uploads/{upload}"
DOWNLOAD_PATH = "/api/v1/downloads/{purpose}/{key}"
# The type of every piece of an upload (tus 1.0.0).
PIECE_TYPE = "application/offset+octet-stream"
# 507: the volume of the upload has no room for it.
_NO_ROOM = HTTPStatus(507)
# The endpoints that are no command; no command may take their addresses.
EXTRA_PATHS = (
    DOCUMENT_PATH,
    CONFIRMATION_PATH,
    EVENTS_PATH,
    TEXTS_PATH,
    SESSION_PATH,
    JOBS_PATH,
    OUTPUT_PATH,
    ACTIVITY_PATH,
    DEFINITION_PATH,
    VITALS_PATH,
    ERRORS_PATH,
    ABOUT_PATH,
    WORKBENCH_PATH,
    SIGN_IN_PATH,
    SIGN_IN_CODE_PATH,  # aquarium:block two-factor
    SIGN_IN_ENROLL_PATH,  # aquarium:block two-factor
    SETUP_PATH,
    SETUP_CODE_PATH,
    SETUP_CHECK_PATH,
    SETUP_RESTORE_PATH,
    SETUP_PREVIEW_PATH,
    SETUP_RESTORED_PATH,
    UPLOADS_PATH,
    UPLOAD_PATH,
    SETUP_UPLOADS_PATH,
    SETUP_UPLOAD_PATH,
    DOWNLOAD_PATH,
)

# aquarium:begin block external-access
# Where an OAuth client gets its token by its client credentials (django-oauth-toolkit, UI-18).
CLIENT_CREDENTIALS_PATH = "/o/token/"
# Where a user allows an MCP client, which then gets its token at the same `/o/token/` (MCP-05).
AUTHORIZATION_PATH = "/o/authorize/"
# The endpoints that are no command an access from outside reaches (outside/door.py, which names
# them by their views): its jobs, the downloads its role opens, and what a client needs to read the
# answers. Every other one stays the browser's.
OUTSIDE_PATHS = (
    JOBS_PATH,
    OUTPUT_PATH,
    SESSION_PATH,
    TEXTS_PATH,
    ABOUT_PATH,
    DEFINITION_PATH,
    DOWNLOAD_PATH,
    DOCUMENT_PATH,
)
# The fixed roles an access may have, its OAuth scope; a custom role is its name (UI-18).
_SCOPES = {
    "read": "The commands of the level `read`.",
    "operate": "The commands of the levels `read` and `operate`.",
}
# aquarium:end block external-access
# The header of a 401 and its values (middleware.signed_out_reason).
SIGNED_OUT_HEADER = "X-Aquarium-Signed-Out"
SIGN_OUT_REASONS = ("signed-out", "expired", *(reason.value for reason in SignOut))
_ERROR = {"$ref": "#/components/schemas/ErrorOutput"}
_JSON = "application/json"
# What each status means, for the description of the answer.
_MEANING = {
    HTTPStatus.BAD_REQUEST: "The call does not fit the command (exit code 2), or a setting it "
    "names is unknown or invalid.",
    HTTPStatus.UNAUTHORIZED: "Not signed in.",
    HTTPStatus.FORBIDDEN: "Not allowed: a command the role does not grant, another account's "
    "record, or a fresh password confirmation is needed (`/api/v1/confirmation`).",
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

# Why a call that needs the CSRF token is refused without it (views.csrf_failure).
_CSRF_REFUSED = "The CSRF token of the cookie is missing or wrong."

_LANGUAGES = typing.get_args(Language.__value__)


def document(program: ProgramInfo, commands: tuple[Command, ...], t: Translator) -> JsonSchema:
    """Returns the OpenAPI document of the program.

    Args:
        program: Name and version.
        commands: The catalog.
        t: The texts; the document uses their English version.

    Returns:
        The document as JSON.

    Raises:
        ValueError: Two result types share a name, a command takes the address of an endpoint
            that is no command, or such an endpoint reuses the name of a result type.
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
    paths |= _extra_paths() | _sign_in_paths() | _transfer_paths()
    extra = _extra_schemas() | _sign_in_schemas() | _transfer_schemas()
    if clash := sorted(schemas.keys() & extra.keys()):
        raise ValueError(f"an endpoint that is no command reuses the name {clash[0]}")
    schemas |= extra
    _refused_without_csrf(paths)
    description = (
        f"The HTTP API of {program.name}: every command of its catalog. Sign in at `/login` "
        f"first; changing calls send the CSRF token of the cookie `{program.name}_csrf` as "
        "`X-CSRFToken`."
    )
    schemes: dict[str, JsonSchema] = {
        "session": {"type": "apiKey", "in": "cookie", "name": f"{program.name}_session"},
        "csrf": {"type": "apiKey", "in": "header", "name": "X-CSRFToken"},
    }
    # aquarium:begin block external-access
    description += (
        " Another program calls with `Authorization: Bearer` instead, without a session or a "
        "CSRF token: a personal access token, or the token an OAuth client gets at "
        f"`{CLIENT_CREDENTIALS_PATH}` by its client credentials. An access has one role, its "
        "scope, and runs what that role and its user's role both grant, never a command of "
        "`admin` alone; `x-aquarium.outside` says which operations it may call."
    )
    schemes |= _outside_schemes()
    _open_to_outside(paths)
    # aquarium:end block external-access
    return {
        "openapi": OPENAPI_VERSION,
        "info": {"title": program.name, "version": program.version, "description": description},
        "paths": dict(sorted(paths.items())),
        "components": {"schemas": dict(sorted(schemas.items())), "securitySchemes": schemes},
        "security": [{"session": []}],
    }


def _also(answers: JsonSchema, status: HTTPStatus, reason: str) -> None:
    """Adds a reason for a status to an operation's answers, or the status with that reason."""
    key = str(status.value)
    if key in answers:
        answers[key] = _answer(status, f"{answers[key]['description']} Or: {reason}")
    else:
        answers[key] = _answer(status, reason)


def _refused_without_csrf(paths: dict[str, dict[str, JsonSchema]]) -> None:
    """Every operation that needs the CSRF token answers 403 without it (SEC-08)."""
    for operations in paths.values():
        for operation in operations.values():
            if any("csrf" in needed for needed in operation.get("security", [])):
                _also(operation["responses"], HTTPStatus.FORBIDDEN, _CSRF_REFUSED)


# aquarium:begin block external-access
def _outside_schemes() -> dict[str, JsonSchema]:
    """The ways in from outside: a bearer token, OAuth 2 with client credentials, and MCP's.

    The authorization code of an MCP client gives a token for `/mcp` alone (RFC 8707), which the
    API refuses: no operation names the scheme `mcp`, and the API reference leaves it out.
    """
    return {
        "bearer": {
            "type": "http",
            "scheme": "bearer",
            "description": "A personal access token, or the token of an OAuth client; it counts "
            "below `/api/v1/` and for this document only.",
        },
        "oauth2": {
            "type": "oauth2",
            "description": "An OAuth client with client credentials: its scope is the role of "
            "its access, which is also the only one it may ask for.",
            "flows": {
                "clientCredentials": {"tokenUrl": CLIENT_CREDENTIALS_PATH, "scopes": _SCOPES}
            },
        },
        "mcp": {
            "type": "oauth2",
            "description": "MCP over the network, not this API: an MCP client signs its user in "
            "with the authorization code and PKCE (S256) and gets a token for `/mcp` alone "
            "(RFC 8707), which this API refuses. The user allows the client on the consent page "
            "and gives it a role; refresh tokens rotate.",
            "flows": {
                "authorizationCode": {
                    "authorizationUrl": AUTHORIZATION_PATH,
                    "tokenUrl": CLIENT_CREDENTIALS_PATH,
                    "refreshUrl": CLIENT_CREDENTIALS_PATH,
                    "scopes": _SCOPES,
                }
            },
        },
    }


def _open_to_outside(paths: dict[str, dict[str, JsonSchema]]) -> None:
    """Marks every operation with whether an access may call it; those it may also take a token.

    A command says it itself (`rights.reachable_from_outside`); an endpoint that is no command is
    open when it is one of `OUTSIDE_PATHS`, and its `x-aquarium` then holds `outside` alone.
    """
    for address, operations in paths.items():
        for operation in operations.values():
            info = operation.setdefault("x-aquarium", {})
            if "command" not in info:
                info["outside"] = address in OUTSIDE_PATHS
            if info["outside"]:
                operation["security"] = [
                    *operation.get("security", [{"session": []}]),
                    {"bearer": []},
                    {"oauth2": []},
                ]
                # Wrong tokens count in the sign-in throttle, which then refuses every token.
                operation["responses"].setdefault("429", _answer(HTTPStatus.TOO_MANY_REQUESTS))


# aquarium:end block external-access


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
        "grant": command.grant.value,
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
        "schedulable": command.schedulable,
        # What a schedule's command line may name, for its completion: options and their choices.
        "options": [
            {"name": f"--{argument.name}", "choices": list(argument.choices)}
            for argument in command.arguments
            if not argument.positional and argument.kind not in {Kind.SECRET, Kind.REST}
        ],
    }
    # aquarium:begin block external-access
    operation["x-aquarium"]["outside"] = reachable_from_outside(command)
    # aquarium:end block external-access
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
        "description": t.text(command.argument_text(argument)),
        "schema": argument_schema(command, argument),
    }


def _body(
    command: Command, arguments: tuple[Argument, ...], extra: list[JsonSchema], t: Translator
) -> JsonSchema:
    properties: dict[str, JsonSchema] = {}
    for argument in arguments:
        schema = argument_schema(command, argument)
        schema["description"] = t.text(command.argument_text(argument))
        properties[argument.parameter] = schema
    for flag in extra:
        properties[flag["name"]] = {**flag["schema"], "description": flag["description"]}
    body: JsonSchema = {"type": "object", "properties": properties, "additionalProperties": False}
    required = [a.parameter for a in arguments if a.required]
    if required:
        body["required"] = required
    return {"required": bool(required), "content": {_JSON: {"schema": body}}}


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
        responses[str(status.value)] = _answer(status)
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
    output = object_schema(JobOutput)
    activity = object_schema(ActivityList)
    definition = object_schema(DefinitionForm)
    program = object_schema(ProgramInfo)
    return {
        "ComponentNotice": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "version": {"type": "string"},
                "ecosystem": {"type": "string"},
                "license": {"type": "string"},
                "inclusion": {"type": "string"},
                "kind": {"type": "string"},
                "part_of": {"type": "string"},
                "source": {"type": "string"},
                "notice": {"type": "string"},
                "texts": {
                    "type": "array",
                    "description": "Ids of the shared license texts it ships with (LIC-05).",
                    "items": {"type": "string"},
                },
            },
            "required": [
                "name",
                "version",
                "ecosystem",
                "license",
                "inclusion",
                "kind",
                "part_of",
                "source",
                "notice",
                "texts",
            ],
            "additionalProperties": False,
        },
        "About": {
            **program,
            "properties": {
                "schema_version": {"type": "integer"},
                **program["properties"],
                "banner": {"type": "string", "description": "The ASCII banner, lines with LF."},
                "components": {
                    "type": "array",
                    "description": "Shipped third-party components and licenses (LIC-01, DAT-07).",
                    "items": {"$ref": "#/components/schemas/ComponentNotice"},
                },
                "notice_texts": {
                    "type": "object",
                    "description": "License texts compiled-in components share, by id (LIC-05).",
                    "additionalProperties": {"type": "string"},
                },
            },
            "required": [
                "schema_version",
                *program["required"],
                "banner",
                "components",
                "notice_texts",
            ],
        },
        "Workbench": {
            "type": "object",
            "properties": {
                "schema_version": {"type": "integer"},
                "tokens": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "light": {"type": "string"},
                            "dark": {
                                "type": ["string", "null"],
                                "description": "Only color tokens have a dark value.",
                            },
                        },
                        "required": ["name", "light", "dark"],
                        "additionalProperties": False,
                    },
                },
                "contrasts": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "foreground": {"type": "string", "description": "The token in front."},
                            "background": {"type": "string", "description": "The token behind."},
                            "scheme": {"type": "string", "enum": ["light", "dark"]},
                            "ratio": {"type": "number", "description": "WCAG 2, from 1 to 21."},
                            "minimum": {"type": "number", "description": "The least ratio."},
                            "front": {"type": "string", "description": "`#rrggbb`."},
                            "back": {
                                "type": "string",
                                "description": "`#rrggbb`; for a light shade the blend that "
                                "gives the weaker contrast.",
                            },
                            "sufficient": {"type": "boolean"},
                        },
                        "required": [
                            "foreground",
                            "background",
                            "scheme",
                            "ratio",
                            "minimum",
                            "front",
                            "back",
                            "sufficient",
                        ],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["schema_version", "tokens", "contrasts"],
            "additionalProperties": False,
        },
        "ErrorsLogged": {
            "type": "object",
            "properties": {
                "schema_version": {"type": "integer"},
                "error_ids": {
                    "type": "array",
                    "items": {"type": ["string", "null"]},
                    "description": "The error ID of each reported error, in its order; `null` "
                    "for one not logged, because this minute's budget was used up.",
                },
            },
            "required": ["schema_version", "error_ids"],
            "additionalProperties": False,
        },
        "SettingsDefinition": {
            **definition,
            "properties": {"schema_version": {"type": "integer"}, **definition["properties"]},
            "required": ["schema_version", *definition["required"]],
        },
        "ActivityList": {
            **activity,
            "properties": {"schema_version": {"type": "integer"}, **activity["properties"]},
            "required": ["schema_version", *activity["required"]],
        },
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
        "JobOutput": {
            **output,
            "properties": {"schema_version": {"type": "integer"}, **output["properties"]},
            "required": ["schema_version", *output["required"]],
        },
        "PolledEvents": {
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
                        "role": {"type": "string"},
                        "commands": {
                            "type": ["array", "null"],
                            "items": {"type": "string"},
                            "description": "the commands the role grants; null for every one",
                        },
                        "theme": {"type": "string", "enum": [theme.value for theme in Theme]},
                        "language": {"type": "string", "enum": list(_LANGUAGES)},
                        "two_factor": {"type": ["boolean", "null"]},
                    },
                    "required": [
                        "name",
                        "admin",
                        "role",
                        "commands",
                        "theme",
                        "language",
                        "two_factor",
                    ],
                    "additionalProperties": False,
                },
                "program": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}, "version": {"type": "string"}},
                    "required": ["name", "version"],
                    "additionalProperties": False,
                },
                "development": {"type": "boolean"},
                "https": {
                    "type": "boolean",
                    "description": "whether the program saw this request over HTTPS, directly "
                    "or from a trusted reverse proxy",
                },
            },
            "required": ["schema_version", "account", "program", "development", "https"],
            "additionalProperties": False,
        },
    }


def _answer(status: HTTPStatus, description: str | None = None) -> JsonSchema:
    answer: JsonSchema = {
        "description": description or _MEANING[status],
        "content": {_JSON: {"schema": _ERROR}},
    }
    if status == HTTPStatus.UNAUTHORIZED and description is None:
        answer["headers"] = {
            SIGNED_OUT_HEADER: {
                "description": "Why: `signed-out` (no session), `expired`, `password` (changed "
                "elsewhere) or `removed` (the account); the Vue app's page tells it (UI-03).",
                "schema": {"type": "string", "enum": list(SIGN_OUT_REASONS)},
            }
        }
        # aquarium:begin block external-access
        answer["description"] = (
            "Not signed in, or the bearer token is missing, wrong, expired or revoked."
        )
        answer["headers"]["WWW-Authenticate"] = {
            "description": "With a bearer token: `Bearer`, with `resource_metadata`, the address "
            "that tells where to get a token (RFC 6750, RFC 9728).",
            "schema": {"type": "string"},
        }
        # aquarium:end block external-access
    return answer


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
                "summary": "confirm the signed-in user's password",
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
                    "200": _ok("PolledEvents", "The events."),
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
        VITALS_PATH: {
            "post": {
                "operationId": "vitals",
                "summary": "report the Core Web Vitals",
                "description": "What the browser measured of the interface with `web-vitals`: "
                "each metric by name, with its value (milliseconds, `CLS` its score) and its "
                "rating. The values are counted for `/metrics` and `dir metric` (LOG-13).",
                "tags": ["session"],
                "requestBody": {
                    "required": True,
                    "content": {
                        _JSON: {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "vitals": {
                                        "type": "array",
                                        "maxItems": VITALS_PER_CALL,
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "name": {"type": "string", "enum": list(VITALS)},
                                                "value": {
                                                    "type": "number",
                                                    "minimum": 0,
                                                    "maximum": VITAL_MAXIMUM,
                                                },
                                                "rating": {"type": "string", "enum": list(RATINGS)},
                                            },
                                            "required": ["name", "value", "rating"],
                                            "additionalProperties": False,
                                        },
                                    }
                                },
                                "required": ["vitals"],
                                "additionalProperties": False,
                            }
                        }
                    },
                },
                "responses": {
                    "204": {"description": "Counted."},
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    **common,
                },
                "security": [{"session": [], "csrf": []}],
            }
        },
        ACTIVITY_PATH: {
            "get": {
                "operationId": "activity",
                "summary": "the program's last day, minute by minute",
                "description": "What the worker process measured once a minute in the last 24 "
                "hours (UI-13), oldest first: memory, the stage of the emergency mode, jobs and "
                "requests. Pass `last` as `after` of the next call. A minute without a measurement "
                "is missing, for example while `serve` did not run.",
                "tags": ["session"],
                "parameters": [
                    {
                        "name": "after",
                        "in": "query",
                        "required": False,
                        "description": "Only minutes after this time, as `last` gave it.",
                        "schema": {"type": "string", "format": "date-time"},
                    }
                ],
                "responses": {
                    "200": _ok("ActivityList", "The minutes."),
                    "304": unchanged,
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    **common,
                },
            }
        },
        OUTPUT_PATH: {
            "get": {
                "operationId": "job_output",
                "summary": "what a job's process wrote",
                "description": "The kept output of a job (DAT-10), oldest first: the lines after "
                "`after`, at most `limit`. Pass `last` as `after` of the next call while the job "
                "runs; `dropped` counts older lines that are no longer kept, `removed` tells that "
                "the whole output went after `jobs.output_keep_days`. Only for the account that "
                "queued the job and administrators.",
                "tags": ["job"],
                "parameters": [
                    {
                        "name": "job",
                        "in": "path",
                        "required": True,
                        "description": "The job number.",
                        "schema": count,
                    },
                    {
                        "name": "after",
                        "in": "query",
                        "required": False,
                        "description": "Only lines with a higher number.",
                        "schema": count,
                    },
                    {
                        "name": "limit",
                        "in": "query",
                        "required": False,
                        "description": "At most this many.",
                        "schema": {**count, "maximum": PAGE_MAXIMUM, "default": PAGE_MAXIMUM},
                    },
                ],
                "responses": {
                    "200": _ok("JobOutput", "The lines."),
                    "304": unchanged,
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    "403": _answer(HTTPStatus.FORBIDDEN),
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
        DEFINITION_PATH: {
            "get": {
                "operationId": "settings_definition",
                "summary": "the settings users change",
                "description": "The settings definition (FMT-10) as the settings and account "
                "pages read it: groups and settings in the order of the page, each with its type, "
                "default, limits, scopes, who changes it and the text keys of label and help. A "
                "setting without scopes is fixed by its environment variable only. Values come "
                "from `set`.",
                "tags": ["session"],
                "responses": {
                    "200": _ok("SettingsDefinition", "The definition."),
                    "304": unchanged,
                    **common,
                },
            }
        },
        ERRORS_PATH: {
            "post": {
                "operationId": "errors",
                "summary": "report errors of the interface",
                "description": "What no view of the Vue app caught: errors of Vue's error handler "
                "(`vue`), uncaught errors of the page (`error`) and promises rejected without a "
                "handler (`rejection`), each with its message, stack trace and the page's path. "
                "Each becomes the log event `browser_error` with an error ID (LOG-05); addresses "
                "lose their query strings, and a process logs at most "
                f"{browser_errors.LOGGED_PER_MINUTE} per minute.",
                "tags": ["session"],
                "requestBody": {
                    "required": True,
                    "content": {
                        _JSON: {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "errors": {
                                        "type": "array",
                                        "maxItems": browser_errors.ERRORS_PER_CALL,
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "kind": {
                                                    "type": "string",
                                                    "enum": list(browser_errors.KINDS),
                                                },
                                                "message": {
                                                    "type": "string",
                                                    "maxLength": browser_errors.MESSAGE_LENGTH,
                                                },
                                                "stack": {
                                                    "type": "string",
                                                    "maxLength": browser_errors.STACK_LENGTH,
                                                },
                                                "page": {
                                                    "type": "string",
                                                    "maxLength": browser_errors.PAGE_LENGTH,
                                                    "pattern": "^/",
                                                },
                                            },
                                            "required": ["kind", "message", "stack", "page"],
                                            "additionalProperties": False,
                                        },
                                    }
                                },
                                "required": ["errors"],
                                "additionalProperties": False,
                            }
                        }
                    },
                },
                "responses": {
                    "200": _ok("ErrorsLogged", "Logged."),
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    **common,
                },
                "security": [{"session": [], "csrf": []}],
            }
        },
        ABOUT_PATH: {
            "get": {
                "operationId": "about",
                "summary": "the program and what it is built with",
                "description": "Name, version, description, repository and license of the program, "
                "the Aquarium template it is built with, Python and the architecture, and the "
                "ASCII banner, for the page About (LIC-01).",
                "tags": ["session"],
                "responses": {"200": _ok("About", "The program."), "304": unchanged, **common},
            }
        },
        WORKBENCH_PATH: {
            "get": {
                "operationId": "workbench",
                "summary": "the design tokens and contrasts for the workbench",
                "description": "Only in development mode, else 404: every design token of "
                "`ui.json` in the light and the dark scheme, and every pair of colors the "
                "interface puts on top of each other with its contrast, as the start check "
                "computes it. The workbench of the Vue app (`/app/styleguide`) shows them (UI-12).",
                "tags": ["session"],
                "responses": {
                    "200": _ok("Workbench", "The tokens and contrasts."),
                    "404": _answer(HTTPStatus.NOT_FOUND, "Not in development mode."),
                    **common,
                },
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


def _form_body(properties: dict[str, JsonSchema], *required: str) -> JsonSchema:
    """A request body of the sign-in islands: one JSON object with these texts."""
    schema = {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": False,
    }
    return {"required": True, "content": {_JSON: {"schema": schema}}}


def _sign_in_schemas() -> dict[str, JsonSchema]:
    version = {"schema_version": {"type": "integer"}}
    return {
        "SignInStep": {
            "type": "object",
            "properties": {
                **version,
                "step": {
                    "type": "string",
                    "enum": ["done", "code", "enroll", "recovery"],
                    "description": "`done`: signed in, open `next`; `code`: the second factor "
                    "follows; `enroll`: an administrator sets it up first, with `secret` and "
                    "`qr`; `recovery`: signed in, show `recovery_codes` once, then open `next`.",
                },
                "next": {"type": "string", "description": "The page to open once signed in."},
                "secret": {
                    "type": ["string", "null"],
                    "description": "The key for the authenticator app, in base32.",
                },
                "qr": {
                    "description": "The key as a QR code: an SVG path of black squares on a "
                    "white field of `side` modules.",
                    "anyOf": [
                        {
                            "type": "object",
                            "properties": {"side": {"type": "integer"}, "path": {"type": "string"}},
                            "required": ["side", "path"],
                            "additionalProperties": False,
                        },
                        {"type": "null"},
                    ],
                },
                "recovery_codes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["schema_version", "step", "next", "secret", "qr", "recovery_codes"],
            "additionalProperties": False,
        },
        "PasswordCheck": {
            "type": "object",
            "properties": {
                **version,
                "problems": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "What the password still lacks, in Django's words; empty "
                    "once it meets the rules.",
                },
            },
            "required": ["schema_version", "problems"],
            "additionalProperties": False,
        },
        "SetupPreview": {
            "type": "object",
            "properties": {
                **version,
                "backup": {"type": "string", "description": "The backup's name."},
                "signed_by": {
                    "type": ["string", "null"],
                    "description": "The fingerprint of the key that signed it, when that is not "
                    "this installation's and `backup.signature` is `strict`: the user confirms "
                    "it, and the restore sends it back in `signed_by`.",
                },
                "internal_only": {
                    "type": "boolean",
                    "description": "It holds an external database, but none is set up here: the "
                    "page says so, and the restore sends `internal_only` to bring back only "
                    "/config.",
                },
            },
            "required": ["schema_version", "backup", "signed_by", "internal_only"],
            "additionalProperties": False,
        },
        "RestoreState": {
            "type": "object",
            "properties": {
                **version,
                "state": {"type": "string", "enum": ["running", "done", "failed"]},
                "error": {"type": ["string", "null"], "description": "Why it failed."},
            },
            "required": ["schema_version", "state", "error"],
            "additionalProperties": False,
        },
    }


def _sign_in_paths() -> dict[str, dict[str, JsonSchema]]:
    """The calls of the islands sign-in and setup (UI-03): without a session, with the CSRF token.

    Failed attempts wait longer each time (SEC-09): `429` with `Retry-After`.
    """
    text = {"type": "string"}
    secret = {"type": "string", "format": "password", "writeOnly": True}
    public: list[JsonSchema] = [{"csrf": []}]
    waits = {
        "429": _answer(
            HTTPStatus.TOO_MANY_REQUESTS,
            "Too many failed attempts from this address; `Retry-After` says when to try again.",
        ),
        "503": _answer(HTTPStatus.SERVICE_UNAVAILABLE),
    }
    refused = {
        "403": _answer(HTTPStatus.FORBIDDEN, "Only the terminal creates the first account."),
        "409": _answer(HTTPStatus.CONFLICT, "An account exists already: sign in instead."),
    }
    step = _ok("SignInStep", "The next step.")
    # aquarium:begin block two-factor
    wrong_code = _answer(
        HTTPStatus.UNAUTHORIZED,
        "The code is wrong (`argument` is `code`), or the sign-in took too long (`argument` "
        "is `null`): start again with the password.",
    )
    # aquarium:end block two-factor
    wrong_setup_code = _answer(HTTPStatus.UNAUTHORIZED, "The one-time code is wrong.")
    code_body = _form_body({"code": text}, "code")
    setup_code = {"code": {**text, "description": "The one-time code, with `code` only."}}
    paths: dict[str, dict[str, JsonSchema]] = {
        SIGN_IN_PATH: {
            "post": {
                "operationId": "sign_in",
                "summary": "sign in with name and password",
                "description": "The first step of the sign-in; the session starts with `done` "
                "or `recovery`, else the second factor follows. `next` is a page of this program "
                "to open afterward, else the app.",
                "tags": ["sign-in"],
                "requestBody": _form_body(
                    {"username": text, "password": secret, "next": text}, "username", "password"
                ),
                "responses": {
                    "200": step,
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    "401": _answer(HTTPStatus.UNAUTHORIZED, "Wrong user name or password."),
                    **waits,
                },
                "security": public,
            }
        },
        # aquarium:begin block two-factor
        SIGN_IN_CODE_PATH: {
            "post": {
                "operationId": "sign_in_code",
                "summary": "sign in with the second factor",
                "description": "The code of the authenticator app or a recovery code, within "
                "five minutes after the password.",
                "tags": ["sign-in"],
                "requestBody": code_body,
                "responses": {
                    "200": step,
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    "401": wrong_code,
                    **waits,
                },
                "security": public,
            }
        },
        SIGN_IN_ENROLL_PATH: {
            "post": {
                "operationId": "sign_in_enroll",
                "summary": "switch on the second factor at the sign-in",
                "description": "The first code of the authenticator app, when administrators "
                "must sign in with a second factor and this one has none yet.",
                "tags": ["sign-in"],
                "requestBody": code_body,
                "responses": {
                    "200": step,
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    "401": wrong_code,
                    **waits,
                },
                "security": public,
            }
        },
        # aquarium:end block two-factor
        SETUP_PATH: {
            "post": {
                "operationId": "setup",
                "summary": "create the first account",
                "description": "Creates the first account, an administrator, and signs it in; "
                "only while no account exists, as `web.password_setup` allows (PLN-05).",
                "tags": ["sign-in"],
                "requestBody": _form_body(
                    {**setup_code, "username": text, "password": secret}, "username", "password"
                ),
                "responses": {
                    "200": step,
                    "400": _answer(
                        HTTPStatus.BAD_REQUEST,
                        "The name or the password breaks a rule; `argument` names the field.",
                    ),
                    "401": wrong_setup_code,
                    **refused,
                    **waits,
                },
                "security": public,
            }
        },
        SETUP_CODE_PATH: {
            "post": {
                "operationId": "setup_code",
                "summary": "check the one-time code",
                "description": "The first step of the setup with the one-time code from the "
                "container log.",
                "tags": ["sign-in"],
                "requestBody": code_body,
                "responses": {
                    "204": {"description": "The code is right."},
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    "401": wrong_setup_code,
                    **refused,
                    **waits,
                },
                "security": public,
            }
        },
        SETUP_CHECK_PATH: {
            "post": {
                "operationId": "setup_check",
                "summary": "check the first account's password",
                "description": "What the password still lacks while it is typed; nothing is saved.",
                "tags": ["sign-in"],
                "requestBody": _form_body({"username": text, "password": secret}),
                "responses": {
                    "200": _ok("PasswordCheck", "What it lacks."),
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    **refused,
                    "503": _answer(HTTPStatus.SERVICE_UNAVAILABLE),
                },
                "security": public,
            }
        },
        SETUP_RESTORE_PATH: {
            "post": {
                "operationId": "setup_restore",
                "summary": "restore a backup instead",
                "description": "Queues the restore of a backup instead of a new account "
                "(BAK-04): one in /data/backups by its name in `backup`, or one uploaded on this "
                "page by its upload in `upload` (`/api/v1/setup/uploads`); afterward the "
                "accounts of the backup sign in. A backup signed by another key than this "
                "installation's needs that key's fingerprint, which the page showed and the user "
                "confirmed, in `signed_by` (BAK-03). A backup with an external database, when "
                "none is set up here, restores only /config with `internal_only`, after the page "
                "said so.",
                "tags": ["sign-in"],
                "requestBody": _form_body(
                    {
                        **setup_code,
                        "backup": text,
                        "upload": text,
                        "signed_by": text,
                        "internal_only": {"type": "boolean", "default": False},
                    }
                ),
                "responses": {
                    "202": _ok("JobQueued", "The restore runs as a job."),
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    "401": wrong_setup_code,
                    **refused,
                    **waits,
                },
                "security": public,
            }
        },
        SETUP_PREVIEW_PATH: {
            "post": {
                "operationId": "setup_preview",
                "summary": "preview an uploaded backup",
                "description": "What a backup uploaded on this page (`upload`) needs before it is "
                "restored, read from its first members only: its name, the fingerprint to "
                "confirm when another key signed it and `backup.signature` is `strict` (BAK-03), "
                "and whether only /config can come back, because it holds an external database "
                "and none is set up here.",
                "tags": ["sign-in"],
                "requestBody": _form_body({**setup_code, "upload": text}, "upload"),
                "responses": {
                    "200": _ok("SetupPreview", "The preview."),
                    "400": _answer(HTTPStatus.BAD_REQUEST),
                    "401": wrong_setup_code,
                    **refused,
                    **waits,
                },
                "security": public,
            }
        },
        SETUP_RESTORED_PATH: {
            "get": {
                "operationId": "setup_restored",
                "summary": "how the restore of the setup goes",
                "description": "`done` once accounts exist; while the restore runs, every call "
                "answers 503.",
                "tags": ["sign-in"],
                "parameters": [
                    {
                        "name": "job",
                        "in": "path",
                        "required": True,
                        "description": "The job of the restore.",
                        "schema": {"type": "integer", "minimum": 0},
                    }
                ],
                "responses": {
                    "200": _ok("RestoreState", "Its state."),
                    "404": _answer(HTTPStatus.NOT_FOUND),
                    "503": _answer(HTTPStatus.SERVICE_UNAVAILABLE),
                },
                "security": [{}],
            }
        },
    }
    return paths


def _transfer_schemas() -> dict[str, JsonSchema]:
    return {
        "UploadInfo": {
            "type": "object",
            "properties": {
                "schema_version": {"type": "integer"},
                "upload": {"type": "string", "description": "The upload's ID."},
                "purpose": {"type": "string"},
                "name": {"type": "string", "description": "The file name it was announced with."},
                "length": {"type": "integer", "minimum": 0},
                "offset": {"type": "integer", "minimum": 0, "description": "The bytes received."},
                "complete": {
                    "type": "boolean",
                    "description": "Every byte is there and the purpose took the file.",
                },
                "result": {
                    "type": ["object", "null"],
                    "additionalProperties": {"type": "string"},
                    "description": "What the purpose answered, such as `backup`, the name of an "
                    "uploaded backup to restore; `null` before.",
                },
            },
            "required": [
                "schema_version",
                "upload",
                "purpose",
                "name",
                "length",
                "offset",
                "complete",
                "result",
            ],
            "additionalProperties": False,
        }
    }


def _transfer_paths() -> dict[str, dict[str, JsonSchema]]:
    """The uploads in pieces after tus 1.0.0 (Core, Creation, Termination) and the downloads."""
    header = {"type": "string"}
    whole = {"type": "string", "pattern": "^[0-9]+$"}
    tus = {
        "name": "Tus-Resumable",
        "in": "header",
        "required": True,
        "description": "`1.0.0`; another version gets `412` with `Tus-Version`.",
        "schema": {"type": "string", "enum": ["1.0.0"]},
    }
    upload = {
        "name": "upload",
        "in": "path",
        "required": True,
        "description": "The upload's ID from `Location`.",
        "schema": {"type": "string", "pattern": "^[0-9a-f]{32}$"},
    }
    setup_code = {
        "name": "Aquarium-Setup-Code",
        "in": "header",
        "required": False,
        "description": "The one-time code of the first setup, when the setup uses one.",
        "schema": header,
    }
    offset = {"Upload-Offset": {"description": "The bytes the server has.", "schema": whole}}
    common = {
        "400": _answer(HTTPStatus.BAD_REQUEST, "A header is missing or cannot be read."),
        "404": _answer(HTTPStatus.NOT_FOUND, "No such upload, or another's."),
        "412": {"description": "Another tus version than 1.0.0."},
        "503": _answer(HTTPStatus.SERVICE_UNAVAILABLE),
    }

    def announce(name: str, *, setup: bool) -> JsonSchema:
        who = "the first setup, purposes for it only" if setup else "the signed-in account"
        return {
            "operationId": name,
            "summary": "announce an upload (tus Creation)",
            "description": f"Announces an upload of {who}. `Upload-Metadata` names `purpose` "
            "(such as `backup`) and `filename`, Base64 as tus has it. The size is checked "
            "against the purpose and `transfer.max_upload_gb`, the free space on /config "
            "against the whole file. `Location` is the upload's address.",
            "tags": ["transfer"],
            "parameters": [
                tus,
                {"name": "Upload-Length", "in": "header", "required": True, "schema": whole},
                {"name": "Upload-Metadata", "in": "header", "required": True, "schema": header},
                *([setup_code] if setup else []),
            ],
            "responses": {
                "201": {
                    "description": "Announced.",
                    "headers": {"Location": {"schema": header}, **offset},
                },
                "403": _answer(HTTPStatus.FORBIDDEN, "The purpose is not for this account."),
                "413": _answer(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "The file is too large."),
                "507": _answer(_NO_ROOM, "/config has no room for the file."),
                **common,
            },
            "x-aquarium-client": False,
        }

    def one(prefix: str, *, setup: bool) -> dict[str, JsonSchema]:
        extra = [setup_code] if setup else []
        return {
            "head": {
                "operationId": f"{prefix}_offset",
                "summary": "where an upload stands",
                "tags": ["transfer"],
                "parameters": [upload, tus, *extra],
                "responses": {
                    "200": {
                        "description": "Its offset and size.",
                        "headers": {**offset, "Upload-Length": {"schema": whole}},
                    },
                    **common,
                },
            },
            "patch": {
                "operationId": f"{prefix}_append",
                "summary": "append a piece",
                "description": "Appends the body at `Upload-Offset`, which must be where the "
                "upload stands. A piece is kept whole or not at all and may be up to "
                "`transfer.chunk_mb` large. After the last piece the purpose takes the file; "
                "`GET` then answers its result.",
                "tags": ["transfer"],
                "parameters": [
                    upload,
                    tus,
                    {"name": "Upload-Offset", "in": "header", "required": True, "schema": whole},
                    *extra,
                ],
                "requestBody": {
                    "required": True,
                    "content": {PIECE_TYPE: {"schema": {"type": "string", "format": "binary"}}},
                },
                "responses": {
                    "204": {"description": "Appended.", "headers": offset},
                    "409": _answer(HTTPStatus.CONFLICT, "The piece begins elsewhere."),
                    "413": _answer(
                        HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "The piece reaches past the size."
                    ),
                    "415": {"description": f"The body is not `{PIECE_TYPE}`."},
                    "422": _answer(
                        HTTPStatus.UNPROCESSABLE_CONTENT,
                        "The purpose refused the complete file, such as one that is no backup.",
                    ),
                    "423": _answer(HTTPStatus.LOCKED, "Another request appends right now."),
                    "507": _answer(_NO_ROOM, "/config is full."),
                    **common,
                },
            },
            "delete": {
                "operationId": f"{prefix}_cancel",
                "summary": "cancel an upload (tus Termination)",
                "tags": ["transfer"],
                "parameters": [upload, tus, *extra],
                "responses": {"204": {"description": "Canceled."}, **common},
                "x-aquarium-client": False,
            },
            "get": {
                "operationId": f"{prefix}_info",
                "summary": "an upload and its result",
                "description": "Where the upload stands and, once complete, what its purpose "
                "answered.",
                "tags": ["transfer"],
                "parameters": [upload, *extra],
                "responses": {"200": _ok("UploadInfo", "The upload."), **common},
            },
        }

    setup_security: list[JsonSchema] = [{"csrf": []}]
    setup_paths = {
        SETUP_UPLOADS_PATH: {"post": {**announce("setup_upload", setup=True)}},
        SETUP_UPLOAD_PATH: one("setup_upload", setup=True),
    }
    for item in setup_paths.values():
        for operation in item.values():
            operation["security"] = setup_security
            _also(operation["responses"], HTTPStatus.CONFLICT, "A user exists, the setup is over.")
    signed_in = {
        UPLOADS_PATH: {"post": announce("upload", setup=False)},
        UPLOAD_PATH: one("upload", setup=False),
        DOWNLOAD_PATH: {
            "get": {
                "operationId": "download",
                "summary": "download a file",
                "description": "The file a purpose gives for a key, such as `backup` and a "
                "backup's name; a normal link of the browser. One `Range` continues a download "
                "(`206`); several ranges get the whole file. `If-Range` with the `ETag` keeps a "
                "continued download from joining two versions of a file; `If-Match` with it "
                "refuses another version (`412`), as the steward continues a download whose "
                "worker ended.",
                "tags": ["transfer"],
                "parameters": [
                    {"name": "purpose", "in": "path", "required": True, "schema": header},
                    {
                        "name": "key",
                        "in": "path",
                        "required": True,
                        "description": "What the purpose names the file by; may hold `/`.",
                        "schema": header,
                    },
                    {"name": "Range", "in": "header", "required": False, "schema": header},
                    {"name": "If-Range", "in": "header", "required": False, "schema": header},
                    {"name": "If-Match", "in": "header", "required": False, "schema": header},
                ],
                "responses": {
                    "200": {
                        "description": "The whole file.",
                        "content": {
                            "application/octet-stream": {
                                "schema": {"type": "string", "format": "binary"}
                            }
                        },
                    },
                    "206": {"description": "The range of `Content-Range`."},
                    "403": _answer(HTTPStatus.FORBIDDEN, "The purpose is not for this account."),
                    "404": _answer(HTTPStatus.NOT_FOUND, "No such purpose or file."),
                    "412": {"description": "The file is no longer the one `If-Match` names."},
                    "416": _answer(
                        HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE,
                        "The range lies outside the file.",
                    ),
                    "503": _answer(HTTPStatus.SERVICE_UNAVAILABLE),
                },
                "x-aquarium-client": False,
            }
        },
    }
    for item in signed_in.values():
        for operation in item.values():
            operation["responses"]["401"] = _answer(HTTPStatus.UNAUTHORIZED)
    return {**signed_in, **setup_paths}
