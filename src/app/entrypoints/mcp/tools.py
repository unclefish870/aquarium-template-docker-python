"""The MCP tools from the catalog (MCP-01, MCP-02, MCP-03): which commands, schemas, annotations.

This module knows neither the MCP SDK nor Django, so the rules can be tested alone; server.py hands
them to the SDK. No tool is written by hand: a catalog command is a tool unless it starts a
session, takes a secret, needs the account's own password (`reauthenticate`) or manages the
accesses from outside (`inside_only`). The arguments follow the same generator as the HTTP API
(api_calls.py), so a tool's input is the body of its `POST`, with `yes` for `confirm`.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.catalog.model import Command, Kind
from app.catalog.rights import granted
from app.catalog.schema import JsonSchema, json_schema
from app.entrypoints.web.api_calls import DRY_RUN, argument_schema
from app.kernel.requester import ADMIN, OPERATE, READ, Requester
from app.platform.i18n import ENGLISH, Translator

# The profiles a local server starts with (MCP-02), from the least to the most.
PROFILES = (READ, OPERATE, ADMIN)
# Confirms a command that asks first (CLI-07); the API calls it `confirm`.
YES = "yes"
# The commands that change schedules: only with `mcp.schedule_changes` (MCP-02, DAT-16).
SCHEDULE_CHANGES = frozenset(
    {"new_schedule", "edit_schedule", "hold_schedule", "unhold_schedule", "del_schedule"}
)
# How often an agent should ask about a job that waits or runs (DAT-10).
POLL_SECONDS = 10
# The largest exported file a tool hands over in its result; a larger one stays to be fetched
# otherwise, so that one call does not fill the agent's context.
EXPORT_MAX_BYTES = 5_000_000


@dataclass(frozen=True, slots=True)
class Annotations:
    """The MCP annotations of a tool (MCP-03); `title` is the command's summary."""

    title: str
    read_only: bool
    destructive: bool
    idempotent: bool
    open_world: bool


@dataclass(frozen=True, slots=True)
class ToolShape:
    """Everything `tools/list` says of one tool.

    Attributes:
        name: The command key, for example `dir_job` (MCP-01).
        description: The command's summary and description in English, and what an agent must
            know of how it runs.
        input_schema: The JSON Schema of its arguments.
        output_schema: The JSON Schema of its `--json` result; `None` for a queued command, whose
            answer is its job, or its preview in a dry run.
        annotations: Its annotations.
    """

    name: str
    description: str
    input_schema: JsonSchema
    output_schema: JsonSchema | None
    annotations: Annotations


def is_tool(command: Command) -> bool:
    """Whether the command is an MCP tool at all, whatever the profile or role (MCP-01, MCP-02)."""
    if command.session or command.reauthenticate or command.inside_only:
        return False
    return not any(a.kind in {Kind.SECRET, Kind.REST} for a in command.arguments)


def profile_requester(profile: str) -> Requester:
    """Who a local server's calls run for (MCP-02): the terminal, with the profile's role.

    The terminal has no account (CLI-07); the profile narrows what it may run, in the use cases
    too: with `read` or `operate`, `set` changes no setting of the program.

    Raises:
        ValueError: The profile is none of `PROFILES`.
    """
    if profile not in PROFILES:
        raise ValueError(profile)
    commands = None if profile == ADMIN else granted(profile)
    return Requester(None, profile, commands, agent=True)


def visible(command: Command, requester: Requester, *, schedule_changes: bool) -> bool:
    """Whether the agent sees and may call the tool now.

    Args:
        command: The catalog entry.
        requester: Who the calls run for.
        schedule_changes: `mcp.schedule_changes` now.
    """
    if not is_tool(command) or not requester.may(command.key):
        return False
    return schedule_changes or command.key not in SCHEDULE_CHANGES


def tools(
    commands: Sequence[Command], requester: Requester, t: Translator, *, schedule_changes: bool
) -> tuple[ToolShape, ...]:
    """The tools the agent sees, in the order of the catalog.

    Args:
        commands: The catalog.
        requester: Who the calls run for.
        t: Texts; the descriptions are English whatever language it speaks.
        schedule_changes: `mcp.schedule_changes` now.
    """
    return tuple(
        shape(command, t)
        for command in commands
        if visible(command, requester, schedule_changes=schedule_changes)
    )


def shape(command: Command, t: Translator) -> ToolShape:
    """What `tools/list` says of the tool of one command, in English whatever `t` speaks."""
    t = t.with_language(ENGLISH)
    return ToolShape(
        name=command.key,
        description=_description(command, t),
        input_schema=input_schema(command, t),
        output_schema=None if command.queued or command.result is None else output_schema(command),
        annotations=Annotations(
            title=t.text(f"command.{command.key}.summary"),
            read_only=not (command.changes_data or command.deletes_data),
            destructive=command.deletes_data,
            idempotent=command.idempotent,
            open_world=command.open_world,
        ),
    )


def input_schema(command: Command, t: Translator) -> JsonSchema:
    """The JSON Schema of a tool's arguments: those of the command, `dry_run` and `yes`.

    The texts are English, as in the OpenAPI document.
    """
    t = t.with_language(ENGLISH)
    properties: JsonSchema = {}
    for argument in command.arguments:
        one = argument_schema(command, argument)
        one["description"] = t.text(command.argument_text(argument))
        properties[argument.parameter] = one
    if command.dry_run:
        properties[DRY_RUN] = {
            "type": "boolean",
            "default": False,
            "description": "Only show what would happen; change nothing.",
        }
    if command.confirm or command.confirm_target:
        properties[YES] = {
            "type": "boolean",
            "default": False,
            "description": "Carry the command out. Without it the tool only shows what would "
            "happen and changes nothing; show that to the user first.",
        }
    schema: JsonSchema = {"type": "object", "properties": properties, "additionalProperties": False}
    required = [a.parameter for a in command.arguments if a.required]
    if required:
        schema["required"] = required
    return schema


def output_schema(command: Command) -> JsonSchema:
    """The JSON Schema of a tool's structured result: the command's `--json` output."""
    if command.result is None:
        raise TypeError(f"{command.key} has no result")
    return json_schema(command.result)


def _description(command: Command, t: Translator) -> str:
    parts = [
        t.text(f"command.{command.key}.summary").capitalize() + ".",
        t.text(f"command.{command.key}.description"),
    ]
    if command.queued:
        parts.append(
            "It runs as a job: the answer is the job's number at once; follow it with type_job, "
            f"every {POLL_SECONDS} seconds at most, which shows the result once the job ended."
        )
    if command.confirm or command.confirm_target:
        parts.append(f"It asks first: without `{YES}` it only shows what would happen.")
    return " ".join(parts)
