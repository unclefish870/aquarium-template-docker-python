"""Adapter: backups as tar.gz archives in /storage/backups, optionally encrypted (BAK-03, BAK-07).

An archive holds `manifest.json` first, then `SHA256SUMS`, then the files below `data/`, so that it
can be checked without the program: `tar -xzf <archive> && sha256sum -c SHA256SUMS`. Archives are
written and read as streams, which lets the encryption wrap them.

`verify` reads the whole archive, which may take long for gigabytes; its result goes to the file
cache (platform/file_cache.py) under the archive's name, size, modification time and inode, so
that the listing shows the last check without reading the archive again. A changed or replaced
archive has another key and counts as unchecked. A restore never trusts the cache: it checks
every file while it extracts.
"""

import hashlib
import io
import json
import os
import tarfile
import zlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import IO, Protocol

from app.kernel.errors import AdapterError, AppError, ConfigError
from app.modules.backup.domain.archive import (
    ENCRYPTED_SUFFIX,
    BackupCheck,
    BackupDamagedError,
    BackupInfo,
    BackupName,
    BackupNotFoundError,
    Manifest,
    ManifestFile,
    safe_path,
)
from app.platform import system
from app.platform.file_cache import FileCache
from app.platform.files import atomic_file, parse_json

_CHUNK = 1 << 20
# What a broken archive raises while it is read.
_BROKEN = (tarfile.TarError, EOFError, zlib.error, OSError, UnicodeDecodeError)


class Writer(Protocol):
    """A stream an archive is written to."""

    def write(self, data: bytes, /) -> int:
        """Writes bytes."""
        ...

    def close(self) -> None:
        """Writes what is left; the stream below stays open."""
        ...


class Reader(Protocol):
    """A stream an archive is read from."""

    def read(self, size: int = -1, /) -> bytes:
        """Reads up to `size` bytes."""
        ...


class StreamCipher(Protocol):
    """Encrypts and decrypts archive streams (building block `backup-encryption`)."""

    def writer(self, raw: IO[bytes]) -> Writer:
        """Returns a stream that encrypts into `raw`."""
        ...

    def reader(self, raw: IO[bytes]) -> Reader:
        """Returns a stream that decrypts from `raw`.

        Raises:
            AppError: The password is wrong or the archive is damaged, while reading.
        """
        ...


class TarArchiveStore:
    """The archives of one program in the backup folder.

    Args:
        folder: The backup folder, /storage/backups.
        data: The data volume, for the same-disk warning.
        program: The program's name; archives of other programs are ignored.
        cipher: Encrypts archives whose name ends in `.enc`; `None` without the block.
        checks: Keeps the result of each check; `None` keeps none.
        now: The current time, for the time of a check.
    """

    def __init__(  # noqa: PLR0913 - the parts of the store
        self,
        folder: Path,
        data: Path,
        program: str,
        cipher: StreamCipher | None = None,
        *,
        checks: FileCache | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._folder = folder
        self._data = data
        self._program = program
        self._cipher = cipher
        self._checks = checks
        self._now = now

    def write(self, name: str, manifest: Manifest, folder: Path) -> int:
        """Writes the archive under a temporary name and renames it when it is complete."""
        target = self._folder / name
        if target.exists():
            raise AdapterError("backup_exists", name=name)
        try:
            with atomic_file(target, exclusive=True) as raw:
                stream = self._encrypting(name, raw)
                _write_tar(stream, manifest, folder)
                stream.close()
            return target.stat().st_size
        except FileExistsError as error:
            raise AdapterError("backup_exists", name=name) from error
        except OSError as error:
            raise AdapterError("backup_unwritable", folder=str(self._folder)) from error

    def list(self) -> tuple[BackupInfo, ...]:
        """Returns the program's archives, newest first."""
        try:
            entries = list(self._folder.iterdir())
        except OSError as error:
            raise AdapterError("backup_unreadable", path=str(self._folder)) from error
        found = []
        for path in entries:
            name = BackupName.parse(path.name, self._program)
            if name is not None and path.is_file():
                info = path.stat()
                found.append(
                    BackupInfo(
                        path.name,
                        name.created,
                        name.version,
                        info.st_size,
                        name.encrypted,
                        self._checked(path, info),
                    )
                )
        return tuple(sorted(found, key=lambda info: (info.created, info.name), reverse=True))

    def manifest(self, name: str) -> Manifest:
        """Reads only the manifest, the archive's first member."""
        with self._members(name) as members:
            return _manifest(members)

    def verify(self, name: str) -> tuple[int, tuple[str, ...]]:
        """Reads every member and compares it with `SHA256SUMS` and the manifest.

        The result is kept for the archive as it was when the check began.
        """
        path = self._folder / name
        try:
            before = path.stat()
        except OSError:
            before = None
        problems: list[str] = []
        files = 0
        try:
            with self._members(name) as members:
                files = _check(members, problems)
        except BackupDamagedError as error:
            problems.append(f"{name}: {error.params.get('detail', 'damaged')}")
        if before is not None and self._checks is not None and self._now is not None:
            check = {
                "at": self._now().isoformat(),
                "sound": not problems,
                "files": files,
                "problems": len(problems),
            }
            self._checks.set(_check_key(path, before), check)
        return files, tuple(problems)

    def _checked(self, path: Path, info: os.stat_result) -> BackupCheck | None:
        """The last check of the archive as it is now, from the cache; `None` without one."""
        if self._checks is None:
            return None
        found = self._checks.get(_check_key(path, info))
        if not isinstance(found, dict):
            return None
        try:  # a damaged entry is no check
            return BackupCheck(
                datetime.fromisoformat(str(found["at"])),
                bool(found["sound"]),
                int(found["files"]),
                int(found["problems"]),
            )
        except KeyError, TypeError, ValueError:
            return None

    def extract(self, name: str, folder: Path) -> Manifest:
        """Extracts the files and checks each against the manifest; any mismatch stops it."""
        with self._members(name) as members:
            manifest = _manifest(members)
            expected = {f"data/{f.path}": f for f in manifest.files}
            for member, content in members:
                if member.name == "SHA256SUMS":
                    continue
                entry = expected.pop(member.name, None)
                if entry is None or not safe_path(entry.path) or not member.isfile():
                    raise BackupDamagedError("backup_damaged", detail=member.name)
                _extract(member, content, entry, folder / entry.path)
            if expected:
                raise BackupDamagedError("backup_damaged", detail=f"{min(expected)} missing")
        return manifest

    def delete(self, name: str) -> None:
        """Removes an archive."""
        try:
            (self._folder / name).unlink(missing_ok=True)
        except OSError as error:
            raise AdapterError("backup_unwritable", folder=str(self._folder)) from error

    def same_device(self) -> bool:
        """Compares the devices of /storage/backups and /data."""
        return system.same_device(self._folder, self._data)

    def _encrypting(self, name: str, raw: IO[bytes]) -> Writer:
        if not name.endswith(ENCRYPTED_SUFFIX):
            return _Plain(raw)
        if self._cipher is None:
            raise ConfigError("backup_password_missing")
        return self._cipher.writer(raw)

    @contextmanager
    def _members(self, name: str) -> Iterator[Iterator[tuple[tarfile.TarInfo, IO[bytes]]]]:
        """The archive's regular files with their content, in order, read as one stream."""
        path = self._folder / name
        if BackupName.parse(name, self._program) is None or not path.is_file():
            raise BackupNotFoundError("backup_not_found", name=name)
        try:
            with path.open("rb") as raw:
                stream = self._decrypting(name, raw)
                with tarfile.open(fileobj=stream, mode="r|gz") as tar:  # type: ignore[call-overload]
                    yield _files(tar)
        except AppError:
            raise
        except _BROKEN as error:
            raise BackupDamagedError("backup_damaged", detail=str(error) or name) from error

    def _decrypting(self, name: str, raw: IO[bytes]) -> Reader:
        if not name.endswith(ENCRYPTED_SUFFIX):
            return raw
        if self._cipher is None:
            raise ConfigError("backup_password_missing")
        return self._cipher.reader(raw)


def _write_tar(stream: Writer, manifest: Manifest, folder: Path) -> None:
    with tarfile.open(fileobj=stream, mode="w|gz") as tar:  # type: ignore[call-overload]
        _add(tar, "manifest.json", json.dumps(manifest.document(), indent=2) + "\n")
        _add(tar, "SHA256SUMS", manifest.sha256sums())
        for file in manifest.files:
            tar.add(folder / file.path, arcname=f"data/{file.path}", recursive=False)


def _check(members: Iterator[tuple[tarfile.TarInfo, IO[bytes]]], problems: list[str]) -> int:
    """Compares every member with the manifest and SHA256SUMS; returns how many were checked."""
    manifest = _manifest(members)
    sums = next(members, None)
    if sums is None or sums[0].name != "SHA256SUMS":
        problems.append("SHA256SUMS: missing")
    elif sums[1].read().decode() != manifest.sha256sums():
        problems.append("SHA256SUMS: does not match manifest.json")
    expected = {f"data/{f.path}": f for f in manifest.files}
    checked = 0
    for member, content in members:
        problem = _mismatch(member, content, expected.pop(member.name, None))
        checked += 1
        if problem:
            problems.append(f"{member.name}: {problem}")
    problems += [f"{missing}: missing" for missing in sorted(expected)]
    return checked


def _files(tar: tarfile.TarFile) -> Iterator[tuple[tarfile.TarInfo, IO[bytes]]]:
    for member in tar:
        content = tar.extractfile(member)
        if content is None:  # a folder or a link: no backup contains one
            raise BackupDamagedError("backup_damaged", detail=member.name)
        yield member, content


def _manifest(members: Iterator[tuple[tarfile.TarInfo, IO[bytes]]]) -> Manifest:
    first = next(members, None)
    if first is None or first[0].name != "manifest.json":
        raise BackupDamagedError("backup_damaged", detail="manifest.json missing")
    try:
        document = parse_json(first[1].read().decode("utf-8"))
    except ValueError as error:
        raise BackupDamagedError("backup_damaged", detail="manifest.json") from error
    return Manifest.from_document(document)


def _mismatch(member: tarfile.TarInfo, content: IO[bytes], entry: ManifestFile | None) -> str:
    if entry is None:
        return "not in the manifest"
    digest = hashlib.sha256()
    size = 0
    while chunk := content.read(_CHUNK):
        digest.update(chunk)
        size += len(chunk)
    if size != entry.size or member.size != entry.size:
        return f"size {size}, expected {entry.size}"
    if digest.hexdigest() != entry.sha256:
        return "checksum does not match"
    return ""


def _extract(
    member: tarfile.TarInfo, content: IO[bytes], entry: ManifestFile, target: Path
) -> None:
    digest = hashlib.sha256()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as file:
            while chunk := content.read(_CHUNK):
                digest.update(chunk)
                file.write(chunk)
        Path(target).chmod(0o660)
        os.utime(target, (member.mtime, member.mtime))
    except OSError as error:  # writing failed, for example a full disk: not the archive's fault
        raise AdapterError("restore_failed", detail=str(error)) from error
    if target.stat().st_size != entry.size or digest.hexdigest() != entry.sha256:
        raise BackupDamagedError("backup_damaged", detail=entry.path)


def _add(tar: tarfile.TarFile, name: str, text: str) -> None:
    data = text.encode("utf-8")
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = 0o640
    tar.addfile(info, io.BytesIO(data))


class _Plain:
    """An unencrypted archive stream: writes through, leaves the file open on close."""

    def __init__(self, raw: IO[bytes]) -> None:
        self._raw = raw

    def write(self, data: bytes, /) -> int:
        return self._raw.write(data)

    def close(self) -> None:
        self._raw.flush()


def _check_key(path: Path, info: os.stat_result) -> str:
    """The archive as it is: another size, time or file is another archive."""
    return f"backup-check:{path.name}:{info.st_size}:{info.st_mtime_ns}:{info.st_ino}"
