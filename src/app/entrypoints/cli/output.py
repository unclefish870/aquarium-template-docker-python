"""The one place that writes user output (CLI-06): data to stdout, messages to stderr.

A structural test keeps every `print` of the program in this module.
"""

import json
import os
from collections.abc import Iterable, Mapping
from typing import TextIO

from app.platform.i18n import Translator

_RED = "\x1b[31m"
_RESET = "\x1b[0m"
_CLEAR_SCREEN = "\x1b[H\x1b[2J"


class Output:
    """Writes data and messages of one command.

    Args:
        stdout: Where data goes.
        stderr: Where messages, prompts and questions go.
        translator: Texts in the language of the call.
        no_color: `--no-color` was given; `NO_COLOR` and a stderr that is no terminal switch colors
            off too.
    """

    def __init__(
        self, stdout: TextIO, stderr: TextIO, translator: Translator, *, no_color: bool
    ) -> None:
        self._stdout = stdout
        self._stderr = stderr
        self._no_color = no_color
        self.translator = translator
        self._color = not no_color and "NO_COLOR" not in os.environ and stderr.isatty()

    def with_language(self, language: str) -> Output:
        """Returns an output for the same streams in another language.

        Raises:
            InvocationError: There are no texts in that language.
        """
        translator = self.translator.with_language(language)
        return Output(self._stdout, self._stderr, translator, no_color=self._no_color)

    def lines(self, lines: Iterable[str]) -> None:
        """Writes data lines to stdout."""
        for line in lines:
            print(line, file=self._stdout)

    def json(self, value: Mapping[str, object]) -> None:
        """Writes one JSON document to stdout (CLI-06)."""
        print(json.dumps(value, ensure_ascii=False, indent=2), file=self._stdout)

    def notes(self, lines: Iterable[str]) -> None:
        """Writes lines to stderr, for example the preview before a confirmation (CLI-07)."""
        for line in lines:
            print(line, file=self._stderr)

    def message(self, key: str, /, **params: object) -> None:
        """Writes a translated message to stderr."""
        print(self.translator.text(key, **params), file=self._stderr)

    def error(self, text: str) -> None:
        """Writes an error to stderr; the prefix carries the meaning, color only underlines it."""
        prefix = self.translator.text("cli.error_prefix")
        if self._color:
            prefix = f"{_RED}{prefix}{_RESET}"
        print(f"{prefix} {text}", file=self._stderr)

    def ask(self, stdin: TextIO, key: str, /, **params: object) -> str:
        """Asks a question on stderr and returns the answer read from stdin."""
        self.prompt(self.translator.text(key, **params) + " ")
        return stdin.readline().strip()

    def prompt(self, text: str) -> None:
        """Writes a prompt to stderr without a line break, so that stdout carries only data."""
        print(text, end="", file=self._stderr, flush=True)

    def end_line(self) -> None:
        """Ends the current prompt line on stderr, for example after Ctrl+D."""
        print(file=self._stderr)

    def clear_screen(self) -> None:
        """Clears the terminal (`cls` in the shell)."""
        print(_CLEAR_SCREEN, end="", file=self._stderr, flush=True)


def fallback_error(stderr: TextIO, text: str) -> None:
    """Writes an error when not even the texts could be loaded, so no translation exists."""
    print(f"Error: {text}", file=stderr)
