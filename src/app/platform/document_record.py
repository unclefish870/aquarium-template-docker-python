"""Changes to one file of documents, recorded first and applied together in one write (DAT-07).

Taken from tinyrecord 0.2.0 (https://github.com/eugene-eeo/tinyrecord), which is published as a
source package only: the build installs no package from source (`no-build`), so its code lives
here, made for the document writer (platform/document_writer.py):

- an operation sets a document under its ID, whole, or deletes it; nothing is inserted with a
  counted ID or updated by a function, which, sent twice, would change twice. `Put` and `Delete`
  sent again change nothing more (idempotent), so that a change the document writer may have written
  before it ended is sent again without harm;
- a changeset holds the changes of all tables of one file, and is applied to the file's tables
  as read, for one write;
- `transaction` hands the changeset to whoever writes it (the document writer's client, or the
  document writer's code in the process itself), without a thread lock: the document writer writes
  one file at a time, under the file's lock;
- a changeset travels as JSON (`wire`, `from_wire`), checked on both ends;
- a change may name the version it was made for (`version`): the document writer applies its
  changeset only while the document's field `version` still holds it, so that a change made on a
  document read before never overwrites a newer one (`ChangedMeanwhileError`, If-Match). A changeset
  whose changes are already in the file passes as well, so that sending it again stays harmless;
- a changeset sent to the document writer carries an ID (`Changeset.id`), and the document writer
  notes the IDs it wrote in the file itself (platform/document_writer.py): one sent again after the
  document writer ended between writing and answering is confirmed without being applied again, so
  that two changesets sent again in another order never undo the order they were written in. Tables
  whose names begin with `_` are the platform's (`RESERVED`): no changeset may name one.

tinyrecord's license:

    MIT License

    Copyright (c) 2014 Eugene Eeo

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import TracebackType

# Any (QUA-02): documents are schemaless by definition (DAT-07).
from typing import Any, Self

from app.kernel.errors import ChangedMeanwhileError
from app.platform.documents import DocumentsError, Tables, encode

# The only kinds of change: set a document whole, or delete it (idempotent, DAT-07).
PUT = "put"
DELETE = "delete"
KINDS = frozenset({PUT, DELETE})
# The field a conditional change compares; a missing document has version 0.
VERSION = "version"
# The start of the names of the platform's own tables in a file, which no changeset may name.
RESERVED = "_"


def version_of(document: Mapping[str, Any] | None) -> int:
    """The version a conditional change compares: the field `version`, 0 without a document."""
    if document is None:
        return 0
    found = document.get(VERSION, 0)
    return found if isinstance(found, int) and not isinstance(found, bool) else 0


class Operation:
    """One change, applied to the tables of a file as read (tinyrecord's `Operation`)."""

    table: str
    doc_id: int
    version: int | None

    def perform(self, tables: Tables) -> None:
        """Applies the change to the tables."""
        raise NotImplementedError

    def done(self, tables: Tables) -> bool:
        """Whether the tables already hold what the change makes."""
        raise NotImplementedError

    def current(self, tables: Tables) -> dict[str, Any] | None:
        """The document the change replaces or deletes, as the tables hold it now."""
        return tables.get(self.table, {}).get(str(self.doc_id))

    def wire(self) -> dict[str, Any]:
        """The change as JSON for the document writer."""
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class Put(Operation):
    """Sets a document under its ID: creates it, or replaces it whole.

    Attributes:
        table: The table.
        doc_id: The document's ID, chosen by the caller (1 and up).
        document: The document; it must fit into JSON (`encode`).
        version: Only while the document has this version (`version_of`); `None` always.
    """

    table: str
    doc_id: int
    document: Mapping[str, Any]
    version: int | None = None

    def perform(self, tables: Tables) -> None:
        """Sets the document in its table, which is made when missing."""
        tables.setdefault(self.table, {})[str(self.doc_id)] = dict(self.document)

    def done(self, tables: Tables) -> bool:
        """Whether the document is already this one."""
        return self.current(tables) == dict(self.document)

    def wire(self) -> dict[str, Any]:
        """The change as JSON for the document writer."""
        wired = {"op": PUT, "table": self.table, "id": self.doc_id, "document": self.document}
        return wired if self.version is None else {**wired, VERSION: self.version}


@dataclass(frozen=True, slots=True)
class Delete(Operation):
    """Deletes a document; one that is not there is fine.

    Attributes:
        table: The table.
        doc_id: The document's ID.
        version: Only while the document has this version (`version_of`); `None` always.
    """

    table: str
    doc_id: int
    version: int | None = None

    def perform(self, tables: Tables) -> None:
        """Deletes the document; a table left empty goes with it: no store keeps one."""
        documents = tables.get(self.table)
        if documents is not None:
            documents.pop(str(self.doc_id), None)
            if not documents:
                del tables[self.table]

    def done(self, tables: Tables) -> bool:
        """Whether the document is already gone."""
        return self.current(tables) is None

    def wire(self) -> dict[str, Any]:
        """The change as JSON for the document writer."""
        wired = {"op": DELETE, "table": self.table, "id": self.doc_id}
        return wired if self.version is None else {**wired, VERSION: self.version}


@dataclass(slots=True)
class Changeset:
    """The changes of one file, in their order (tinyrecord's `Changeset`).

    Attributes:
        record: The changes.
        id: Its ID on its way to the document writer, the same each time it is sent; `None` before.
    """

    record: list[Operation] = field(default_factory=list)
    id: int | None = None

    def append(self, change: Operation) -> None:
        """Adds a change at the end."""
        self.record.append(change)

    def execute(self, tables: Tables) -> None:
        """Applies every change, in order, to the tables of the file as read.

        Applied again, it gives the same tables: every change sets or deletes (idempotent). The
        versions of conditional changes are compared first, against the tables before any change
        of this changeset; one that differs leaves the tables as they are, unless every change
        is already in them, as after a changeset sent again.

        Raises:
            ChangedMeanwhileError: A document has another version than its change names.
        """
        for change in self.record:
            if change.version is None:
                continue
            now = version_of(change.current(tables))
            if now != change.version:
                if all(one.done(tables) for one in self.record):
                    return
                raise ChangedMeanwhileError(
                    "changed_meanwhile", version=change.version, current=now
                )
        for change in self.record:
            change.perform(tables)

    def wire(self) -> list[dict[str, Any]]:
        """The changes as JSON for the document writer."""
        return [change.wire() for change in self.record]


type Write = Callable[[str, Changeset], None]
"""Writes the changeset of one group of documents."""


def from_wire(given: object) -> Changeset:
    """The changeset a process sent to the document writer.

    Raises:
        DocumentsError: `documents_change_refused`, not a list of changes the document writer knows,
            or `documents_not_json`, a document JSON cannot hold.
    """
    if not isinstance(given, list):
        raise DocumentsError("documents_change_refused", detail="no list of changes")
    changes = Changeset()
    for entry in given:
        changes.append(_operation(entry))
    return changes


def _operation(entry: object) -> Operation:
    if not isinstance(entry, dict) or entry.get("op") not in KINDS:
        raise DocumentsError("documents_change_refused", detail="neither put nor delete")
    table, doc_id = entry.get("table"), entry.get("id")
    if not isinstance(table, str) or not table or table.startswith(RESERVED):
        raise DocumentsError("documents_change_refused", detail="no table")
    if not isinstance(doc_id, int) or isinstance(doc_id, bool) or doc_id < 1:
        raise DocumentsError("documents_change_refused", detail="no document ID")
    version = entry.get(VERSION)
    if version is not None and (
        not isinstance(version, int) or isinstance(version, bool) or version < 0
    ):
        raise DocumentsError("documents_change_refused", detail="no version")
    if entry["op"] == DELETE:
        return Delete(table, doc_id, version)
    document = entry.get("document")
    if not isinstance(document, dict):
        raise DocumentsError("documents_change_refused", detail="no document")
    return Put(table, doc_id, document, version)


class AbortSignal(Exception):  # noqa: N818 - tinyrecord's name
    """Ends a transaction without its changes; the block ends quietly."""


def abort() -> None:
    """Drops every change of the transaction; to be called within its block only."""
    raise AbortSignal


class transaction:  # noqa: N801 - tinyrecord's name, used as `with transaction(...)`
    """Records changes and hands them over in one piece when the block ends without an error.

    Args:
        write: Writes the changeset: the document writer's client, or the document writer's code
        itself.

    Raises:
        DocumentsError: `documents_not_json` at once, for a document JSON cannot hold; from
            `write` at the end, when the file cannot be written.
    """

    def __init__(self, write: Callable[[Changeset], None]) -> None:
        self.record = Changeset()
        self._write = write

    def put(
        self, table: str, doc_id: int, document: Mapping[str, Any], *, version: int | None = None
    ) -> None:
        """Sets a document under its ID, whole; with `version` only while it has that version."""
        _check(table, doc_id, version)
        encode(document)  # refused here, where the caller is, not in the document writer
        self.record.append(Put(table, doc_id, dict(document), version))

    def delete(self, table: str, doc_id: int, *, version: int | None = None) -> None:
        """Deletes a document, one that is not there is fine; with `version` only at that one."""
        _check(table, doc_id, version)
        self.record.append(Delete(table, doc_id, version))

    def __enter__(self) -> Self:
        """Begins recording."""
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        """Hands the changes over when the block ended without an error; `abort` ends quietly."""
        if kind is None and self.record.record:
            self._write(self.record)
        return isinstance(value, AbortSignal)


def _check(table: str, doc_id: int, version: int | None) -> None:
    """Refuses a table of the platform, an ID below 1 and a negative version, at the caller."""
    if not table or table.startswith(RESERVED):
        raise ValueError(table)
    if isinstance(doc_id, bool) or doc_id < 1:
        raise ValueError(doc_id)
    if version is not None and (isinstance(version, bool) or version < 0):
        raise ValueError(version)
