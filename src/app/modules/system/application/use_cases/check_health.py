"""Use case `health`: the state for the container health check (CTR-10)."""

from collections.abc import Sequence

from app.modules.system.application.ports.probes import HealthProbe
from app.modules.system.domain.health import CheckResult, HealthReport


class CheckHealth:
    """Runs every health probe.

    Args:
        probes: The probes of the core and of the kept blocks.
        optional: Probes that are shown but that the health does not depend on, such as the
            external paths.
    """

    def __init__(self, probes: Sequence[HealthProbe], optional: Sequence[HealthProbe] = ()) -> None:
        self._probes = probes
        self._optional = optional

    def __call__(self) -> HealthReport:
        """Returns the result of every probe."""
        required = (CheckResult(probe.name, probe.healthy()) for probe in self._probes)
        optional = (
            CheckResult(probe.name, probe.healthy(), required=False) for probe in self._optional
        )
        return HealthReport((*required, *optional))
