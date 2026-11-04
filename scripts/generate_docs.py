#!/usr/bin/env python3
"""Generates the reference documents from the command catalog and the settings definition.

docs/cli.md, docs/openapi.json and the browser's API client come from the catalog, the table of
the settings users change in docs/configuration.md from config/settings/settings.xml.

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
from pathlib import Path

import client_code
from app.catalog.commands import COMMANDS
from app.catalog.model import Command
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
SETTINGS = ROOT / "config" / "settings"
_REGION = re.compile(r"(<!-- generated: settings -->\n).*?(<!-- end generated -->)", re.DOTALL)
_BLOCK = re.compile(r"aquarium:(begin|end) block ([\w-]+)")

ERROR_EXAMPLE = (
    '{"schema_version": 1, "error": {"message": "...", "exit_code": 4, "error_id": "E-3F9A", '
    '"argument": null}}'
)

# Headings and phrases of the document itself, which is English (DOC-06); the command texts come
# from i18n.
WORDS = {
    "intro": "Generated from the command catalog (`scripts/generate_docs.py`); do not edit.",
    "form": "Command form",
    "options": "Global options",
    "option": "Option",
    "meaning": "Meaning",
    "commands": "Commands",
    "verbs": "Verbs",
    "verb": "Verb",
    "verbs_intro": "Every verb has one fixed meaning (CLI-04); new verbs are added here.",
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
    "session": "Starts a session; not available as an MCP tool.",
}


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
            _values(setting),
            f"`{setting.default}`" if setting.default else "empty",
            ", ".join(setting.scopes) or "only the environment",
            f"`{setting.environment}`" if setting.environment else "\N{EN DASH}",
            "at the next start" if setting.restart else "at once",
            texts.text(setting.help),
            marker,
        )
        lines.append(("| " + " | ".join(cells) + " |").replace("|  |", "| |"))
    current = CONFIGURATION.read_text(encoding="utf-8")
    table = "\n".join(lines) + "\n"
    return _REGION.sub(lambda found: found[1] + table + found[2], current, count=1)


def _values(setting: SettingDefinition) -> str:
    if setting.type == "bool":
        return "`true`, `false`"
    if setting.type == "enum":
        return ", ".join(f"`{choice}`" for choice in setting.choices)
    if setting.type == "int":
        return f"whole number, {setting.allowed()}"
    return "text" if setting.pattern is None else f"text matching `{setting.pattern}`"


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
    lines = [words["intro"], "", f"## {words['form']}", ""]
    lines += [
        "```text",
        f"{program} [options] <verb> [<object>] [<arguments>] [--options]",
        "```",
        "",
    ]
    lines += [
        f"## {words['options']}",
        "",
        f"| {words['option']} | {words['meaning']} |",
        "| --- | --- |",
    ]
    lines += [f"| `{flags}` | {t.text(f'option.{key}')} |" for flags, key in GLOBAL_OPTIONS]
    lines += ["", f"## {words['verbs']}", "", words["verbs_intro"], ""]
    lines += [f"| {words['verb']} | {words['meaning']} |", "| --- | --- |"]
    verbs = dict.fromkeys(command.verb for command in COMMANDS)
    lines += [f"| `{verb}` | {t.text(f'verb.{verb}')} |" for verb in verbs]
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
        f"| `{code.value}` | {t.text(f'exit_code.{code.name.lower()}')} |" for code in ExitCode
    ]
    lines += ["", f"## {words['errors']}", "", words["errors_intro"], ""]
    lines += ["```json", ERROR_EXAMPLE, "```"]
    return "\n".join(lines)


def _command(program: str, command: Command, t: Translator) -> list[str]:
    words = WORDS
    key = command.key
    summary = t.text(f"command.{key}.summary")
    lines = [f"### `{command.name}`", "", f"{summary[:1].upper()}{summary[1:]}.", ""]
    lines += [
        t.text(f"command.{key}.description"),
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
            lines.append(f"| `{label}` | {t.text(f'command.{key}.arguments.{argument.name}')} |")
        lines.append("")
    lines += [
        f"{words['examples']}:",
        "",
        "```text",
        *(f"{program} {e}" for e in command.examples),
        "```",
        "",
    ]
    codes = ", ".join(f"`{code.value}`" for code in command.exit_codes)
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
    """Writes docs/cli.md and docs/openapi.json, or with --check compares them."""
    parser = argparse.ArgumentParser(description="Generate the reference docs from the catalog.")
    parser.add_argument("--check", action="store_true", help="exit 1 if a file is out of date")
    files = {
        TARGET: render(),
        OPENAPI: render_openapi(),
        CLIENT: render_client(),
        CONFIGURATION: render_settings(),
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
