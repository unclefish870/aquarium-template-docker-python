"""TinyDB for document-like program information that is mostly read, for example tool descriptions.

Building block `tinydb` (DAT-07). Everything relational or written concurrently belongs in SQLite;
working data never comes here (DAT-01). The program's documents live in /config/program.tinydb, and
only one way writes to them: the start, a migration or an administrator's command through the
queue. The shipped ones are read straight from reference/seed/reference.tinydb and never written
(DAT-03). Every write replaces the file atomically, so a backup copies either the old or the new
state, never half of one (BAK-02).
"""

import json
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any

from tinydb import TinyDB
from tinydb.storages import Storage

from app.kernel.errors import AdapterError
from app.platform import locks
from app.platform.config_files import ConfigFiles
from app.platform.files import read_json_document


class DocumentsError(AdapterError):
    """A TinyDB file is damaged or cannot be read or written."""


class AtomicJSONStorage(Storage):
    """TinyDB's JSON format, written atomically through the config volume's writer, never in place.

    Args:
        path: The file; it is created on the first write.
        read_only: Refuse every write, for the shipped documents.
    """

    def __init__(self, path: Path, *, read_only: bool = False) -> None:
        self._path = path
        self._read_only = read_only

    # Any (QUA-02): documents are schemaless by definition (DAT-07).
    def read(self) -> dict[str, dict[str, Any]] | None:
        """Returns the stored tables, or `None` for a missing or empty file."""
        try:
            return read_json_document(self._path)
        except (OSError, ValueError) as error:
            raise DocumentsError("documents_damaged", file=str(self._path)) from error

    def write(self, data: dict[str, dict[str, Any]]) -> None:
        """Replaces the file with the new state."""
        if self._read_only:
            raise DocumentsError("documents_read_only", file=str(self._path))
        content = json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        try:  # the file lies directly on the volume, `AppPaths.program_documents`
            ConfigFiles(self._path.parent).write(self._path.name, content.encode("utf-8"))
        except OSError as error:
            raise DocumentsError("documents_unwritable", file=str(self._path)) from error


@contextmanager
def opened(path: Path, folder: Path | None = None, *, read_only: bool = False) -> Iterator[TinyDB]:
    """Opens a TinyDB file for one use; adapters keep no database open between calls.

    TinyDB reads, changes and writes the whole file, so a writer holds the file's lock for the
    whole use: processes sharing the volume take turns and never lose each other's update.

    Args:
        path: The file, `AppPaths.program_documents` or `AppPaths.reference_documents`.
        folder: The lock folder, `AppPaths.locks`; needed unless `read_only`.
        read_only: For the shipped documents.

    Returns:
        A context with the database.
    """
    with ExitStack() as stack:
        if not read_only:
            if folder is None:
                raise ValueError(path)  # a writer without its lock would lose updates
            stack.enter_context(locks.held(folder / f"{path.name}.lock"))
        database = TinyDB(path, storage=AtomicJSONStorage, read_only=read_only)
        stack.callback(database.close)
        yield database
