"""Ports of the tool directory: measuring the tools and the system, and keeping the record."""

from typing import Protocol

from app.modules.system.domain.tool_directory import ToolDirectory


class DirectoryProbe(Protocol):
    """Describes the tools and the system as they are now."""

    def measure(self) -> ToolDirectory:
        """Asks every tool and reads the system; an unusable tool is an entry, no error."""
        ...


class DirectoryStore(Protocol):
    """The record of the start, kept with the program's documents (DAT-07)."""

    def recorded(self) -> ToolDirectory | None:
        """The record; `None` when there is none yet, or it has another form.

        Raises:
            AppError: The documents cannot be read.
        """
        ...

    def record(self, directory: ToolDirectory) -> None:
        """Replaces the record.

        Raises:
            AppError: The documents cannot be written.
        """
        ...
