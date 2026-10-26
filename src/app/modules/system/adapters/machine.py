"""Adapters to the machine: volume facts and the core health probes."""

import os
from pathlib import Path

from app.platform import system
from app.platform.files import parse_json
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


class ServeProbe:
    """Healthy while `serve` runs both children, or when `serve` does not run (CTR-10, CTR-15).

    Args:
        state_file: Where `serve` writes the process IDs of its children.
    """

    name = "processes"

    def __init__(self, state_file: Path) -> None:
        self._state_file = state_file

    def healthy(self) -> bool:
        """Reads the state file: both children alive, and `serve` has not failed."""
        try:
            state = parse_json(self._state_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return True
        except OSError, ValueError:
            return False
        if not isinstance(state, dict):
            return False
        pids = state.get("pids", {})
        if state.get("failed") or set(pids) != {"web", "worker"}:
            return False
        return all(_alive(pid) for pid in pids.values())


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
