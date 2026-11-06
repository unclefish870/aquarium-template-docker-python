"""Backup archives: their name, `manifest.json` and `SHA256SUMS` (BAK-03), and the results."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any, Literal

from app.kernel.errors import DomainError, NotFoundError, UnsupportedVersionError
from app.kernel.exit_codes import ExitCode

MANIFEST_FORMAT = 1
SUFFIX = ".tar.gz"
ENCRYPTED_SUFFIX = ".tar.gz.enc"
_STAMP = "%Y-%m-%dT%H-%M-%SZ"
# A PEP 440 version has no hyphen, so `photo-sorter-1.0.0-…` never counts as a backup of `photo`.
_VERSION = r"[0-9][0-9A-Za-z.+!]*"
_NAME = re.compile(
    rf"(?P<version>{_VERSION})-backup-"
    r"(?P<stamp>\d{4}-\d\d-\d\dT\d\d-\d\d-\d\dZ)\.tar\.gz(?P<enc>\.enc)?"
)

# Why a backup was made: `backup`, the scheduler, an update, a migration or a restore beginning.
type Reason = Literal["manual", "scheduled", "update", "migration", "restore"]


@dataclass(frozen=True, slots=True)
class BackupName:
    """The parts of an archive's name: `<program>-<version>-backup-<UTC time>.tar.gz[.enc]`."""

    program: str
    version: str
    created: datetime
    encrypted: bool

    def __str__(self) -> str:
        """The file name."""
        suffix = ENCRYPTED_SUFFIX if self.encrypted else SUFFIX
        return f"{self.program}-{self.version}-backup-{self.created.strftime(_STAMP)}{suffix}"

    @classmethod
    def parse(cls, name: str, program: str) -> BackupName | None:
        """Reads a file name; `None` if it is no backup of this program.

        Args:
            name: The file name, without folder.
            program: The program's name, which every one of its backups starts with.
        """
        if not name.startswith(f"{program}-"):
            return None
        match = _NAME.fullmatch(name.removeprefix(f"{program}-"))
        if match is None:
            return None
        created = datetime.strptime(match["stamp"], _STAMP).replace(tzinfo=UTC)
        return cls(program, match["version"], created, encrypted=bool(match["enc"]))


def is_version(text: str) -> bool:
    """Whether `text` can stand as the version in an archive's name, which `parse` reads back."""
    return re.fullmatch(_VERSION, text) is not None


@dataclass(frozen=True, slots=True)
class ManifestFile:
    """One backed-up file: its path below `/data`, size and SHA-256."""

    path: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class Manifest:
    """What `manifest.json` records about a backup (BAK-03).

    Attributes:
        program: The program's name.
        version: The program version the data belongs to; before an update the previous one.
        created: When, in UTC.
        reason: Why it was made.
        schemas: The schema version of every database, by file.
        files: Every file in the backup, sorted by path.
    """

    program: str
    version: str
    created: datetime
    reason: Reason
    schemas: Mapping[str, int] = field(hash=False)
    files: tuple[ManifestFile, ...]

    # Any (QUA-02): the JSON document of manifest.json, a listed format exception (FMT-03).
    def document(self) -> dict[str, Any]:
        """Returns the content of manifest.json."""
        return {
            "format": MANIFEST_FORMAT,
            "program": self.program,
            "version": self.version,
            "created": self.created.isoformat(),
            "reason": self.reason,
            "schemas": dict(sorted(self.schemas.items())),
            "files": [{"path": f.path, "size": f.size, "sha256": f.sha256} for f in self.files],
        }

    @classmethod
    def from_document(cls, document: object) -> Manifest:
        """Reads the content of manifest.json.

        Raises:
            BackupDamagedError: Something is missing or has the wrong type.
        """
        try:
            if not isinstance(document, dict) or document["format"] != MANIFEST_FORMAT:
                raise TypeError
            files = tuple(
                ManifestFile(_text(f["path"]), _number(f["size"]), _text(f["sha256"]))
                for f in document["files"]
            )
            schemas = {_text(key): _number(value) for key, value in document["schemas"].items()}
            created = datetime.fromisoformat(_text(document["created"]))
            reason = document["reason"]
            if reason not in {"manual", "scheduled", "update", "migration", "restore"}:
                raise TypeError
            return cls(
                _text(document["program"]),
                _text(document["version"]),
                created,
                reason,
                schemas,
                files,
            )
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise BackupDamagedError("backup_damaged", detail="manifest.json") from error

    def sha256sums(self) -> str:
        """Returns `SHA256SUMS`, made from the same entries, so that both always agree.

        A path with a backslash or a line break is escaped, and its line starts with a
        backslash, as `sha256sum` writes it.
        """
        return "".join(_sums_line(f.sha256, f"data/{f.path}") for f in self.files)


def _sums_line(digest: str, path: str) -> str:
    if not any(char in path for char in "\\\n\r"):
        return f"{digest}  {path}\n"
    escaped = path.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")
    return f"\\{digest}  {escaped}\n"


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError
    return value


def _number(value: object) -> int:
    if type(value) is not int or value < 0:
        raise TypeError
    return value


def safe_path(path: str) -> bool:
    """Tells whether a path from an archive stays inside the folder it is restored to."""
    parts = PurePosixPath(path).parts
    return bool(parts) and not PurePosixPath(path).is_absolute() and ".." not in parts


def check_restorable(manifest: Manifest, program: str, supported: Mapping[str, int]) -> None:
    """Refuses a backup of another program, or one with a newer schema than this version knows.

    Args:
        manifest: The backup's manifest.
        program: This program's name.
        supported: The schema versions this program knows, by file; others are not checked.

    Raises:
        DomainError: The backup belongs to another program.
        UnsupportedVersionError: A schema is newer than this version knows (DAT-04, BAK-04).
    """
    if manifest.program != program:
        raise DomainError("backup_other_program", program=manifest.program)
    for name, version in sorted(manifest.schemas.items()):
        if name in supported and version > supported[name]:
            raise UnsupportedVersionError(
                "backup_too_new", file=name, version=version, supported=supported[name]
            )


@dataclass(frozen=True, slots=True)
class BackupCheck:
    """The last `verify` of an archive as it is now (BAK-03).

    Attributes:
        at: When it was checked, in UTC.
        sound: Every file matched its checksum.
        files: How many files were checked.
        problems: How many problems were found.
    """

    at: datetime
    sound: bool
    files: int
    problems: int


@dataclass(frozen=True, slots=True)
class BackupInfo:
    """One archive in /storage/backups.

    Attributes:
        name: The file name.
        created: When it was made, in UTC.
        version: The program version its data belongs to.
        size: The archive's size in bytes.
        encrypted: Whether it is encrypted (BAK-07).
        checked: Its last check, if the archive did not change since; `None` before one.
    """

    name: str
    created: datetime
    version: str
    size: int
    encrypted: bool
    checked: BackupCheck | None = None


@dataclass(frozen=True, slots=True)
class BackupList:
    """The archives `dir backup` shows, newest first unless reversed.

    Attributes:
        folder: The backup folder.
        backups: The archives.
        same_device: `/storage/backups` is on the same disk as `/data` (BAK-05).
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    folder: str
    backups: tuple[BackupInfo, ...]
    same_device: bool
    next: str | None = None


@dataclass(frozen=True, slots=True)
class BackupReport:
    """The result of `backup`.

    Attributes:
        name: The new archive, or the one a dry run would create.
        size: Its size; in a dry run the size of the data.
        files: The number of files in it.
        removed: Older archives removed by the clean-up (`backup.keep`), or those a dry run would.
        created: Whether the archive was written; `False` for a dry run.
    """

    name: str
    size: int
    files: int
    removed: tuple[str, ...]
    created: bool


@dataclass(frozen=True, slots=True)
class VerifyReport:
    """The result of `verify`: every file checked against `SHA256SUMS` and the manifest.

    Attributes:
        name: The archive.
        files: The number of files checked.
        problems: What does not match, one entry per file; empty for a sound backup.
    """

    name: str
    files: int
    problems: tuple[str, ...]

    def exit_status(self) -> ExitCode:
        """0 for a sound backup, 5 for a damaged one."""
        return ExitCode.INPUT if self.problems else ExitCode.SUCCESS


@dataclass(frozen=True, slots=True)
class RestoreReport:
    """The result of `restore`, or its preview.

    Attributes:
        name: The archive.
        version: The program version its data belongs to.
        created: When it was made.
        files: The files it brings back.
        replaced: The files on /data it replaces or removes now.
        safety_backup: The backup of the current state made first; `None` in a preview.
        restored: Whether it was restored; `False` for the preview.
    """

    name: str
    version: str
    created: datetime
    files: tuple[str, ...]
    replaced: tuple[str, ...]
    safety_backup: str | None
    restored: bool


class BackupNotFoundError(NotFoundError):
    """There is no archive of this name in /storage/backups."""


class BackupDamagedError(DomainError):
    """The archive cannot be read, or its content does not match its checksums."""
