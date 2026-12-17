#!/usr/bin/env python3
"""A commit message of Aquarium itself: its form and no traces.

The form is the one every project keeps (GIT-08, scripts/commit_message.py), and Aquarium's own
messages always have a body that says what changed and why. They also carry none of the traces of
scripts/maintain/traces.py: no decision or session number, nothing about how the template came
about, no line that credits an AI tool, no German.
The commit-msg hook runs this check instead of the form alone while this folder exists, that is
in the template's own repository and its forks.

    python3 scripts/maintain/check_commit.py MESSAGE_FILE

The rules for commits: MAINTAINING.md and CONTRIBUTING.md.

Python 3.9 or newer, the standard library only: the hook runs it with the host's python3.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]  # scripts/: the shared modules

import commit_message  # noqa: E402
from maintain import traces  # noqa: E402

# The messages Git writes itself or a rebase folds away: the form check lets them pass.
_EXEMPT = ("Merge ", 'Revert "', "fixup! ", "squash! ", "amend! ")


def problems(message: str) -> list[str]:
    """What breaks the form or leaves a trace; empty when the message is right."""
    found = [f"{problem} (GIT-08)" for problem in commit_message.problems(message)]
    # The lines Git keeps, as the form check reads them: no comments, nothing below the scissors.
    kept = commit_message._lines(message)
    exempt = kept and kept[0].startswith(_EXEMPT)
    if kept and not exempt and not any(kept[2:]):
        found.append("the message needs a body that says what changed and why (MAINTAINING.md)")
    return found + [str(trace) for trace in traces.in_lines(kept)]


def main(argv: list[str]) -> int:
    """Check the message file Git passes; name every problem."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("message_file", metavar="MESSAGE_FILE", help="the file Git passes")
    path = Path(parser.parse_args(argv[1:]).message_file)
    try:
        found = problems(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise SystemExit(f"commit-msg: {path}: {error.strerror or error}") from None
    for problem in found:
        sys.stderr.write(f"commit-msg: {problem}\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
