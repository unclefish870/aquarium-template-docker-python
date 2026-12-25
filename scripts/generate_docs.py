#!/usr/bin/env python3
"""Generates the reference documents from the command catalog and the settings definition.

docs/cli.md, docs/openapi.json and the browser's API client come from the catalog, the table of
the settings users change in docs/configuration.md from config/settings/settings.xml, the tables of
what /config and /data hold in docs/data.md from the data map, config/build/data_map.toml.

    scripts/dev scripts/generate_docs.py           write the files
    scripts/dev scripts/generate_docs.py --check   exit 1 if a file is out of date

The client, frontend/src/api/generated.ts, comes from the OpenAPI document (client_code.py). The
structural tests run the check in the fast gate: a catalog change without regenerating is red
(CLI-02, DOC-06, DOC-10, UI-18).
"""

import argparse
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path

import client_code
import data_map
from app.catalog.commands import COMMANDS
from app.catalog.model import Command
from app.catalog.verbs import OWN
from app.entrypoints.cli.help import argument_label, usage
from app.entrypoints.cli.parser import GLOBAL_OPTIONS
from app.entrypoints.web.openapi import document
from app.kernel.exit_codes import ExitCode
from app.platform.i18n import Translator, load_texts
from app.platform.settings_definition import SettingDefinition, load_definition, load_schema
from app.platform.system import read_program_info

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "docs" / "cli.md"
OPENAPI = ROOT / "docs" / "openapi.json"
CLIENT = ROOT / client_code.TARGET
CONFIGURATION = ROOT / "docs" / "configuration.md"
DATA = ROOT / "docs" / "data.md"
SETTINGS = ROOT / "config" / "settings"
# What Markdown reads as markup in a plain text (`_plain`); `_` is left, since GitHub never
# reads it inside a word, and a key such as `web.backup_key` would become hard to read.
_MARKDOWN = re.compile(r"[\\`*<>\[\]|]")
# The tables of docs/data.md: what /config holds, and what /data and the external places hold.
_DATA_REGIONS: dict[str, Callable[[data_map.Place], bool]] = {
    "config": lambda place: place.where == "/config",
    "volumes": lambda place: place.where != "/config",
}
_BLOCK = re.compile(r"aquarium:(begin|end) block ([\w-]+)")

ERROR_EXAMPLE = (
    '{"schema_version": 1, "error": {"message": "...", "exit_code": 4, "error_id": "E-3F9A", '
    '"argument": null}}'
)

# Headings and phrases of the document itself, which is English (DOC-06); the command texts come
# from i18n.
WORDS = {
    "overview": "Overview",
    "overview_text": "For everyone who works on the command line, and for agents and scripts: "
    "every command of the catalog with its arguments, options, examples, exit codes and "
    "permission level. Except the sessions, the same commands are the endpoints of the HTTP API.",
    "intro": "Generated from the command catalog (`scripts/generate_docs.py`); do not edit.",
    "see_also": "See also",
    "form": "Command form",
    "once": "Exactly once",
    "once_intro": (
        "A command runs as two processes in the same terminal: the command line announces it to "
        "the command line's Steward, which gives it a request ID, and runs it as its child. A "
        "command that changes data stores its exit code and result together with its change. "
        "When the child is killed in the middle, it starts again with the same ID, and a change "
        "made already shows its stored result instead of running twice. It is not started again "
        "when what went out cannot be taken back: a command that read the standard input or a "
        "secret from a pipe, an export without `--json` that wrote its file to the standard "
        "output, or a call that ended its process twice. `--help`, `--version`, `health`, "
        "`serve`, and `restore` while `serve` is stopped run without the announcement. While "
        "`serve` does not run, as with `docker compose run --rm app <command>`, the command line "
        "starts a deputy for the length of the command: the command line's Steward, the Watcher "
        "and the program's other services."
    ),
    "options": "Global options",
    "option": "Option",
    "meaning": "Meaning",
    "commands": "Commands",
    "verbs": "Verbs",
    "verb": "Verb",
    "verbs_intro": "The verbs the commands of this program use, from the fixed verbs of the CLI "
    "and those kept for added functions; the fixed verbs no command uses yet are not listed. "
    "Every verb has one fixed meaning (CLI-04); the program's own verbs (CLI-10) name the "
    "verbs they differ from.",
    "errors": "Errors with `--json`",
    "errors_intro": "A failed command also writes its error to stdout; `error_id` is `null` "
    "for a rejected input. `--help --json` gives the schema as `error_output_schema`.",
    "arguments": "Arguments",
    "argument": "Argument",
    "examples": "Examples",
    "codes": "Exit codes",
    "code": "Code",
    "json": "Output with `--json`: schema version {version}; `{program} {name} --help --json` "
    "shows the schema.",
    "level": "Permission level: `{level}`.",
    "confirm": "Asks for confirmation; `--yes` confirms, `--dry-run` only shows the effect.",
    "dry_run": "Changes data; `--dry-run` only shows the effect.",
    "session": "Starts a session.",
}
# The documents that continue the command reference (DOC-03).
SEE_ALSO = [
    "- [api.md](api.md): the same commands as HTTP endpoints.",
    "- [operations.md](operations.md): the log events and error IDs behind an exit code.",
    "- [configuration.md](configuration.md): the settings that `set` changes.",
    "- [README.md](README.md): every document with one sentence.",
]
# aquarium:begin block external-access
WORDS["session"] = "Starts a session; not available as an MCP tool."
SEE_ALSO.insert(1, "- [mcp.md](mcp.md): the same commands as MCP tools for AI agents.")
# aquarium:end block external-access


def render() -> str:
    """Returns the content of docs/cli.md."""
    program = read_program_info(ROOT / "pyproject.toml").name
    texts = load_texts(ROOT / "config" / "frontend" / "i18n")
    return "# Command reference\n\n" + _part(program, Translator(texts, "en")) + "\n"


def render_settings() -> str:
    """Returns docs/configuration.md with the table of the settings users change (FMT-10)."""
    definition = load_definition(SETTINGS / "settings.xml", load_schema(SETTINGS / "settings.xsd"))
    texts = Translator(load_texts(ROOT / "config" / "frontend" / "i18n"), "en")
    blocks = _blocks(SETTINGS / "settings.xml")
    lines = [
        "Generated from `config/settings/settings.xml` (`scripts/generate_docs.py`); do not edit.",
        "",
        "| Key | Values | Default | Stored for | Environment variable | Takes effect | Meaning | |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for setting in definition.settings.values():
        block = blocks.get(setting.key)
        marker = f"<!-- aquarium:block {block} -->" if block else ""
        cells = (
            f"`{setting.key}`",
            _values(setting, texts),
            f"`{setting.default}`" if setting.default else "empty",
            ", ".join(setting.scopes) or "only the environment",
            f"`{setting.environment}`" if setting.environment else "\N{EN DASH}",
            "at the next start" if setting.restart else "at once",
            _plain(texts.text(setting.help)),
            marker,
        )
        lines.append(("| " + " | ".join(cells) + " |").replace("|  |", "| |"))
    current = CONFIGURATION.read_text(encoding="utf-8")
    table = "\n".join(lines) + "\n"
    return _filled(current, "settings", table)


def render_data() -> str:
    """Returns docs/data.md with the tables of the data map (DAT-01, DAT-17)."""
    places = data_map.load(ROOT)
    content = DATA.read_text(encoding="utf-8")
    source = data_map.PATH.as_posix()
    intro = f"Generated from `{source}` (`scripts/generate_docs.py`); do not edit.\n\n"
    for name, belongs in _DATA_REGIONS.items():
        rows = data_map.table(
            [place for place in places if belongs(place)], backup=name == "config"
        )
        content = _filled(content, f"data {name}", intro + rows)
    return content


def _verb_meaning(verb: str, t: Translator) -> str:
    """The meaning of a verb; for one of the program's own, the verbs it differs from (CLI-10)."""
    meaning = _plain(t.text(f"verb.{verb}"))
    own = next((own for own in OWN if own.name == verb), None)
    if own is None:
        return meaning
    unlike = "; ".join(f"not `{name}`: {_plain(text)}" for name, text in own.unlike.items())
    return f"{meaning} ({unlike})"


def _plain(text: str) -> str:
    """A text of the program as Markdown shows it word for word.

    The texts are plain, written for the terminal: `*.raw`, `**` and `<file>` would otherwise
    become emphasis or an HTML tag, and `|` would end a table cell.
    """
    return _MARKDOWN.sub(lambda found: "\\" + found[0], text)


def _filled(content: str, name: str, body: str) -> str:
    """The document with every region `generated: <name>` holding this body.

    A document in several languages has the region once in each part (DOC-06); each gets the same
    table, in English like every generated reference.
    """
    region = re.compile(rf"(<!-- generated: {name} -->\n).*?(<!-- end generated -->)", re.DOTALL)
    content, found = region.subn(lambda match: match[1] + body + match[2], content)
    if not found:
        raise ValueError(f"the document needs a region `generated: {name}`")
    return content


def _values(setting: SettingDefinition, texts: Translator) -> str:
    """The values a setting takes; a list, its unit and when it applies are said with them."""
    words = _kind(setting)
    if setting.multiple:
        words = f"a list separated by commas of {words}"
    if setting.unit is not None:
        words += f", in {_plain(texts.text(setting.unit))}"
    condition = setting.enabled_when
    if condition is not None:
        words += f"; applies when `{condition.key}` is `{condition.value}`"
    return words


def _kind(setting: SettingDefinition) -> str:
    if setting.type == "bool":
        return "`true`, `false`"
    if setting.type == "enum":
        return ", ".join(f"`{choice}`" for choice in setting.choices)
    if setting.type == "int":
        return f"whole number, {setting.allowed()}"
    if setting.type == "float":
        return f"decimal number, {setting.allowed()}"
    if setting.pattern is None:
        return "text"
    # A table of Markdown splits its cells at every bar, inside code too.
    return f"text matching `{setting.pattern.replace('|', '\\|')}`"


def _blocks(path: Path) -> dict[str, str]:
    """The building block of every setting inside a block's region of the definition."""
    found, inside = {}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        marker = _BLOCK.search(line)
        if marker is not None:
            inside = marker[2] if marker[1] == "begin" else None
        elif inside is not None and (key := re.search(r'key="([^"]+)"', line)):
            found[key[1]] = inside
    return found


def render_openapi() -> str:
    """Returns the content of docs/openapi.json, the document `/api/openapi.json` serves."""
    return json.dumps(_document(), ensure_ascii=False, indent=2) + "\n"


def render_client() -> str:
    """Returns the content of frontend/src/api/generated.ts."""
    program = read_program_info(ROOT / "pyproject.toml").name
    return client_code.render(_document(), program)


def _document() -> dict[str, object]:
    program = read_program_info(ROOT / "pyproject.toml")
    texts = load_texts(ROOT / "config" / "frontend" / "i18n")
    return document(program, COMMANDS, Translator(texts, "en"))


def _part(program: str, t: Translator) -> str:
    words = WORDS
    lines = [f"## {words['overview']}", "", words["overview_text"], "", words["intro"], ""]
    lines += [f"## {words['form']}", ""]
    lines += [
        "```text",
        f"{program} [options] <verb> [<object>] [<arguments>] [--options]",
        "```",
        "",
        f"## {words['once']}",
        "",
        words["once_intro"],
        "",
    ]
    lines += [
        f"## {words['options']}",
        "",
        f"| {words['option']} | {words['meaning']} |",
        "| --- | --- |",
    ]
    lines += [f"| `{flags}` | {_plain(t.text(f'option.{key}'))} |" for flags, key in GLOBAL_OPTIONS]
    lines += ["", f"## {words['verbs']}", "", words["verbs_intro"], ""]
    lines += [f"| {words['verb']} | {words['meaning']} |", "| --- | --- |"]
    verbs = dict.fromkeys(command.verb for command in COMMANDS)
    lines += [f"| `{verb}` | {_verb_meaning(verb, t)} |" for verb in verbs]
    lines += ["", f"## {words['commands']}"]
    for command in COMMANDS:
        lines += ["", *_command(program, command, t)]
    lines += [
        "",
        f"## {words['codes']}",
        "",
        f"| {words['code']} | {words['meaning']} |",
        "| --- | --- |",
    ]
    lines += [
        f"| `{code.value}` | {_plain(t.text(f'exit_code.{code.name.lower()}'))} |"
        for code in ExitCode
    ]
    lines += ["", f"## {words['errors']}", "", words["errors_intro"], ""]
    lines += ["```json", ERROR_EXAMPLE, "```", "", f"## {words['see_also']}", ""]
    lines += SEE_ALSO
    return "\n".join(lines)


def _command(program: str, command: Command, t: Translator) -> list[str]:
    words = WORDS
    key = command.key
    summary = _plain(t.text(f"command.{key}.summary"))
    lines = [f"### `{command.name}`", "", f"{summary[:1].upper()}{summary[1:]}.", ""]
    lines += [
        _plain(t.text(f"command.{key}.description")),
        "",
        "```text",
        usage(program, command),
        "```",
        "",
    ]
    if command.arguments:
        lines += [f"| {words['argument']} | {words['meaning']} |", "| --- | --- |"]
        for argument in command.arguments:
            label = argument_label(argument)
            meaning = _plain(t.text(command.argument_text(argument)))
            lines.append(f"| `{label}` | {meaning} |")
        lines.append("")
    lines += [
        f"{words['examples']}:",
        "",
        "```text",
        *(f"{program} {e}" for e in command.examples),
        "```",
        "",
    ]
    codes = ", ".join(f"`{code.value}`" for code in sorted(command.exit_codes))
    lines.append(f"{words['codes']}: {codes}. {words['level'].format(level=command.level.value)}")
    if command.session:
        lines += ["", words["session"]]
    elif command.confirm:
        lines += ["", words["confirm"]]
    elif command.dry_run:
        lines += ["", words["dry_run"]]
    if command.result is not None:
        output = words["json"].format(
            version=command.schema_version, program=program, name=command.name
        )
        lines += ["", output]
    return lines


def main() -> int:
    """Writes the generated documents, or with --check compares them."""
    parser = argparse.ArgumentParser(description="Generate the reference docs from the catalog.")
    parser.add_argument("--check", action="store_true", help="exit 1 if a file is out of date")
    files = {
        TARGET: render(),
        OPENAPI: render_openapi(),
        CLIENT: render_client(),
        CONFIGURATION: render_settings(),
        DATA: render_data(),
    }
    if parser.parse_args().check:
        stale = [
            path.relative_to(ROOT).as_posix()
            for path, content in files.items()
            if (path.read_text(encoding="utf-8") if path.exists() else "") != content
        ]
        for name in stale:
            sys.stderr.write(f"{name} is out of date: run scripts/dev scripts/generate_docs.py\n")
        return 1 if stale else 0
    for path, content in files.items():
        path.write_text(content, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
