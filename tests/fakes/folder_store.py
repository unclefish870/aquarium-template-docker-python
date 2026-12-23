"""A remote store on a local folder, as an SFTP server behaves.

The contract of the file gateway's port runs a remote area against it (QUA-09), so that what
`RemoteArea` guarantees holds without a server: a rename that must not replace fails on an
existing target in one step (`os.link`, as SFTP's plain rename), links are never followed and
left out of every listing, and the server tells its free space and takes a modification time.
The contract tests against real WebDAV and SFTP servers add what only a server shows.
"""

import os
import stat
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from app.platform.gateways.file_gateway.remote import RemoteEntry


class FolderStore:
    """A folder of a server, here on the local disk; every path is relative to `root`."""

    links = True

    def __init__(self, root: Path) -> None:
        self.root = root

    def entries(self, folder: str) -> list[RemoteEntry]:
        """The files and folders directly inside a folder, links left out."""
        found = []
        with os.scandir(self._path(folder)) as listing:
            for item in listing:
                entry = _entry(item.name, item.stat(follow_symlinks=False))
                if entry is not None:
                    found.append(entry)
        return found

    def entry(self, path: str) -> RemoteEntry | None:
        """One file or folder, a link itself left out; links on the way are followed (`lstat`)."""
        target = self._path(path)
        try:
            status = target.lstat()
        except FileNotFoundError, NotADirectoryError:
            return None
        return _entry(target.name, status)

    def open(self, path: str, start: int) -> BinaryIO:
        """A regular file opened for reading at `start`."""
        file = self._path(path).open("rb")
        file.seek(start)
        return file

    def upload(self, path: str, pieces: Iterable[bytes], size: int | None) -> None:
        """Writes a file, replacing one of that name."""
        del size
        with self._path(path).open("wb") as file:
            for piece in pieces:
                file.write(piece)

    def rename(self, source: str, target: str, *, replace: bool) -> None:
        """Renames in one step; without `replace` an existing target stays."""
        if replace:
            self._path(source).replace(self._path(target))
            return
        os.link(self._path(source), self._path(target))  # FileExistsError for an existing target
        self._path(source).unlink()

    def make_folder(self, path: str) -> None:
        """Creates one folder."""
        self._path(path).mkdir()

    def remove(self, path: str) -> None:
        """Removes one file."""
        self._path(path).unlink()

    def free_bytes(self) -> int:
        """The bytes still free on the disk."""
        status = os.statvfs(self.root)
        return status.f_bavail * status.f_frsize

    def set_modified(self, path: str, when: datetime) -> None:
        """Sets the modification time of a file."""
        stamp = when.timestamp()
        os.utime(self._path(path), (stamp, stamp), follow_symlinks=False)

    def _path(self, path: str) -> Path:
        return self.root / path


def _entry(name: str, status: os.stat_result) -> RemoteEntry | None:
    if not (stat.S_ISREG(status.st_mode) or stat.S_ISDIR(status.st_mode)):
        return None
    folder = stat.S_ISDIR(status.st_mode)
    return RemoteEntry(
        name=name,
        folder=folder,
        size=0 if folder else status.st_size,
        modified=datetime.fromtimestamp(status.st_mtime, UTC),
    )
