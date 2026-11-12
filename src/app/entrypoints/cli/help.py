"""`--help` and `--help --json`, generated from the catalog and i18n (CLI-02, CLI-06, CLI-11).

docs/cli.md is generated from the same functions (scripts/generate_docs.py).
"""

import re
from collections.abc import Sequence
from typing import Any

from app.catalog.model import Argument, Command, ErrorOutput, Kind
from app.catalog.schema import json_schema
from app.entrypoints.cli.parser import GLOBAL_OPTIONS
from app.entrypoints.cli.styled import Part, Role, Styled
from app.kernel.program import ProgramInfo
from app.platform.i18n import Translator

HELP_SCHEMA_VERSION = 1

# Any (QUA-02): the catalog is a JSON document that nests freely.
type JsonObject = dict[str, Any]

# The program help breaks its lists here; fixed, so that the generated documents do not depend on a
# terminal.
_WIDTH = 80
_SEPARATOR = "\N{MIDDLE DOT}"
# Words, options, placeholders, separators and blanks of a usage line, an example or a label.
_TOKEN = re.compile(r"<[^>]*>|\.\.\.|[\[\]|()]|--?[\w-]+|[\w./:-]+|\s+|.")
_DIM_TOKENS = frozenset({"...", "[", "]", "|", "(", ")", "options"})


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
    """Returns the help of the program: one line per verb, then the global options.

    A command without an object shows its summary; a verb with objects shows its objects, and
    `myprog <verb> --help` the commands (CLI-12).

    Args:
        program: Name and version.
        commands: The catalog.
        t: The texts.

    Returns:
        The lines of the help.
    """
    lines = [
        *start_lines(program, t),
        "",
        _heading(t.text("cli.commands")),
        *_verb_lines(commands, t),
        "",
        _heading(t.text("cli.global_options")),
        *_global_option_lines(t),
        "",
        _dim(t.text("cli.more_help", program=program.name)),
    ]
    return lines


def start_lines(program: ProgramInfo, t: Translator) -> list[str]:
    """Returns the name line and the usage of the program, which `myprog` without arguments shows.

    Args:
        program: Name and version.
        t: The texts.

    Returns:
        The lines: name, version and description, a blank line, the usage.
    """
    usage_text = f"{program.name} [options] <command> [<arguments>]"
    return [
        Styled(("accent", program.name), f" {program.version} - {t.text('program.description')}"),
        "",
        _usage_line(t, usage_text),
    ]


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
        _usage_line(t, f"{program.name} {verb} <object> [<arguments>]"),
        "",
        _heading(t.text("cli.commands")),
        *(
            Styled("  ", ("accent", c.name.ljust(width)), f"  {t.text(f'command.{c.key}.summary')}")
            for c in group
        ),
        "",
        _dim(t.text("cli.more_help", program=program.name)),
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
    lines: list[str] = [
        _usage_line(t, usage(program.name, command)),
        "",
        t.text(f"command.{command.key}.summary"),
        "",
        t.text(f"command.{command.key}.description"),
    ]
    if command.arguments:
        width = max(len(argument_label(argument)) for argument in command.arguments)
        lines += ["", _heading(t.text("cli.arguments"))]
        for argument in command.arguments:
            label = argument_label(argument)
            text = t.text(command.argument_text(argument))
            lines.append(
                Styled("  ", *_label_parts(label), " " * (width - len(label)), f"  {text}")
            )
    lines += ["", _heading(t.text("cli.examples"))]
    lines += [
        Styled("  ", *_words(f"{program.name} {example}", word=None))
        for example in command.examples
    ]
    lines += ["", _heading(t.text("cli.exit_codes"))]
    lines += [
        f"  {code.value:>3}  {t.text(f'exit_code.{code.name.lower()}')}"
        for code in sorted(command.exit_codes)
    ]
    lines += ["", _heading(t.text("cli.global_options")), *_global_option_lines(t)]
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
                "description": _texts(t, command.argument_text(argument)),
            }
            for argument in command.arguments
        ],
        "examples": list(command.examples),
        "exit_codes": [code.value for code in sorted(command.exit_codes)],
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
    return [
        Styled("  ", *_words(flags.ljust(width)), f"  {t.text(f'option.{key}')}")
        for flags, key in GLOBAL_OPTIONS
    ]


def _verb_lines(commands: Sequence[Command], t: Translator) -> list[str]:
    """One entry per verb in catalog order; objects that do not fit one line continue below."""
    verbs = list(dict.fromkeys(command.verb for command in commands))
    width = max(len(verb) for verb in verbs)
    lines: list[str] = []
    for verb in verbs:
        group = [command for command in commands if command.verb == verb]
        if group[0].object is None:
            lines.append(
                Styled(
                    "  ",
                    ("accent", verb.ljust(width)),
                    f"  {t.text(f'command.{group[0].key}.summary')}",
                )
            )
            continue
        room = _WIDTH - width - 4
        rows = _wrapped([command.object or "" for command in group], room)
        for number, row in enumerate(rows):
            lead: Part = ("accent", verb.ljust(width)) if number == 0 else " " * width
            tail: Part = ("dim", f" {_SEPARATOR}") if number < len(rows) - 1 else ""
            parts: list[Part] = []
            for position, name in enumerate(row):
                parts += [("dim", f" {_SEPARATOR} ")] if position else []
                parts.append(name)
            lines.append(Styled("  ", lead, "  ", *parts, tail))
    return lines


def _wrapped(names: Sequence[str], room: int) -> list[list[str]]:
    """Breaks names joined by ` · ` into rows of at most `room` characters, none cut off."""
    rows: list[list[str]] = [[]]
    for name in names:
        used = sum(len(item) for item in rows[-1]) + 3 * len(rows[-1])
        if rows[-1] and used + len(name) + 2 > room:
            rows.append([])
        rows[-1].append(name)
    return rows


def _heading(text: str) -> Styled:
    return Styled(("heading", text))


def _dim(text: str) -> Styled:
    return Styled(("dim", text))


def _usage_line(t: Translator, usage_text: str) -> Styled:
    """The usage line: its lead-in bold, the command words and options in the accent color."""
    lead, found, _ = t.text("cli.usage", usage=usage_text).partition(usage_text)
    return Styled(("heading", lead), *_words(usage_text)) if found else Styled(lead)


def _words(text: str, *, word: Role | None = "accent") -> list[Part]:
    """Splits a usage line or an example: options and words in accent, placeholders dim."""
    parts: list[Part] = []
    for token in _TOKEN.findall(text):
        if token.startswith("<") or token in _DIM_TOKENS:
            parts.append(("dim", token))
        elif token.startswith("-") and len(token) > 1:
            parts.append(("accent", token))
        elif word and not token.isspace() and token[0].isalnum():
            parts.append((word, token))
        else:
            parts.append(token)
    return parts


def _label_parts(label: str) -> list[Part]:
    """An argument label: placeholders dim, options in the accent color."""
    return [("dim", label)] if label.startswith(("<", "(")) else _words(label)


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
