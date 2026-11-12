"""Adapter: files of one account waiting on /config, in /config/outbox/downloads (DAT-17).

They are exported CSV files to fetch, and the preference documents of an account: exported to
fetch, or uploaded to import (FMT-07).

Each account has a folder of its own, named by a hash of its name, so that a name never becomes
a path and no account reaches another's files; the terminal's folder is `terminal`. A file is
removed once it was sent whole, or by the clean-up a few minutes after it was written or a
download of it last began. `outbox/` is never backed up.
"""

import hashlib
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import IO, BinaryIO

from app.kernel.errors import NotFoundError
from app.modules.transfer.application.ports.transfer_ports import Download
from app.platform.config_files import ConfigFiles

# Where the files wait, relative to /config.
FOLDER = "outbox/downloads"
_TERMINAL = "terminal"
# What waits here: CSV files and preference documents.
_SUFFIXES = (".csv", ".json")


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
            yield file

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
        now = time.time()
        os.utime(path, (now, now))  # a new try: the clean-up waits again
        info = path.stat()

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
        """Removes every file last touched before `moment`, and empty folders; returns how many."""
        root = self._files.root
        if not root.is_dir():
            return 0
        removed = 0
        limit = moment.timestamp()
        for folder in root.iterdir():
            if not folder.is_dir() or folder.is_symlink():
                continue
            for file in folder.iterdir():
                if file.is_file() and file.stat().st_mtime < limit:
                    self._files.remove(self._files.relative(file))
                    removed += 1
            if not any(folder.iterdir()):
                self._files.remove_tree(self._files.relative(folder))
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
