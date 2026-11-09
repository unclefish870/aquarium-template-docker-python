"""Health of the running program, as the container health check sees it (CTR-10)."""

from dataclasses import dataclass, field

from app.kernel.exit_codes import ExitCode


@dataclass(frozen=True, slots=True)
class CheckResult:
    """The outcome of one health check.

    Attributes:
        name: What was checked, for example `config_volume`.
        healthy: Whether the check passed.
        required: Whether the program's health depends on it; an external path the user mounted
            (`external:photos`) is shown, but a share that is away does not make the program sick.
    """

    name: str
    healthy: bool
    required: bool = True


@dataclass(frozen=True, slots=True)
class HealthReport:
    """All health checks; the program is healthy only if every required check passed."""

    checks: tuple[CheckResult, ...]
    healthy: bool = field(init=False)

    def __post_init__(self) -> None:
        """Derives `healthy` from the checks, so that the two can never disagree."""
        healthy = all(check.healthy for check in self.checks if check.required)
        object.__setattr__(self, "healthy", healthy)

    @property
    def failed(self) -> tuple[str, ...]:
        """The names of the failed required checks."""
        return tuple(c.name for c in self.checks if c.required and not c.healthy)

    @property
    def unreachable(self) -> tuple[str, ...]:
        """The names of the failed checks the health does not depend on."""
        return tuple(c.name for c in self.checks if not c.required and not c.healthy)

    def exit_status(self) -> ExitCode:
        """`health` exits with 1 when unhealthy (ARC-11)."""
        return ExitCode.SUCCESS if self.healthy else ExitCode.UNEXPECTED
