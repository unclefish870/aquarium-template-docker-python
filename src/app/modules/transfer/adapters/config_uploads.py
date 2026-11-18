"""Adapter: uploads in pieces in /config/inbox/uploads (DAT-05).

Each upload is two files: `<id>.json`, what was announced (and, once complete, the purpose's
answer), and `<id>.part`, the bytes so far. The size of the part is the offset, so there is no
second record that could disagree with it; a piece is appended whole or not at all
(`ConfigFiles.appending`). The folder lies on the same volume as the inbox of the backups, so a
purpose takes a complete file by renaming it, without copying gigabytes again. `inbox/` is never
backed up.

While one request appends, it holds the upload's lock file (`<id>.lock`, platform/locks.py), so
that the web interface's processes never append to the same upload at once.
"""

import hashlib
import json
import os
import stat
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from app.kernel.errors import AdapterError
from app.modules.transfer.application.ports.transfer_ports import Readable, TakenFile
from app.modules.transfer.domain.uploads import (
    Upload,
    UploadBusyError,
    UploadOffsetError,
    UploadState,
)
from app.platform import locks
from app.platform.config_files import ConfigFiles
from app.platform.files import parse_json

# Where the uploads wait, relative to /config.
FOLDER = "inbox/uploads"
_CHUNK = 1 << 20
_SUFFIXES = (".json", ".part", ".taken", ".lock")


class ConfigUploads:
    """The uploads in one folder of the config volume.

    Args:
        files: The writer of that folder, such as `ConfigFiles(/config).below(FOLDER)`.
    """

    def __init__(self, files: ConfigFiles) -> None:
        self._files = files

    def create(self, upload: Upload) -> None:
        """Records a new upload with an empty part, after the space for all of it was checked."""
        self._files.ensure_space(upload.length)
        record = {
            "purpose": upload.purpose,
            "name": upload.name,
            "length": upload.length,
            "owner": upload.owner,
            "created": upload.created.isoformat(),
        }
        self._files.write(f"{upload.id}.json", _encoded(record), exclusive=True)
        self._files.write(f"{upload.id}.part", b"", exclusive=True)

    def state(self, upload_id: str) -> UploadState | None:
        """Where the upload stands, from its record and the size of its part."""
        record = self._record(upload_id)
        if record is None:
            return None
        try:
            upload = Upload(
                upload_id,
                str(record["purpose"]),
                str(record["name"]),
                int(str(record["length"])),
                str(record["owner"]),
                datetime.fromisoformat(str(record["created"])),
            )
        except KeyError, ValueError:
            return None  # a damaged record is no upload; the clean-up removes it
        result = record.get("result")
        if isinstance(result, dict):
            return UploadState(upload, upload.length, {str(k): str(v) for k, v in result.items()})
        size = self._part_size(upload_id)
        return None if size is None else UploadState(upload, size)

    def append(self, upload_id: str, offset: int, piece: Readable, size: int) -> int:
        """Appends the piece after checking that the rest of the upload still fits on /config."""
        state = self.state(upload_id)
        if state is not None:
            self._files.ensure_space(state.upload.length - offset)
        with self._files.appending(f"{upload_id}.part") as part:
            reached = os.fstat(part.fileno()).st_size
            if reached != offset:
                raise UploadOffsetError("upload_offset_wrong", offset=reached)
            left = size
            while left:
                chunk = piece.read(min(left, _CHUNK))
                if not chunk:  # the connection ended within the piece; nothing of it is kept
                    raise UploadOffsetError("upload_offset_wrong", offset=offset)
                part.write(chunk)
                left -= len(chunk)
        return offset + size

    def taken(self, upload: Upload) -> TakenFile:
        """The complete part for the purpose, with its SHA-256 computed only when asked for.

        The purpose gets a second name of the part (`<id>.taken`), which it may rename into a
        place of its own: the part stays until `finish`, so that the last piece sent again after
        its worker ended in the middle of the purpose finds it still (DAT-11).
        """
        self._files.link(f"{upload.id}.part", f"{upload.id}.taken")
        path = self._files.path(f"{upload.id}.taken")
        return TakenFile(upload.name, upload.length, path, upload.owner, lambda: _sha256(path))

    def finish(self, upload_id: str, result: Mapping[str, str]) -> None:
        """Keeps the result; removes what the purpose left of the part, and the lock."""
        record = self._record(upload_id) or {}
        record["result"] = dict(result)
        self._files.write(f"{upload_id}.json", _encoded(record))
        self._files.remove(f"{upload_id}.taken")
        self._files.remove(f"{upload_id}.part")
        self._files.remove(f"{upload_id}.lock")  # held until the block ends; nobody appends again

    def remove(self, upload_id: str) -> None:
        """Removes the part, the record and the lock file; missing ones are fine."""
        for suffix in (".taken", ".part", ".json", ".lock"):
            self._files.remove(f"{upload_id}{suffix}")

    def older_than(self, moment: datetime) -> Iterator[str]:
        """The uploads whose part (or, once complete, record) last changed before `moment`."""
        folder = self._files.root
        if not folder.is_dir():
            return
        seen: set[str] = set()
        for entry in sorted(folder.iterdir()):
            upload_id, suffix = entry.stem, entry.suffix
            if suffix not in _SUFFIXES or upload_id in seen:
                continue
            seen.add(upload_id)
            changed = self._changed(upload_id)
            if changed is not None and changed < moment:
                yield upload_id

    @contextmanager
    def holding(self, upload_id: str) -> Iterator[None]:
        """Holds the upload's lock while the block runs.

        Raises:
            UploadBusyError: Another request holds it.
        """
        with locks.held(self._files.path(f"{upload_id}.lock"), wait=False) as held:
            if not held:
                raise UploadBusyError("upload_busy")
            yield

    def _record(self, upload_id: str) -> dict[str, object] | None:
        path = self._files.path(f"{upload_id}.json")
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except FileNotFoundError:
            return None
        except OSError as error:
            raise AdapterError("file_unreadable", path=str(path)) from error
        with os.fdopen(fd, encoding="utf-8") as file:
            try:
                record = parse_json(file.read())
            except ValueError:
                return None  # a damaged record is no upload; the clean-up removes it
        return record if isinstance(record, dict) else None

    def _part_size(self, upload_id: str) -> int | None:
        try:
            status = os.lstat(self._files.path(f"{upload_id}.part"))
        except FileNotFoundError:
            return None
        return status.st_size if stat.S_ISREG(status.st_mode) else None

    def _changed(self, upload_id: str) -> datetime | None:
        """The last change of the part, else of the record, else of the lock file."""
        for suffix in (".part", ".json", ".lock"):
            try:
                status = os.lstat(self._files.path(f"{upload_id}{suffix}"))
            except FileNotFoundError:
                continue
            return datetime.fromtimestamp(status.st_mtime, UTC)
        return None


def _encoded(record: Mapping[str, object]) -> bytes:
    return json.dumps(record, ensure_ascii=False, sort_keys=True).encode()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()
