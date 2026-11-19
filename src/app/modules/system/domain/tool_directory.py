"""The tool directory with the system profile: what the start of the program found (DAT-07).

Every start describes the external programs the wrappers name (SEC-02) and the system it runs
on, and records both as documents in `/config/documents/system.tinydb`. `status` and the pages
"Status" and "About" show the record, and a job that needs a tool reads it before it starts.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from app.kernel.errors import AdapterError, ToolNotFoundError


class ToolState(StrEnum):
    """How the start found a tool."""

    OK = "ok"
    MISSING = "missing"  # no executable file at its path
    FAILED = "failed"  # it is there, but did not answer as its wrapper expects
    UNFIT = "unfit"  # it answered, but its wrapper cannot work with this version


class ToolUnusableError(AdapterError):
    """A tool is in the image but cannot be used: it failed at the start, or does not fit."""


@dataclass(frozen=True, slots=True)
class ToolEntry:
    """One external program of the program.

    Attributes:
        name: The tool's name, as its wrapper gives it.
        path: Its absolute path inside the image.
        state: How the start found it.
        version: The version the tool named; `None` unless it could be asked.
        sha256: The SHA-256 of the program file; `None` unless it could be read.
        capabilities: What this build of the tool can do, in its wrapper's words.
    """

    name: str
    path: Path
    state: ToolState
    version: str | None = None
    sha256: str | None = None
    capabilities: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SystemProfile:
    """The system the program started on.

    Attributes:
        architecture: The machine architecture, for example `x86_64` or `aarch64`.
        cores: The cores the container may use (affinity and CPU quota).
        cpu_quota: The cgroup CPU quota as `cpu.max` writes it, `None` without one.
        memory_limit: The container's memory limit in bytes, or the machine's memory; `None`
            when it cannot be read.
        python: The Python version.
        django: The Django version.
        granian: The version of the web server Granian.
        base_image: The base image the program's image is built on, by its digest; empty when
            the build did not name one.
    """

    architecture: str
    cores: int
    cpu_quota: str | None
    memory_limit: int | None
    python: str
    django: str
    granian: str
    base_image: str


@dataclass(frozen=True, slots=True)
class ToolDirectory:
    """What the start recorded.

    Attributes:
        system: The system profile.
        tools: The tools, by name.
    """

    system: SystemProfile
    tools: tuple[ToolEntry, ...] = ()

    def tool(self, name: str) -> ToolEntry | None:
        """The entry of a tool, `None` when no wrapper named it at the start."""
        return next((entry for entry in self.tools if entry.name == name), None)


def require(directory: ToolDirectory | None, names: Iterable[str]) -> None:
    """Checks that the tools a job needs are there and fit.

    Args:
        directory: The record of the start; `None` when nothing is recorded yet.
        names: The tools' names.

    Raises:
        ToolNotFoundError: A tool is missing from the image.
        ToolUnusableError: A tool failed at the start, does not fit, or is not recorded.
    """
    for name in names:
        entry = None if directory is None else directory.tool(name)
        if entry is None:
            raise ToolUnusableError("tool_not_recorded", tool=name)
        if entry.state is ToolState.MISSING:
            raise ToolNotFoundError("tool_not_found", tool=str(entry.path))
        if entry.state is ToolState.FAILED:
            raise ToolUnusableError("tool_unusable", tool=name)
        if entry.state is ToolState.UNFIT:
            raise ToolUnusableError("tool_unfit", tool=name, version=entry.version or "")
