#!/usr/bin/env python3
"""Generates docs/cli.md from the command catalog and the i18n texts (CLI-02, DOC-06, DOC-10).

    scripts/dev scripts/generate_docs.py           write the file
    scripts/dev scripts/generate_docs.py --check   exit 1 if the file is out of date

The structural tests run the check in the fast gate: a catalog change without regenerating is red.
"""

import argparse
import sys
from pathlib import Path

from app.catalog.commands import COMMANDS
from app.catalog.model import Command
from app.entrypoints.cli.help import usage
from app.entrypoints.cli.parser import GLOBAL_OPTIONS
from app.kernel.exit_codes import ExitCode
from app.platform.i18n import Translator, load_texts
from app.platform.system import read_program_info

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "docs" / "cli.md"

NOTICE = """\
> **English:** This document is bilingual. The English version comes first, the German version \
follows below. The English version is authoritative.
> **Deutsch:** Dieses Dokument ist zweisprachig. Zuerst kommt die englische Fassung, darunter die \
deutsche. Maßgeblich ist die englische Fassung.
>
> [English](#english) · [Deutsch](#deutsch)"""

ERROR_EXAMPLE = (
    '{"schema_version": 1, "error": {"message": "...", "exit_code": 4, "error_id": "E-3F9A"}}'
)

# Headings and phrases of the document itself; the command texts come from i18n.
WORDS = {
    "en": {
        "part": "English",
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
    },
    "de": {
        "part": "Deutsch",
        "intro": "Erzeugt aus dem Befehlskatalog (`scripts/generate_docs.py`); nicht ändern.",
        "form": "Form der Befehle",
        "options": "Globale Optionen",
        "option": "Option",
        "meaning": "Bedeutung",
        "commands": "Befehle",
        "verbs": "Verben",
        "verb": "Verb",
        "verbs_intro": "Jedes Verb hat eine feste Bedeutung (CLI-04); neue Verben kommen hierher.",
        "errors": "Fehler mit `--json`",
        "errors_intro": "Ein gescheiterter Befehl schreibt seinen Fehler auch auf stdout; "
        "`error_id` ist `null` bei einer abgewiesenen Eingabe. `--help --json` liefert das "
        "Schema als `error_output_schema`.",
        "arguments": "Argumente",
        "argument": "Argument",
        "examples": "Beispiele",
        "codes": "Exit-Codes",
        "code": "Code",
        "json": "Ausgabe mit `--json`: Schema-Version {version}; `{program} {name} --help --json` "
        "zeigt das Schema.",
        "level": "Berechtigungsstufe: `{level}`.",
        "confirm": "Fragt nach; `--yes` bestätigt, `--dry-run` zeigt nur die Wirkung.",
        "dry_run": "Ändert Daten; `--dry-run` zeigt nur die Wirkung.",
        "session": "Startet eine Sitzung; nicht als MCP-Werkzeug verfügbar.",
    },
}


def render() -> str:
    """Returns the content of docs/cli.md."""
    program = read_program_info(ROOT / "pyproject.toml").name
    texts = load_texts(ROOT / "config" / "frontend" / "i18n")
    parts = [_part(program, Translator(texts, language)) for language in ("en", "de")]
    title = "# Command reference · Befehlsreferenz"
    return "\n\n".join([title, NOTICE, parts[0], "---", parts[1]]) + "\n"


def _part(program: str, t: Translator) -> str:
    words = WORDS[t.language]
    lines = [f"## {words['part']}", "", words["intro"], "", f"### {words['form']}", ""]
    lines += [
        "```text",
        f"{program} [options] <verb> [<object>] [<arguments>] [--options]",
        "```",
        "",
    ]
    lines += [
        f"### {words['options']}",
        "",
        f"| {words['option']} | {words['meaning']} |",
        "| --- | --- |",
    ]
    lines += [f"| `{flags}` | {t.text(f'option.{key}')} |" for flags, key in GLOBAL_OPTIONS]
    lines += ["", f"### {words['verbs']}", "", words["verbs_intro"], ""]
    lines += [f"| {words['verb']} | {words['meaning']} |", "| --- | --- |"]
    verbs = dict.fromkeys(command.verb for command in COMMANDS)
    lines += [f"| `{verb}` | {t.text(f'verb.{verb}')} |" for verb in verbs]
    lines += ["", f"### {words['commands']}"]
    for command in COMMANDS:
        lines += ["", *_command(program, command, t)]
    lines += [
        "",
        f"### {words['codes']}",
        "",
        f"| {words['code']} | {words['meaning']} |",
        "| --- | --- |",
    ]
    lines += [
        f"| `{code.value}` | {t.text(f'exit_code.{code.name.lower()}')} |" for code in ExitCode
    ]
    lines += ["", f"### {words['errors']}", "", words["errors_intro"], ""]
    lines += ["```json", ERROR_EXAMPLE, "```"]
    return "\n".join(lines)


def _command(program: str, command: Command, t: Translator) -> list[str]:
    words = WORDS[t.language]
    key = command.key
    summary = t.text(f"command.{key}.summary")
    lines = [f"#### `{command.name}`", "", f"{summary[:1].upper()}{summary[1:]}.", ""]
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
            label = f"<{argument.name}>" if argument.positional else f"--{argument.name}"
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
    """Writes docs/cli.md, or with --check compares it."""
    parser = argparse.ArgumentParser(description="Generate docs/cli.md from the command catalog.")
    parser.add_argument("--check", action="store_true", help="exit 1 if docs/cli.md is out of date")
    content = render()
    if parser.parse_args().check:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current != content:
            sys.stderr.write(
                "docs/cli.md is out of date: run scripts/dev scripts/generate_docs.py\n"
            )
            return 1
        return 0
    TARGET.write_text(content, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
