"""Lines of text that know which of their parts stand out (CLI-12).

A `Styled` line is an ordinary string, so help, documents and tests read it as before. Only
`Output` (output.py) knows how to paint the roles, and only for a person at a terminal.
"""

from typing import Literal

# What a part of a line means: `heading` (bold), `accent` (commands, options, IDs; the program's
# accent color, never a meaning), `dim` (separators, placeholders, side notes), and the meaning
# colors `ok`, `error` and `warning`. The three `mark_` roles are flair (CLI-12): a check mark, a
# cross or blanks that keep the columns, shown at a terminal only, left out for a pipe, `-q` and a
# log.
type Role = Literal[
    "heading", "accent", "dim", "ok", "error", "warning", "mark_ok", "mark_fail", "mark_none"
]
FLAIR: frozenset[str] = frozenset({"mark_ok", "mark_fail", "mark_none"})
OK_MARK = "\N{HEAVY CHECK MARK} "
FAIL_MARK = "\N{HEAVY BALLOT X} "
NO_MARK = "  "
type Part = str | tuple[Role, str]


class Styled(str):
    """A line of text with roles for some of its parts.

    Attributes:
        segments: The parts in order, each with its role, `None` for plain text.
    """

    segments: tuple[tuple[str, Role | None], ...]

    def __new__(cls, *parts: Part) -> Styled:
        """Joins the parts; a bare string is plain text, a pair is text with a role."""
        merged: list[tuple[str, Role | None]] = []
        for part in parts:
            text, role = (part, None) if isinstance(part, str) else (part[1], part[0])
            if merged and merged[-1][1] == role:  # one run of the same role is one segment
                text = merged.pop()[0] + text
            merged.append((text, role))
        segments = tuple(merged)
        line = super().__new__(cls, "".join(text for text, _ in segments))
        line.segments = segments
        return line
