"""How the rack cache stores keys and values: JSON and raw numbers, never pickle (SEC-04).

diskcache's own `Disk` unpickles in four places: `put` and `get` for keys that are not str,
bytes, int or float, `store` and `fetch` for values that are not. Whoever can write a row into
the cache's files would run code in the program. CVE-2025-69872 names the versions up to 5.6.3, but
later ones unpickle in the same places.
diskcache's `JSONDisk` does not close that: its `get` and `fetch` hand any other row to the
`Disk` they extend, which unpickles it. `SafeJSONDisk` implements all four itself and never
calls the class it extends for them:

- keys: str, bytes and int only (Django's keys are str); anything else is refused;
- values: int and finite float raw, so that diskcache's `incr` adds to them in SQLite; the rest
  as JSON, from 32 KiB on in a file of its own, still JSON. A tuple comes back as a list, and a
  value JSON cannot hold, such as a `set`, is refused when it is stored;
- reading: raw keys only, and values of the modes RAW and BINARY only; a row with a pickled key
  or value, or of mode TEXT, which this program never writes, raises `UnsafeEntry` before
  anything is loaded. The cache backend (platform/cache_backend.py) removes it and answers as
  if there were none.

A structure test checks that diskcache unpickles nowhere else, and that no other `Disk` is used.
"""

import json
import math
import os
import sqlite3
from pathlib import Path

from diskcache.core import MODE_BINARY, MODE_RAW, UNKNOWN, Disk

from app.platform.files import parse_json

# SQLite's integers: a larger int goes as JSON.
_INT_RANGE = range(-(2**63), 2**63)
_FOLDER_MODE = 0o770
_FILE_LIKE = "the rack cache keeps no file-like values"
# How often a value's file is tried when its folder went meanwhile.
_TRIES = 10


class UnsafeEntry(Exception):  # noqa: N818 - says what was found, not that something failed
    """A row of the cache this program never writes: refused before it is read."""


class SafeJSONDisk(Disk):  # type: ignore[misc]  # diskcache brings no types
    """diskcache's `Disk` without pickle: keys and values as JSON or raw numbers."""

    def put(self, key: object) -> tuple[object, bool]:
        """The key as SQLite stores it, and that it is raw.

        Raises:
            TypeError: The key is not str, bytes or an int SQLite can hold.
        """
        if type(key) is bytes:
            return sqlite3.Binary(key), True
        if type(key) is str or (type(key) is int and key in _INT_RANGE):
            return key, True
        raise TypeError(f"a cache key must be str, bytes or int, not {type(key).__name__}")

    def get(self, key: object, raw: bool) -> object:
        """The key of a row, as `put` took it.

        Raises:
            UnsafeEntry: The key is pickled.
        """
        if not raw:
            raise UnsafeEntry("pickled key")
        return bytes(key) if isinstance(key, bytes) else key

    def store(
        self, value: object, read: bool, key: object = UNKNOWN
    ) -> tuple[int, int, str | None, object]:
        """The value as a row holds it: size, mode, file name and the value itself.

        Raises:
            TypeError: A file-like value, or one JSON cannot hold.
            ValueError: A number JSON cannot hold, such as NaN.
        """
        if read:
            raise TypeError(_FILE_LIKE)
        if (type(value) is float and math.isfinite(value)) or (
            type(value) is int and value in _INT_RANGE
        ):
            return 0, MODE_RAW, None, value
        data = json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        encoded = data.encode()
        if len(encoded) < self.min_file_size:
            return 0, MODE_RAW, None, sqlite3.Binary(encoded)
        filename, full_path = self.filename(key, value)
        _write_shared(Path(full_path), encoded)
        return len(encoded), MODE_BINARY, filename, None

    def fetch(self, mode: int, filename: str | None, value: object, read: bool) -> object:
        """The value of a row, as `store` took it.

        Raises:
            TypeError: A file-like value is asked for.
            UnsafeEntry: The row is of a mode this program never writes, such as a pickled one.
        """
        if read:
            raise TypeError(_FILE_LIKE)
        if mode == MODE_RAW and type(value) in {int, float}:
            return value
        if mode == MODE_RAW and isinstance(value, bytes):
            return _parsed(value)
        if mode == MODE_BINARY and filename is not None:
            return _parsed((Path(self._directory) / filename).read_bytes())
        raise UnsafeEntry(f"mode {mode}, {type(value).__name__}")


def _parsed(data: bytes) -> object:
    """The JSON the program wrote.

    Raises:
        UnsafeEntry: It is no JSON: the program never wrote it.
    """
    try:
        return parse_json(data.decode())
    except ValueError as error:  # also UnicodeDecodeError
        raise UnsafeEntry("no JSON") from error


def _write_shared(path: Path, data: bytes) -> None:
    """Writes a value's file, which every user ID of the group reads and removes (CTR-13).

    diskcache puts it two folders deep; another process may remove an empty one meanwhile, so
    the folders are made again a few times, as diskcache does.
    """
    for attempt in range(_TRIES):
        for folder in (path.parent.parent, path.parent):
            try:
                folder.mkdir(mode=_FOLDER_MODE)
            except FileExistsError:
                continue
            folder.chmod(_FOLDER_MODE)  # the umask took bits away
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o660)
        except FileNotFoundError:
            if attempt == _TRIES - 1:
                raise
            continue
        with os.fdopen(descriptor, "wb") as writer:
            os.fchmod(descriptor, 0o660)
            writer.write(data)
        return
