"""Backup archives: name, `manifest.json`, `SHA256SUMS` and its signature (BAK-03), the results."""

import hashlib
import json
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
# The members before the files: the manifest, the checksums of it and of every file, their Ed25519
# signature and the public key that checks it (platform/signing.py).
MANIFEST = "manifest.json"
SUMS = "SHA256SUMS"
SIGNATURE = "SHA256SUMS.sig"
PUBLIC_KEY = "backup_signing.pub"
# The folders of the two parts in the archive: the files of /config, and the export of the program's
# own external database, which only a program with one has (BAK-02).
CONFIG = "config"
EXTERNAL = "external"
# The export holds one file per table with this suffix, beside its counters and revisions.
TABLE_SUFFIX = ".jsonl"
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
    """One backed-up file: its path below `/config`, size and SHA-256."""

    path: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class ExternalPart:
    """The second part of a backup: the program's own external database (BAK-02).

    Attributes:
        revisions: The migrations the database recorded when it was exported; a restore refuses
            one this version does not know.
        files: Its files below `external/`: one `<table>.jsonl` per table, and one with the
            counters and the revisions.
        format: The form of the export, which a restore must know; 0 in a backup from before the
            form that fits every database.
    """

    revisions: tuple[str, ...]
    files: tuple[ManifestFile, ...]
    format: int

    @property
    def tables(self) -> tuple[str, ...]:
        """The tables it holds, by their files."""
        return tuple(
            f.path.removesuffix(TABLE_SUFFIX) for f in self.files if f.path.endswith(TABLE_SUFFIX)
        )


@dataclass(frozen=True, slots=True)
class Manifest:
    """What `manifest.json` records about a backup (BAK-03).

    Attributes:
        program: The program's name.
        version: The program version the data belongs to; before an update the previous one.
        created: When, in UTC.
        reason: Why it was made.
        schemas: The schema version of every database, by file.
        files: Every file of /config in the backup, sorted by path.
        external: The program's own external database; `None` for a program without one, and
            for a backup that left it out.
    """

    program: str
    version: str
    created: datetime
    reason: Reason
    schemas: Mapping[str, int] = field(hash=False)
    files: tuple[ManifestFile, ...]
    external: ExternalPart | None = None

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
            "files": [_file_entry(f) for f in self.files],
            "external": None
            if self.external is None
            else {
                "format": self.external.format,
                "revisions": list(self.external.revisions),
                "files": [_file_entry(f) for f in self.external.files],
            },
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
            files = _files(document["files"])
            external = _external(document["external"])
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
                external,
            )
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise BackupDamagedError("backup_damaged", detail="manifest.json") from error

    def text(self) -> bytes:
        """Returns manifest.json as the archive holds it."""
        return (json.dumps(self.document(), indent=2) + "\n").encode("utf-8")

    def sha256sums(self, manifest: bytes) -> str:
        """Returns `SHA256SUMS`: manifest.json first, then the files of /config, then the export.

        A path with a backslash or a line break is escaped, and its line starts with a
        backslash, as `sha256sum` writes it.

        Args:
            manifest: manifest.json as the archive holds it.
        """
        first = _sums_line(hashlib.sha256(manifest).hexdigest(), MANIFEST)
        return first + "".join(_sums_line(f.sha256, member) for member, f in self.members())

    def members(self) -> tuple[tuple[str, ManifestFile], ...]:
        """Every file by its name in the archive: `config/…`, then `external/…`."""
        files = [(f"{CONFIG}/{f.path}", f) for f in self.files]
        if self.external is not None:
            files += [(f"{EXTERNAL}/{f.path}", f) for f in self.external.files]
        return tuple(files)


def _file_entry(file: ManifestFile) -> dict[str, object]:
    return {"path": file.path, "size": file.size, "sha256": file.sha256}


def _files(entries: object) -> tuple[ManifestFile, ...]:
    if not isinstance(entries, list):
        raise TypeError
    return tuple(
        ManifestFile(_text(f["path"]), _number(f["size"]), _text(f["sha256"])) for f in entries
    )


def _external(document: object) -> ExternalPart | None:
    if document is None:
        return None
    if not isinstance(document, dict) or not isinstance(document["revisions"], list):
        raise TypeError
    return ExternalPart(
        tuple(map(_text, document["revisions"])),
        _files(document["files"]),
        _number(document.get("format", 0)),
    )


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


def trusted(signer: str, own: str, signed_by: str | None) -> bool:
    """Whether a backup's key is this installation's, or the one the user confirmed.

    Args:
        signer: The fingerprint of the key that signed the backup.
        own: The fingerprint of this installation's key.
        signed_by: The fingerprint the user confirmed (`--signed-by`), if any; spaces, colons
            and case do not matter.
    """
    return _compact(signer) == _compact(own) or (
        signed_by is not None and _compact(signed_by) == _compact(signer) != ""
    )


def _compact(fingerprint: str) -> str:
    return "".join(char for char in fingerprint.lower() if char in "0123456789abcdef")


def check_signer(name: str, signer: str, own: str, signed_by: str | None) -> None:
    """Refuses a backup signed by another key, unless its fingerprint was confirmed.

    Raises:
        BackupOtherKeyError: Neither this installation's key nor the confirmed one signed it; the
            message names the fingerprint and how to confirm it, so that nobody is locked out
            of their own backup.
    """
    if not trusted(signer, own, signed_by):
        raise BackupOtherKeyError(
            "backup_other_key", name=name, fingerprint=signer, confirm=_compact(signer)
        )


@dataclass(frozen=True, slots=True)
class ArchiveHeader:
    """What an archive's first members tell, after its signature was checked.

    Attributes:
        manifest: The manifest.
        signer: The fingerprint of the key that signed it, in groups of four.
    """

    manifest: Manifest
    signer: str


@dataclass(frozen=True, slots=True)
class ArchiveCheck:
    """What `verify` found in an archive.

    Attributes:
        files: How many files were checked.
        problems: What does not match, one entry per file; empty for a sound backup.
        signer: The fingerprint of the key that signed it; `None` without a valid signature.
    """

    files: int
    problems: tuple[str, ...]
    signer: str | None


@dataclass(frozen=True, slots=True)
class BackupCheck:
    """The last `verify` of an archive as it is now (BAK-03).

    Attributes:
        at: When it was checked, in UTC.
        sound: Every file matched its checksum.
        files: How many files were checked.
        problems: How many problems were found.
        other_key: Another key than this installation's signed it (BAK-03).
    """

    at: datetime
    sound: bool
    files: int
    problems: int
    other_key: bool = False


@dataclass(frozen=True, slots=True)
class BackupInfo:
    """One archive in /data/backups, or one that waits on /config to get there.

    Attributes:
        name: The file name.
        created: When it was made, in UTC.
        version: The program version its data belongs to.
        size: The archive's size in bytes.
        encrypted: Whether it is encrypted (BAK-07).
        checked: Its last check, if the archive did not change since; `None` before one.
        waiting: It is only on `/config` and waits for the data volume (the outbox).
    """

    name: str
    created: datetime
    version: str
    size: int
    encrypted: bool
    checked: BackupCheck | None = None
    waiting: bool = False


@dataclass(frozen=True, slots=True)
class BackupList:
    """The archives `dir backup` shows, newest first unless reversed.

    Attributes:
        folder: The backup folder.
        backups: The archives.
        same_device: `/data/backups` is on the same disk as `/config` (BAK-05).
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
        waiting: It is written on /config but waits for the data volume, which cannot be reached
            now; the worker delivers it later (the outbox).
        external_tables: How many tables of the program's own external database it holds;
            `None` without that part.
    """

    name: str
    size: int
    files: int
    removed: tuple[str, ...]
    created: bool
    waiting: bool = False
    external_tables: int | None = None


@dataclass(frozen=True, slots=True)
class VerifyReport:
    """The result of `verify`: the signature, and every file checked against `SHA256SUMS`.

    Attributes:
        name: The archive.
        files: The number of files checked.
        problems: What does not match, one entry per file; empty for a sound backup.
        signer: The fingerprint of the key that signed it; `None` without a valid signature.
        own_key: This installation's key signed it; another key's backup is sound too, but a
            restore asks for its fingerprint.
    """

    name: str
    files: int
    problems: tuple[str, ...]
    signer: str | None = None
    own_key: bool = False

    def exit_status(self) -> ExitCode:
        """0 for a sound backup, 5 for a damaged one."""
        return ExitCode.INPUT if self.problems else ExitCode.SUCCESS


# How many paths a check after a restore names at most (BAK-08).
RESTORE_EXAMPLES = 5


@dataclass(frozen=True, slots=True)
class RestoreFinding:
    """What one module's check found on /data after a restore (BAK-08).

    A backup holds /config and the program's own database as one state, while /data is backed up
    on its own: after a restore, the two may no longer match. A module that records files of /data
    registers a check that compares them quickly, by whether each file is there and its size;
    reading them whole is a command of the module's own, which the report names.

    Attributes:
        check: The check's name, the module's.
        checked: How many recorded files it compared.
        missing: Recorded files that are not on /data.
        changed: Recorded files whose size differs.
        unrecorded: Files on /data the restored data does not know.
        examples: A few of the paths it found, at most `RESTORE_EXAMPLES`.
        command: The module's command that reads a file whole; empty for none.
        error_id: The check itself failed, with this error ID in the log; the restore stands.
    """

    check: str
    checked: int = 0
    missing: int = 0
    changed: int = 0
    unrecorded: int = 0
    examples: tuple[str, ...] = ()
    command: str = ""
    error_id: str | None = None

    @property
    def matches(self) -> bool:
        """Whether /data matches the restored data, as far as this check sees."""
        return self.error_id is None and not (self.missing or self.changed or self.unrecorded)


@dataclass(frozen=True, slots=True)
class RestoreReport:
    """The result of `restore`, or its preview.

    Attributes:
        name: The archive.
        version: The program version its data belongs to.
        created: When it was made.
        files: The files it brings back.
        replaced: The files on /config it replaces or removes now.
        safety_backup: The backup of the current state made first; `None` in a preview.
        restored: Whether it was restored; `False` for the preview.
        signer: The fingerprint of the key that signed it.
        other_key: Another key than this installation's signed it, and its fingerprint is not
            confirmed: with `backup.signature: soft` it restores with a warning.
        confirm_key: With `strict`, the restore needs that fingerprint confirmed: the preview
            shows it, and a yes or `--signed-by` confirms it.
        external: The backup holds the program's own external database (BAK-02).
        external_database: The external database the restore replaces, as messages name it;
            `None` when it stays as it is: the backup has no such part, or `--internal-only`.
        external_tables: The tables it brings back into that database.
        external_missing: The backup holds an external database, but this installation has none
            set up. The preview says so, and a yes restores only /config (`--internal-only`); the
            restore itself never leaves the database out unasked.
        checks: What the modules' checks found on /data once it was restored (BAK-08); empty in a
            preview and without a registered check.
    """

    name: str
    version: str
    created: datetime
    files: tuple[str, ...]
    replaced: tuple[str, ...]
    safety_backup: str | None
    restored: bool
    signer: str = ""
    other_key: bool = False
    confirm_key: bool = False
    external: bool = False
    external_database: str | None = None
    external_tables: tuple[str, ...] = ()
    external_missing: bool = False
    checks: tuple[RestoreFinding, ...] = ()

    def confirmed(self) -> dict[str, object]:
        """What a yes to this preview adds to the restore (CLI-07).

        The fingerprint it showed, and `internal_only` when it said that only /config comes back.
        """
        confirmed: dict[str, object] = {"signed_by": self.signer} if self.confirm_key else {}
        if self.external_missing:
            confirmed["internal_only"] = True
        return confirmed


class BackupNotFoundError(NotFoundError):
    """There is no archive of this name in /data/backups."""


class BackupDamagedError(DomainError):
    """The archive cannot be read, or its content does not match its checksums or signature."""


class BackupOtherKeyError(DomainError):
    """Another key signed the archive, and its fingerprint was not confirmed.

    The same exit code as a damaged archive (5); the message names the fingerprint and the option
    that confirms it.
    """
