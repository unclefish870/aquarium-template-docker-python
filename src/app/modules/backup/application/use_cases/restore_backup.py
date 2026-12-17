"""Use case `restore`: bring back a backup safely (BAK-04)."""

import dataclasses
import logging
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import BinaryIO

from app.kernel.errors import BlockedError, ConfigError, InvocationError, new_error_id
from app.kernel.events import Event
from app.kernel.program import ProgramInfo
from app.modules.backup.application.ports.backup_ports import (
    ArchiveStore,
    DataSource,
    ExternalData,
    Maintenance,
    OwnKey,
    PendingRestore,
    RestoreCheck,
    RunningJobs,
    Switching,
)
from app.modules.backup.application.use_cases.create_backup import CreateBackup
from app.modules.backup.application.use_cases.show_backups import archive_name
from app.modules.backup.domain.archive import (
    RESTORE_EXAMPLES,
    BackupDamagedError,
    ExternalPart,
    Manifest,
    RestoreFinding,
    RestoreReport,
    check_restorable,
    check_signer,
    trusted,
)

logger = logging.getLogger(__name__)

# How long the modules' checks of /data may take together after a restore (BAK-08): the program
# waits for them before it runs again, so a check that runs out of time ends with an error ID.
CHECK_SECONDS = 60.0


class RestoreBackup:
    """Replaces the data with a backup, after a safety backup of the current state.

    A changed archive never restores: its signature does not hold. A backup another key signed,
    such as one made before `/config` was lost, or one someone changed and signed again, is told
    apart by its key's fingerprint (`backup.signature`, BAK-03). `soft` restores it without a
    question and warns (`backup_other_key`, a notification if set up), so that it never stands in
    the way. `strict` needs the fingerprint confirmed: the preview shows it, and a yes or
    `--signed-by` confirms it; with the key from the Docker secret the preview refuses it already,
    and `--signed-by` still restores it, so that nobody is locked out of their own backup.

    Once switched, the checks the modules registered compare /data with the restored data
    (BAK-08): the report and the event `restore_checked` name what does not match, and the restore
    stands all the same. They run after the job is entered again into the restored job table
    (`check_data`), together for at most `check_seconds`.

    A backup with the program's own external database restores both parts by default (BAK-02),
    into whichever of the supported databases is set up: the old state goes only once /config is
    switched, so that a failure on either side leaves both as they were. `--internal-only` leaves
    the database as it is, for when it cannot be reached or its part of the backup is not wanted.

    It runs in two halves (DAT-11): first the archive is checked and extracted and the safety
    backup made while the program runs on; then the files are switched (`finish`) only where no
    process has a database open. `switching` decides where: `serve` ends every process with a
    database and runs the switch in a child of its own, without `serve` the job's caller switches
    once the job ended, and a restore outside a job switches at once in its own process.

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
        migrate: Applies the migrations of an older backup afterward (DAT-04).
        check: Checks the extracted files before anything changes, for databases whose version
            the manifest cannot tell, such as Django's; raises like `check_restorable`.
        external: The program's own external database; `None` without the relational database
        gateway.
        switching: Who switches the databases, and how they stay closed meanwhile.
        checks: The modules' checks of /data against the restored data (BAK-08).
        check_seconds: How long they may take together.
        clock: Seconds that only go forward, for their time.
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
        switching: Switching,
        checks: Sequence[RestoreCheck] = (),
        check_seconds: float = CHECK_SECONDS,
        clock: Callable[[], float] = time.monotonic,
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
        self._switching = switching
        self._checks = tuple(checks)
        self._check_seconds = check_seconds
        self._clock = clock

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
            BlockedError: A job runs (exit code 7); not for a dry run without `verify`, which
                only reads the archive's head.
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
        if verify or not dry_run:  # a preview of the head alone reads nothing a job changes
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
            pending, report = self._prepare(
                name, manifest, part, replaced=replaced, own=own, signed_by=signed_by
            )
        if self._switching.hand_over(pending, report):
            self.finish(pending)
            return dataclasses.replace(report, checks=self.check_data(pending.name))
        return report

    def _prepare(  # noqa: PLR0913 - what the report says about the archive
        self,
        name: str,
        manifest: Manifest,
        part: ExternalPart | None,
        *,
        replaced: tuple[str, ...],
        own: str,
        signed_by: str | None,
    ) -> tuple[PendingRestore, RestoreReport]:
        """Extracts the archive and backs up the current state; the switch comes after.

        The staging folders stay for the switch, which moves their entries in place; on an error
        here they are removed.
        """
        folder = self._source.staging()
        loaded = None
        try:
            loaded = None if part is None else self._source.staging()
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
            # The database is backed up first only when the restore replaces it, and never what an
            # earlier restore left halfway: the backup made before that one holds its state.
            before = None
            if part is not None and self._external is not None:
                before = self._external.interrupted()
            safety = self._backup(
                reason="restore",
                protect=(name,) if before is None else (name, before),
                internal_only=part is None or before is not None,
            )
        except BaseException:  # also Ctrl+C: nothing is left on /config
            self._source.discard(folder)
            if loaded is not None:
                self._source.discard(loaded)
            raise
        files = tuple(f.path for f in manifest.files)
        report = RestoreReport(
            name,
            manifest.version,
            manifest.created,
            files,
            replaced,
            safety.name,
            True,
            extracted.signer,
            not trusted(extracted.signer, own, signed_by),
        )
        pending = PendingRestore(name, folder, loaded, part, len(files), safety.name)
        return pending, self._with_external(report, manifest, part)

    def finish(self, pending: PendingRestore) -> None:
        """Switches the databases of a prepared restore and migrates them (BAK-04, DAT-11).

        Runs only where no other process has a database open: `serve`'s switch, the job's
        caller, or the restore itself outside a job (`Switching`). The external database's part
        is loaded first and committed once /config is in place, before its old state is deleted:
        a failing switch rolls the database back, a failing commit /config. The staging folders
        and the handover are gone afterward, also after an error. The checks of /data follow
        (`check_data`) once the job is entered again into the restored job table.

        Raises:
            AdapterError: The switch failed; the data is as before, or the next start puts it
                back.
            BlockedError: A job uses the data (exit code 7).
        """
        part = pending.part
        try:
            with self._maintenance.active() as alone:
                if not alone:
                    self._refuse_while_jobs_run(always=True)
                self._replace(pending)
                self._migrate()
        finally:
            self._source.discard(pending.folder)
            if pending.loaded is not None:
                self._source.discard(pending.loaded)
            self._switching.done()
        logger.info(
            Event.BACKUP_RESTORED,
            extra={
                "backup": pending.name,
                "files": pending.files,
                "safety_backup": pending.safety,
            }
            | ({} if part is None else {"external_tables": len(part.tables)}),
        )

    def check_data(self, name: str) -> tuple[RestoreFinding, ...]:
        """Runs every registered check once, after the switch (BAK-08).

        One that fails or runs out of the time the checks have together is named with an error
        ID, and the restore stands.

        Args:
            name: The restored archive's name, for the log.

        Returns:
            What each check found on /data.
        """
        until = self._clock() + self._check_seconds
        found = []
        for check in self._checks:
            try:
                if self._clock() > until:  # a check never begins once the time is up
                    raise TimeoutError("the time of the checks after the restore is up")
                compared = check(until)
                finding = RestoreFinding(
                    check.name,
                    checked=compared.checked,
                    missing=compared.missing,
                    changed=compared.changed,
                    unrecorded=compared.unrecorded,
                    examples=tuple(compared.examples)[:RESTORE_EXAMPLES],
                    command=compared.command,
                )
            except Exception as error:
                finding = RestoreFinding(check.name, error_id=new_error_id())
                logger.error(
                    Event.RESTORE_CHECKED,
                    exc_info=error,
                    extra={"backup": name, "check": check.name, "error_id": finding.error_id},
                )
            else:
                logger.log(
                    logging.INFO if finding.matches else logging.WARNING,
                    Event.RESTORE_CHECKED,
                    extra={
                        "backup": name,
                        "check": finding.check,
                        "checked": finding.checked,
                        "missing": finding.missing,
                        "changed": finding.changed,
                        "unrecorded": finding.unrecorded,
                    },
                )
            found.append(finding)
        return tuple(found)

    def _replace(self, pending: PendingRestore) -> None:
        """The external part loaded, /config switched while no process has a database open."""
        part = pending.part
        with ExitStack() as database:
            if part is not None and pending.loaded is not None and self._external is not None:
                database.enter_context(
                    self._external.restore(pending.loaded, part, safety=pending.safety)
                )
            with self._switching.closed():
                self._source.replace(pending.folder, commit=database.close)

    def finish_taken(self, by: str) -> PendingRestore | None:
        """Switches the restore handed over to this process, if there is one.

        Args:
            by: Who this process is: `serve`'s switch (`serve`), or a job's caller (`caller`).

        Returns:
            The restore it switched, with its job's result as the job handed it over; `None` when
            none was handed over. `checked_result` adds the checks of /data.

        Raises:
            AdapterError: The switch failed, as `finish`.
            BlockedError: As `finish`.
        """
        pending = self._switching.taken(by)
        if pending is None:
            return None
        self.finish(pending)
        return pending

    def checked_result(self, switched: object) -> str | None:
        """The result of a switched restore's job with what the checks found on /data (BAK-08).

        The caller runs it once the job is entered again into the restored job table, so that a
        check that takes long or ends the process leaves the job table as the switch left it.

        Args:
            switched: The restore `finish_taken` switched.

        Returns:
            The job's result with the checks, `None` without a result or a check.
        """
        if not isinstance(switched, PendingRestore) or switched.result is None or not self._checks:
            return None
        return self._switching.checked(switched.result, self.check_data(switched.name))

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
