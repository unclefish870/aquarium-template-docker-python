"""`/llms.txt`: a short plain-text guide for AI agents (UI-17, CLI-11).

Generated from pyproject.toml and the command catalog, in English like `--help --json` (CLI-06). It
names only what the README and docs/cli.md publish anyway.
"""

from collections.abc import Sequence

from app.catalog.model import Command
from app.entrypoints.cli.help import usage
from app.kernel.program import ProgramInfo
from app.platform.i18n import ENGLISH, Translator


def llms_txt(program: ProgramInfo, commands: Sequence[Command], t: Translator) -> str:
    """Returns the text of `/llms.txt` in the format of llmstxt.org.

    Args:
        program: Name, version, description and repository.
        commands: The catalog.
        t: The texts; the English ones are used.

    Returns:
        The text, ending with a line break.
    """
    name = program.name
    lines = [f"# {name}", ""]
    if program.description:
        lines += [f"> {program.description}", ""]
    lines += [
        f"Version {program.version}. Every function is a command of the CLI; the web interface "
        "calls the same use cases.",
        "",
        "## Discovery",
        "",
        f"- `{name} --help --json`: every command with its arguments, exit codes and the schema "
        "of its `--json` output",
        f"- `{name} <command> --json`: the result of one command as JSON",
        f"- `docker exec <container> {name} <command>`: run a command in the running container",
    ]
    if program.repository:
        lines += [
            "",
            "## Docs",
            "",
            f"- [README]({program.repository}#readme): what the program does, installation, use",
            f"- [Command reference]({program.repository}/blob/main/docs/cli.md): every command, "
            "generated from the catalog",
        ]
    # aquarium:begin block external-access
    lines += [
        "",
        "## Access from outside",
        "",
        "- `/api/openapi.json`: the API of every command, called with `Authorization: Bearer "
        "<token>` of an access",
        f"- `docker exec -i <container> {name} mcp --profile read`: the MCP server for an agent "
        "on the same computer; from another one `/mcp` with a token",
    ]
    if program.repository:
        lines += [
            f"- [API]({program.repository}/blob/main/docs/api.md): accesses, scopes, examples",
            f"- [MCP]({program.repository}/blob/main/docs/mcp.md): setup per AI client",
        ]
    # aquarium:end block external-access
    lines += ["", "## Commands", ""]
    lines += [
        f"- `{usage(name, command)}`: {t.text_in(ENGLISH, f'command.{command.key}.summary')}"
        for command in commands
    ]
    return "\n".join(lines) + "\n"
