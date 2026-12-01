"""The line editing of the shell at a terminal (CLI-09, CLI-12): tab menu and highlighting."""

from prompt_toolkit.completion import CompleteEvent
from prompt_toolkit.document import Document
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from app.catalog.commands import COMMANDS
from app.entrypoints.shell.prompt import CatalogLexer, command_words, completions, make_session


def test_the_tab_menu_offers_verbs_objects_and_options_of_the_catalog() -> None:
    tree = completions(COMMANDS)
    assert {"cls", "exit", "dir", "health", "status"} <= set(tree)
    assert {"job", "audit"} <= set(tree["dir"])
    assert "--status" in tree["dir"]["job"]
    assert {"--json", "--dry-run"} <= set(tree["dir"]["job"])  # the global options work anywhere


def test_sessions_are_not_offered_because_they_do_not_work_in_the_shell() -> None:
    tree = completions(COMMANDS)
    assert not {"serve", "manage", "shell"} & set(tree)


def test_the_first_two_words_that_name_a_command_are_highlighted() -> None:
    lexer = CatalogLexer(command_words(COMMANDS))
    fragments = lexer.lex_document(Document("dir job --status failed job"))(0)
    styles = [(fragment[0], fragment[1]) for fragment in fragments if fragment[1].strip()]
    assert styles == [
        ("class:command", "dir"),
        ("class:command", "job"),
        ("class:option", "--status"),
        ("", "failed"),
        ("", "job"),  # a third word is an argument, even if it is named like an object
    ]


def test_a_session_reads_a_line_and_completes_from_the_catalog() -> None:
    with create_pipe_input() as keys:
        session = make_session(COMMANDS, color=False, input=keys, output=DummyOutput())
        keys.send_text("health --json\r")
        assert session.prompt("> ") == "health --json"
        completer = session.completer
        assert completer is not None
        found = completer.get_completions(Document("dir j"), CompleteEvent())
        assert [completion.text for completion in found] == ["job"]
        found = completer.get_completions(Document("dir job --st"), CompleteEvent())
        assert [completion.text for completion in found] == ["--status"]
