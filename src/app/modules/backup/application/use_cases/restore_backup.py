"""Use case `restore`: bring back a backup safely (BAK-04)."""

import logging
from collections.abc import Callable, Mapping
from pathlib import Path

from app.kernel.errors import BlockedError
from app.kernel.events import Event
from app.kernel.program import ProgramInfo
from app.modules.backup.application.ports.backup_ports import (
    ArchiveStore,
    DataSource,
    Maintenance,
    RunningJobs,
)
from app.modules.backup.application.use_cases.create_backup import CreateBackup
from app.modules.backup.application.use_cases.show_backups import archive_name
from app.modules.backup.domain.archive import (
    BackupDamagedError,
    RestoreReport,
    check_restorable,
)

logger = logging.getLogger(__name__)


class RestoreBackup:
    """Replaces the data with a backup, after a safety backup of the current state.

    Args:
        archives: The archives.
        source: The data.
        backup: Makes the safety backup.
        program: This program's name.
        supported: The schema versions this program knows, by file.
        jobs: The running jobs; a restore never runs beside one.
        maintenance: The web interface's maintenance mode.
        migrate: Applies the migrations of an older backup afterwards (DAT-04).
        check: Checks the extracted files before anything changes, for databases whose version
            the manifest cannot tell, such as Django's; raises like `check_restorable`.
    """

    def __init__(  # noqa: PLR0913 - every step of BAK-04 has its port
        self,
        archives: ArchiveStore,
        source: DataSource,
        backup: CreateBackup,
        program: ProgramInfo,
        *,
        supported: Mapping[str, int],
        jobs: RunningJobs,
        maintenance: Maintenance,
        migrate: Callable[[], object],
        check: Callable[[Path], object] = lambda _folder: None,
    ) -> None:
        self._archives = archives
        self._source = source
        self._backup = backup
        self._program = program
        self._supported = supported
        self._jobs = jobs
        self._maintenance = maintenance
        self._check = check
        self._migrate = migrate

    def __call__(self, name: str, *, dry_run: bool = False, verify: bool = True) -> RestoreReport:
        """Runs `restore <name>`; the confirmation shows the dry run first (CLI-07).

        Args:
            name: The archive's file name in /storage/backups.
            dry_run: Show what would be restored and replaced.
            verify: Check the whole archive in a dry run too; the web's preview leaves that to the
                restore, which always checks it, so that a page view never reads gigabytes.

        Returns:
            The files restored and the safety backup.

        Raises:
            BackupNotFoundError: There is no such archive.
            BackupDamagedError: It does not match its checksums; nothing was changed.
            UnsupportedVersionError: It comes from a newer program version (exit code 6).
            BlockedError: A job runs (exit code 7).
        """
        name = archive_name(name)
        self._source.recover()
        manifest = self._archives.manifest(name)
        check_restorable(manifest, self._program.name, self._supported)
        files = tuple(f.path for f in manifest.files)
        self._refuse_while_jobs_run()
        # The whole archive is checked before anything changes, so that a damaged one never
        # costs a safety backup or a clean-up (BAK-04).
        if verify or not dry_run:
            _, problems = self._archives.verify(name)
            if problems:
                raise BackupDamagedError("backup_damaged", detail=problems[0])
        if dry_run:
            return RestoreReport(
                name, manifest.version, manifest.created, files, self._source.current(), None, False
            )
        with self._maintenance.active() as alone:
            if not alone:
                self._refuse_while_jobs_run(always=True)
            replaced = self._source.current()
            with self._source.staging() as folder:
                self._archives.extract(name, folder)
                self._check(folder)  # before the safety backup, which a refusal does not need
                safety = self._backup(reason="restore", protect=(name,))
                self._source.replace(folder)
            self._migrate()
        logger.info(
            Event.BACKUP_RESTORED,
            extra={"backup": name, "files": len(files), "safety_backup": safety.name},
        )
        return RestoreReport(
            name, manifest.version, manifest.created, files, replaced, safety.name, True
        )

    def _refuse_while_jobs_run(self, *, always: bool = False) -> None:
        running = self._jobs.running()
        if running or always:
            jobs = ", ".join(map(str, running)) or "?"
            raise BlockedError("restore_jobs_running", jobs=jobs)
