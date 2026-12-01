"""The interactive shell (CLI-09): the commands of single calls, plus `cls` and `exit`.

The shell is announced to the command line's steward as a session, each of its lines once more as
a call of its own (DAT-11).
"""

import os
import shlex
import sys
from collections.abc import Sequence

from prompt_toolkit import PromptSession

from app.entrypoints.application import Application, Terminal
from app.entrypoints.cli.calls import LINE, Call
from app.entrypoints.cli.output import Output
from app.entrypoints.cli.run import execute
from app.entrypoints.shell.prompt import make_session
from app.kernel.exit_codes import ExitCode


def run_shell(
    app: Application,
    terminal: Terminal,
    arguments: Sequence[str] = (),  # noqa: ARG001 - every session runner takes the arguments
) -> ExitCode:
    """Reads and runs commands until `exit` or the end of the input (Ctrl+D)."""
    output = Output(terminal.stdout, terminal.stderr, app.translator, no_color=terminal.no_color)
    _greet(app, output)
    session = _editor(app, terminal)
    sessions = {command.verb for command in app.commands if command.session}
    names = {name for command in app.commands for name in (command.verb, command.object) if name}
    while True:
        try:
            line = _read(terminal, output, f"{app.program.name}> ", session)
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
            output.banner()
        elif any(word != word.lower() and word.lower() in names for word in command):
            # One name per thing (CLI-08): a hint, never an alias.
            output.message("shell.lowercase", command=" ".join(word.lower() for word in command))
        elif words[0] in sessions:
            output.message("shell.session", command=words[0])
        else:
            _line(app, words, " ".join(command), terminal)


def _line(app: Application, words: Sequence[str], what: str, terminal: Terminal) -> None:
    """Runs one line; announced to the command line's steward on its own (DAT-11).

    A line is never started again: the shell read it from the standard input.
    """
    calls = app.calls
    if calls is None:
        execute(app, words, terminal)
        return
    key = calls.begin(LINE, what or "shell", pid=os.getpid())
    code = execute(app, words, terminal, Call(key, 1, calls.socket))
    calls.ended(key, code=int(code))


def _editor(app: Application, terminal: Terminal) -> PromptSession[str] | None:
    """The line editing for a person at a terminal; a pipe or a test reads plain lines."""
    if terminal.stdin is sys.stdin and sys.stdin.isatty() and sys.stdout.isatty():
        color = not terminal.no_color and "NO_COLOR" not in os.environ
        return make_session(app.commands, color=color)
    return None


def _greet(app: Application, output: Output) -> None:
    """The banner for a person at a terminal, never for a pipe (CLI-09), then the welcome."""
    output.banner()
    output.message("shell.welcome", program=app.program.name, version=app.program.version)


def _read(
    terminal: Terminal, output: Output, prompt: str, session: PromptSession[str] | None
) -> str:
    """Reads one line; at a terminal with line editing, otherwise with the prompt on stderr."""
    if session is not None:
        return session.prompt([("class:prompt", prompt)])
    output.prompt(prompt)
    line = terminal.stdin.readline()
    if not line:
        raise EOFError
    return line
