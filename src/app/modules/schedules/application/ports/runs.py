"""Port to the queue a schedule's runs go into (DAT-10)."""

from typing import Protocol

from app.modules.schedules.application.ports.command_lines import Planned
from app.modules.schedules.domain.schedule import LastRun


class Runs(Protocol):
    """Queues runs and reads their jobs."""

    def submit(self, schedule: str, planned: Planned, *, actor: str | None, way: str) -> int:
        """Queues one run of the schedule's command and returns its job."""
        ...

    def last(self, job: int) -> LastRun | None:
        """The run's job, `None` if it no longer exists (for example after a restore)."""
        ...

    def newest(self, schedule: str) -> LastRun | None:
        """The schedule's newest job, `None` if it has none."""
        ...
