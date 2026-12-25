"""The kept results in `/config/documents/results.tinydb` (DAT-18): dear to compute, cheap to keep.

One document per result, under a number made of the hash of its key; it names its key, so that a
result under another's number is no hit. A missing result is computed again, never an error, and
one that cannot be written is left out: a full disk or a scribe that is away stops nobody. A
damaged file goes with the next write, since nothing in it is worth more than the time to compute
it again.

They are only what the program can compute again from its own data, such as the last check of each
backup archive; never the users' data and never a copy of the databases. A backup leaves the file
out, and a restore keeps the one that is there (BAK-02). The clean-up keeps the results below
`cache.files_max_mb` and removes those written longest ago first.
"""

import contextlib
import hashlib
import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path

from app.kernel.errors import AdapterError
from app.platform.document_record import transaction
from app.platform.documents import Documents, DocumentsError, group_file
from app.platform.scribe import Write

GROUP = "results"
# The file, relative to /config: a backup leaves it out (bootstrap.py).
FILE = Path("documents") / f"{GROUP}.tinydb"
TABLE = "result"
_MEGABYTE = 1024 * 1024
# The bytes of the hash a document's ID is made of; SQLite's largest number is above it.
_ID_BYTES = 7


class KeptResults:
    """Results by key, with the program's documents.

    Args:
        folder: The documents' folder, `AppPaths.documents`.
        write: How this process writes documents (platform/scribe.py).
        discard: Removes the group's file when it is damaged (`DocumentFiles.discard_damaged`).
        max_mb: The most megabytes the results may take after the clean-up (`cache.files_max_mb`).
        now: The current time.
    """

    def __init__(
        self,
        folder: Path,
        write: Write,
        discard: Callable[[str], None],
        max_mb: int,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._path = group_file(folder, GROUP)
        self._documents = Documents.of(self._path)
        self._write = write
        self._discard = discard
        self._max_bytes = max_mb * _MEGABYTE
        self._now = now

    def get(self, key: str) -> object | None:
        """The value under `key`; `None` when there is none, or it cannot be read."""
        try:
            found = self._documents.get(TABLE, _number(key))
        except DocumentsError:
            return None
        return None if found is None or found.get("key") != key else found.get("value")

    def set(self, key: str, value: object) -> None:
        """Stores a value JSON can hold; when it cannot be written, nothing happens."""
        document = {"key": key, "at": self._now().isoformat(), "value": value}

        def store() -> None:
            with transaction(lambda changes: self._write(GROUP, changes)) as change:
                change.put(TABLE, _number(key), document)

        with contextlib.suppress(AdapterError, OSError):  # the scribe's errors, and the disk's
            try:
                store()
            except DocumentsError as error:
                if error.message_key != "documents_damaged":
                    raise
                self._discard(GROUP)
                store()

    def prune(self) -> int:
        """Removes the results written longest ago until the rest is below the limit.

        Returns:
            How many results were removed; none when the file is damaged, which goes with the next
            write, or when the scribe or the disk refuses the write: the next clean-up tries again.
        """
        with contextlib.suppress(AdapterError, OSError):
            return self._pruned()
        return 0

    def _pruned(self) -> int:
        kept = sorted(
            (str(document.get("at")), document.doc_id, _size(document))
            for document in self._documents.all(TABLE)
        )
        total = self._path.stat().st_size if kept else 0
        removed = 0
        with transaction(lambda changes: self._write(GROUP, changes)) as change:
            for _, number, size in kept:
                if total <= self._max_bytes:
                    break
                change.delete(TABLE, number)
                removed += 1
                total -= size
        return removed


def _size(document: Mapping[str, object]) -> int:
    """About how many bytes of the file a document takes: indented, two levels deep."""
    text = json.dumps(document, indent=2, ensure_ascii=False)
    return len(text.encode()) + 4 * text.count("\n")


def _number(key: str) -> int:
    """The document's ID for a key, always above zero."""
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[:_ID_BYTES]) + 1
