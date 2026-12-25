"""Ports of the backup module (BAK)."""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, Protocol

from app.modules.backup.domain.archive import (
    ArchiveCheck,
    ArchiveHeader,
    BackupInfo,
    ExternalPart,
    Manifest,
    ManifestFile,
    RestoreFinding,
    RestoreReport,
)


@dataclass(frozen=True, slots=True)
class ArchiveFile:
    """An archive to download (module `transfer`).

    Attributes:
        name: Its name.
        size: Its size in bytes.
        modified: When it last changed.
        read: Opens it positioned at `start`; the caller reads up to `end` and no further.
    """

    name: str
    size: int
    modified: datetime
    read: Callable[[int, int | None], AbstractContextManager[BinaryIO]]


@dataclass(frozen=True, slots=True)
class Snapshot:
    """A consistent copy of the data in a staging folder.

    Attributes:
        folder: The staging folder; its content becomes `config/` in the archive.
        files: Every copied file with size and SHA-256, sorted by path.
        schemas: The schema version of every database.
    """

    folder: Path
    files: tuple[ManifestFile, ...]
    schemas: Mapping[str, int] = field(hash=False)


class DataSource(Protocol):
    """The program's data on /config (BAK-02)."""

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
        """Returns the paths a restore would replace or remove, below /config."""
        ...

    def replace(self, folder: Path, commit: Callable[[], object] | None = None) -> None:
        """Replaces the data with the content of a folder, switching over in one step each.

        If a step fails, the data is put back as it was (BAK-04).

        Args:
            folder: The restored data.
            commit: Runs once everything is in place, before the old data is deleted, such as the
                commit of the external database's restore; if it fails, the data is put back too
                and its error raised.
        """
        ...

    def staging(self) -> Path:
        """Makes an empty folder on the config volume to restore into.

        It stays for the switch (`replace`), which may come in another process; `discard`
        removes it after the switch or an error.
        """
        ...

    def discard(self, folder: Path) -> None:
        """Removes a staging folder, whatever is left in it; a missing one is fine."""
        ...

    def recover(self) -> None:
        """Rolls back a restore a killed process left half done, and removes its leftovers.

        The staging folders of a restore handed over for its switch stay (`Switching`).
        """
        ...


@dataclass(frozen=True, slots=True)
class ExternalSnapshot:
    """The export of the program's own external database in a staging folder.

    Attributes:
        folder: The staging folder; its content becomes `external/` in the archive.
        part: Its files with size and SHA-256, and the revisions the database recorded.
    """

    folder: Path
    part: ExternalPart


class ExternalData(Protocol):
    """The program's own external database, the second part of a backup (BAK-02).

    A foreign database, which another system owns, is never part of a backup.
    """

    @property
    def present(self) -> bool:
        """Whether the program has one; without it a backup has no second part."""
        ...

    @property
    def shown(self) -> str:
        """The database and where it is, for messages; never the user or the password."""
        ...

    def interrupted(self) -> str | None:
        """The backup with its state from before a restore that ended halfway; `None` when whole.

        After one it holds no state worth a backup, and that one is the only way back.

        Raises:
            AppError: It cannot be reached.
        """
        ...

    def size(self) -> int:
        """Estimates the size of its export in bytes, for the space on /config.

        Raises:
            AppError: It cannot be reached, or an earlier restore ended halfway.
        """
        ...

    def export(self) -> AbstractContextManager[ExternalSnapshot]:
        """Exports every table from the same moment, removed when the block ends.

        Raises:
            AppError: It cannot be reached, it holds something no other database can, or an
                earlier restore ended halfway.
        """
        ...

    def check(self, part: ExternalPart) -> None:
        """Refuses an export this version cannot read, before anything changes.

        Raises:
            UnsupportedVersionError: It has another form, or migrations of a newer program
                version (exit code 6).
        """
        ...

    def restore(
        self, folder: Path, part: ExternalPart, *, safety: str
    ) -> AbstractContextManager[None]:
        """Replaces the database with an export of any supported one, kept when the block ends.

        The tables are rebuilt to the export's revisions, loaded, and migrated to this version's;
        an error in the block takes all of it back, so that the database stays as it was.

        Args:
            folder: The export's files, extracted from the archive.
            part: What the manifest says about them.
            safety: The backup of the state before, named where the old state cannot come back.

        Raises:
            AppError: It cannot be reached, or the export does not fit its revisions.
        """
        ...


class ArchiveStore(Protocol):
    """The archives in /data/backups, made on /config first and delivered there (the outbox)."""

    def write(
        self, name: str, manifest: Manifest, folder: Path, external: Path | None = None
    ) -> int:
        """Writes an archive atomically on /config, signed with this installation's key.

        Args:
            name: The file name.
            manifest: Its manifest; `SHA256SUMS` is made from it and signed.
            folder: The files, as `config/` in the archive.
            external: The export of the external database, as `external/`, when the manifest
                has that part.

        Returns:
            Its size.
        """
        ...

    def deliver(self, name: str) -> bool:
        """Copies an archive written on /config to /data/backups and reads it back.

        Returns:
            Whether it is there now; `False` while /data cannot be reached: it waits.
        """
        ...

    def deliver_waiting(self) -> tuple[str, ...]:
        """Delivers every archive that waits; returns those delivered."""
        ...

    def waiting(self) -> tuple[str, ...]:
        """The archives that wait on /config for the data volume."""
        ...

    def drop_waiting(self, name: str) -> None:
        """Removes an archive that waits on /config; the data volume is not touched.

        One that does not wait is left alone.
        """
        ...

    def receive(self, stream: BinaryIO) -> str:
        """Takes an archive from a stream into the inbox on /config, under its own name.

        The name comes from its signed manifest, so that any file name of the upload works.

        Returns:
            The archive's name, for `restore`.

        Raises:
            BackupDamagedError: It is no readable archive, or its signature does not hold.
        """
        ...

    def adopt(self, path: Path) -> str:
        """Takes a complete file on /config, such as an upload, into the inbox by renaming it.

        Returns:
            The archive's name from its signed manifest, for `restore`.

        Raises:
            BackupDamagedError: It is no readable archive, or its signature does not hold.
        """
        ...

    def download(self, name: str) -> ArchiveFile:
        """The archive to download: from /data/backups, else its copy on /config.

        Raises:
            BackupNotFoundError: There is no archive of that name.
        """
        ...

    def tidy_inbox(self, now: datetime) -> int:
        """Removes archives a restore left in the inbox a day ago; returns how many."""
        ...

    def receive_from(self, path: Path) -> str:
        """Takes an archive from a file in /data or an external folder into the inbox.

        Raises:
            PathNotAllowedError: The path lies outside the areas of the file gateway.
            BackupNotFoundError: There is no file at the path.
        """
        ...

    def list(self) -> tuple[BackupInfo, ...]:
        """Returns every archive of the program, newest first."""
        ...

    def manifest(self, name: str) -> Manifest:
        """Reads an archive's manifest, after its signature was checked.

        Raises:
            BackupNotFoundError: There is no archive of this name.
            BackupDamagedError: The archive cannot be read, or its signature does not hold.
        """
        ...

    def header(self, name: str) -> ArchiveHeader:
        """Reads an archive's manifest and the fingerprint of the key that signed it.

        Raises:
            BackupNotFoundError: There is no archive of this name.
            BackupDamagedError: The archive cannot be read, or its signature does not hold.
        """
        ...

    def verify(self, name: str) -> ArchiveCheck:
        """Checks the signature and every file against `SHA256SUMS` and the manifest."""
        ...

    def extract(self, name: str, folder: Path, external: Path | None = None) -> ArchiveHeader:
        """Extracts the files of an archive into a folder and checks them on the way.

        Args:
            name: The archive.
            folder: Where the files of `config/` go.
            external: Where the export of the external database goes; `None` only checks it.

        Returns:
            The manifest and the signing key's fingerprint, read from the archive as extracted.

        Raises:
            BackupDamagedError: The signature does not hold, or a file does not match its
                checksum or would leave the folder.
        """
        ...

    def delete(self, name: str) -> None:
        """Removes an archive."""
        ...

    def same_device(self) -> bool:
        """Tells whether /data/backups is on the same disk as /config (BAK-05)."""
        ...

    def ensure_space(self, size: int) -> None:
        """Refuses a backup that needs `size` bytes on /config and does not fit beside the reserve.

        Raises:
            AdapterError: `config_volume_full`.
        """
        ...


class OwnKey(Protocol):
    """This installation's signing key, which every new archive is signed with (BAK-03)."""

    @property
    def from_secret(self) -> bool:
        """The key comes from the Docker secret: with `strict`, another key's backup is refused."""
        ...

    def fingerprint(self) -> str:
        """The fingerprint of its public key."""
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


@dataclass(frozen=True, slots=True)
class PendingRestore:
    """A restore whose archive is extracted, checked and backed up, before its switch (BAK-04).

    Attributes:
        name: The archive's name.
        folder: The staging folder on /config with the backup's files.
        loaded: The staging folder with the external database's part, `None` without one.
        part: That part, `None` when the restore leaves the external database as it is.
        files: How many files the backup restores.
        safety: The name of the safety backup made just before.
        result: The job's result as JSON text, as the job handed it over; `None` outside a job.
    """

    name: str
    folder: Path
    loaded: Path | None
    part: ExternalPart | None
    files: int
    safety: str
    result: str | None = None


class ComparedFiles(Protocol):
    """What a module's check found on /data, in the module's own type (`RestoreFinding`)."""

    @property
    def checked(self) -> int:
        """How many recorded files it compared."""
        ...

    @property
    def missing(self) -> int:
        """Recorded files that are not on /data."""
        ...

    @property
    def changed(self) -> int:
        """Recorded files whose size differs."""
        ...

    @property
    def unrecorded(self) -> int:
        """Files on /data the restored data does not know."""
        ...

    @property
    def examples(self) -> Sequence[str]:
        """A few of the paths it found."""
        ...

    @property
    def command(self) -> str:
        """The command that reads a file whole; empty for none."""
        ...


class RestoreCheck(Protocol):
    """What a module registers to compare /data with the restored data (BAK-08).

    It runs once the restore is switched and migrated and its job is entered again, in the
    process that switched it, and only reads: whether each file the module recorded is on /data
    with its size, and which files there it does not know. It never reads a file whole, so that a
    restore of much data ends in time, and stops with `TimeoutError` once the time the checks have
    together is up.
    The module answers in a type of its own with the fields of `ComparedFiles`, as modules never
    import one another (ARC-04).
    """

    @property
    def name(self) -> str:
        """Identifies the check in the report and the log, the module's name."""
        ...

    def __call__(self, until: float) -> ComparedFiles:
        """Compares /data with the restored data; a failure raises.

        Args:
            until: When its time is up, in seconds of `time.monotonic()`; it then raises
                `TimeoutError`.
        """
        ...


class Switching(Protocol):
    """Who switches the databases of a prepared restore, and how no process has them open.

    The database engine shares state between the processes of a database by its path: the files are
    only switched while no process, no thread of this one either, has a database open (DAT-11).
    """

    def hand_over(self, pending: PendingRestore, report: RestoreReport) -> bool:
        """Leaves the switch to `serve` or to the job's caller, or tells the caller to switch.

        Args:
            pending: The prepared restore.
            report: What it reports once switched: the job's result.

        Returns:
            `True` when this process switches now itself; `False` when another does it later
            and keeps the staging folders until then.
        """
        ...

    def taken(self, by: str) -> PendingRestore | None:
        """The restore handed over to this process to switch now; `None` without one.

        Args:
            by: Who this process is: `serve`'s switch, or the caller of a job.
        """
        ...

    def checked(self, result: str, checks: tuple[RestoreFinding, ...]) -> str:
        """The job's result as it handed it over, with what the checks found once switched.

        Args:
            result: The job's result as JSON text, from the handover.
            checks: What the modules' checks found (BAK-08).
        """
        ...

    def closed(self) -> AbstractContextManager[None]:
        """Closes this process's connections and holds every database closed for all processes.

        Raises:
            AdapterError: A database is still open elsewhere (`database_in_use`).
        """
        ...

    def done(self) -> None:
        """Forgets the handover once its switch is done or failed."""
        ...
