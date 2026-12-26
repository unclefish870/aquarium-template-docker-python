"""The command catalog follows the command standard (CLI-02 to CLI-10, MCP-01)."""

import dataclasses
import json
import re
import shlex
from collections.abc import Mapping, Sequence
from pathlib import Path

# Any (QUA-02): texts as JSON holds them.
from typing import Any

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
from app.catalog.verbs import FIXED, FOR_ADDED_FUNCTIONS, FORBIDDEN, OWN, OwnVerb, refused
from app.entrypoints.cli.parser import GLOBAL_OPTIONS, build_parser
from app.entrypoints.cli.render import RENDERERS
from app.kernel.exit_codes import ExitCode
from app.platform.constraints import COMMAND_LEVELS

ROOT = Path(__file__).resolve().parents[3]
RULES = ROOT / ".agents/skills/aquarium-backend/references/rules-cli.md"
TEXTS = {
    path.stem: json.loads(path.read_text(encoding="utf-8"))
    for path in sorted((ROOT / "config/frontend/i18n").glob("*.json"))
}
# A verb of the program's own never borrows a shell command or the name of a part of Aquarium.
SHELL_WORDS = {"cls", "exit"}
PART_NAMES = {
    "steward",
    "watcher",
    "scribe",  # aquarium:variant reef
    "regulator",
    "halo",
    "sanctum",
    "gateway",
    "deputy",
}
OWN_NAME = re.compile(r"[a-z]{3,}")
NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
GLOBAL_NAMES = {"help", "version", "json", "yes", "dry-run", "lang", "no-color"}


@pytest.fixture(params=COMMANDS, ids=lambda command: command.name)
def command(request: pytest.FixtureRequest) -> Command:
    return request.param  # type: ignore[no-any-return]  # a fixture's parameter


def test_names_are_lowercase_with_hyphens(command: Command) -> None:
    for name in (command.verb, command.object, *(argument.name for argument in command.arguments)):
        assert name is None or NAME.fullmatch(name), name


def test_verbs_are_fixed_ones_and_never_forbidden_synonyms() -> None:
    """CLI-04, CLI-10: a verb of CLI-04 or of the program's own; the catalog refuses any other."""
    assert refused(command.verb for command in COMMANDS) == []
    assert refused(["dir", "ls", "frobnicate", "undelete"]) == ["frobnicate", "ls"]


def test_every_verb_has_its_meaning_in_every_language() -> None:
    """CLI-10, UI-15: the verb table of docs/cli.md takes the meaning from i18n."""
    for language, texts in TEXTS.items():
        missing = {command.verb for command in COMMANDS} - set(texts["verb"])
        assert missing == set(), language


def _rule_verbs(section: str) -> set[str]:
    rows = [line for line in section.splitlines() if line.startswith("| `")]
    return {verb for row in rows for verb in re.findall(r"`([a-z-]+)`", row.split("|")[1])}


def _section(rule: str) -> str:
    return RULES.read_text(encoding="utf-8").split(f"## {rule} ")[1].split("\n---\n")[0]


@pytest.mark.texts
def test_the_verb_lists_are_the_ones_of_the_rule() -> None:
    """CLI-04, PRI-13: both lists of app/catalog/verbs.py stand in the rule, none more or less."""
    fixed, added = _section("CLI-04").split("**Verbs for functions a program adds.**")
    assert _rule_verbs(fixed) == FIXED
    assert _rule_verbs(added) == FOR_ADDED_FUNCTIONS
    assert not FIXED & FOR_ADDED_FUNCTIONS


@pytest.mark.texts
def test_the_forbidden_words_are_the_ones_of_the_rule() -> None:
    """CLI-10, PRI-13: the table of forbidden words, row by row; each names verbs that exist."""
    table = _section("CLI-10").split("**Forbidden words.**")[1].split("**Why.**")[0]
    rows = [line.split("|")[1:3] for line in table.splitlines() if line.startswith("| `")]
    words = {
        word: tuple(re.findall(r"`([a-z-]+)`", verbs))
        for never, verbs in rows
        for word in re.findall(r"`([a-z-]+)`", never)
    }
    assert words == dict(FORBIDDEN)
    assert sum(len(re.findall(r"`([a-z-]+)`", never)) for never, _ in rows) == len(FORBIDDEN)
    assert not set(FORBIDDEN) & (FIXED | FOR_ADDED_FUNCTIONS)
    assert {verb for verbs in FORBIDDEN.values() for verb in verbs} <= FIXED | FOR_ADDED_FUNCTIONS


def _own_verb_findings(
    own: Sequence[OwnVerb], commands: Sequence[Command], texts: Mapping[str, Any]
) -> list[str]:
    """What breaks CLI-10 in the program's own verbs, as `<verb>: <what>`."""
    names = [verb.name for verb in own]
    known = FIXED | FOR_ADDED_FUNCTIONS | set(names)
    objects = {command.object for command in commands if command.object}
    options = {argument.name for command in commands for argument in command.arguments}
    used = {command.verb for command in commands}
    findings = []
    for verb in own:
        name = verb.name
        if not OWN_NAME.fullmatch(name):
            findings.append(f"{name}: form")
        if name in FIXED | FOR_ADDED_FUNCTIONS or name in FORBIDDEN or names.count(name) > 1:
            findings.append(f"{name}: taken")
        if name in objects | options | GLOBAL_NAMES | SHELL_WORDS | PART_NAMES:
            findings.append(f"{name}: names something else")
        unlike = verb.unlike.items()
        if not unlike or any(n not in known or n == name or not s.strip() for n, s in unlike):
            findings.append(f"{name}: check for doubles")
        if name not in used:
            findings.append(f"{name}: unused")
        findings += [
            f"{name}: no meaning in {language}"
            for language, words in texts.items()
            if name not in words.get("verb", {})
        ]
    return findings


def test_the_programs_own_verbs_follow_the_rule() -> None:
    """CLI-10: form, check for doubles, a command that uses it, a meaning in each language."""
    assert _own_verb_findings(OWN, COMMANDS, TEXTS) == []


def test_the_check_of_the_programs_own_verbs_finds_each_kind() -> None:
    difference = {"import": "import takes files the user gives; harvest collects pages itself"}
    own = (
        OwnVerb("harvest", difference),
        OwnVerb("sync2", difference),
        OwnVerb("merge", difference),
        OwnVerb("zip", difference),
        OwnVerb("job", difference),
        OwnVerb("steward", difference),
        OwnVerb("gather", {}),
        OwnVerb("glean", {"frobnicate": "no such verb"}),
    )
    commands = [dataclasses.replace(DIR_JOB, verb=verb.name, object="page") for verb in own]
    commands.append(DIR_JOB)
    texts = {"en": {"verb": {verb.name: "a meaning" for verb in own}}, "de": {"verb": {}}}
    findings = _own_verb_findings(own, commands, texts)
    assert [f for f in findings if not f.endswith("no meaning in de")] == [
        "sync2: form",
        "merge: taken",
        "zip: taken",
        "job: names something else",
        "steward: names something else",
        "gather: check for doubles",
        "glean: check for doubles",
    ]
    assert "harvest: no meaning in de" in findings
    assert _own_verb_findings(own[:1], commands[:1], {"en": texts["en"]}) == []
    assert _own_verb_findings(own[:1], [DIR_JOB], {"en": texts["en"]}) == ["harvest: unused"]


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


def test_only_a_queued_command_that_is_no_task_waits_for_an_approval() -> None:
    """The job asks from its use case; the items of a task run on in many processes (DAT-10)."""
    for command in (c for c in COMMANDS if c.approval):
        assert command.queued and command.changes_data, command.name
        assert not command.name.startswith("run "), command.name
        assert ExitCode.BLOCKED in command.exit_codes, command.name  # the CLI ends with it
        assert command.prepares_data, command.name  # it always goes through the queue


def test_the_input_of_an_approval_never_reaches_the_audit_log() -> None:
    approve = next(c for c in COMMANDS if c.key == "approve_job")
    assert [a.name for a in approve.arguments if a.masked] == ["input"]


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
