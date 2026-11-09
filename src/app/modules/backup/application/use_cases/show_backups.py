"""Use cases `dir backup` and `verify` (BAK-01, BAK-05)."""

from pathlib import PurePath

from app.kernel.paging import Key, behind, cut, position
from app.modules.backup.application.ports.backup_ports import ArchiveStore, OwnKey
from app.modules.backup.domain.archive import (
    BackupInfo,
    BackupList,
    BackupNotFoundError,
    VerifyReport,
    trusted,
)


class ListBackups:
    """Lists the archives in /data/backups and warns when they share the disk with /config.

    Args:
        archives: The archives.
        folder: The backup folder, as the output names it.
    """

    def __init__(self, archives: ArchiveStore, folder: str) -> None:
        self._archives = archives
        self._folder = folder

    def __call__(
        self, *, reverse: bool = False, limit: int | None = None, after: str | None = None
    ) -> BackupList:
        """Runs `dir backup`.

        Args:
            reverse: Oldest first.
            limit: At most this many.
            after: The cursor of the page before.

        Raises:
            InvocationError: The cursor is not valid.
        """
        start = position(after, float, str)
        backups = self._archives.list()  # newest first
        if reverse:
            backups = tuple(reversed(backups))
        rest = behind(backups, _key, start, descending=not reverse)
        page, following = cut(rest, limit, _key)
        return BackupList(self._folder, page, self._archives.same_device(), following)


class VerifyBackup:
    """Checks an archive's signature and files against its `SHA256SUMS` and manifest (BAK-03).

    Args:
        archives: The archives.
        key: This installation's key, to tell whether it signed the archive.
    """

    def __init__(self, archives: ArchiveStore, key: OwnKey) -> None:
        self._archives = archives
        self._key = key

    def __call__(self, name: str) -> VerifyReport:
        """Runs `verify <name>`.

        Raises:
            BackupNotFoundError: There is no such archive.
        """
        check = self._archives.verify(archive_name(name))
        own = check.signer is not None and trusted(check.signer, self._key.fingerprint(), None)
        return VerifyReport(name, check.files, check.problems, check.signer, own_key=own)


def _key(info: BackupInfo) -> Key:
    return (info.created.timestamp(), info.name)


def archive_name(name: str) -> str:
    """Returns a name the user gave, refusing anything that is not a file name in /data/backups.

    Raises:
        BackupNotFoundError: The name contains a folder.
    """
    if PurePath(name).name != name or name in {"", ".", ".."}:
        raise BackupNotFoundError("backup_not_found", name=name)
    return name
