"""Adapter: backups as tar.gz archives in /data/backups, optionally encrypted (BAK-03, BAK-07).

An archive holds `manifest.json` first, then `SHA256SUMS` (of `manifest.json` and of every file),
its Ed25519 signature `SHA256SUMS.sig` and the public key `backup_signing.pub`, then the files below
`config/`, and with the program's own external database its export below `external/` (BAK-02).
It is packed with gzip at level 9, always, also when that takes longer than the copy. It can be
checked without the program: `tar -xzf <archive>`, then
`openssl pkeyutl -verify -pubin -inkey backup_signing.pub -rawin -in SHA256SUMS -sigfile
SHA256SUMS.sig` and `sha256sum -c SHA256SUMS`. Every read checks the signature; whose key signed,
the fingerprint tells, and the restore decides whether to trust it. Archives are written and read
as streams, which lets the encryption wrap them; an encrypted archive is signed inside.

`verify` reads the whole archive, which may take long for gigabytes; its result goes to the file
cache (platform/file_cache.py) under the archive's name, size, modification time and inode, so
that the listing shows the last check without reading the archive again. A changed or replaced
archive has another key and counts as unchecked. A restore never trusts the cache: it checks
every file while it extracts.
"""

import hashlib
import io
import os
import secrets
import tarfile
import zlib
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from datetime import datetime
from pathlib import Path
from typing import IO, BinaryIO, Protocol

from app.kernel.errors import AdapterError, AppError, ConfigError, DomainError
from app.kernel.files import FileArea, FileInfo, FileMissingError
from app.modules.backup.application.ports.backup_ports import ArchiveFile
from app.modules.backup.domain.archive import (
    ENCRYPTED_SUFFIX,
    EXTERNAL,
    MANIFEST,
    PUBLIC_KEY,
    SIGNATURE,
    SUMS,
    ArchiveCheck,
    ArchiveHeader,
    BackupCheck,
    BackupDamagedError,
    BackupInfo,
    BackupName,
    BackupNotFoundError,
    Manifest,
    ManifestFile,
    safe_path,
)
from app.platform import signing, system
from app.platform.config_files import ConfigFiles
from app.platform.file_cache import FileCache
from app.platform.files import parse_json
from app.platform.gateways.file_gateway import locate
from app.platform.outbox import Outbox

# An archive as it is now: size, modification time and inode; a check holds for this one only.
type _Version = tuple[int, datetime, int]
_CHUNK = 1 << 20
# Every archive is packed with the highest level, whatever it costs in time (BAK-03).
GZIP_LEVEL = 9
# How long an archive taken into the inbox waits for its restore.
_INBOX_KEPT = 24 * 3600
# How every plain archive begins; an encrypted one does not (BAK-07).
_GZIP = b"\x1f\x8b"
# Where a restore fetches an archive from /data to before it extracts it (BAK-04).
INBOX = "inbox"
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


class Signer(Protocol):
    """Signs the checksums of every new archive (platform/signing.py)."""

    def sign(self, data: bytes) -> tuple[bytes, bytes]:
        """Returns the signature of `data` and the public key as PEM."""
        ...

    def fingerprint(self) -> str:
        """The fingerprint of its public key, to tell another key's archives in the list."""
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
    """The archives of one program: made in the outbox on /config, kept in /data/backups.

    An archive is written whole and signed in `/config/outbox/backups/`, then the file gateway
    delivers it to `/data/backups` and reads it back (platform/outbox.py); one delivered archive
    stays on /config as the local copy. The archive on /data is the one that counts: `verify`
    checks it, because it is what is left when /config is lost, and a restore fetches it into
    `/config/inbox/` first, so that it never extracts from a share that may go away meanwhile.
    The local copy is read only while the archive is not on /data: it waits, or /data is away.

    Args:
        outbox: The outbox of the backups, with `/data/backups` as its target.
        config: The writer of the config volume, which a restore extracts into; its folder for
            the same-disk warning.
        program: The program's name; archives of other programs are ignored.
        cipher: Encrypts archives whose name ends in `.enc`; `None` without the block.
        signer: Signs every new archive.
        checks: Keeps the result of each check; `None` keeps none.
        now: The current time, for the time of a check.
        shown: The backup folder as messages name it, `/data/backups`.
        areas: The areas of the file gateway by their folder, for `restore --from`.
    """

    def __init__(  # noqa: PLR0913 - the parts of the store
        self,
        outbox: Outbox,
        config: ConfigFiles,
        program: str,
        cipher: StreamCipher | None = None,
        *,
        signer: Signer,
        checks: FileCache | None = None,
        now: Callable[[], datetime] | None = None,
        shown: Path,
        areas: Mapping[Path, FileArea] | None = None,
    ) -> None:
        self._outbox = outbox
        self._shelf = outbox.target
        self._files = config
        self._config = config.root
        self._program = program
        self._cipher = cipher
        self._signer = signer
        self._checks = checks
        self._now = now
        self._shown = shown
        self._areas = areas or {}

    def write(
        self, name: str, manifest: Manifest, folder: Path, external: Path | None = None
    ) -> int:
        """Writes the archive in the outbox under a temporary name, renamed when complete."""
        if self._on_shelf(name) is not None:
            raise AdapterError("backup_exists", name=name)
        try:
            with self._outbox.writing(name) as raw:
                stream = self._encrypting(name, raw)
                _write_tar(stream, manifest, (folder, external), self._signer)
                stream.close()
        except FileExistsError as error:
            raise AdapterError("backup_exists", name=name) from error
        except OSError as error:
            raise AdapterError("backup_unwritable", folder=str(self._config)) from error
        local = self._outbox.local(name)
        return local.stat().st_size if local is not None else 0

    def deliver(self, name: str) -> bool:
        """Copies the archive to /data/backups and reads it back; `False` while it waits."""
        return self._outbox.deliver(name)

    def deliver_waiting(self) -> tuple[str, ...]:
        """Delivers every archive that waits on /config."""
        return self._outbox.deliver_waiting()

    def waiting(self) -> tuple[str, ...]:
        """The archives that wait on /config for the data volume."""
        return tuple(n for n in self._outbox.waiting() if BackupName.parse(n, self._program))

    def drop_waiting(self, name: str) -> None:
        """Removes an archive that waits on /config, without a call to the data volume."""
        if name in self.waiting():
            self._outbox.discard(name)

    def receive(self, stream: BinaryIO, size: int = 0) -> str:
        """Takes an archive from a stream into the inbox, named after its signed manifest.

        The reserve of /config stays free (DAT-05): checked once for a known `size`, else before
        each piece.
        """
        inbox = self._files.below(INBOX)
        part = f".receiving-{secrets.token_hex(4)}"
        try:
            with inbox.writing(part, exclusive=True, size=size) as target:
                self._copy(stream, target, checked=size == 0)
        except OSError as error:  # writing on /config failed, a full disk
            inbox.remove(part)
            raise AdapterError("restore_failed", detail=str(error)) from error
        try:
            name = self._named(inbox.path(part))
            inbox.move(part, name)
        except BaseException:
            inbox.remove(part)
            raise
        return name

    def _copy(self, stream: BinaryIO, target: IO[bytes], *, checked: bool) -> None:
        """Copies a stream in pieces; with `checked`, the reserve before each piece."""
        while chunk := stream.read(_CHUNK):
            if checked:
                self._files.ensure_space(len(chunk))
            target.write(chunk)

    def adopt(self, path: Path) -> str:
        """Takes a complete file on /config into the inbox by renaming it, named as `receive`."""
        name = self._named(path)
        self._files.move(self._files.relative(path), f"{INBOX}/{name}")
        return name

    def download(self, name: str) -> ArchiveFile:
        """The archive on /data/backups through the file gateway, else its local copy on /config."""
        if BackupName.parse(name, self._program) is None:
            raise BackupNotFoundError("backup_not_found", name=name)
        found = self._on_shelf(name)
        if found is not None and not found.folder:
            shelf = self._shelf
            return ArchiveFile(
                name,
                found.size,
                found.modified,
                lambda start, end: shelf.read(name, start=start, end=end),
            )
        local = self._outbox.local(name)
        if local is None:
            raise BackupNotFoundError("backup_not_found", name=name)
        status = local.stat()
        modified = datetime.fromtimestamp(status.st_mtime).astimezone()
        return ArchiveFile(
            name, status.st_size, modified, lambda start, _end: _opened_at(local, start)
        )

    def _named(self, path: Path) -> str:
        """The name of the archive in a file on /config, from its signed manifest."""
        with path.open("rb") as raw:
            encrypted = raw.read(len(_GZIP)) != _GZIP  # not a plain tar.gz: encrypted
        suffix = ENCRYPTED_SUFFIX if encrypted else ""
        with path.open("rb") as raw, self._tar(raw, encrypted) as members:
            manifest = _header(members).manifest
        if manifest.program != self._program:  # said now, not as a missing backup at the restore
            raise DomainError("backup_other_program", program=manifest.program)
        name = str(BackupName(manifest.program, manifest.version, manifest.created, encrypted))
        if not name.endswith(suffix) or BackupName.parse(name, self._program) is None:
            raise BackupDamagedError("backup_damaged", detail=name)  # a version no name holds
        return name

    def tidy_inbox(self, now: datetime) -> int:
        """Removes what a restore left in the inbox a day ago: a preview, a stopped restore.

        Returns:
            How many files it removed.
        """
        inbox = self._files.below(INBOX)
        removed = 0
        for path in inbox.root.glob("*") if inbox.root.is_dir() else ():
            if path.is_file() and now.timestamp() - path.stat().st_mtime > _INBOX_KEPT:
                inbox.remove(path.name)
                removed += 1
        return removed

    def receive_from(self, path: Path) -> str:
        """Takes an archive from a file in an area of the file gateway into the inbox."""
        _, area, relative = locate(self._areas, path)
        try:
            size = area.info(relative).size
            with area.read(relative) as stream:
                return self.receive(stream, size)
        except FileMissingError as error:
            raise BackupNotFoundError("backup_not_found", name=str(path)) from error

    def list(self) -> tuple[BackupInfo, ...]:
        """Returns the program's archives on /data and those waiting on /config, newest first.

        Without the data volume only the local ones are listed: the health check tells it is away.
        """
        own = self._own()
        found: dict[str, BackupInfo] = {}
        try:
            shelf = [e for e in self._shelf.children() if not e.folder]
        except AdapterError, FileMissingError:
            shelf = []
        for entry in shelf:
            version = (entry.size, entry.modified, entry.inode)
            info = self._info(entry.path.name, version, own, waiting=False)
            if info is not None:
                found[info.name] = info
        for name in (*self._outbox.sent(), *self._outbox.waiting()):
            local = self._outbox.local(name)
            if name in found or local is None:
                continue
            status = local.stat()
            modified = datetime.fromtimestamp(status.st_mtime).astimezone()
            waiting = name in self._outbox.waiting()
            version = (status.st_size, modified, status.st_ino)
            info = self._info(name, version, own, waiting=waiting)
            if info is not None:
                found[name] = info
        return tuple(sorted(found.values(), key=lambda i: (i.created, i.name), reverse=True))

    def manifest(self, name: str) -> Manifest:
        """Reads the manifest, after the signature of the first members was checked."""
        return self.header(name).manifest

    def header(self, name: str) -> ArchiveHeader:
        """Reads only the first members: the manifest, the checksums and their signature."""
        with self._members(name) as members:
            return _header(members)

    def verify(self, name: str) -> ArchiveCheck:
        """Reads every member and compares it with `SHA256SUMS`, its signature and the manifest.

        The result is kept for the archive as it was when the check began.
        """
        before = self._status(name)
        problems: list[str] = []
        files = 0
        signer = None
        try:
            with self._members(name) as members:
                files, signer = _check(members, problems)
        except BackupDamagedError as error:
            problems.append(f"{name}: {error.params.get('detail', 'damaged')}")
        if before is not None and self._checks is not None and self._now is not None:
            check = {
                "at": self._now().isoformat(),
                "sound": not problems,
                "files": files,
                "problems": len(problems),
                "signer": signer if not problems else None,
            }
            self._checks.set(_check_key(name, before), check)
        return ArchiveCheck(files, tuple(problems), signer if not problems else None)

    def extract(self, name: str, folder: Path, external: Path | None = None) -> ArchiveHeader:
        """Extracts the files and checks each against the signed manifest; any mismatch stops it.

        An archive only on /data is fetched into the inbox on /config first. The signature is
        checked again: the archive may have changed since `verify`. Without a folder for the
        export of the external database, its files are only checked.
        """
        with self._fetched(name), self._members(name) as members:
            header = _header(members)
            expected = dict(header.manifest.members())
            for member, content in members:
                entry = expected.pop(member.name, None)
                if entry is None or not safe_path(entry.path) or not member.isfile():
                    raise BackupDamagedError("backup_damaged", detail=member.name)
                target = external if member.name.startswith(f"{EXTERNAL}/") else folder
                if target is not None:
                    _extract(
                        member, content, entry, self._files.below(self._files.relative(target))
                    )
                elif _mismatch(
                    member, content, entry
                ):  # left out of this restore, checked all the same
                    raise BackupDamagedError("backup_damaged", detail=member.name)
            if expected:
                raise BackupDamagedError("backup_damaged", detail=f"{min(expected)} missing")
        return header

    def delete(self, name: str) -> None:
        """Removes an archive from /data/backups and its local copy."""
        try:
            self._shelf.delete(name)
        except AdapterError as error:
            raise AdapterError("backup_unwritable", folder=str(self._shown)) from error
        self._outbox.discard(name)

    def ensure_space(self, size: int) -> None:
        """Refuses a backup of `size` bytes that does not fit on /config beside the reserve.

        Raises:
            AdapterError: `config_volume_full`, with the sizes needed and free.
        """
        self._files.ensure_space(size)

    def same_device(self) -> bool:
        """Compares the devices of /data/backups and /config."""
        return system.same_device(self._shown, self._config)

    def _info(
        self, name: str, version: _Version, own: str | None, *, waiting: bool
    ) -> BackupInfo | None:
        parsed = BackupName.parse(name, self._program)
        if parsed is None:
            return None
        return BackupInfo(
            name,
            parsed.created,
            parsed.version,
            version[0],
            parsed.encrypted,
            self._checked(name, version, own),
            waiting=waiting,
        )

    def _on_shelf(self, name: str) -> FileInfo | None:
        try:
            return self._shelf.info(name)
        except AdapterError, FileMissingError:
            return None

    def _status(self, name: str) -> _Version | None:
        """The archive that counts as it is now: on /data, else the local one."""
        found = self._on_shelf(name)
        if found is not None:
            return found.size, found.modified, found.inode
        local = self._outbox.local(name)
        if local is None:
            return None
        status = local.stat()
        modified = datetime.fromtimestamp(status.st_mtime).astimezone()
        return status.st_size, modified, status.st_ino

    def _own(self) -> str | None:
        """This installation's fingerprint; `None` while its key cannot be read."""
        try:
            return self._signer.fingerprint()
        except AppError:
            return None

    def _checked(self, name: str, version: _Version, own: str | None) -> BackupCheck | None:
        """The last check of the archive as it is now, from the cache; `None` without one."""
        if self._checks is None:
            return None
        found = self._checks.get(_check_key(name, version))
        if not isinstance(found, dict):
            return None
        try:  # a damaged entry is no check
            signer = found.get("signer")
            return BackupCheck(
                datetime.fromisoformat(str(found["at"])),
                bool(found["sound"]),
                int(found["files"]),
                int(found["problems"]),
                other_key=isinstance(signer, str) and own is not None and signer != own,
            )
        except KeyError, TypeError, ValueError:
            return None

    def _inbox(self, name: str) -> Path | None:
        path = self._files.path(f"{INBOX}/{name}")
        return path if path.is_file() and not path.is_symlink() else None

    @contextmanager
    def _fetched(self, name: str) -> Iterator[None]:
        """The archive on /config while the block runs: fetched from /data into the inbox.

        Without it on /data (waiting, or /data away) the local copy in the outbox is read.
        """
        if BackupName.parse(name, self._program) is None:
            raise BackupNotFoundError("backup_not_found", name=name)
        inbox = self._files.below(INBOX)
        if self._inbox(name) is not None:  # taken in by `receive`: gone once restored
            try:
                yield
            finally:
                inbox.remove(name)
            return
        found = self._on_shelf(name)
        if found is None:
            yield  # only the local copy: `_raw` reads it
            return
        self._files.ensure_space(found.size)  # the reserve of /config stays free (DAT-05)
        try:
            with self._shelf.read(name) as source, inbox.writing(name, exclusive=True) as target:
                while chunk := source.read(_CHUNK):
                    target.write(chunk)
        except (AdapterError, FileMissingError) as error:  # the share failed
            inbox.remove(name)
            raise AdapterError("backup_unreadable", path=str(self._shown / name)) from error
        except OSError as error:  # writing on /config failed, a full disk: not the archive's fault
            inbox.remove(name)
            raise AdapterError("restore_failed", detail=str(error)) from error
        try:
            yield
        finally:
            inbox.remove(name)

    def _encrypting(self, name: str, raw: IO[bytes]) -> Writer:
        if not name.endswith(ENCRYPTED_SUFFIX):
            return _Plain(raw)
        if self._cipher is None:
            raise ConfigError("backup_password_missing")
        return self._cipher.writer(raw)

    @contextmanager
    def _members(self, name: str) -> Iterator[Iterator[tuple[tarfile.TarInfo, IO[bytes]]]]:
        """The archive's regular files with their content, in order, read as one stream.

        From the copy on /config when there is one, else from /data through the file gateway.
        """
        if BackupName.parse(name, self._program) is None:
            raise BackupNotFoundError("backup_not_found", name=name)
        with self._raw(name) as raw, self._tar(raw, name.endswith(ENCRYPTED_SUFFIX)) as members:
            yield members

    @contextmanager
    def _tar(
        self, raw: IO[bytes], encrypted: bool
    ) -> Iterator[Iterator[tuple[tarfile.TarInfo, IO[bytes]]]]:
        """The regular files of an archive stream, decrypted when it is encrypted."""
        try:
            stream = self._decrypting(encrypted, raw)
            with tarfile.open(fileobj=stream, mode="r|gz") as tar:  # type: ignore[call-overload]  # typeshed has no overload for a stream from a file object
                yield _files(tar)
        except AppError:
            raise
        except _BROKEN as error:
            raise BackupDamagedError("backup_damaged", detail=str(error) or "archive") from error

    @contextmanager
    def _raw(self, name: str) -> Iterator[IO[bytes]]:
        """The archive that counts: fetched to the inbox, on /data, else the local copy."""
        with ExitStack() as stack:
            fetched = self._inbox(name)
            if fetched is not None:
                yield stack.enter_context(fetched.open("rb"))
                return
            try:
                raw: IO[bytes] = stack.enter_context(self._shelf.read(name))
            except AdapterError, FileMissingError:
                local = self._outbox.local(name)
                if local is None:
                    raise BackupNotFoundError("backup_not_found", name=name) from None
                raw = stack.enter_context(local.open("rb"))
            yield raw

    def _decrypting(self, encrypted: bool, raw: IO[bytes]) -> Reader:
        if not encrypted:
            return raw
        if self._cipher is None:  # a program without encrypted backups reads plain tar.gz only
            raise BackupDamagedError("backup_damaged", detail="not a tar.gz archive")
        return self._cipher.reader(raw)


def _write_tar(
    stream: Writer, manifest: Manifest, folders: tuple[Path, Path | None], signer: Signer
) -> None:
    """Writes the archive: the first members, then `config/` and `external/` from their folders."""
    text = manifest.text()
    sums = manifest.sha256sums(text).encode("utf-8")
    signature, public = signer.sign(sums)
    config, external = folders
    with tarfile.open(  # type: ignore[call-overload]  # not /config: the outbox's stream
        fileobj=stream, mode="w|gz", compresslevel=GZIP_LEVEL
    ) as tar:
        _add(tar, MANIFEST, text)
        _add(tar, SUMS, sums)
        _add(tar, SIGNATURE, signature)
        _add(tar, PUBLIC_KEY, public)
        for member, file in manifest.members():
            source = config if not member.startswith(f"{EXTERNAL}/") else external
            if source is None:  # pragma: no cover - the use case passes the export with its part
                raise ValueError(member)
            tar.add(source / file.path, arcname=member, recursive=False)


def _check(
    members: Iterator[tuple[tarfile.TarInfo, IO[bytes]]], problems: list[str]
) -> tuple[int, str | None]:
    """Compares every member with the signed SHA256SUMS and the manifest.

    A broken signature does not stop the check, so that it tells whether the files are intact.

    Returns:
        How many files were checked, and the fingerprint of the signing key if it signed.
    """
    manifest, raw = _read_manifest(members)
    signer = _signed(members, manifest, raw, problems)
    expected = dict(manifest.members())
    checked = 0
    for member, content in members:
        problem = _mismatch(member, content, expected.pop(member.name, None))
        checked += 1
        if problem:
            problems.append(f"{member.name}: {problem}")
    problems += [f"{missing}: missing" for missing in sorted(expected)]
    return checked, signer


def _files(tar: tarfile.TarFile) -> Iterator[tuple[tarfile.TarInfo, IO[bytes]]]:
    for member in tar:
        content = tar.extractfile(member)
        if content is None:  # a folder or a link: no backup contains one
            raise BackupDamagedError("backup_damaged", detail=member.name)
        yield member, content


def _header(members: Iterator[tuple[tarfile.TarInfo, IO[bytes]]]) -> ArchiveHeader:
    """Reads the first members; any problem with them or their signature stops the reading.

    Raises:
        BackupDamagedError: A member is missing, or the checksums or signature do not match.
    """
    manifest, raw = _read_manifest(members)
    problems: list[str] = []
    signer = _signed(members, manifest, raw, problems)
    if problems or signer is None:
        raise BackupDamagedError("backup_damaged", detail=problems[0] if problems else SIGNATURE)
    return ArchiveHeader(manifest, signer)


def _read_manifest(members: Iterator[tuple[tarfile.TarInfo, IO[bytes]]]) -> tuple[Manifest, bytes]:
    raw = _next(members, MANIFEST)
    try:
        document = parse_json(raw.decode("utf-8"))
    except ValueError as error:
        raise BackupDamagedError("backup_damaged", detail=MANIFEST) from error
    return Manifest.from_document(document), raw


def _signed(
    members: Iterator[tuple[tarfile.TarInfo, IO[bytes]]],
    manifest: Manifest,
    raw: bytes,
    problems: list[str],
) -> str | None:
    """Reads SHA256SUMS, its signature and the public key; notes a mismatch.

    Returns:
        The fingerprint of the key that signed, `None` when the signature does not hold.

    Raises:
        BackupDamagedError: One of them is missing.
    """
    sums = _next(members, SUMS)
    if sums.decode("utf-8", "replace") != manifest.sha256sums(raw):
        problems.append(f"{SUMS}: does not match {MANIFEST}")
    signature = _next(members, SIGNATURE)
    public = _next(members, PUBLIC_KEY)
    try:
        return signing.checked(public, signature, sums)
    except ValueError as error:
        problems.append(f"{SIGNATURE}: {error}")
        return None


# The first members are small; a crafted archive never makes the program read a large one whole.
_HEADER_LIMIT = 64 << 20


def _next(members: Iterator[tuple[tarfile.TarInfo, IO[bytes]]], name: str) -> bytes:
    """The content of the next member, which must have this name.

    Raises:
        BackupDamagedError: The next member has another name or is too large.
    """
    member = next(members, None)
    if member is None or member[0].name != name:
        raise BackupDamagedError("backup_damaged", detail=f"{name} missing")
    if member[0].size > _HEADER_LIMIT:
        raise BackupDamagedError("backup_damaged", detail=f"{name} too large")
    return member[1].read()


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
    member: tarfile.TarInfo, content: IO[bytes], entry: ManifestFile, folder: ConfigFiles
) -> None:
    """Writes one file into the restore's folder on the config volume, never over another."""
    digest = hashlib.sha256()
    try:
        with folder.writing(entry.path, exclusive=True, size=entry.size) as file:
            while chunk := content.read(_CHUNK):
                digest.update(chunk)
                file.write(chunk)
        target = folder.path(entry.path)
        os.utime(target, (member.mtime, member.mtime), follow_symlinks=False)
    except OSError as error:  # writing failed, for example a full disk: not the archive's fault
        raise AdapterError("restore_failed", detail=str(error)) from error
    if target.stat().st_size != entry.size or digest.hexdigest() != entry.sha256:
        raise BackupDamagedError("backup_damaged", detail=entry.path)


def _add(tar: tarfile.TarFile, name: str, data: bytes) -> None:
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


def _check_key(name: str, version: _Version) -> str:
    """The archive as it is: another size, time or inode (a file put in its place) differs."""
    size, modified, inode = version
    return f"backup-check:{name}:{size}:{modified.timestamp():.6f}:{inode}"


@contextmanager
def _opened_at(path: Path, start: int) -> Iterator[BinaryIO]:
    """A local archive opened at `start`, never through a symbolic link."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as file:
        file.seek(start)
        yield file
