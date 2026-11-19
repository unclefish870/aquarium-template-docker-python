"""The file cache in `/config/cache` (DAT-18): what is expensive to compute and cheap to keep.

One JSON file per entry, named after the hash of its key, never pickled: a file can be replaced
(SEC-04). Each file names its key, so that a file under the wrong name is no hit. A missing,
unreadable or damaged entry is computed again, never an error; a write that fails is left out.

The cache holds only what the program can compute again from its own data, such as the last
check of each backup archive; never the users' data and never a copy of the databases. It is not
backed up, a restore leaves it alone (BAK-02), and the clean-up keeps it below
`cache.files_max_mb`, removing the entries written longest ago first.

It counts against the disk, not the memory (platform/memory_regulator.py): it gives way to the rest
of `/config` and keeps `FREE_SHARE` of its file system free. A value is not written while less is
free, and the clean-up lowers its limit to what leaves that much free.
"""

import contextlib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath

from app.platform.config_files import ConfigFiles
from app.platform.files import parse_json

_SUFFIX = ".json"
_MEGABYTE = 1024 * 1024
# The share of the file system of `/config` the file cache leaves free for the rest.
FREE_SHARE = 0.10


class FileCache:
    """Entries as JSON files below one folder.

    Args:
        files: The writer of the folder, `/config/cache` (platform/config_files.py).
        max_mb: The most megabytes the folder may hold after the clean-up (`cache.files_max_mb`).
    """

    def __init__(self, files: ConfigFiles, max_mb: int) -> None:
        self._files = files
        self.folder = files.root
        self._max_bytes = max_mb * _MEGABYTE

    def get(self, key: str) -> object | None:
        """The value under `key`; `None` when there is none, or it cannot be read."""
        try:
            stored = parse_json(self._path(key).read_text(encoding="utf-8"))
        except OSError, ValueError:
            return None
        if not isinstance(stored, dict) or stored.get("key") != key:
            return None
        return stored.get("value")

    def set(self, key: str, value: object) -> None:
        """Stores a value JSON can hold; when it cannot be written, nothing happens."""
        content = json.dumps({"key": key, "value": value}, ensure_ascii=False, sort_keys=True)
        disk = _disk(self.folder)
        if disk is not None and disk[1] - len(content) < FREE_SHARE * disk[0]:
            return  # the disk is nearly full: the rest of /config comes first
        with contextlib.suppress(OSError):
            self._files.write(self._name(key), content.encode("utf-8"))

    def delete(self, key: str) -> None:
        """Removes the entry, if there is one."""
        self._files.remove(self._name(key))

    def prune(self) -> int:
        """Removes the entries written longest ago until the folder is below its limit.

        The limit is `cache.files_max_mb`, lowered so that `FREE_SHARE` of the disk stays free.

        Returns:
            How many entries were removed.
        """
        entries: list[tuple[float, int, Path]] = []
        for root, _folders, files in os.walk(self.folder):
            for name in files:
                path = Path(root) / name
                with contextlib.suppress(OSError):
                    info = path.stat()
                    entries.append((info.st_mtime, info.st_size, path))
        total = sum(size for _, size, _ in entries)
        limit = self._max_bytes
        disk = _disk(self.folder)
        if disk is not None:
            disk_size, free = disk
            limit = max(0, min(limit, int(total + free - FREE_SHARE * disk_size)))
        removed = 0
        for _, size, path in sorted(entries):
            if total <= limit:
                break
            with contextlib.suppress(OSError):
                self._files.remove(self._files.relative(path), missing_ok=False)
                removed += 1
            total -= size
        return removed

    def _path(self, key: str) -> Path:
        return self.folder / self._name(key)

    @staticmethod
    def _name(key: str) -> PurePosixPath:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return PurePosixPath(digest[:2]) / f"{digest}{_SUFFIX}"


def _disk(folder: Path) -> tuple[int, int] | None:
    """The size of the folder's file system and what is free there; `None` when unknown."""
    try:
        space = os.statvfs(folder)
    except OSError:
        return None
    return space.f_blocks * space.f_frsize, space.f_bavail * space.f_frsize
