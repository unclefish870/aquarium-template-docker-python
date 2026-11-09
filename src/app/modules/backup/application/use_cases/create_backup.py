"""Use case `backup`: create a backup and clean up old ones (BAK-01 to BAK-03)."""

import logging
import time
from collections.abc import Callable, Collection
from contextlib import ExitStack
from datetime import datetime, timedelta

from app.kernel.errors import AdapterError, AppError
from app.kernel.events import Event
from app.kernel.program import ProgramInfo
from app.modules.backup.application.ports.backup_ports import (
    ArchiveStore,
    DataSource,
    ExternalData,
    ExternalSnapshot,
    Snapshot,
)
from app.modules.backup.domain.archive import (
    BackupName,
    BackupReport,
    Manifest,
    Reason,
    is_version,
)
from app.modules.backup.domain.retention import kept

logger = logging.getLogger(__name__)

# How often a backup takes the next second when another one wrote its name meanwhile.
_NAME_TRIES = 10


class CreateBackup:
    """Backs up everything the program owns on /config into one archive in /data/backups.

    The archive is made whole on /config, then delivered; while /data cannot be reached it waits
    there, the report says so, and the clean-up of old archives waits too. A program with its own
    external database backs it up in the same archive, as its second part (BAK-02): exported after
    the files of /config, since a unit of work writes its business data before the core, so that
    the export never lacks what the copy of the core refers to. Without the database at hand the
    backup fails; the backup before an update too, which then waits for it.

    Args:
        source: The data.
        archives: The archives.
        program: Name and version, for the archive's name and manifest.
        keep: How many of the newest backups the clean-up keeps (`backup.keep`).
        now: The current time, in UTC.
        encrypted: Whether the archives are encrypted (BAK-07).
        external: The program's own external database; `None` without the database arm.
    """

    def __init__(  # noqa: PLR0913 - the parts of one backup, all needed
        self,
        source: DataSource,
        archives: ArchiveStore,
        program: ProgramInfo,
        keep: int,
        now: Callable[[], datetime],
        *,
        encrypted: bool = False,
        external: ExternalData | None = None,
    ) -> None:
        self._source = source
        self._archives = archives
        self._program = program
        self._keep = keep
        self._now = now
        self._encrypted = encrypted
        self._external = external

    def __call__(
        self,
        *,
        dry_run: bool = False,
        reason: Reason = "manual",
        protect: Collection[str] = (),
        version: str | None = None,
        internal_only: bool = False,
    ) -> BackupReport:
        """Runs `backup`; also used before a migration and before a restore.

        Args:
            dry_run: Name the archive and the clean-up, write and remove nothing.
            reason: Why the backup is made; recorded in the manifest.
            protect: Archives the clean-up never removes, for example the one being restored.
            version: The version the data belongs to when it is not this program's: before an
                update the previous one, so that going back finds its backup by name (BAK-03).
                Unknown or no version name: this program's.
            internal_only: Leave the external database out, for the safety backup of a restore
                that leaves it as it is.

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
        external = self._external
        if external is not None and (internal_only or not external.present):
            external = None
        count, size = self._source.size()
        started = time.monotonic()
        try:
            if external is not None:  # a database that cannot be reached fails the backup now
                size += external.size()
            if dry_run:
                return BackupReport(name, size, count, removed, created=False)
            # The snapshot and the archive both on /config, before the archive is delivered.
            self._archives.ensure_space(2 * size)
            with ExitStack() as stack:
                snapshot = stack.enter_context(self._source.snapshot())
                exported = None if external is None else stack.enter_context(external.export())
                chosen = name
                created, name, manifest, size = self._write(
                    (snapshot, exported), version, reason, created, name
                )
                if name != chosen:  # the clean-up counts the archive under its new name
                    removed = tuple(
                        old for old in self._expired(extra=(name, created)) if old not in protect
                    )
            delivered = self._archives.deliver(name)
            if delivered:
                for old in removed:
                    self._archives.delete(old)
        except AppError as error:
            if dry_run:  # nothing was attempted
                raise
            logger.error(
                Event.BACKUP_FAILED,
                extra={"backup": name, "reason": reason, "error": error.message_key},
            )
            raise
        tables = None if manifest.external is None else len(manifest.external.tables)
        logger.info(
            Event.BACKUP_CREATED,
            extra={
                "backup": name,
                "reason": reason,
                "files": len(manifest.files),
                "size": size,
                "removed": len(removed) if delivered else 0,
                "waiting": not delivered,
                "ms": round((time.monotonic() - started) * 1000),
            }
            | ({} if tables is None else {"external_tables": tables}),
        )
        return BackupReport(
            name,
            size,
            len(manifest.files),
            removed if delivered else (),
            created=True,
            waiting=not delivered,
            external_tables=tables,
        )

    def _write(
        self,
        parts: tuple[Snapshot, ExternalSnapshot | None],
        version: str,
        reason: Reason,
        created: datetime,
        name: str,
    ) -> tuple[datetime, str, Manifest, int]:
        """Writes the archive; under the next free second if another backup took the name.

        Two backups of the same second may choose the same name before either is written
        (BAK-03); the second then puts the same copy under the next free one.

        Args:
            parts: The copy of /config, and the export of the external database if there is one.
            version: The version the data belongs to.
            reason: Why the backup is made.
            created: The time of its name.
            name: Its name.

        Returns:
            The time and name it was written under, its manifest and its size.
        """
        snapshot, exported = parts
        external = None if exported is None else exported.part
        folder = None if exported is None else exported.folder
        for attempt in range(_NAME_TRIES):
            manifest = Manifest(
                self._program.name,
                version,
                created,
                reason,
                snapshot.schemas,
                snapshot.files,
                external,
            )
            try:
                return (
                    created,
                    name,
                    manifest,
                    self._archives.write(name, manifest, snapshot.folder, folder),
                )
            except AdapterError as error:
                if error.message_key != "backup_exists" or attempt + 1 == _NAME_TRIES:
                    raise
                created, name = self._free_name(version, after=created)
        raise AssertionError  # pragma: no cover - the loop returns or raises

    def _free_name(self, version: str, after: datetime | None = None) -> tuple[datetime, str]:
        """The time and name of the new archive; a second later if an archive has the name.

        A safety backup right after a backup would otherwise replace the one being restored.

        Args:
            version: The version the data belongs to.
            after: A time whose name was taken meanwhile; the new one is later.
        """
        taken = {info.name for info in self._archives.list()}
        created = self._now().replace(microsecond=0)
        if after is not None:
            created = max(created, after + timedelta(seconds=1))
        while True:
            name = BackupName(self._program.name, version, created, self._encrypted)
            if str(name) not in taken:
                return created, str(name)
            created += timedelta(seconds=1)

    def _expired(self, *, extra: tuple[str, datetime]) -> tuple[str, ...]:
        """The archives the clean-up removes once the new one exists."""
        listed = {b.name: b.created for b in self._archives.list()}
        backups = [*listed.items(), extra] if extra[0] not in listed else list(listed.items())
        stays = kept(backups, self._keep) | {extra[0]}  # even with a clock that went back
        return tuple(name for name, _ in backups if name not in stays)


class DeliverBackups:
    """Delivers the archives that wait on /config, then cleans up as `backup` would have.

    Run by the worker in its clean-up round and at the start: a backup made while /data was away
    reaches it without anyone's doing, and only then are the old ones beyond `backup.keep` removed.

    Args:
        archives: The archives.
        keep: How many of the newest backups the clean-up keeps (`backup.keep`).
        now: The current time, for what a restore left in the inbox.
    """

    def __init__(self, archives: ArchiveStore, keep: int, now: Callable[[], datetime]) -> None:
        self._archives = archives
        self._keep = keep
        self._now = now

    def __call__(self) -> tuple[str, ...]:
        """Returns the archives delivered now."""
        self._archives.tidy_inbox(self._now())
        delivered = self._archives.deliver_waiting()
        if delivered:
            listed = [(b.name, b.created) for b in self._archives.list() if not b.waiting]
            stays = kept(listed, self._keep) | set(delivered)
            for name, _ in listed:
                if name not in stays:
                    self._archives.delete(name)
        return delivered
