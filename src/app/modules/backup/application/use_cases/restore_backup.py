"""Use case `restore`: bring back a backup safely (BAK-04)."""

import dataclasses
import logging
from collections.abc import Callable, Mapping
from contextlib import ExitStack
from pathlib import Path
from typing import BinaryIO

from app.kernel.errors import BlockedError, ConfigError, InvocationError
from app.kernel.events import Event
from app.kernel.program import ProgramInfo
from app.modules.backup.application.ports.backup_ports import (
    ArchiveStore,
    DataSource,
    ExternalData,
    Maintenance,
    OwnKey,
    RunningJobs,
)
from app.modules.backup.application.use_cases.create_backup import CreateBackup
from app.modules.backup.application.use_cases.show_backups import archive_name
from app.modules.backup.domain.archive import (
    BackupDamagedError,
    ExternalPart,
    Manifest,
    RestoreReport,
    check_restorable,
    check_signer,
    trusted,
)

logger = logging.getLogger(__name__)


class RestoreBackup:
    """Replaces the data with a backup, after a safety backup of the current state.

    A changed archive never restores: its signature does not hold. A backup another key signed,
    such as one made before `/config` was lost, or one someone changed and signed again, is told
    apart by its key's fingerprint (`backup.signature`, BAK-03). `soft` restores it without a
    question and warns (`backup_other_key`, a notification if set up), so that it never stands in
    the way. `strict` needs the fingerprint confirmed: the preview shows it, and a yes or
    `--signed-by` confirms it; with the key from the Docker secret the preview refuses it already,
    and `--signed-by` still restores it, so that nobody is locked out of their own backup.

    A backup with the program's own external database restores both parts by default (BAK-02):
    the database in one transaction, which commits only once /config is switched, so that a
    failure on either side leaves both as they were. `--internal-only` leaves the database as it
    is, for when it cannot be reached or its part of the backup is not wanted.

    Args:
        archives: The archives.
        source: The data.
        backup: Makes the safety backup.
        program: This program's name.
        supported: The schema versions this program knows, by file.
        jobs: The running jobs; a restore never runs beside one.
        maintenance: The web interface's maintenance mode.
        key: This installation's signing key.
        strict: `backup.signature` is `strict`: another key's fingerprint is confirmed first.
        migrate: Applies the migrations of an older backup afterwards (DAT-04).
        check: Checks the extracted files before anything changes, for databases whose version
            the manifest cannot tell, such as Django's; raises like `check_restorable`.
        external: The program's own external database; `None` without the database arm.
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
        key: OwnKey,
        strict: bool = False,
        migrate: Callable[[], object],
        check: Callable[[Path], object] = lambda _folder: None,
        external: ExternalData | None = None,
    ) -> None:
        self._archives = archives
        self._source = source
        self._backup = backup
        self._program = program
        self._supported = supported
        self._jobs = jobs
        self._maintenance = maintenance
        self._key = key
        self._strict = strict
        self._check = check
        self._migrate = migrate
        self._external = external

    def __call__(  # noqa: PLR0913 - the options of `restore`
        self,
        name: str | None = None,
        *,
        from_: str | None = None,
        dry_run: bool = False,
        verify: bool = True,
        signed_by: str | None = None,
        internal_only: bool = False,
    ) -> RestoreReport:
        """Runs `restore <name>`; the confirmation shows the dry run first (CLI-07).

        Args:
            name: The archive's file name in /data/backups, or one taken into the inbox.
            from_: A file in /data or an external folder to restore instead, such as a backup
                copied to the share by hand; it is taken into the inbox first (`restore --from`).
            dry_run: Show what would be restored and replaced.
            verify: Check the whole archive in a dry run too; the web's preview leaves that to the
                restore, which always checks it, so that a page view never reads gigabytes.
            signed_by: The confirmed fingerprint of the key that signed it, when that is not this
                installation's key.
            internal_only: Restore only /config and leave the external database as it is.

        Returns:
            The files restored and the safety backup.

        Raises:
            BackupNotFoundError: There is no such archive.
            BackupDamagedError: It does not match its checksums or its signature; nothing was
                changed.
            BackupOtherKeyError: With `strict`, another key signed it, and its fingerprint is
                not confirmed.
            UnsupportedVersionError: It comes from a newer program version (exit code 6).
            BlockedError: A job runs (exit code 7).
            ConfigError: It holds an external database, but this installation has none.
        """
        if (name is None) == (from_ is None):
            raise InvocationError("restore_name_or_from")
        name = self._archives.receive_from(Path(from_)) if from_ else archive_name(name or "")
        self._source.recover()
        header = self._archives.header(name)
        manifest = header.manifest
        check_restorable(manifest, self._program.name, self._supported)
        missing = self._external_missing(manifest, internal_only=internal_only)
        if missing and not dry_run:
            raise ConfigError("backup_external_missing", name=name)
        part = self._part(manifest, internal_only=internal_only or missing)
        own = self._key.fingerprint()
        other_key = not trusted(header.signer, own, signed_by)
        if self._strict and (not dry_run or self._key.from_secret):
            check_signer(name, header.signer, own, signed_by)
        files = tuple(f.path for f in manifest.files)
        self._refuse_while_jobs_run()
        # The whole archive is checked before anything changes, so that a damaged one never
        # costs a safety backup or a clean-up (BAK-04).
        if verify or not dry_run:
            problems = self._archives.verify(name).problems
            if problems:
                raise BackupDamagedError("backup_damaged", detail=problems[0])
        if dry_run:
            preview = RestoreReport(
                name,
                manifest.version,
                manifest.created,
                files,
                self._source.current(),
                None,
                False,
                header.signer,
                other_key,
                other_key and self._strict,
                external_missing=missing,
            )
            return self._with_external(preview, manifest, part)
        with self._maintenance.active() as alone:
            if not alone:
                self._refuse_while_jobs_run(always=True)
            replaced = self._source.current()
            signer, safety = self._switch(name, manifest, part, own=own, signed_by=signed_by)
            self._migrate()
        logger.info(
            Event.BACKUP_RESTORED,
            extra={
                "backup": name,
                "files": len(files),
                "safety_backup": safety,
            }
            | ({} if part is None else {"external_tables": len(part.tables)}),
        )
        report = RestoreReport(
            name,
            manifest.version,
            manifest.created,
            files,
            replaced,
            safety,
            True,
            signer,
            not trusted(signer, own, signed_by),
        )
        return self._with_external(report, manifest, part)

    def _switch(
        self,
        name: str,
        manifest: Manifest,
        part: ExternalPart | None,
        *,
        own: str,
        signed_by: str | None,
    ) -> tuple[str, str]:
        """Extracts the archive, backs up the current state and puts the backup's in its place.

        Returns:
            The fingerprint of the key that signed the archive as extracted, and the name of the
            safety backup.
        """
        with ExitStack() as stack:
            folder = stack.enter_context(self._source.staging())
            loaded = None if part is None else stack.enter_context(self._source.staging())
            # The archive may have been replaced since it was checked: its key counts as read.
            extracted = self._archives.extract(name, folder, loaded)
            if self._strict:
                check_signer(name, extracted.signer, own, signed_by)
            if extracted.manifest != manifest:  # replaced by another one: not what was checked
                raise BackupDamagedError("backup_damaged", detail=name)
            if not trusted(extracted.signer, own, signed_by):
                # soft: it restores; whoever did not reinstall learns of it
                logger.warning(
                    Event.BACKUP_OTHER_KEY,
                    extra={"backup": name, "fingerprint": extracted.signer},
                )
            self._check(folder)  # before the safety backup, which a refusal does not need
            # The database is backed up first only when the restore replaces it.
            safety = self._backup(reason="restore", protect=(name,), internal_only=part is None)
            with ExitStack() as database:
                if part is not None and loaded is not None and self._external is not None:
                    # Loaded now and committed once /config is in place, before its old state is
                    # deleted: a failing switch rolls the database back, a failing commit /config.
                    database.enter_context(self._external.restore(loaded, part))
                self._source.replace(folder, commit=database.close)
        return extracted.signer, safety.name

    def _external_missing(self, manifest: Manifest, *, internal_only: bool) -> bool:
        """Whether the backup's external database is asked for, but none is set up here.

        The preview reports it, so that the caller can offer to restore only /config; the restore
        refuses, since it never leaves a part of the backup out unasked.
        """
        if manifest.external is None or internal_only:
            return False
        return self._external is None or not self._external.present

    def _part(self, manifest: Manifest, *, internal_only: bool) -> ExternalPart | None:
        """The part of the external database this restore brings back; `None` when it stays.

        Raises:
            UnsupportedVersionError: Its migrations are newer than this version knows.
        """
        if manifest.external is None or internal_only or self._external is None:
            return None
        self._external.check(manifest.external)
        return manifest.external

    def _with_external(
        self, report: RestoreReport, manifest: Manifest, part: ExternalPart | None
    ) -> RestoreReport:
        """The report with what it says about the external database."""
        if manifest.external is None:
            return report
        shown = None if part is None or self._external is None else self._external.shown
        return dataclasses.replace(
            report,
            external=True,
            external_database=shown,
            external_tables=() if part is None else part.tables,
        )

    def receive(self, stream: BinaryIO) -> str:
        """Takes an archive from a stream into the inbox, for `restore -` (the standard input).

        The command line reads the stream before the restore is queued, since a job never sees the
        caller's standard input; the restore then runs on the name this returns.

        Returns:
            The archive's name.
        """
        return self._archives.receive(stream)

    def _refuse_while_jobs_run(self, *, always: bool = False) -> None:
        running = self._jobs.running()
        if running or always:
            jobs = ", ".join(map(str, running)) or "?"
            raise BlockedError("restore_jobs_running", jobs=jobs)
