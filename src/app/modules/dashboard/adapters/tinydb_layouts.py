"""Adapter: the layouts in `/config/documents/dashboard.tinydb`, one document per account (DAT-07).

Built like the tool directory (modules/system/adapters/tinydb_tool_directory.py): read in every
process through the one open instance of the file, written through the scribe as one document set
under its ID. A document's ID comes from the account's name (`document_id`), so that writing it
needs no counter and a change sent again changes nothing more; the document names its account,
and one of another account under the same ID counts as none. Each write names the version it was
made on, and the scribe writes it only while the document still has it: a change made on an older
reading never overwrites a newer one, even between two processes.
"""

import hashlib
from collections.abc import Mapping, Sequence
from pathlib import Path

from app.kernel.errors import DomainError
from app.modules.dashboard.domain.layout import Dashboard, Layouts, as_json, dashboards_of
from app.platform.document_record import transaction
from app.platform.documents import Documents, group_file
from app.platform.scribe import Write

GROUP = "dashboard"
TABLE = "layouts"


def document_id(account: str) -> int:
    """The ID of an account's document: 56 bits of the SHA-256 of its name, from 1."""
    return int.from_bytes(hashlib.sha256(account.encode()).digest()[:7], "big") + 1


class TinyDbLayouts:
    """Keeps each account's layouts with the program's documents.

    Args:
        folder: The documents' folder, `AppPaths.documents`.
        write: How this process writes documents (platform/scribe.py).
    """

    def __init__(self, folder: Path, write: Write) -> None:
        self._documents = Documents.of(group_file(folder, GROUP))
        self._write = write

    def layouts(self, account: str) -> Layouts:
        """The account's layouts; none with version 0 without a document of its own.

        A document this version cannot read counts as none, at its version, so that the view
        shows the tiles in their order and the next change replaces it.

        Raises:
            DocumentsError: The file is damaged or cannot be read.
        """
        found = self._documents.get(TABLE, document_id(account))
        if not isinstance(found, Mapping) or found.get("account") != account:
            return Layouts(account)
        version = found.get("version")
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            return Layouts(account)
        try:
            return Layouts(account, version, dashboards_of(found.get("dashboards")))
        except DomainError:
            return Layouts(account, version)

    def keep(self, account: str, dashboards: Sequence[Dashboard], version: int) -> Layouts:
        """Replaces the account's layouts, if their document still has `version`.

        Without dashboards the document goes, and the version starts again at 0.

        Raises:
            ChangedMeanwhileError: The document has another version now.
            DocumentsError: The file is damaged or cannot be written.
        """
        doc_id = document_id(account)
        with transaction(lambda changes: self._write(GROUP, changes)) as change:
            if not dashboards:
                change.delete(TABLE, doc_id, version=version)
            else:
                document = {
                    "account": account,
                    "version": version + 1,
                    "dashboards": as_json(dashboards),
                }
                change.put(TABLE, doc_id, document, version=version)
        if not dashboards:
            return Layouts(account)
        return Layouts(account, version + 1, tuple(dashboards))

    def forget(self, account: str) -> None:
        """Removes the account's document, whatever its version.

        Raises:
            DocumentsError: The file is damaged or cannot be written.
        """
        doc_id = document_id(account)
        found = self._documents.get(TABLE, doc_id)
        if not isinstance(found, Mapping) or found.get("account") != account:
            return  # none, or another account's under the same ID
        with transaction(lambda changes: self._write(GROUP, changes)) as change:
            change.delete(TABLE, doc_id)
