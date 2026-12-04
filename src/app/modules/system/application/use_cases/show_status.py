"""Use case `status`: the overview of the program's state (CLI-04)."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime, timedelta

from app.kernel.errors import AppError
from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.requester import TERMINAL, Requester
from app.kernel.settings import Settings
from app.modules.system.application.ports.activity import ActivityStore, JobHistory
from app.modules.system.application.ports.probes import (
    ConnectionListProbe,
    ConnectionProbe,
    ServerProbe,
    VolumeProbe,
)
from app.modules.system.domain.activity import DAY, LastDay, hour_of, hours, last_day
from app.modules.system.domain.status import (
    CleanupDue,
    ConnectionStatus,
    DataPart,
    StatusReport,
    VolumeStatus,
)
from app.modules.system.domain.tool_directory import ToolDirectory


class ShowStatus:
    """Collects program facts, settings, volumes, external paths, what `/config` holds, the server.

    Args:
        program: Name, version and platform.
        settings: The settings in effect now; a language set in another process shows at once.
        paths: The program paths.
        volumes: Facts about the volumes' file systems.
        server: Cores, workers, threads and the memory emergency mode.
        backup_key: Returns the fingerprint of the key that signs the backups (BAK-03).
        activity: The measured minutes of the last day.
        ended_jobs: How many jobs ended per hour.
        now: The current time, with time zone.
        waiting_backups: How many backups wait on /config for the data volume.
        cleanups_due: The deleted accounts whose module cleanups have not all run yet (DAT-03).
        connections: The connections to services outside the program, such as its external
            database.
        directory: Returns the tool directory with the system profile, as the last start
            recorded it (DAT-07).
    """

    def __init__(  # noqa: PLR0913 - one per part of the overview
        self,
        program: ProgramInfo,
        settings: Callable[[], Settings],
        paths: AppPaths,
        volumes: VolumeProbe,
        server: ServerProbe,
        *,
        backup_key: Callable[[], str],
        activity: ActivityStore,
        ended_jobs: JobHistory,
        now: Callable[[], datetime],
        waiting_backups: Callable[[], int] = lambda: 0,
        cleanups_due: Callable[[], tuple[CleanupDue, ...]] = tuple,
        connections: Sequence[ConnectionProbe | ConnectionListProbe] = (),
        directory: Callable[[], ToolDirectory | None] = lambda: None,
    ) -> None:
        self._program = program
        self._settings = settings
        self._paths = paths
        self._volumes = volumes
        self._server = server
        self._backup_key = backup_key
        self._activity = activity
        self._ended_jobs = ended_jobs
        self._now = now
        self._waiting_backups = waiting_backups
        self._cleanups_due = cleanups_due
        self._connections = connections
        self._directory = directory

    def __call__(self, *, requester: Requester = TERMINAL) -> StatusReport:
        """Returns the current state.

        Where the connections go, hosts and ports of the network, and the names of deleted
        accounts an administrator sees alone: every role reads the status, from outside too.
        """
        settings = self._settings()
        connections = tuple(
            state
            for probe in self._connections
            for state in (
                probe.statuses() if isinstance(probe, ConnectionListProbe) else (probe.status(),)
            )
        )
        if not requester.admin:
            connections = _anonymous(connections)
        directory = self._recorded()
        return StatusReport(
            program=self._program.name,
            version=self._program.version,
            python=self._program.python,
            architecture=self._program.architecture,
            language=settings.ui.language,
            log_files=settings.log.files,
            volumes=self._volume_list(),
            same_device=self._volumes.same_device(self._paths.config, self._paths.data),
            server=self._server.server(),
            data=tuple(
                DataPart(name, size)
                for name, size in self._volumes.part_sizes(self._paths.config).items()
            ),
            last_day=self._last_day(),
            backup_key=self._key(),
            waiting_backups=self._waiting_backups(),
            cleanups_due=self._due(requester),
            connections=connections,
            system=None if directory is None else directory.system,
            tools=() if directory is None else directory.tools,
        )

    def _recorded(self) -> ToolDirectory | None:
        """The record of the start; `None` when it cannot be read: the overview stays usable."""
        try:
            return self._directory()
        except AppError:
            return None

    def _due(self, requester: Requester) -> tuple[CleanupDue, ...]:
        """The cleanups still due; without the names for who is no administrator.

        Empty when they cannot be read: the overview stays usable.
        """
        try:
            due = self._cleanups_due()
        except AppError:
            return ()
        if requester.admin:
            return due
        return tuple(replace(entry, user=None) for entry in due)

    def _volume_list(self) -> tuple[VolumeStatus, ...]:
        """`/config`, `/data`, then each external path by its name (DAT-01).

        An external path set `read_only` counts as not writable, whatever its mount allows: the
        file gateway refuses every write there.
        """
        volumes = [
            VolumeStatus(
                name,
                path,
                self._volumes.free_bytes(path),
                self._volumes.is_writable(path),
                self._volumes.capabilities(path),
            )
            for name, path in (("config", self._paths.config), ("data", self._paths.data))
        ]
        volumes.extend(
            VolumeStatus(
                name,
                external.path,
                self._volumes.free_bytes(external.path),
                not external.read_only and self._volumes.is_writable(external.path),
                self._volumes.capabilities(external.path),
            )
            for name, external in self._paths.external.items()
        )
        return tuple(volumes)

    def _key(self) -> str | None:
        """The signing key's fingerprint; `None` when the key cannot be read or made.

        The overview stays usable; the next backup names the problem.
        """
        try:
            return self._backup_key()
        except AppError:
            return None

    def _last_day(self) -> LastDay:
        """The measured minutes and the 24 hours of jobs up to the current one."""
        now = self._now()
        first_hour = hour_of(now) - timedelta(hours=23)
        jobs = hours(now, self._ended_jobs(first_hour))
        return last_day(self._activity.samples(now - DAY), jobs)


def _anonymous(connections: tuple[ConnectionStatus, ...]) -> tuple[ConnectionStatus, ...]:
    """The connections without where they go, and named ones of a need only by number.

    An administrator names the connections of a `multiple` need, for example after a station; who is
    no administrator sees `<need>_1`, `<need>_2`, … in the order of the names.
    """
    numbers: dict[str, int] = {}
    shown = []
    for connection in connections:
        name = connection.name
        if connection.need is not None and connection.need != name:
            numbers[connection.need] = numbers.get(connection.need, 0) + 1
            name = f"{connection.need}_{numbers[connection.need]}"
        shown.append(replace(connection, name=name, target=None))
    return tuple(shown)
