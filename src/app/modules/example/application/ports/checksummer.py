"""Port to the external program that computes checksums (SEC-02)."""

from pathlib import Path
from typing import Protocol


class Checksummer(Protocol):
    """Computes the SHA-256 of a file."""

    def digest(self, path: Path) -> str:
        """Returns the SHA-256 in lowercase hexadecimal.

        Raises:
            ToolNotFoundError: The program is missing.
            ToolExecutionError: The program failed, for example on an unreadable file.
        """
        ...
