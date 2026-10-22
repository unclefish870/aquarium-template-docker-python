"""Adapters to the machine: volume facts and the core health probes."""

from pathlib import Path

from app.platform import system
from app.platform.user_settings import UserSettingsFile


class LocalVolumes:
    """Volume facts from the local file system."""

    def free_bytes(self, folder: Path) -> int | None:
        """Returns the free space, or `None` if the folder is missing."""
        return system.free_bytes(folder)

    def is_writable(self, folder: Path) -> bool:
        """Tells whether the program can write in the folder."""
        return system.is_writable(folder)

    def same_device(self, first: Path, second: Path) -> bool:
        """Compares the devices of two folders."""
        return system.same_device(first, second)


class WritableFolderProbe:
    """Healthy while the program can write in a folder, for example the data volume.

    Args:
        name: The name of the check.
        folder: The folder.
    """

    def __init__(self, name: str, folder: Path) -> None:
        self.name = name
        self._folder = folder

    def healthy(self) -> bool:
        """Tries to create and remove a file."""
        return system.is_writable(self._folder)


class SettingsFileProbe:
    """Healthy while the user settings file can be read; reads only, never creates or repairs it.

    Args:
        file: The user settings file.
    """

    name = "settings"

    def __init__(self, file: UserSettingsFile) -> None:
        self._file = file

    def healthy(self) -> bool:
        """Parses the file; a missing one is healthy, the next command creates it."""
        return not self._file.path.exists() or self._file.peek() is not None
