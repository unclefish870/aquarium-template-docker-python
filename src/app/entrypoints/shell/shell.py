"""The interactive shell (CLI-09): the commands of single calls, plus `cls` and `exit`."""

import contextlib
import shlex
import sys
from collections.abc import Sequence

from app.entrypoints.application import Application, Terminal
from app.entrypoints.cli.output import Output
from app.entrypoints.cli.run import execute
from app.kernel.exit_codes import ExitCode
from app.platform.system import read_banner

with contextlib.suppress(ImportError):
    import readline  # noqa: F401 - line editing and history for input()


def run_shell(
    app: Application,
    terminal: Terminal,
    arguments: Sequence[str] = (),  # noqa: ARG001
) -> ExitCode:
    """Reads and runs commands until `exit` or the end of the input (Ctrl+D)."""
    output = Output(terminal.stdout, terminal.stderr, app.translator, no_color=terminal.no_color)
    _greet(app, terminal, output)
    sessions = {command.verb for command in app.commands if command.session}
    names = {name for command in app.commands for name in (command.verb, command.object) if name}
    while True:
        try:
            line = _read(terminal, output, f"{app.program.name}> ")
        except EOFError:
            output.end_line()
            return ExitCode.SUCCESS
        except KeyboardInterrupt:
            output.end_line()
            continue
        try:
            words = shlex.split(line)
        except ValueError:
            output.message("shell.unclosed_quote")
            continue
        if not words:
            continue
        command = [word for word in words if not word.startswith("-")][:2]
        if words[0] == "exit":
            return ExitCode.SUCCESS
        if words[0] == "cls":
            output.clear_screen()
        elif any(word != word.lower() and word.lower() in names for word in command):
            # One name per thing (CLI-08): a hint, never an alias.
            output.message("shell.lowercase", command=" ".join(word.lower() for word in command))
        elif words[0] in sessions:
            output.message("shell.session", command=words[0])
        else:
            execute(app, words, terminal)


def _greet(app: Application, terminal: Terminal, output: Output) -> None:
    """The banner for a person at a terminal, never for a pipe (CLI-09), then the welcome."""
    if terminal.stdout.isatty():
        output.notes([*read_banner().splitlines(), ""])
    output.message("shell.welcome", program=app.program.name, version=app.program.version)


def _read(terminal: Terminal, output: Output, prompt: str) -> str:
    """Reads one line; on a terminal with line editing, otherwise with the prompt on stderr."""
    if terminal.stdin is sys.stdin and sys.stdin.isatty() and sys.stdout.isatty():
        return input(prompt)
    output.prompt(prompt)
    line = terminal.stdin.readline()
    if not line:
        raise EOFError
    return line
