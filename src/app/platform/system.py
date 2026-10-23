"""Facts about the program and the machine: name and version, free space, writable folders."""

import platform
import shutil
import tempfile
from pathlib import Path

from app.kernel.errors import ConfigError
from app.kernel.program import ProgramInfo
from app.platform.files import read_toml


def read_program_info(pyproject: Path) -> ProgramInfo:
    """Reads name, version, description and repository from pyproject.toml (PRI-13, SET-10).

    Args:
        pyproject: The file pyproject.toml.

    Returns:
        The program's facts and the platform it runs on.

    Raises:
        ConfigError: The file is missing or has no name or version.
    """
    project = read_toml(pyproject).get("project", {})
    name, version = project.get("name"), project.get("version")
    if not isinstance(name, str) or not isinstance(version, str):
        raise ConfigError(
            "config_invalid", file=str(pyproject), detail="[project] needs name and version"
        )
    description = project.get("description")
    repository = project.get("urls", {}).get("Repository")
    return ProgramInfo(
        name,
        version,
        platform.python_version(),
        platform.machine(),
        description if isinstance(description, str) else "",
        repository if isinstance(repository, str) else "",
    )


def free_bytes(folder: Path) -> int | None:
    """Returns the free space of the folder's file system, `None` if the folder is missing.

    Args:
        folder: The folder.

    Returns:
        The free bytes, or `None`.
    """
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


def is_writable(folder: Path) -> bool:
    """Tells whether a file can be created and removed in the folder, by trying it.

    Args:
        folder: The folder.

    Returns:
        Whether a file could be created there.
    """
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def same_device(first: Path, second: Path) -> bool:
    """Tells whether two folders are on the same file system, for example /data and /backups.

    Args:
        first: A folder.
        second: Another folder.

    Returns:
        Whether both are on one device; `False` if one is missing.
    """
    try:
        return first.stat().st_dev == second.stat().st_dev
    except OSError:
        return False
