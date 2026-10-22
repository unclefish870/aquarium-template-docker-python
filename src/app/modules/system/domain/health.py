"""Health of the running program, as the container health check sees it (CTR-10)."""

from dataclasses import dataclass, field

from app.kernel.exit_codes import ExitCode


@dataclass(frozen=True, slots=True)
class CheckResult:
    """The outcome of one health check.

    Attributes:
        name: What was checked, for example `data_volume`.
        healthy: Whether the check passed.
    """

    name: str
    healthy: bool


@dataclass(frozen=True, slots=True)
class HealthReport:
    """All health checks; the program is healthy only if every check passed."""

    checks: tuple[CheckResult, ...]
    healthy: bool = field(init=False)

    def __post_init__(self) -> None:
        """Derives `healthy` from the checks, so that the two can never disagree."""
        object.__setattr__(self, "healthy", all(check.healthy for check in self.checks))

    @property
    def failed(self) -> tuple[str, ...]:
        """The names of the failed checks."""
        return tuple(check.name for check in self.checks if not check.healthy)

    def exit_status(self) -> ExitCode:
        """`health` exits with 1 when unhealthy (ARC-11)."""
        return ExitCode.SUCCESS if self.healthy else ExitCode.UNEXPECTED
