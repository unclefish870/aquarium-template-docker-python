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
        description: The one-line description, for `/llms.txt` (UI-17).
        repository: The repository's address, empty if the project has none.
    """

    name: str
    version: str
    python: str
    architecture: str
    description: str = ""
    repository: str = ""
