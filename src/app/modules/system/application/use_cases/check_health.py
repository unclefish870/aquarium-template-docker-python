"""Use case `health`: the state for the container health check (CTR-10)."""

from collections.abc import Sequence

from app.modules.system.application.ports.probes import HealthProbe
from app.modules.system.domain.health import CheckResult, HealthReport


class CheckHealth:
    """Runs every health probe.

    Args:
        probes: The probes of the core and of the kept blocks.
    """

    def __init__(self, probes: Sequence[HealthProbe]) -> None:
        self._probes = probes

    def __call__(self) -> HealthReport:
        """Returns the result of every probe."""
        return HealthReport(
            tuple(CheckResult(probe.name, probe.healthy()) for probe in self._probes)
        )
