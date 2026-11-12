"""The one place that writes user output (CLI-06): data to stdout, messages to stderr.

A structural test keeps every `print` of the program in this module, and every use of rich: the
only place where colors come in. Foreign text (file names, values) is escaped by `_shown` and never
read as rich markup, because a styled line is built from `Text` parts, not from a markup string.
"""

import codecs
import getpass
import io
import json
import os
import sys
import typing
from collections.abc import Buffer, Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from typing import IO, TextIO

from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskID,
    TextColumn,
    TimeElapsedColumn,
)
from rich.text import Text

from app.entrypoints.cli.styled import FAIL_MARK, FLAIR, OK_MARK, Role, Styled
from app.platform.i18n import Translator
from app.platform.log import escaped
from app.platform.system import read_banner

_CLEAR_SCREEN = "\x1b[H\x1b[2J"
# The accent color of the program: the dark value of `color-accent` in config/frontend/ui.json (a
# structural test keeps them equal). It marks banner, commands, options, IDs and the prompt, and
# never carries a meaning. rich converts it for terminals with 256 or 16 colors.
ACCENT = "#6aa9e3"
_STYLES: dict[Role, str] = {
    "heading": "bold",
    "accent": ACCENT,
    "dim": "dim",
    "ok": "green",
    "error": "bold red",
    "warning": "yellow",
    "mark_ok": "green",
    "mark_fail": "bold red",
    "mark_none": "",
}


class Output:
    """Writes data and messages of one command.

    Args:
        stdout: Where data goes.
        stderr: Where messages, prompts and questions go.
        translator: Texts in the language of the call.
        no_color: `--no-color` was given; `NO_COLOR` and a stream that is no terminal switch colors
            off too.
        quiet: `-q` was given: no flair (banner, marks), as for a pipe (CLI-12).
    """

    def __init__(
        self,
        stdout: TextIO,
        stderr: TextIO,
        translator: Translator,
        *,
        no_color: bool,
        quiet: bool = False,
    ) -> None:
        self._stdout = stdout
        self._stderr = stderr
        self._no_color = no_color
        self._quiet = quiet
        self.translator = translator
        self._consoles: dict[int, Console] = {}
        self._bar_shown = False  # a progress bar is on stderr: lines go through its console

    def with_language(self, language: str) -> Output:
        """Returns an output for the same streams in another language.

        Raises:
            InvocationError: There are no texts in that language.
        """
        translator = self.translator.with_language(language)
        return Output(
            self._stdout, self._stderr, translator, no_color=self._no_color, quiet=self._quiet
        )

    def lines(self, lines: Iterable[str]) -> None:
        """Writes data lines to stdout; the parts of a `Styled` line show their roles in color."""
        for line in lines:
            self._write(self._stdout, line, breaks=False)

    def data(self) -> IO[bytes]:
        """Stdout for bytes, such as an exported CSV file; text written to it stays as it is."""
        self._stdout.flush()
        binary: IO[bytes] | None = getattr(self._stdout, "buffer", None)
        return binary if binary is not None else typing.cast("IO[bytes]", _TextBytes(self._stdout))

    def json(self, value: Mapping[str, object]) -> None:
        """Writes one JSON document to stdout (CLI-06)."""
        text = json.dumps(value, ensure_ascii=False, indent=2)
        print("".join(_json_char(char) for char in text), file=self._stdout)

    def notes(self, lines: Iterable[str]) -> None:
        """Writes lines to stderr, for example the preview before a confirmation (CLI-07)."""
        for line in lines:
            self._write(self._stderr, line)

    def message(self, key: str, /, **params: object) -> None:
        """Writes a translated message to stderr."""
        self._write(self._stderr, self.translator.text(key, **params))

    def mark(self, key: str, /, *, ok: bool, **params: object) -> None:
        """Writes a translated message to stderr, led by a check mark or a cross at a terminal.

        The mark is flair (CLI-12): the words carry the meaning, so a pipe or `-q` gets them alone.
        """
        mark: Styled = Styled(
            ("mark_ok", OK_MARK) if ok else ("mark_fail", FAIL_MARK),
            self.translator.text(key, **params),
        )
        self._write(self._stderr, mark)

    def warning(self, key: str, /, **params: object) -> None:
        """Writes a warning to stderr, such as what a question is about to do (CLI-12)."""
        self._write(self._stderr, Styled(("warning", self.translator.text(key, **params))))

    def footer(self, text: str) -> None:
        """Writes the summary below a list to stderr, dim, for a person at a terminal only."""
        if self._flair(self._stderr):
            self._write(self._stderr, Styled(("dim", text)))

    @contextmanager
    def progress(self, label: str) -> Iterator[Callable[[int, int], None] | None]:
        """Shows the progress of a job on stderr while the block runs, at a terminal only.

        Yields:
            A function to call with the items handled and all items, which shows the bar from
            its first call and writes `47 percent completed`; `None` where there is no bar (a
            pipe, `-q`), so that nobody asks for numbers for nothing.
        """
        if not self._flair(self._stderr):
            yield None
            return
        bar = Progress(
            SpinnerColumn(style=ACCENT),
            TextColumn(label.replace("{", "{{").replace("}", "}}"), markup=False),
            BarColumn(complete_style=ACCENT, finished_style=ACCENT),
            TextColumn("{task.fields[text]}", markup=False),
            TimeElapsedColumn(),
            console=self._console(self._stderr),
            transient=True,
        )
        tasks: list[TaskID] = []

        def update(handled: int, total: int) -> None:
            percent = handled * 100 // total
            text = self.translator.text(
                "cli.progress", percent=percent, handled=f"{handled:,}", total=f"{total:,}"
            )
            if not tasks:
                bar.start()
                self._bar_shown = True
                tasks.append(bar.add_task("", total=total, completed=handled, text=text))
            else:
                bar.update(tasks[0], total=total, completed=handled, text=text)

        try:
            yield update
        finally:
            bar.stop()
            self._bar_shown = False

    def error(self, text: str) -> None:
        """Writes an error to stderr; the prefix carries the meaning, color only underlines it."""
        prefix = self.translator.text("cli.error_prefix")
        self._write(self._stderr, Styled(("error", prefix), " ", text))

    def hint(self, key: str, /, **params: object) -> None:
        """Writes a hint to stderr that tells what to do next (CLI-12)."""
        prefix = self.translator.text("cli.hint_prefix")
        self._write(self._stderr, Styled(("dim", prefix), " ", self.translator.text(key, **params)))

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

    def banner(self, *, data: bool = False) -> None:
        """Writes the banner in the accent color, for a person at a terminal only (CLI-05).

        Args:
            data: Write it to stdout, as `--version` does; otherwise to stderr, as the shell does.
        """
        stream = self._stdout if data else self._stderr
        if not self._flair(stream):
            return
        for line in (*read_banner().splitlines(), ""):
            self._write(stream, Styled(("accent", line)))

    def _flair(self, stream: TextIO) -> bool:
        """Whether this stream gets what only people at a terminal get: banner and marks."""
        return not self._quiet and stream.isatty()

    def _paints(self, stream: TextIO) -> bool:
        return not self._no_color and "NO_COLOR" not in os.environ and stream.isatty()

    def _write(self, stream: TextIO, line: str, *, breaks: bool = True) -> None:
        """Writes one line; a styled one in color if the stream is a terminal that shows it.

        The flair parts of a styled line (marks) are left out where the stream gets no flair.
        """
        if isinstance(line, Styled):
            flair = self._flair(stream)
            segments = [(text, role) for text, role in line.segments if flair or role not in FLAIR]
            if self._paints(stream) and any(role for _, role in segments):
                text = Text()
                for part, role in segments:
                    text.append(_shown(part, breaks=breaks), style=_STYLES[role] if role else None)
                self._console(stream).print(text)
                return
            line = "".join(part for part, _ in segments)
        if self._bar_shown and stream is self._stderr:
            self._console(stream).print(Text(_shown(line, breaks=breaks)))
            return
        print(_shown(line, breaks=breaks), file=stream)

    def _console(self, stream: TextIO) -> Console:
        key = id(stream)
        if key not in self._consoles:
            # Text is never markup, and rich must neither wrap nor crop a line: the terminal does.
            self._consoles[key] = Console(
                file=stream,
                force_terminal=True,
                no_color=not self._paints(stream),
                markup=False,
                highlight=False,
                emoji=False,
                soft_wrap=True,
            )
        return self._consoles[key]


class _TextBytes(io.RawIOBase):
    """Bytes written as UTF-8 text to a text stream without a byte buffer, as in tests."""

    def __init__(self, text: TextIO) -> None:
        super().__init__()
        self._text = text
        self._decoder = codecs.getincrementaldecoder("utf-8")()

    def writable(self) -> bool:
        """Always: it only writes."""
        return True

    def write(self, data: Buffer, /) -> int:
        """Writes the bytes as text."""
        chunk = bytes(data)
        self._text.write(self._decoder.decode(chunk))
        return len(chunk)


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
