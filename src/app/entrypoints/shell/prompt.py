"""Line editing of the shell at a terminal: suggestions, highlighting and a menu (CLI-09).

Everything comes from the command catalog (CLI-02): the tab menu offers verbs, objects and options,
the highlighting marks the words that name a command. `prompt_toolkit` is imported here alone.
"""

import re
from collections.abc import Callable, Iterable, Sequence

# Any (QUA-02): the completion tree nests freely.
from typing import Any

from prompt_toolkit import PromptSession
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from prompt_toolkit.completion import CompleteEvent, Completer, Completion
from prompt_toolkit.document import Document
from prompt_toolkit.formatted_text import StyleAndTextTuples
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.input import Input
from prompt_toolkit.lexers import Lexer
from prompt_toolkit.output import ColorDepth, Output
from prompt_toolkit.styles import Style

from app.catalog.model import Command, Kind
from app.entrypoints.cli.output import ACCENT
from app.entrypoints.cli.parser import GLOBAL_OPTIONS

# What the shell itself understands besides the catalog (CLI-09).
SHELL_WORDS = ("cls", "exit")
_STYLE = Style.from_dict({"prompt": f"bold {ACCENT}", "command": ACCENT, "option": "#a3a3a3"})
_WORD = re.compile(r"\s+|\S+")


def completions(commands: Sequence[Command]) -> dict[str, Any]:
    """Returns what the tab menu offers: verb, then object, then the options of the command.

    Sessions (`serve`, `manage`, `shell`) are left out: they do not work inside the shell.
    """
    global_flags = {
        flag: None for flags, _ in GLOBAL_OPTIONS for flag in re.findall(r"--[\w-]+", flags)
    }
    tree: dict[str, Any] = dict.fromkeys(SHELL_WORDS)
    for command in commands:
        if command.session:
            continue
        own = {
            f"--{argument.name}": None
            for argument in command.arguments
            if not argument.positional and argument.kind not in {Kind.SECRET, Kind.REST}
        }
        options = own | global_flags
        if command.object is None:
            tree[command.verb] = options
        else:
            tree.setdefault(command.verb, {})[command.object] = options
    return tree


def command_words(commands: Sequence[Command]) -> frozenset[str]:
    """Returns the words that name a command: verbs and objects of the shell's catalog."""
    names = {
        word
        for command in commands
        if not command.session
        for word in (command.verb, command.object)
    }
    return frozenset({*names, *SHELL_WORDS} - {None})  # type: ignore[arg-type]  # without `None` only `str` is left


class CatalogCompleter(Completer):
    """Offers the next word from the tree of `completions`: verb, object, then options.

    prompt_toolkit's own `NestedCompleter` does not complete words that start with `-`.
    """

    def __init__(self, tree: dict[str, Any]) -> None:
        self._tree = tree

    def get_completions(
        self,
        document: Document,
        complete_event: CompleteEvent,  # noqa: ARG002 - the interface passes it
    ) -> Iterable[Completion]:
        """Returns the words that continue the line, filtered by what is typed of the last one."""
        *done, partial = document.text_before_cursor.split(" ")
        node: Any = self._tree
        for word in done:
            child = node.get(word)
            if isinstance(child, dict):
                node = child  # a verb or an object; an option or an argument stays at its level
        for name in node:
            if name.startswith(partial):
                yield Completion(name, start_position=-len(partial))


class CatalogLexer(Lexer):
    """Marks the first two words that name a command, and every `--option`."""

    def __init__(self, names: frozenset[str]) -> None:
        self._names = names

    def lex_document(self, document: Document) -> Callable[[int], StyleAndTextTuples]:
        """Returns the styled fragments of each line."""

        def line(number: int) -> StyleAndTextTuples:
            fragments: StyleAndTextTuples = []
            seen = 0
            for token in _WORD.findall(document.lines[number]):
                style = ""
                if token.startswith("-"):
                    style = "class:option"
                elif not token.isspace():
                    if seen < 2 and token in self._names:  # noqa: PLR2004 - verb and object
                        style = "class:command"
                    seen += 1
                fragments.append((style, token))
            return fragments

        return line


def make_session(
    commands: Sequence[Command],
    *,
    color: bool,
    input: Input | None = None,  # prompt_toolkit's own name; tests pass a pipe
    output: Output | None = None,
) -> PromptSession[str]:
    """Returns the editing session: history suggestions as you type, highlighting, a tab menu.

    Args:
        commands: The catalog.
        color: Whether the terminal may show colors (`NO_COLOR`, `--no-color`).
        input: Where the keys come from; the terminal if `None`.
        output: Where the screen goes; the terminal if `None`.
    """
    return PromptSession(
        history=InMemoryHistory(),
        auto_suggest=AutoSuggestFromHistory(),
        completer=CatalogCompleter(completions(commands)),
        complete_while_typing=False,
        lexer=CatalogLexer(command_words(commands)),
        style=_STYLE,
        color_depth=None if color else ColorDepth.DEPTH_1_BIT,
        input=input,
        output=output,
    )
