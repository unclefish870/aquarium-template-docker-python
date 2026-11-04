"""Use case `status`: the overview of the program's state (CLI-04)."""

from collections.abc import Callable
from datetime import datetime, timedelta

from app.kernel.paths import AppPaths
from app.kernel.program import ProgramInfo
from app.kernel.settings import Settings
from app.modules.system.application.ports.activity import ActivityStore, JobHistory
from app.modules.system.application.ports.probes import ServerProbe, VolumeProbe
from app.modules.system.domain.activity import DAY, LastDay, hour_of, hours, last_day
from app.modules.system.domain.status import DataPart, StatusReport, VolumeStatus


class ShowStatus:
    """Collects program facts, settings, the volumes with what `/data` holds, the web server.

    Args:
        program: Name, version and platform.
        settings: The settings in effect now; a language set in another process shows at once.
        paths: The program paths.
        volumes: Facts about the volumes' file systems.
        server: Cores, workers, threads and the memory emergency mode.
        activity: The measured minutes of the last day.
        ended_jobs: How many jobs ended per hour.
        now: The current time, with time zone.
    """

    def __init__(  # noqa: PLR0913 - one per part of the overview
        self,
        program: ProgramInfo,
        settings: Callable[[], Settings],
        paths: AppPaths,
        volumes: VolumeProbe,
        server: ServerProbe,
        *,
        activity: ActivityStore,
        ended_jobs: JobHistory,
        now: Callable[[], datetime],
    ) -> None:
        self._program = program
        self._settings = settings
        self._paths = paths
        self._volumes = volumes
        self._server = server
        self._activity = activity
        self._ended_jobs = ended_jobs
        self._now = now

    def __call__(self) -> StatusReport:
        """Returns the current state."""
        settings = self._settings()
        volumes = tuple(
            VolumeStatus(
                name, path, self._volumes.free_bytes(path), self._volumes.is_writable(path)
            )
            for name, path in (("data", self._paths.data), ("storage", self._paths.storage))
        )
        return StatusReport(
            program=self._program.name,
            version=self._program.version,
            python=self._program.python,
            architecture=self._program.architecture,
            language=settings.ui.language,
            log_files=settings.log.files,
            volumes=volumes,
            same_device=self._volumes.same_device(self._paths.data, self._paths.storage),
            server=self._server.server(),
            data=tuple(
                DataPart(name, size)
                for name, size in self._volumes.part_sizes(self._paths.data).items()
            ),
            last_day=self._last_day(),
        )

    def _last_day(self) -> LastDay:
        """The measured minutes and the 24 hours of jobs up to the current one."""
        now = self._now()
        first_hour = hour_of(now) - timedelta(hours=23)
        jobs = hours(now, self._ended_jobs(first_hour))
        return last_day(self._activity.samples(now - DAY), jobs)
