"""The fixed exit codes of every Aquarium program (ARC-11), documented in docs/operations.md."""

from enum import IntEnum
from typing import Protocol, runtime_checkable


class ExitCode(IntEnum):
    """Exit codes; projects add their own from 10 upwards only."""

    SUCCESS = 0
    UNEXPECTED = 1  # for `health`: unhealthy
    USAGE = 2  # also: confirmation needed without a terminal and without --yes (CLI-07)
    CONFIGURATION = 3
    TOOL = 4
    INPUT = 5
    VERSION = 6  # data from a newer program version
    BLOCKED = 7
    ABORTED = 130  # Ctrl+C, SIGINT


@runtime_checkable
class ExitStatus(Protocol):
    """A result that decides the exit code itself, for example `health` (unhealthy is 1).

    The method has its own name, so that a result field such as `exit_code: int` never matches.
    """

    def exit_status(self) -> ExitCode:
        """Returns the exit code of the command that produced the result."""
        ...
