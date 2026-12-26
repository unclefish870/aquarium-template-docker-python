"""Adapter: files of one account waiting on /config, in /config/outbox/downloads (DAT-17).

They are exported CSV files to fetch, and the preference documents of an account: exported to
fetch, or uploaded to import (FMT-07).

Each account has a folder of its own, named by a hash of its name, so that a name never becomes
a path and no account reaches another's files; the terminal's folder is `terminal`. A file is
removed once it was sent whole, or by the clean-up a few minutes after it was written or a
download of it last began. `outbox/` is never backed up.
"""

import hashlib
import io
import os
import time
from collections.abc import Buffer, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import IO, BinaryIO, cast

from app.kernel.errors import NotFoundError
from app.modules.transfer.application.ports.transfer_ports import Download
from app.platform.config_files import ConfigFiles

# Where the files wait, relative to /config.
FOLDER = "outbox/downloads"
_TERMINAL = "terminal"
# What waits here: CSV files and preference documents.
_SUFFIXES = (".csv", ".json")
# How much is written between two checks of the free space.
_CHECKED = 1024 * 1024


class _Reserved(io.RawIOBase):
    """A file being written that keeps the reserve of /config free (DAT-05).

    The free space is checked before each megabyte.
    """

    def __init__(self, file: IO[bytes], files: ConfigFiles) -> None:
        self._file = file
        self._files = files
        self._unchecked = 0

    def writable(self) -> bool:
        return True

    def write(self, data: Buffer, /) -> int:
        size = memoryview(data).nbytes
        if self._unchecked + size > _CHECKED or self._unchecked == 0:
            self._files.ensure_space(max(size, _CHECKED))
            self._unchecked = 0
        self._unchecked += size
        return self._file.write(data)

    def flush(self) -> None:
        if not self._file.closed:  # also called when the wrapper is collected, after the file
            self._file.flush()


class ConfigExports:
    """The exported files in one folder of the config volume.

    Args:
        files: The writer of that folder, such as `ConfigFiles(/config).below(FOLDER)`.
    """

    def __init__(self, files: ConfigFiles) -> None:
        self._files = files

    @contextmanager
    def writing(self, owner: str | None, name: str) -> Iterator[IO[bytes]]:
        """A new file of the owner, written atomically; never over one of the same name.

        Raises:
            FileExistsError: The owner has a file of the name.
        """
        relative = self._relative(owner, name)
        if self._files.path(relative).exists():
            raise FileExistsError(name)
        with self._files.writing(relative, exclusive=True) as file:
            yield cast("IO[bytes]", _Reserved(file, self._files))  # a raw binary file, as IO wants

    def size(self, owner: str | None, name: str) -> int:
        """The size of a written file in bytes."""
        return self._files.path(self._relative(owner, name)).stat().st_size

    def download(self, owner: str, name: str) -> Download:
        """A file of the owner to send; it counts as fetched now, and is removed once sent whole.

        Raises:
            NotFoundError: The owner has no such file.
        """
        relative = self._relative(owner, name)
        path = self._found(relative, name)
        info = path.stat()
        # A new try: the clean-up waits again. Only the access time, so that the file's version
        # (`Last-Modified`, `ETag`) stays and a broken download continues (`If-Range`).
        os.utime(path, (time.time(), info.st_mtime))

        @contextmanager
        def read(start: int, _end: int | None) -> Iterator[BinaryIO]:
            with path.open("rb") as file:
                file.seek(start)
                yield file

        return Download(
            name,
            info.st_size,
            datetime.fromtimestamp(info.st_mtime, UTC),
            read,
            sent=lambda: self._files.remove(relative),
        )

    @contextmanager
    def reading(self, owner: str | None, name: str) -> Iterator[BinaryIO]:
        """Opens a file of the owner to read it; it stays.

        Raises:
            NotFoundError: The owner has no such file.
        """
        with self._found(self._relative(owner, name), name).open("rb") as file:
            yield file

    @contextmanager
    def take(self, owner: str | None, name: str) -> Iterator[BinaryIO]:
        """Opens a file of the owner; removes it when the block ends without an error.

        Raises:
            NotFoundError: The owner has no such file.
        """
        relative = self._relative(owner, name)
        with self._found(relative, name).open("rb") as file:
            yield file
        self._files.remove(relative)

    def older_than(self, moment: datetime) -> int:
        """Removes every file written or fetched last before `moment`, and empty folders.

        Returns:
            How many files were removed.
        """
        root = self._files.root
        if not root.is_dir():
            return 0
        removed = 0
        limit = moment.timestamp()
        for folder in root.iterdir():
            if not folder.is_dir() or folder.is_symlink():
                continue
            for file in folder.glob("*"):
                relative = self._files.relative(file)
                status = self._files.status(relative)  # `None`: fetched and removed meanwhile
                if status is not None and max(status.st_mtime, status.st_atime) < limit:
                    self._files.remove(relative)
                    removed += 1
            # Only while it is empty: the account may begin a new file at this moment.
            self._files.remove_empty(self._files.relative(folder))
        return removed

    def _found(self, relative: PurePosixPath, name: str) -> Path:
        path = self._files.path(relative)
        if not path.is_file() or path.is_symlink():
            raise NotFoundError("export_not_found", file=name)
        return path

    @staticmethod
    def _relative(owner: str | None, name: str) -> PurePosixPath:
        """`<owner's folder>/<name>`; a name that is no plain file name finds nothing."""
        if PurePosixPath(name).name != name or name.startswith(".") or not name.endswith(_SUFFIXES):
            raise NotFoundError("export_not_found", file=name)
        folder = _TERMINAL if owner is None else hashlib.sha256(owner.encode()).hexdigest()[:32]
        return PurePosixPath(folder) / name
