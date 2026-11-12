"""The command catalog follows the command standard (CLI-02 to CLI-10, MCP-01)."""

import dataclasses
import re
import shlex

import pytest

from app.catalog.commands import (
    BACKUP,
    COMMANDS,
    DEL_SCHEDULE,
    DIR_JOB,
    EDIT_SCHEDULE,
    NEW_SCHEDULE,
    VERIFY,
)
from app.catalog.model import Command, Kind, Level, asks_first, named
from app.catalog.schema import json_schema
from app.catalog.table import rows_field
from app.entrypoints.cli.parser import GLOBAL_OPTIONS, build_parser
from app.entrypoints.cli.render import RENDERERS
from app.kernel.exit_codes import ExitCode
from app.platform.constraints import COMMAND_LEVELS

FIXED_VERBS = {
    "dir", "type", "new", "edit", "del", "copy", "move", "ren", "find", "tree", "set", "backup",
    "restore", "verify", "run", "stop", "resume", "retry", "import", "export", "health",
    "status", "serve", "shell", "mcp", "manage", "undo", "migrate",
}  # fmt: skip
FORBIDDEN_VERBS = {
    "ls",
    "list",
    "show",
    "get",
    "rm",
    "remove",
    "create",
    "add",
    "update",
    "start",
    "cancel",
    "clear",
}
NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
GLOBAL_NAMES = {"help", "version", "json", "yes", "dry-run", "lang", "no-color"}


@pytest.fixture(params=COMMANDS, ids=lambda command: command.name)
def command(request: pytest.FixtureRequest) -> Command:
    return request.param  # type: ignore[no-any-return]


def test_names_are_lowercase_with_hyphens(command: Command) -> None:
    for name in (command.verb, command.object, *(argument.name for argument in command.arguments)):
        assert name is None or NAME.fullmatch(name), name


def test_verbs_are_fixed_ones_and_never_forbidden_synonyms(command: Command) -> None:
    assert command.verb not in FORBIDDEN_VERBS
    # A project's own verbs are listed in the verb table of docs/cli.md (CLI-10); the template has
    # none.
    assert command.verb in FIXED_VERBS


def test_commands_are_unique() -> None:
    keys = [command.key for command in COMMANDS]
    assert len(keys) == len(set(keys))


def test_a_verb_has_either_one_command_without_object_or_only_commands_with_objects() -> None:
    for verb in {command.verb for command in COMMANDS}:
        objects = [command.object for command in COMMANDS if command.verb == verb]
        assert objects == [None] or None not in objects, verb


def test_at_most_two_positional_arguments_and_they_come_first(command: Command) -> None:
    positional = [argument.positional for argument in command.arguments]
    assert sum(positional) <= 2
    assert positional == sorted(positional, reverse=True)


def test_arguments_never_reuse_global_option_names(command: Command) -> None:
    names = [argument.name for argument in command.arguments]
    assert len(names) == len(set(names))
    assert not set(names) & GLOBAL_NAMES


def test_arguments_never_take_the_names_the_ways_of_a_call_pass_themselves(
    command: Command,
) -> None:
    """The web, the API and the jobs pass these beside the arguments (`Site.call`, `perform`)."""
    assert not {a.parameter for a in command.arguments} & {"requester", "confirmed", "way"}


def test_choices_only_on_choice_arguments_and_flags_never_positional(command: Command) -> None:
    for argument in command.arguments:
        assert bool(argument.choices) == (argument.kind is Kind.CHOICE)
        assert not (argument.kind is Kind.FLAG and argument.positional)
        assert argument.default is None or not argument.required


def test_safety_flags_are_consistent(command: Command) -> None:
    assert not command.deletes_data or command.changes_data
    # CLI-07: what deletes asks first; the clean-up of `backup` follows `backup.keep` (BAK-01).
    assert not command.deletes_data or command.confirm or command.key in {"backup"}
    assert not command.confirm or command.changes_data
    assert command.dry_run is command.changes_data


def test_examples_parse_and_name_the_command(command: Command) -> None:
    parser = build_parser("myprog", COMMANDS)
    assert command.examples
    for example in command.examples:
        assert example.startswith(command.name)
        namespace = parser.parse_args(shlex.split(example))
        assert (namespace.verb, getattr(namespace, "object", None)) == (
            command.verb,
            command.object,
        )


def test_results_are_dataclasses_with_a_json_schema(command: Command) -> None:
    if command.session:
        assert command.result is None
        return
    assert command.result is not None
    assert dataclasses.is_dataclass(command.result)
    assert json_schema(command.result)["type"] == "object"
    assert command.schema_version >= 1


def test_every_command_ends_with_success_or_its_own_exit_codes(command: Command) -> None:
    assert ExitCode.SUCCESS in command.exit_codes
    assert len(command.exit_codes) == len(set(command.exit_codes))


def test_every_command_with_a_use_case_has_a_renderer() -> None:
    assert set(RENDERERS) == {command.key for command in COMMANDS if not command.session}


def test_the_help_lists_every_global_option_of_the_parser() -> None:
    parser = build_parser("myprog", COMMANDS)
    listed = {flag.split(" ")[0] for flags, _ in GLOBAL_OPTIONS for flag in flags.split(", ")}
    parsed = {flag for action in parser._actions for flag in action.option_strings}
    assert parsed == listed - {"-vv"}


def test_a_schedulable_command_takes_no_secret_and_acts_for_no_one() -> None:
    """A schedule runs without anyone at the terminal (DAT-16)."""
    schedulable = [c for c in COMMANDS if c.schedulable]
    assert {c.name for c in schedulable} >= {"backup", "verify"}
    for command in schedulable:
        assert not (command.session or command.requester or command.reauthenticate), command.name
        assert all(a.kind not in {Kind.SECRET, Kind.REST} for a in command.arguments), command.name


def test_a_queued_command_takes_no_secret() -> None:
    """A queued command's arguments are stored with its job, and in every backup too."""
    for command in (c for c in COMMANDS if c.queued):
        assert all(a.kind is not Kind.SECRET for a in command.arguments), command.name


def test_a_command_line_names_its_command_by_its_words() -> None:
    assert named("backup", COMMANDS) is BACKUP
    assert named("verify x.tar.gz --json", COMMANDS) is VERIFY
    assert named("dir job --limit 3", COMMANDS) is DIR_JOB
    assert named("dir", COMMANDS) is None
    assert named("nothing here", COMMANDS) is None
    assert named('broken "quote', COMMANDS) is None
    assert named("", COMMANDS) is None


def test_a_schedule_asks_first_only_for_a_command_that_deletes_data() -> None:
    assert asks_first(NEW_SCHEDULE, {"command": "backup"}, COMMANDS)  # it cleans up old backups
    assert not asks_first(NEW_SCHEDULE, {"command": "verify x.tar.gz"}, COMMANDS)
    assert not asks_first(EDIT_SCHEDULE, {"command": None}, COMMANDS)
    assert asks_first(DEL_SCHEDULE, {}, COMMANDS)  # asks always
    assert not asks_first(DIR_JOB, {}, COMMANDS)


def test_the_mirror_of_the_catalog_knows_every_level() -> None:
    """DAT-15: the table `command` limits its levels to the catalog's."""
    assert set(COMMAND_LEVELS) == {level.value for level in Level}


def test_every_list_exports_as_csv_right_after_it() -> None:
    """DAT-06: `export <object>` follows each `dir <object>`, also a list an agent adds."""
    for index, command in enumerate(COMMANDS):
        if command.verb != "dir":
            continue
        export = COMMANDS[index + 1]
        assert (export.verb, export.object, export.exports) == (
            "export",
            command.object,
            command.key,
        )
        assert export.arguments == tuple(
            a for a in command.arguments if a.name not in {"limit", "after"}
        )
        assert export.level is command.level
        assert export.queued and export.requester and export.changes_data
        assert not (export.schedulable or export.deletes_data or export.confirm)
        assert rows_field(command.result or object)  # one tuple of rows beside `next`
    exports = [c for c in COMMANDS if c.exports is not None]
    assert all(COMMANDS[COMMANDS.index(c) - 1].key == c.exports for c in exports)


def test_an_export_takes_the_texts_of_its_lists_arguments() -> None:
    export = next(c for c in COMMANDS if c.key == "export_job")
    status = next(a for a in export.arguments if a.name == "status")
    assert export.argument_text(status) == "command.dir_job.arguments.status"
