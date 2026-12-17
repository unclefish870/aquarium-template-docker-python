#!/usr/bin/env python3
"""Traces that do not belong in Aquarium's repository: the public part of the check.

Aquarium reads as the finished product. What stays with its makers is found here:

- decision numbers of their own records: an E with two to four digits (a lint code such as
  `noqa: E501` or `ruff E501` is not one, nor `"E501"` in a list of a file),
- a working session named by its number: a number with a period in parentheses, or an ordinal
  before the word for a session,
- how the template came about: the words that tell where a thing comes from or what it was called
  before, and the milestones of its own build (a milestone, a space and its step; MW, S0, C4 or C5
  with a number or letter); a project's plan writes its steps with a hyphen (M1-S1), which stays,
- in a commit message or a pull request: a line that credits an AI tool (a co-author who is a
  person stays),
- German prose in an English text.

A text (a commit message, a pull request, release notes) is checked strictly: one German word is
enough, outside code and quotes: a label of the German interface is quoted (`"Zurück"`), and so
is a name with an umlaut. A file is checked leniently, since a few files hold German on purpose
(translations, the German headings of a project's documents): a line counts as German prose with
three German words, one of them a word that English never uses. The words and names are put
together from parts, so that this file is checked like every other one.

    python3 scripts/maintain/traces.py TEXT ...          check texts strictly; `-` reads stdin
    python3 scripts/maintain/traces.py --file FILE ...   check files of the repository leniently

Python 3.9 or newer, the standard library only: the commit-msg hook runs it with the host's
python3.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path


def _parts(listed: str) -> list[str]:
    """Words written with a hyphen inside, so that no listed word stands whole in this file."""
    return [word.replace("-", "") for word in listed.split()]


# Lint rules look like decision numbers: `noqa: E731` and `ruff E501` everywhere, `"E501"` in a
# list of a file such as pyproject.toml.
_LINT_CODE = re.compile(
    r"noqa: [A-Z0-9, ]*\bE\d{3}\b|\b(?:ruff|flake8|pycodestyle|pylint)\W+E\d{3}\b", re.IGNORECASE
)
_LINT_LIST = re.compile(r"\"E\d{3}\"")
DECISION = re.compile(r"\bE\d{2,4}\b")
SESSION = re.compile(r"\(\d{2,3}\.\)|\b\d{2,3}(?:st|[nr]d|th) " + "ses" + r"sion\b", re.IGNORECASE)
ORIGIN = re.compile(
    "|".join(rf"\b{word}\b" for word in _parts("insp-ired forme-rly"))
    + r"|\bwas "
    + "ren"
    + r"amed\b|\bused to be "
    + "ca"
    + r"lled\b"
    + r"|\bMW\d{1,2}[a-z]?\b|\bM\d{1,2} S\d{1,2}[a-z]?\b|\bS0[ab]\b|\bC[45][abdst]\d?\b",
    re.IGNORECASE,
)
_TOOLS = _parts("Cla-ude Gem-ini Copi-lot Cod-ex Cur-sor Ai-der Chat-GPT Qw-en Anti-gravity")
AGENT = re.compile(
    r"^\s*co-"
    + "authored"
    + r"-by:.*\b(?:"
    + "|".join(_TOOLS)
    + r"|bot)\b"
    + r"|\bgenerated (?:with|by) \[?(?:"
    + "|".join(_TOOLS)
    + r")\b"
    + r"|noreply@"
    + "anthropic"
    + r"\.com|\U0001f916",
    re.IGNORECASE,
)
# German words English never uses, and more German words that a line of German prose has.
_STRONG = _parts(
    "un-d ni-cht o-der wi-rd wer-den f-ür au-ch we-nn no-ch so-wie ei-ne ei-nen ü-ber si-ch "
    "sin-d z-um z-ur d-er d-as i-st n-ach"
)
_MORE = _parts("d-ie d-en d-em ei-n i-m z-u v-on a-ls m-it a-uf b-ei a-us w-ir i-ch")
_GERMAN_WORD = re.compile(r"\b(" + "|".join(_STRONG + _MORE) + r")\b", re.IGNORECASE)
_STRONG_SET = frozenset(_STRONG)
GERMAN_WORDS = 3  # the German words a line of German prose in a file has at least
_UMLAUT_WORD = re.compile(r"\w*[äöüÄÖÜß]\w*")
# Code and quotes in a text: what they hold is named, not written in the text's language.
_QUOTED = re.compile(r"`[^`]*`|\"[^\"]*\"|“[^”]*”")


@dataclass(frozen=True)
class Trace:
    """One trace in a text: its line, its kind and what was found."""

    line: int
    kind: str
    found: str

    def __str__(self) -> str:
        """The trace as `line <n>: <kind>: <found>`."""
        return f"line {self.line}: {self.kind}: {self.found}"


def _first(pattern: re.Pattern[str], line: str) -> str | None:
    match = pattern.search(line)
    return match.group(0) if match else None


def german_in_text(line: str) -> str | None:
    """A German word in a line of an English text, strictly: one is enough.

    Code and quotes are left out, and a word in capitals is an abbreviation (`DER`, `IST`).
    """
    prose = _QUOTED.sub(" ", line)
    umlaut = _first(_UMLAUT_WORD, prose)
    if umlaut:
        return umlaut
    for match in _GERMAN_WORD.finditer(prose):
        word = match.group(0)
        if word.lower() in _STRONG_SET and not word.isupper():
            return word
    return None


def german_in_file(line: str) -> str | None:
    """German prose in a line of a file, leniently: three German words, one English never uses."""
    words = {match.group(0).lower() for match in _GERMAN_WORD.finditer(line)}
    if len(words) >= GERMAN_WORDS and words & _STRONG_SET:
        return " ".join(sorted(words))
    return None


def _decision(line: str) -> str | None:
    return _first(DECISION, _LINT_CODE.sub("", line))


def _decision_in_file(line: str) -> str | None:
    return _decision(_LINT_LIST.sub("", line))


def _pattern(pattern: re.Pattern[str]) -> Callable[[str], str | None]:
    return lambda line: _first(pattern, line)


# A check of one line: what it found, or None. Only annotations name the types: the hook may run
# this file with Python 3.9, which does not evaluate them.
TEXT_KINDS: dict[str, Callable[[str], str | None]] = {
    "decision number": _decision,
    "session number": _pattern(SESSION),
    "how it came about": _pattern(ORIGIN),
    "line of an AI tool": _pattern(AGENT),
    "German": german_in_text,
}
FILE_KINDS: dict[str, Callable[[str], str | None]] = {
    "decision number": _decision_in_file,
    "session number": _pattern(SESSION),
    "how it came about": _pattern(ORIGIN),
    "German prose": german_in_file,
}


def in_lines(
    lines: Iterable[str], kinds: dict[str, Callable[[str], str | None]] | None = None
) -> list[Trace]:
    """Every trace in the lines, by the checks of `kinds` (the strict ones of a text by default)."""
    checks = TEXT_KINDS if kinds is None else kinds
    found = []
    for number, line in enumerate(lines, 1):
        for kind, check in checks.items():
            hit = check(line)
            if hit:
                found.append(Trace(number, kind, hit))
    return found


def in_text(text: str) -> list[Trace]:
    """Every trace in a text such as a commit message or a pull request, checked strictly."""
    return in_lines(text.splitlines())


def main(argv: list[str]) -> int:
    """Check each named text strictly, or with --file leniently; name every trace; exit 1 if any."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="+", metavar="TEXT", help="a text or file; - reads stdin")
    parser.add_argument("--file", action="store_true", help="check files of the repository")
    args = parser.parse_args(argv[1:])
    names, kinds = args.names, FILE_KINDS if args.file else TEXT_KINDS
    found = 0
    for name in names:
        try:
            text = sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8")
        except OSError as error:
            raise SystemExit(f"{name}: {error.strerror or error}") from None
        for trace in in_lines(text.splitlines(), kinds):
            sys.stderr.write(f"{name}: {trace}\n")
            found += 1
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
