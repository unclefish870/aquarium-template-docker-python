#!/usr/bin/env python3
"""The form of a commit message (GIT-08), checked by the commit-msg hook.

Conventional Commits with 50/72: a type of the list, an optional scope in lowercase, a subject of
at most 72 characters that starts in lowercase and does not end with a period, a blank line before a
body, body lines of at most 72 characters (a line with a link may be longer). Merge commits, the
message `git revert` writes (`Revert "…"`), and the `fixup!` and `squash!` commits a rebase folds
away, pass. What the message says stays the agent's and the review's (REV-02). Python 3.9 or newer,
the standard library only: the hook runs it with the host's python3, else in the dev container.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

TYPES = ("feat", "fix", "refactor", "perf", "docs", "test", "build", "ci", "chore", "revert")
SUBJECT = re.compile(rf"^(?:{'|'.join(TYPES)})(?:\([a-z0-9][a-z0-9-]*\))?!?: \S")
MOST = 72
SCISSORS = "# ------------------------ >8 ------------------------"


def _lines(message: str) -> list[str]:
    """The lines Git keeps: no comments, nothing after the scissors, no blank lines at the end."""
    lines = []
    for line in message.splitlines():
        if line.startswith(SCISSORS):
            break
        if not line.startswith("#"):
            lines.append(line.rstrip())
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _subject(subject: str) -> list[str]:
    """What breaks GIT-08 in the subject line."""
    if not SUBJECT.match(subject):
        kinds = ", ".join(TYPES)
        return [f"the subject is not '<type>(<scope>): <subject>' with a type of {kinds}"]
    text = subject.split(": ", 1)[1]
    found = []
    if text[0].isupper():
        found.append("the subject starts in lowercase after the colon")
    if text.endswith("."):
        found.append("the subject does not end with a period")
    return found


def problems(message: str) -> list[str]:
    """What breaks GIT-08 in a message; empty when its form is right."""
    lines = _lines(message)
    if not lines:
        return ["the message is empty"]
    subject = lines[0]
    if subject.startswith(("Merge ", 'Revert "', "fixup! ", "squash! ", "amend! ")):
        return []
    found = _subject(subject)
    if len(subject) > MOST:
        found.append(f"the subject has {len(subject)} characters, at most {MOST}")
    if len(lines) > 1 and lines[1]:
        found.append("a blank line separates the subject from the body")
    found += [
        f"line {number} has {len(line)} characters, at most {MOST}"
        for number, line in enumerate(lines[2:], 3)
        if len(line) > MOST and "://" not in line
    ]
    return found


def main(argv: list[str]) -> int:
    """Check the message file Git passes; name every problem and the rule."""
    found = problems(Path(argv[1]).read_text(encoding="utf-8"))
    for problem in found:
        sys.stderr.write(f"commit-msg: {problem} (GIT-08)\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
