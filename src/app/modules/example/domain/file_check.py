"""State that fits together with `/data`: a recorded SHA-256 per file and its check (BAK-08).

The reference for a program that keeps files on `/data` next to its database. A backup holds the
database as one state; the files on `/data` are not in it (BAK-02), so after a restore the two
can differ. The pattern that makes the difference visible:

- the originals never change: a file that came in is never replaced (the file gateway writes new
  files only);
- the SHA-256 of what came in is recorded in the program database, taken from the writing itself;
- an import is idempotent: the same bytes again under the same name change nothing;
- one command, `check file`, reads the file and says whether it still is the original.
"""

import hashlib
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import BinaryIO

from app.kernel.exit_codes import ExitCode

SHA256_LENGTH = 64  # hexadecimal digits of a SHA-256
_PIECE = 1 << 20


class CheckStatus(StrEnum):
    """What `check file` found."""

    INTACT = "intact"
    CHANGED = "changed"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class FileFingerprint:
    """The SHA-256 of a file, recorded when it came in.

    Attributes:
        path: The file's absolute path, as the file store names it.
        sha256: The SHA-256 of its content, lowercase hexadecimal.
        size: Its size in bytes when it came in.
        recorded: When it was recorded, UTC.
    """

    path: str
    sha256: str
    size: int
    recorded: datetime


# How many paths the check after a restore names at most.
RECORD_EXAMPLES = 5


@dataclass(frozen=True, slots=True)
class FilesAgainstRecords:
    """The recorded files against /data after a restore, compared quickly (BAK-08).

    Attributes:
        checked: How many recorded files were compared.
        missing: Recorded files that are not on /data.
        changed: Recorded files whose size differs, or that are a folder now.
        unrecorded: Files in /data/files that nothing records.
        examples: The first few paths of those, at most `RECORD_EXAMPLES`.
        command: The command that reads a file whole and compares its SHA-256.
    """

    checked: int
    missing: int
    changed: int
    unrecorded: int
    examples: tuple[str, ...]
    command: str = "check file"


@dataclass(frozen=True, slots=True)
class FileCheck:
    """The result of `check file`.

    Attributes:
        path: The file.
        status: `intact` if its SHA-256 is the recorded one, `changed` if it differs, `unknown`
            if nothing was recorded for it, for example a file put there by hand.
        sha256: The SHA-256 of its content now.
        recorded: What was recorded when it came in; `None` for `unknown`.
    """

    path: Path
    status: CheckStatus
    sha256: str
    recorded: FileFingerprint | None

    def exit_status(self) -> ExitCode:
        """0 for an intact file, 5 for any other: nothing else proves it is the original."""
        return ExitCode.SUCCESS if self.status is CheckStatus.INTACT else ExitCode.INPUT


def sha256_of(source: BinaryIO) -> str:
    """Returns the SHA-256 of a stream from where it stands to its end, piece by piece."""
    digest = hashlib.sha256()
    for piece in iter(lambda: source.read(_PIECE), b""):
        digest.update(piece)
    return digest.hexdigest()


def judge(path: Path, sha256: str, recorded: FileFingerprint | None) -> FileCheck:
    """Compares a file's SHA-256 now with the recorded one.

    Args:
        path: The file.
        sha256: Its SHA-256 now.
        recorded: What was recorded when it came in, `None` if nothing was.
    """
    if recorded is None:
        status = CheckStatus.UNKNOWN
    elif recorded.sha256 == sha256:
        status = CheckStatus.INTACT
    else:
        status = CheckStatus.CHANGED
    return FileCheck(path, status, sha256, recorded)
