"""Exclusions: glob patterns of files that `run checksum` leaves out.

They are the example module's own data, the reference for data a program keeps in
`/config/program.sqlite` (DAT-03): pure rules here, the table in the adapters.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from fnmatch import fnmatchcase
from pathlib import PurePosixPath

from app.kernel.changes import Change
from app.kernel.errors import DomainError, InvocationError, NotFoundError

NAME_MOST = 64
PATTERN_MOST = 256
_NAME = re.compile(rf"[a-z0-9][a-z0-9_-]{{0,{NAME_MOST - 1}}}")


@dataclass(frozen=True, slots=True)
class Exclusion:
    """A glob pattern of files that `run checksum` leaves out.

    Attributes:
        name: Its name, which `del exclusion` takes.
        pattern: A pattern without `/` matches a file's name (`*.raw`); one with `/` matches its
            path below the folder of the run (`cache/**`).
        owner: The account that made it; `None` for the terminal. Only the name: an account
            lives in the core database, and no relation crosses the two (DAT-03). Deleting the
            account leaves the name here.
        created: When it was made, UTC.
    """

    name: str
    pattern: str
    owner: str | None
    created: datetime


@dataclass(frozen=True, slots=True)
class ExclusionList:
    """The exclusions `dir exclusion` shows, by name.

    Attributes:
        exclusions: The exclusions of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    exclusions: tuple[Exclusion, ...]
    next: str | None = None


@dataclass(frozen=True, slots=True)
class ExclusionReport:
    """The result of `new` and `del exclusion`.

    Attributes:
        exclusion: The exclusion as it is now, or was before `del`.
        changed: Whether anything was stored; `False` for a dry run.
        removed: Whether it is deleted, or would be in a dry run.
    """

    exclusion: Exclusion
    changed: bool = False
    removed: bool = False

    def audit_changes(self) -> tuple[Change, ...]:
        """The pattern before and after (LOG-14); a dry run changes nothing."""
        if not self.changed:
            return ()
        subject = f"exclusion {self.exclusion.name} pattern"
        if self.removed:
            return (Change(subject, self.exclusion.pattern, None),)
        return (Change(subject, None, self.exclusion.pattern),)


class ExclusionNotFoundError(NotFoundError):
    """There is no exclusion with this name."""


class ExclusionExistsError(DomainError):
    """An exclusion with this name exists already."""


def check_name(name: str) -> None:
    """Accepts lower-case letters, digits, `-` and `_`, at most `NAME_MOST`.

    Raises:
        InvocationError: The name is not valid (exit code 2).
    """
    if not _NAME.fullmatch(name):
        raise InvocationError("exclusion_name_invalid", name=name)


def check_pattern(pattern: str) -> None:
    """Accepts a relative glob pattern of at most `PATTERN_MOST` characters.

    Raises:
        InvocationError: It is empty, too long, absolute or holds a control character; an
            absolute pattern would never match a path below the folder.
    """
    if (
        not pattern.strip()
        or len(pattern) > PATTERN_MOST
        or pattern.startswith("/")
        or any(not char.isprintable() for char in pattern)
    ):
        raise InvocationError("exclusion_pattern_invalid", pattern=pattern)


def excluded(relative: PurePosixPath, patterns: Iterable[str]) -> bool:
    """Tells whether a file is left out, by its path below the folder of the run.

    A pattern without `/` matches the file's name in every folder; one with `/` matches the
    whole path, where `**` stands for any number of folders. Upper and lower case differ, as in
    the file system.

    Args:
        relative: The file's path below the folder, such as `2026/raw/a.cr3`.
        patterns: The patterns of the exclusions.
    """
    return any(
        relative.full_match(pattern) if "/" in pattern else fnmatchcase(relative.name, pattern)
        for pattern in patterns
    )
