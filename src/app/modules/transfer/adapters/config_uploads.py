"""Adapter: uploads in pieces in /config/inbox/uploads (DAT-05).

What was announced, and, once complete, the purpose's answer, is a row of the table `upload`
(django_uploads.py); the bytes so far are a file, `<id>.part`. The size of the part is the offset,
so there is no second record that could disagree with it; a piece is appended whole or not at all
(`ConfigFiles.appending`). The folder lies on the same volume as the inbox of the backups, so a
purpose takes a complete file by renaming it, without copying gigabytes again. `inbox/` is never
backed up.

While one request appends, it holds the upload's lock file (`<id>.lock`, platform/locks.py), so
that the web interface's processes never append to the same upload at once. It holds it until its
commit and what follows it are done (`once.when_over`).

Up to version 1.4.0 the row was a file, `<id>.json`; the start takes over those it finds.
"""

import functools
import hashlib
import os
import stat
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from app.modules.transfer.adapters.django_uploads import UploadRecord
from app.modules.transfer.application.ports.transfer_ports import Readable, TakenFile
from app.modules.transfer.domain.uploads import (
    Upload,
    UploadBusyError,
    UploadOffsetError,
    UploadState,
)
from app.platform import locks, once
from app.platform.config_files import ConfigFiles
from app.platform.files import parse_json

# Where the uploads wait, relative to /config.
FOLDER = "inbox/uploads"
_CHUNK = 1 << 20
_SUFFIXES = (".part", ".taken", ".lock")
_OLD_SUFFIX = ".json"


class UploadRecords(Protocol):
    """What is known of each upload beside its bytes (`DjangoUploadRecords`)."""

    def add(self, record: UploadRecord) -> None:
        """Stores a new upload; one whose ID is there already stays as it is."""
        ...

    def get(self, upload_id: str) -> UploadRecord | None:
        """The record of an upload, `None` without one."""
        ...

    def finish(self, upload_id: str, result: Mapping[str, str], now: datetime) -> None:
        """Keeps the purpose's answer."""
        ...

    def remove(self, upload_id: str) -> None:
        """Forgets an upload; one that is not there is fine."""
        ...

    def changed(self) -> dict[str, datetime]:
        """When each upload was announced or finished, by its ID."""
        ...


class ConfigUploads:
    """The uploads in one folder of the config volume.

    Args:
        files: The writer of that folder, such as `ConfigFiles(/config).below(FOLDER)`.
        records: What is known of each upload beside its bytes.
        now: The current time.
    """

    def __init__(
        self,
        files: ConfigFiles,
        records: UploadRecords,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._files = files
        self._records = records
        self._now = now

    def create(self, upload: Upload) -> None:
        """Records a new upload with an empty part, after the space for all of it was checked."""
        self._files.ensure_space(upload.length)
        self._records.add(UploadRecord(upload, None, self._now()))
        self._files.write(f"{upload.id}.part", b"", exclusive=True)

    def state(self, upload_id: str) -> UploadState | None:
        """Where the upload stands, from its record and the size of its part."""
        record = self._records.get(upload_id)
        if record is None:
            return None
        if record.result is not None:
            return UploadState(record.upload, record.upload.length, dict(record.result))
        size = self._part_size(upload_id)
        return None if size is None else UploadState(record.upload, size)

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
        """Keeps the result; removes what the purpose left of the part, and the lock.

        In a request only once it committed (`once.after_commit`): the purpose may have written the
        program database, and a commit that lost takes its change back, so that the same request
        again must find the part (DAT-11).
        """

        def finished() -> None:
            self._records.finish(upload_id, result, self._now())
            self._remove_files(upload_id)

        once.after_commit(finished)

    def remove(self, upload_id: str) -> None:
        """Removes the part, the record and the lock file; missing ones are fine.

        In a request once it ended, also when the purpose refused the file (`once.after_end`).
        """

        def removed() -> None:
            self._remove_files(upload_id)
            self._records.remove(upload_id)

        once.after_end(removed)

    def older_than(self, moment: datetime) -> Iterator[str]:
        """The uploads whose part (or, once complete, record) last changed before `moment`.

        Also a part without a record and a record without a part, which a stop in between or a
        restore leaves behind.
        """
        recorded = self._records.changed()
        for upload_id in sorted(recorded.keys() | self._ids(_SUFFIXES)):
            changed = self._changed(upload_id, recorded.get(upload_id))
            if changed is not None and changed < moment:
                yield upload_id

    def take_over(self) -> int:
        """Moves the records that were files into the table (`<id>.json`).

        Returns:
            How many uploads the files described.
        """
        taken = 0
        for upload_id in sorted(self._ids((_OLD_SUFFIX,))):
            record = self._old_record(upload_id)
            if record is not None:  # a damaged one is no upload; the clean-up removes its part
                self._records.add(record)
                taken += 1
            self._files.remove(f"{upload_id}{_OLD_SUFFIX}")
        return taken

    @contextmanager
    def holding(self, upload_id: str) -> Iterator[None]:
        """Holds the upload's lock while the block runs, in a request until all of it is done.

        Raises:
            UploadBusyError: Another request holds it.
        """
        held = locks.take(self._files.path(f"{upload_id}.lock"))
        if held is None:
            raise UploadBusyError("upload_busy")
        try:
            yield
        finally:
            # In a request the result is stored after the commit (`finish`): whoever took the lock
            # before would find a complete upload without its result and hand it over once more.
            once.when_over(functools.partial(os.close, held))

    def _remove_files(self, upload_id: str) -> None:
        for suffix in (".taken", ".part", ".lock"):
            self._files.remove(f"{upload_id}{suffix}")

    def _ids(self, suffixes: tuple[str, ...]) -> set[str]:
        """The IDs of the uploads with a file of one of the suffixes."""
        folder = self._files.root
        if not folder.is_dir():
            return set()
        return {entry.stem for entry in folder.iterdir() if entry.suffix in suffixes}

    def _old_record(self, upload_id: str) -> UploadRecord | None:
        """What the file of an upload of version 1.4.0 or older says; `None` for a damaged one."""
        path = self._files.path(f"{upload_id}{_OLD_SUFFIX}")
        try:
            changed = datetime.fromtimestamp(os.lstat(path).st_mtime, UTC)
            with os.fdopen(
                os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC), encoding="utf-8"
            ) as file:
                found = parse_json(file.read())
            upload = Upload(
                upload_id,
                str(found["purpose"]),
                str(found["name"]),
                int(str(found["length"])),
                str(found["owner"]),
                datetime.fromisoformat(str(found["created"])),
            )
        except OSError, KeyError, TypeError, ValueError:
            return None
        result = found.get("result")
        answer = {str(k): str(v) for k, v in result.items()} if isinstance(result, dict) else None
        return UploadRecord(upload, answer, changed)

    def _part_size(self, upload_id: str) -> int | None:
        try:
            status = os.lstat(self._files.path(f"{upload_id}.part"))
        except FileNotFoundError:
            return None
        return status.st_size if stat.S_ISREG(status.st_mode) else None

    def _changed(self, upload_id: str, recorded: datetime | None) -> datetime | None:
        """The last change of the part, else of the record, else of the other files."""
        part = self._file_changed(f"{upload_id}.part")
        if part is not None or recorded is not None:
            return part or recorded
        return self._file_changed(f"{upload_id}.taken") or self._file_changed(f"{upload_id}.lock")

    def _file_changed(self, name: str) -> datetime | None:
        try:
            status = os.lstat(self._files.path(name))
        except FileNotFoundError:
            return None
        return datetime.fromtimestamp(status.st_mtime, UTC)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()
