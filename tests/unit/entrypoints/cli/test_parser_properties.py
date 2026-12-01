"""The parser takes any command line without crashing (QUA-12)."""

import argparse
import contextlib

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.catalog.commands import COMMANDS
from app.entrypoints.cli.parser import (
    UsageError,
    build_parser,
    command_words,
    scan_global_options,
)

WORDS = st.sampled_from(
    ["set", "health", "status", "shell", "dir", "type", "file", "log.level", "--json", "-v", "-vv",
     "-q", "--lang", "de", "--yes", "-n", "--version", "--help", "--", "-", "--limit", "3", "x"]
)  # fmt: skip
ARGV = st.lists(WORDS | st.text(max_size=8), max_size=8)


@given(ARGV)
def test_any_command_line_parses_or_is_a_usage_error(argv: list[str]) -> None:
    parser = build_parser("myprog", COMMANDS)
    with contextlib.suppress(UsageError, argparse.ArgumentError):
        parser.parse_args(argv)


@given(ARGV)
def test_the_scan_of_global_options_never_fails(argv: list[str]) -> None:
    options = scan_global_options(argv)
    verb, obj = command_words(argv, COMMANDS)
    assert options.verbose >= 0
    assert verb is None or verb in argv
    assert obj is None or obj in argv


@pytest.mark.parametrize(
    ("argv", "version"),
    [(["--version"], True), (["-v", "--version"], True), (["status", "--version"], False)],
)
def test_version_counts_only_before_the_command(argv: list[str], version: bool) -> None:
    assert scan_global_options(argv).version is version


def test_lang_values_are_no_command_words() -> None:
    assert command_words(["--lang", "dir", "status"], COMMANDS) == ("status", None)
