"""The one place that writes user output (CLI-06): data to stdout, messages to stderr.

A structural test keeps every `print` of the program in this module.
"""

import getpass
import json
import os
import sys
from collections.abc import Iterable, Mapping
from typing import TextIO

from app.platform.i18n import Translator
from app.platform.log import escaped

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
            print(_shown(line, breaks=False), file=self._stdout)

    def json(self, value: Mapping[str, object]) -> None:
        """Writes one JSON document to stdout (CLI-06)."""
        text = json.dumps(value, ensure_ascii=False, indent=2)
        print("".join(_json_char(char) for char in text), file=self._stdout)

    def notes(self, lines: Iterable[str]) -> None:
        """Writes lines to stderr, for example the preview before a confirmation (CLI-07)."""
        for line in lines:
            print(_shown(line), file=self._stderr)

    def message(self, key: str, /, **params: object) -> None:
        """Writes a translated message to stderr."""
        print(_shown(self.translator.text(key, **params)), file=self._stderr)

    def error(self, text: str) -> None:
        """Writes an error to stderr; the prefix carries the meaning, color only underlines it."""
        prefix = self.translator.text("cli.error_prefix")
        if self._color:
            prefix = f"{_RED}{prefix}{_RESET}"
        print(f"{prefix} {_shown(text)}", file=self._stderr)

    def ask(self, stdin: TextIO, key: str, /, **params: object) -> str:
        """Asks a question on stderr and returns the answer read from stdin."""
        self.prompt(self.translator.text(key, **params) + " ")
        return stdin.readline().strip()

    def ask_secret(self, stdin: TextIO, key: str, /, **params: object) -> str:
        """Asks for a secret on stderr; on the process's terminal without echo (SEC-09)."""
        prompt = _shown(self.translator.text(key, **params)) + " "
        if stdin is sys.stdin:
            return getpass.getpass(prompt, stream=self._stderr)
        self.prompt(prompt)
        return stdin.readline().rstrip("\r\n")

    def prompt(self, text: str) -> None:
        """Writes a prompt to stderr without a line break, so that stdout carries only data."""
        print(_shown(text), end="", file=self._stderr, flush=True)

    def end_line(self) -> None:
        """Ends the current prompt line on stderr, for example after Ctrl+D."""
        print(file=self._stderr)

    def clear_screen(self) -> None:
        """Clears the terminal (`cls` in the shell)."""
        print(_CLEAR_SCREEN, end="", file=self._stderr, flush=True)


def fallback_error(stderr: TextIO, text: str) -> None:
    """Writes an error when not even the texts could be loaded, so no translation exists."""
    print(f"Error: {_shown(text)}", file=stderr)


def _shown(text: str, *, breaks: bool = True) -> str:
    """The text with control and format characters escaped as in the log (SEC-01).

    A file name could otherwise steer the terminal: set its title, clear it or reverse the text.
    Tabs stay, and line breaks unless `breaks` is false: a data line is one line, so a name with
    a line break cannot forge a second one. The colors this module adds itself are added after.
    """
    kept = "\t\n" if breaks else "\t"
    if text.isprintable():
        return text
    return "".join(char if char.isprintable() or char in kept else escaped(char) for char in text)


def _json_char(char: str) -> str:
    """JSON escapes what `json.dumps` leaves raw with `ensure_ascii=False`: C1, DEL, bidi marks."""
    if char.isprintable() or char in "\n":
        return char
    data = char.encode("utf-16-be")
    return "".join(f"\\u{int.from_bytes(data[i : i + 2]):04x}" for i in range(0, len(data), 2))
