"""The file cache in `/config/cache` (DAT-18): what is expensive to compute and cheap to keep.

One JSON file per entry, named after the hash of its key, never pickled: a file can be replaced
(SEC-04). Each file names its key, so that a file under the wrong name is no hit. A missing,
unreadable or damaged entry is computed again, never an error; a write that fails is left out.

The cache holds only what the program can compute again from its own data, such as the last
check of each backup archive; never the users' data and never a copy of the databases. It is not
backed up, a restore leaves it alone (BAK-02), and the clean-up keeps it below
`cache.files_max_mb`, removing the entries written longest ago first.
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
        with contextlib.suppress(OSError):
            self._files.write(self._name(key), content.encode("utf-8"))

    def delete(self, key: str) -> None:
        """Removes the entry, if there is one."""
        self._files.remove(self._name(key))

    def prune(self) -> int:
        """Removes the entries written longest ago until the folder is below its limit.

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
        removed = 0
        for _, size, path in sorted(entries):
            if total <= self._max_bytes:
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
