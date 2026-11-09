"""What the program leaves behind in `/config` when a process is killed mid-write (DAT-17).

An atomic write (platform/config_files.py, platform/reference.py) writes a temporary file next
to its target and renames it; the volume check (platform/volumes.py) writes a probe and removes
it. A process killed in between leaves the temporary file behind. The upkeep of the worker
process removes such files once they are older than any write takes, and nothing else: the names
are the program's own, and `/config` holds no working data (DAT-01).
"""

import os
import time
from collections.abc import Callable
from pathlib import Path

from app.platform.config_files import ConfigFiles
from app.platform.volumes import PROBE_PREFIX

# No atomic write or volume check takes this long; a younger file may belong to one that runs.
LEFTOVER_SECONDS = 3600.0


def leftover(name: str) -> bool:
    """Whether a file name is one of the program's temporary files."""
    return (name.startswith(".") and name.endswith(".tmp")) or name.startswith(PROBE_PREFIX)


def remove_leftovers(
    files: ConfigFiles,
    clock: Callable[[], float] = time.time,
    older_than: float = LEFTOVER_SECONDS,
) -> int:
    """Removes the program's temporary files on the volume that are older than `older_than`.

    Returns:
        How many files were removed.
    """
    cutoff = clock() - older_than
    return sum(
        _remove_older(files, Path(root) / name, cutoff)
        for root, _folders, names in os.walk(files.root)
        for name in names
        if leftover(name)
    )


def _remove_older(files: ConfigFiles, path: Path, cutoff: float) -> bool:
    """Removes the file if it was last changed before `cutoff`."""
    try:
        if path.lstat().st_mtime >= cutoff:
            return False
        files.remove(files.relative(path), missing_ok=False)
    except OSError:
        return False  # gone meanwhile, or not ours to remove
    return True
