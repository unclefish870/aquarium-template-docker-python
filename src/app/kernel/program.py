"""Facts about the running program, for --version, `status` and the `run_started` event."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ProgramInfo:
    """Name and version from pyproject.toml (PRI-13), and the platform the program runs on.

    Attributes:
        name: The command name (SET-10).
        version: The program version.
        python: The Python version.
        architecture: The machine architecture, for example `x86_64` or `aarch64`.
    """

    name: str
    version: str
    python: str
    architecture: str
