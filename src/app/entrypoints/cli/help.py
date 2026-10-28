"""`--help` and `--help --json`, generated from the catalog and i18n (CLI-02, CLI-06, CLI-11).

docs/cli.md is generated from the same functions (scripts/generate_docs.py).
"""

from collections.abc import Sequence
from typing import Any

from app.catalog.model import Argument, Command, ErrorOutput, Kind
from app.catalog.schema import json_schema
from app.entrypoints.cli.parser import GLOBAL_OPTIONS
from app.kernel.program import ProgramInfo
from app.platform.i18n import Translator

HELP_SCHEMA_VERSION = 1

# Any (QUA-02): the catalog is a JSON document that nests freely.
type JsonObject = dict[str, Any]


def usage(program: str, command: Command) -> str:
    """Returns the usage line, for example `myprog dir job [--status <text>]`.

    Args:
        program: The command name.
        command: The command.

    Returns:
        The usage line.
    """
    parts = (_usage_part(argument) for argument in command.arguments)
    return " ".join([program, command.name, *(part for part in parts if part)])


def program_help(program: ProgramInfo, commands: Sequence[Command], t: Translator) -> list[str]:
    """Returns the help of the program: commands and global options.

    Args:
        program: Name and version.
        commands: The catalog.
        t: The texts.

    Returns:
        The lines of the help.
    """
    width = max(len(command.name) for command in commands)
    lines = [
        f"{program.name} {program.version} - {t.text('program.description')}",
        "",
        t.text("cli.usage", usage=f"{program.name} [options] <command> [<arguments>]"),
        "",
        t.text("cli.commands"),
    ]
    lines += [f"  {c.name.ljust(width)}  {t.text(f'command.{c.key}.summary')}" for c in commands]
    lines += [
        "",
        t.text("cli.global_options"),
        *_global_option_lines(t),
        "",
        t.text("cli.more_help", program=program.name),
    ]
    return lines


def verb_help(
    program: ProgramInfo, verb: str, commands: Sequence[Command], t: Translator
) -> list[str]:
    """Returns the help of a verb with objects, for example `myprog dir --help`: its commands.

    Args:
        program: Name and version.
        verb: The verb.
        commands: The catalog.
        t: The texts.

    Returns:
        The lines of the help.
    """
    group = [command for command in commands if command.verb == verb]
    width = max(len(command.name) for command in group)
    return [
        t.text("cli.usage", usage=f"{program.name} {verb} <object> [<arguments>]"),
        "",
        t.text("cli.commands"),
        *(f"  {c.name.ljust(width)}  {t.text(f'command.{c.key}.summary')}" for c in group),
        "",
        t.text("cli.more_help", program=program.name),
    ]


def command_help(program: ProgramInfo, command: Command, t: Translator) -> list[str]:
    """Returns the help of one command: usage, description, arguments, examples, exit codes.

    Args:
        program: Name and version.
        command: The command.
        t: The texts.

    Returns:
        The lines of the help.
    """
    lines = [
        t.text("cli.usage", usage=usage(program.name, command)),
        "",
        t.text(f"command.{command.key}.summary"),
        "",
        t.text(f"command.{command.key}.description"),
    ]
    if command.arguments:
        width = max(len(argument_label(argument)) for argument in command.arguments)
        lines += ["", t.text("cli.arguments")]
        for argument in command.arguments:
            text = t.text(f"command.{command.key}.arguments.{argument.name}")
            lines.append(f"  {argument_label(argument).ljust(width)}  {text}")
    lines += [
        "",
        t.text("cli.examples"),
        *(f"  {program.name} {example}" for example in command.examples),
    ]
    lines += ["", t.text("cli.exit_codes")]
    lines += [
        f"  {code.value:>3}  {t.text(f'exit_code.{code.name.lower()}')}"
        for code in command.exit_codes
    ]
    lines += ["", t.text("cli.global_options"), *_global_option_lines(t)]
    return lines


def catalog_json(program: ProgramInfo, commands: Sequence[Command], t: Translator) -> JsonObject:
    """Returns the catalog of `--help --json`, texts in English and the UI languages (CLI-06).

    Args:
        program: Name and version.
        commands: The catalog.
        t: The texts in every language.

    Returns:
        The catalog as a JSON object.
    """
    return {
        "schema_version": HELP_SCHEMA_VERSION,
        "program": program.name,
        "version": program.version,
        "languages": list(t.languages),
        "global_options": [
            {"flags": flags, "description": _texts(t, f"option.{key}")}
            for flags, key in GLOBAL_OPTIONS
        ],
        "commands": [command_json(command, t) for command in commands],
        "error_output_schema": json_schema(ErrorOutput),
    }


def command_json(command: Command, t: Translator) -> JsonObject:
    """Returns one command of the machine-readable catalog.

    Args:
        command: The command.
        t: The texts in every language.

    Returns:
        The command as a JSON object.
    """
    return {
        "name": command.name,
        "key": command.key,
        "verb": command.verb,
        "object": command.object,
        "summary": _texts(t, f"command.{command.key}.summary"),
        "description": _texts(t, f"command.{command.key}.description"),
        "arguments": [
            {
                "name": argument.name,
                "kind": argument.kind.value,
                "positional": argument.positional,
                "required": argument.required,
                "default": argument.default,
                "choices": list(argument.choices),
                "description": _texts(t, f"command.{command.key}.arguments.{argument.name}"),
            }
            for argument in command.arguments
        ],
        "examples": list(command.examples),
        "exit_codes": [code.value for code in command.exit_codes],
        "level": command.level.value,
        "changes_data": command.changes_data,
        "deletes_data": command.deletes_data,
        "confirm": command.confirm,
        "confirm_target": command.confirm_target,
        "dry_run": command.dry_run,
        "session": command.session,
        "output_schema": None if command.result is None else json_schema(command.result),
    }


def _texts(t: Translator, key: str) -> dict[str, str]:
    return {language: t.text_in(language, key) for language in t.languages}


def _global_option_lines(t: Translator) -> list[str]:
    width = max(len(flags) for flags, _ in GLOBAL_OPTIONS)
    return [f"  {flags.ljust(width)}  {t.text(f'option.{key}')}" for flags, key in GLOBAL_OPTIONS]


def argument_label(argument: Argument) -> str:
    """Returns how the help names an argument: `<path>`, `--limit`, or `(password)` when asked."""
    if argument.kind is Kind.SECRET:
        return f"({argument.name})"
    if argument.kind is Kind.REST:
        return f"<{argument.name}> ..."
    return f"<{argument.name}>" if argument.positional else f"--{argument.name}"


def _usage_part(argument: Argument) -> str:
    if argument.kind is Kind.SECRET:
        return ""  # asked, never typed (SEC-09)
    if argument.kind is Kind.REST:
        part = f"<{argument.name}> ..."
    elif argument.positional:
        part = f"<{argument.name}>"
    elif argument.kind is Kind.FLAG:
        part = f"--{argument.name}"
    elif argument.choices:
        part = f"--{argument.name} {'|'.join(argument.choices)}"
    else:
        part = f"--{argument.name} <{argument.kind.value}>"
    return part if argument.required else f"[{part}]"
