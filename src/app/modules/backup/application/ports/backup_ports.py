"""Ports of the backup module (BAK)."""

from collections.abc import Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from app.modules.backup.domain.archive import BackupInfo, Manifest, ManifestFile


@dataclass(frozen=True, slots=True)
class Snapshot:
    """A consistent copy of the data in a staging folder.

    Attributes:
        folder: The staging folder; its content becomes `data/` in the archive.
        files: Every copied file with size and SHA-256, sorted by path.
        schemas: The schema version of every database and of the settings file.
    """

    folder: Path
    files: tuple[ManifestFile, ...]
    schemas: Mapping[str, int] = field(hash=False)


class DataSource(Protocol):
    """The program's data on /data (BAK-02)."""

    def snapshot(self) -> AbstractContextManager[Snapshot]:
        """Copies everything to back up into a staging folder, removed when the block ends.

        SQLite databases are copied with the SQLite backup API, so the copy is consistent even
        while the program writes (BAK-02).
        """
        ...

    def size(self) -> tuple[int, int]:
        """Returns the number of files to back up and their size, without copying."""
        ...

    def current(self) -> tuple[str, ...]:
        """Returns the paths a restore would replace or remove, below /data."""
        ...

    def replace(self, folder: Path) -> None:
        """Replaces the data with the content of a folder, switching over in one step each.

        If a step fails, the data is put back as it was (BAK-04).
        """
        ...

    def staging(self) -> AbstractContextManager[Path]:
        """An empty folder on the data volume to restore into, removed when the block ends."""
        ...

    def recover(self) -> None:
        """Rolls back a restore a killed process left half done, and removes its leftovers."""
        ...


class ArchiveStore(Protocol):
    """The archives in /backups."""

    def write(self, name: str, manifest: Manifest, folder: Path) -> int:
        """Writes an archive atomically and returns its size.

        Args:
            name: The file name.
            manifest: Its manifest; `SHA256SUMS` is made from it.
            folder: The files, as `data/` in the archive.
        """
        ...

    def list(self) -> tuple[BackupInfo, ...]:
        """Returns every archive of the program, newest first."""
        ...

    def manifest(self, name: str) -> Manifest:
        """Reads an archive's manifest.

        Raises:
            BackupNotFoundError: There is no archive of this name.
            BackupDamagedError: The archive cannot be read.
        """
        ...

    def verify(self, name: str) -> tuple[int, tuple[str, ...]]:
        """Checks every file against `SHA256SUMS` and the manifest.

        Returns:
            The number of files checked and the problems found.
        """
        ...

    def extract(self, name: str, folder: Path) -> Manifest:
        """Extracts the files of an archive into a folder and checks them on the way.

        Raises:
            BackupDamagedError: A file does not match its checksum or would leave the folder.
        """
        ...

    def delete(self, name: str) -> None:
        """Removes an archive."""
        ...

    def same_device(self) -> bool:
        """Tells whether /backups is on the same disk as /data (BAK-05)."""
        ...


class RunningJobs(Protocol):
    """Which jobs run now; a restore waits for none of them, it refuses (BAK-04)."""

    def running(self) -> tuple[int, ...]:
        """Returns the numbers of the running jobs."""
        ...


class Maintenance(Protocol):
    """The maintenance mode during a restore: no job and no web request uses the data (BAK-04)."""

    def active(self) -> AbstractContextManager[bool]:
        """Turns the maintenance mode on while the block runs.

        Returns:
            A context that tells whether it is on; `False` while a job uses the data.
        """
        ...
