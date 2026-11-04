"""Use case `backup`: create a backup and clean up old ones (BAK-01 to BAK-03)."""

import logging
import time
from collections.abc import Callable, Collection
from datetime import datetime, timedelta

from app.kernel.errors import AppError
from app.kernel.events import Event
from app.kernel.program import ProgramInfo
from app.modules.backup.application.ports.backup_ports import ArchiveStore, DataSource
from app.modules.backup.domain.archive import (
    BackupName,
    BackupReport,
    Manifest,
    Reason,
    is_version,
)
from app.modules.backup.domain.retention import Keep, kept

logger = logging.getLogger(__name__)


class CreateBackup:
    """Backs up everything the program owns on /data into one archive in /storage/backups.

    Args:
        source: The data.
        archives: The archives.
        program: Name and version, for the archive's name and manifest.
        keep: Which older backups the clean-up keeps.
        now: The current time, in UTC.
        encrypted: Whether the archives are encrypted (BAK-07).
    """

    def __init__(  # noqa: PLR0913 - the parts of one backup, all needed
        self,
        source: DataSource,
        archives: ArchiveStore,
        program: ProgramInfo,
        keep: Keep,
        now: Callable[[], datetime],
        *,
        encrypted: bool = False,
    ) -> None:
        self._source = source
        self._archives = archives
        self._program = program
        self._keep = keep
        self._now = now
        self._encrypted = encrypted

    def __call__(
        self,
        *,
        dry_run: bool = False,
        reason: Reason = "manual",
        protect: Collection[str] = (),
        version: str | None = None,
    ) -> BackupReport:
        """Runs `backup`; also used before a migration and before a restore.

        Args:
            dry_run: Name the archive and the clean-up, write and remove nothing.
            reason: Why the backup is made; recorded in the manifest.
            protect: Archives the clean-up never removes, for example the one being restored.
            version: The version the data belongs to when it is not this program's: before an
                update the previous one, so that going back finds its backup by name (BAK-03).
                Unknown or no version name: this program's.

        Returns:
            The new archive and the old ones removed.

        Raises:
            AppError: The data cannot be copied or the archive cannot be written; logged as
                `backup_failed`, so that it can notify (UI-16).
        """
        if version is None or not is_version(version):
            version = self._program.version
        created, name = self._free_name(version)
        removed = tuple(old for old in self._expired(extra=(name, created)) if old not in protect)
        if dry_run:
            count, size = self._source.size()
            return BackupReport(name, size, count, removed, created=False)
        started = time.monotonic()
        try:
            with self._source.snapshot() as snapshot:
                manifest = Manifest(
                    self._program.name,
                    version,
                    created,
                    reason,
                    snapshot.schemas,
                    snapshot.files,
                )
                size = self._archives.write(name, manifest, snapshot.folder)
            for old in removed:
                self._archives.delete(old)
        except AppError as error:
            logger.error(
                Event.BACKUP_FAILED,
                extra={"backup": name, "reason": reason, "error": error.message_key},
            )
            raise
        logger.info(
            Event.BACKUP_CREATED,
            extra={
                "backup": name,
                "reason": reason,
                "files": len(manifest.files),
                "size": size,
                "removed": len(removed),
                "ms": round((time.monotonic() - started) * 1000),
            },
        )
        return BackupReport(name, size, len(manifest.files), removed, created=True)

    def _free_name(self, version: str) -> tuple[datetime, str]:
        """The time and name of the new archive; a second later if an archive has the name.

        A safety backup right after a backup would otherwise replace the one being restored.
        """
        taken = {info.name for info in self._archives.list()}
        created = self._now().replace(microsecond=0)
        while True:
            name = BackupName(self._program.name, version, created, self._encrypted)
            if str(name) not in taken:
                return created, str(name)
            created += timedelta(seconds=1)

    def _expired(self, *, extra: tuple[str, datetime]) -> tuple[str, ...]:
        """The archives the clean-up removes once the new one exists."""
        backups = [(b.name, b.created) for b in self._archives.list()] + [extra]
        stays = kept(backups, self._keep) | {extra[0]}  # even with a clock that went back
        return tuple(name for name, _ in backups if name not in stays)
