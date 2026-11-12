"""The `argparse` parser from the catalog (CLI-02) and the scan of the global options (CLI-05).

The parser only parses. Help texts and error messages come from i18n (help.py, UI-15), so argparse's
own help is switched off and its errors become `UsageError`.
"""

import argparse
import difflib
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from app.catalog.model import MAX_INTEGER, Command, Kind

# The global options with their text keys below `option.`, in the order the help lists them.
GLOBAL_OPTIONS: tuple[tuple[str, str], ...] = (
    ("-h, --help", "help"),
    ("--version", "version"),
    ("-v, -vv", "verbose"),
    ("-q", "quiet"),
    ("--json", "json"),
    ("-y, --yes", "yes"),
    ("-n, --dry-run", "dry_run"),
    ("--lang <code>", "lang"),
    ("--no-color", "no_color"),
)


@dataclass(frozen=True, slots=True)
class UnknownCommand:
    """Words of the command line that name no command, and the nearest command if one is close."""

    words: str
    suggestion: str | None


class UsageError(Exception):
    """The command line does not fit the catalog (exit code 2); the detail is argparse's text."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise UsageError(message)


@dataclass(frozen=True, slots=True)
class GlobalOptions:
    """The global options of one call (CLI-05)."""

    help: bool
    version: bool
    verbose: int
    quiet: bool
    json: bool
    yes: bool
    dry_run: bool
    language: str | None
    no_color: bool


def _add_global_options(parser: argparse.ArgumentParser, *, suppress: bool) -> None:
    # In the command parsers the defaults are suppressed, so that an option before the command is
    # not reset.
    def default(value: object) -> object:
        return argparse.SUPPRESS if suppress else value

    parser.add_argument("-h", "--help", action="store_true", default=default(False))
    parser.add_argument("-v", dest="verbose", action="count", default=default(0))
    parser.add_argument("-q", dest="quiet", action="store_true", default=default(False))
    parser.add_argument("--json", action="store_true", default=default(False))
    parser.add_argument("-y", "--yes", action="store_true", default=default(False))
    parser.add_argument("-n", "--dry-run", action="store_true", default=default(False))
    parser.add_argument("--lang", dest="language", default=default(None))
    parser.add_argument("--no-color", action="store_true", default=default(False))


def build_parser(program: str, commands: Sequence[Command]) -> argparse.ArgumentParser:
    """Returns the parser of all catalog commands; `--version` only before the command.

    Args:
        program: The command name for the usage line.
        commands: The catalog.

    Returns:
        The parser; it raises `UsageError` instead of exiting.
    """
    parser = _Parser(prog=program, add_help=False, allow_abbrev=False, exit_on_error=False)
    _add_global_options(parser, suppress=False)
    parser.add_argument("--version", action="store_true")
    options = _Parser(add_help=False, allow_abbrev=False, exit_on_error=False)
    _add_global_options(options, suppress=True)
    verbs = parser.add_subparsers(dest="verb", parser_class=_Parser)
    for verb in dict.fromkeys(command.verb for command in commands):
        group = [command for command in commands if command.verb == verb]
        verb_parser = verbs.add_parser(
            verb, add_help=False, allow_abbrev=False, parents=[] if group[0].object else [options]
        )
        if group[0].object is None:
            _add_arguments(verb_parser, group[0])
            continue
        objects = verb_parser.add_subparsers(dest="object", parser_class=_Parser, required=True)
        for command in group:
            object_parser = objects.add_parser(
                command.object or "", add_help=False, allow_abbrev=False, parents=[options]
            )
            _add_arguments(object_parser, command)
    return parser


def scan_global_options(argv: Sequence[str]) -> GlobalOptions:
    """Reads the global options anywhere in the command line, without validating the rest.

    The program needs them before the full parse: the language for every message, the log level for
    the start.

    Args:
        argv: The command line without the program name.

    Returns:
        The global options; unparsable values count as not given.
    """
    scanner = _Parser(add_help=False, allow_abbrev=False, exit_on_error=False)
    _add_global_options(scanner, suppress=False)
    scanner.add_argument("--version", action="store_true")
    options = argv[: argv.index("--")] if "--" in argv else argv
    try:
        namespace, _ = scanner.parse_known_args(list(options))
    except UsageError, argparse.ArgumentError:
        namespace, _ = scanner.parse_known_args([])
    words = _words(argv)
    # --version is global only (CLI-05); after the command, the full parse rejects it.
    namespace.version = "--version" in argv[: words[0][0] if words else len(argv)]
    return global_options(namespace)


def global_options(namespace: argparse.Namespace) -> GlobalOptions:
    """Returns the global options of a parsed command line.

    Args:
        namespace: The result of the full parse.

    Returns:
        The global options.
    """
    return GlobalOptions(
        help=namespace.help,
        version=getattr(namespace, "version", False),
        verbose=namespace.verbose,
        quiet=namespace.quiet,
        json=namespace.json,
        yes=namespace.yes,
        dry_run=namespace.dry_run,
        language=namespace.language,
        no_color=namespace.no_color,
    )


def program_words(argv: Sequence[str], commands: Sequence[Command]) -> Sequence[str]:
    """Returns the part of the command line the program reads itself.

    That is all of it, except for a command with a `REST` argument such as `manage`: every word
    after it is handed on unchanged, also words that look like global options (`--help`, `-v`).

    Args:
        argv: The command line without the program name.
        commands: The catalog.

    Returns:
        The words up to the command, or all of them.
    """
    words = _words(argv)
    if not words:
        return argv
    position, verb = words[0]
    passes_on = any(
        command.verb == verb
        and command.object is None
        and any(argument.kind is Kind.REST for argument in command.arguments)
        for command in commands
    )
    return argv[: position + 1] if passes_on else argv


def command_words(
    argv: Sequence[str], commands: Sequence[Command]
) -> tuple[str | None, str | None]:
    """Returns verb and object without parsing, for `--help` with incomplete arguments.

    Args:
        argv: The command line without the program name.
        commands: The catalog.

    Returns:
        The verb and the object, each `None` if absent.
    """
    words = [word for _, word in _words(argv)]
    verb = words[0] if words else None
    has_objects = any(command.verb == verb and command.object for command in commands)
    return verb, (words[1] if has_objects and len(words) > 1 else None)


def unknown_command(argv: Sequence[str], commands: Sequence[Command]) -> UnknownCommand | None:
    """Returns the command words that match no command, with the closest command (CLI-12).

    Args:
        argv: The part of the command line the program reads itself.
        commands: The catalog.

    Returns:
        The unknown words, `None` if the verb and, for a verb with objects, the object exist or
        no word was given.
    """
    words = [word for _, word in _words(argv)]
    if not words:
        return None
    verbs = list(dict.fromkeys(command.verb for command in commands))
    if words[0] not in verbs:
        return UnknownCommand(words[0], _closest(words[0], verbs))
    objects = [
        command.object for command in commands if command.verb == words[0] and command.object
    ]
    if objects and len(words) > 1 and words[1] not in objects:
        near = _closest(words[1], objects)
        return UnknownCommand(f"{words[0]} {words[1]}", near and f"{words[0]} {near}")
    return None


def unknown_switch(argv: Sequence[str], command: Command) -> str | None:
    """Returns the first `--option` that neither the program nor the command has, or `None`.

    Args:
        argv: The part of the command line the program reads itself.
        command: The command that the line names.

    Returns:
        The option as typed, without a `=value`.
    """
    known = {flag for flags, _ in GLOBAL_OPTIONS for flag in re.findall(r"--[\w-]+", flags)}
    known |= {
        f"--{a.name}" for a in command.arguments if not a.positional and a.kind is not Kind.SECRET
    }
    for item in argv:
        if item == "--":
            break
        if item.startswith("--") and item.split("=", 1)[0] not in known:
            return item.split("=", 1)[0]
    return None


def _closest(word: str, names: Sequence[str]) -> str | None:
    found = difflib.get_close_matches(word, names, n=1)
    return found[0] if found else None


def _words(argv: Sequence[str]) -> list[tuple[int, str]]:
    """Returns the position and text of every argument that is no option and no option value."""
    words: list[tuple[int, str]] = []
    skip = False
    for position, item in enumerate(argv):
        if item == "--":
            break
        if skip or item.startswith("-"):
            skip = item == "--lang"
            continue
        words.append((position, item))
    return words


def _add_arguments(parser: argparse.ArgumentParser, command: Command) -> None:
    for argument in command.arguments:
        if argument.kind is Kind.SECRET:
            continue  # asked by the CLI, never parsed (SEC-09)
        if argument.kind is Kind.REST:  # handed on; the CLI passes it without parsing it
            parser.add_argument(argument.parameter, nargs=argparse.REMAINDER)
            continue
        if argument.kind is Kind.FLAG:
            parser.add_argument(f"--{argument.name}", dest=argument.parameter, action="store_true")
            continue
        convert = _CONVERTERS[argument.kind]
        choices = argument.choices or None
        if argument.positional:
            nargs = None if argument.required else "?"
            parser.add_argument(
                argument.parameter,
                nargs=nargs,
                type=convert,
                default=argument.default,
                choices=choices,
            )
        else:
            parser.add_argument(
                f"--{argument.name}",
                dest=argument.parameter,
                required=argument.required,
                type=convert,
                default=argument.default,
                choices=choices,
            )


def _count(text: str) -> int:
    if not (text.isascii() and text.isdecimal()) or int(text) > MAX_INTEGER:
        raise argparse.ArgumentTypeError(f"not a whole number of 0 or more: {text!r}")
    return int(text)


_CONVERTERS: dict[Kind, Callable[[str], object]] = {
    Kind.TEXT: str,
    Kind.INTEGER: _count,
    Kind.PATH: Path,
    Kind.CHOICE: str,
}
