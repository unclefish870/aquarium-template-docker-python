"""Use cases `dir backup` and `verify` (BAK-01, BAK-05)."""

from pathlib import PurePath

from app.modules.backup.application.ports.backup_ports import ArchiveStore
from app.modules.backup.domain.archive import BackupList, BackupNotFoundError, VerifyReport


class ListBackups:
    """Lists the archives in /backups and warns when they share the disk with /data.

    Args:
        archives: The archives.
        folder: The backup folder, as the output names it.
    """

    def __init__(self, archives: ArchiveStore, folder: str) -> None:
        self._archives = archives
        self._folder = folder

    def __call__(self, *, reverse: bool = False, limit: int | None = None) -> BackupList:
        """Runs `dir backup`.

        Args:
            reverse: Oldest first.
            limit: At most this many.
        """
        backups = self._archives.list()
        if reverse:
            backups = tuple(reversed(backups))
        return BackupList(self._folder, backups[:limit], self._archives.same_device())


class VerifyBackup:
    """Checks an archive's files against its `SHA256SUMS` and manifest (BAK-03).

    Args:
        archives: The archives.
    """

    def __init__(self, archives: ArchiveStore) -> None:
        self._archives = archives

    def __call__(self, name: str) -> VerifyReport:
        """Runs `verify <name>`.

        Raises:
            BackupNotFoundError: There is no such archive.
        """
        files, problems = self._archives.verify(archive_name(name))
        return VerifyReport(name, files, problems)


def archive_name(name: str) -> str:
    """Returns a name the user gave, refusing anything that is not a file name in /backups.

    Raises:
        BackupNotFoundError: The name contains a folder.
    """
    if PurePath(name).name != name or name in {"", ".", ".."}:
        raise BackupNotFoundError("backup_not_found", name=name)
    return name
