"""Port to the command lines a schedule runs: read against the catalog."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from app.modules.schedules.domain.schedule import ArgumentValue


@dataclass(frozen=True, slots=True)
class Planned:
    """A command line read against the catalog.

    Attributes:
        line: The line, as it will be shown.
        command: The key of its command.
        arguments: The use case's arguments.
        admin_only: Only administrators may run the command.
        deletes_data: The command deletes data; a schedule of it asks first.
    """

    line: str
    command: str
    arguments: Mapping[str, ArgumentValue] = field(hash=False)
    admin_only: bool = False
    deletes_data: bool = False


class CommandLines(Protocol):
    """Reads command lines and shows what they would do."""

    def parse(self, line: str) -> Planned:
        """The command and arguments of a line.

        Raises:
            InvocationError: The line does not fit the catalog, has options of the program, or
                names a command that cannot be scheduled (exit code 2).
        """
        ...

    def preview(self, planned: Planned) -> tuple[str, ...]:
        """The lines of the command's dry run, as the CLI shows them."""
        ...
