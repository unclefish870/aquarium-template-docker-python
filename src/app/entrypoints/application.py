"""What bootstrap.py hands to the entry points: the wired program and the terminal it talks to."""

import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TextIO

from app.catalog.model import Command
from app.kernel.exit_codes import ExitCode
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import Settings
from app.platform.i18n import Translator
from app.platform.secrets import SecretsReader


@dataclass(frozen=True, slots=True)
class Terminal:
    """The streams of a CLI or shell session; tests pass their own.

    Attributes:
        no_color: `--no-color` was given when the session started; each line may add it too.
    """

    stdin: TextIO = field(default_factory=lambda: sys.stdin)
    stdout: TextIO = field(default_factory=lambda: sys.stdout)
    stderr: TextIO = field(default_factory=lambda: sys.stderr)
    no_color: bool = False


@dataclass(frozen=True, slots=True)
class StartOptions:
    """The global options the entry point knows before the program is wired.

    Attributes:
        language: `--lang`, if given.
        console_level: The level of the stderr log for this call (LOG-04); `None` for a service
            without `-v` or `-q`, which logs at `log.level`.
        peek_settings: Read the user settings without creating, repairing or migrating them, for
            `--help` and `--version`, which must work even without a writable `/data`.
        prepare_data: Bring the program's data up to date: create or migrate the settings file,
            apply pending database migrations (DAT-04). Off for `--help`, `--version` and the
            commands that work on data of any version (`Command.prepares_data`); they read the
            settings without changing them.
        check_volume: Check the data volume (CTR-13). Off for `--help`, `--version`, `health`
            and the children of `serve`, which checked it before it started them.
    """

    language: str | None
    console_level: int | None
    peek_settings: bool = False
    prepare_data: bool = True
    check_volume: bool = True


type Session = Callable[["Application", Terminal, Sequence[str]], ExitCode]
"""Runs a session command such as `shell` until it ends; the words are those a `REST` argument
hands on (`manage`), empty for the others."""


@dataclass(frozen=True, slots=True)
class Application:
    """The wired program.

    Attributes:
        program: Name, version and platform.
        paths: The program paths.
        settings: The settings in effect.
        translator: Texts in the language in effect.
        commands: The command catalog.
        actions: The use case of every command that is no session, by command key.
        sessions: The runner of every session command, by command key.
        config_sources: The files and variables the settings came from, for the `run_started` event.
        secrets: The secrets reader; values it reads are masked in every log (SEC-05, LOG-11).
    """

    program: ProgramInfo
    paths: AppPaths
    settings: Settings
    translator: Translator
    commands: tuple[Command, ...]
    actions: Mapping[str, Callable[..., object]] = field(hash=False)
    sessions: Mapping[str, Session] = field(hash=False)
    config_sources: tuple[str, ...]
    secrets: SecretsReader

    def command(self, verb: str, obj: str | None) -> Command | None:
        """Returns the command with this verb and object, if it exists."""
        return next((c for c in self.commands if c.verb == verb and c.object == obj), None)
