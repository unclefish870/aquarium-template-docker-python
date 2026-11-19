"""Changes to one file of documents, recorded first and applied together in one write (DAT-07).

Taken from tinyrecord 0.2.0 (https://github.com/eugene-eeo/tinyrecord), which is published as a
source package only: the build installs no package from source (`no-build`), so its code lives
here, adapted for the planner (platform/planner.py):

- the operations set a document under its ID, whole, or delete it; tinyrecord's `InsertMultiple`
  and `Update` are gone, because an insert counts the ID up and an update with a function changes
  what is there: sent twice, both would change twice. `Put` and `Delete` sent again change
  nothing more (idempotent), so that a change the planner may have written before it ended is
  sent again without harm;
- a changeset holds the changes of all tables of one file, and is applied to the file's tables
  as read, for one write; tinyrecord applied one table through TinyDB's `_update_table`;
- `transaction` hands the changeset to whoever writes it (the planner's client, or the planner's
  code in the process itself) instead of taking a thread lock: the planner writes one file at a
  time, under the file's lock;
- a changeset travels as JSON (`wire`, `from_wire`), checked on both ends.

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
from typing import Any, Self

from app.platform.documents import DocumentsError, Tables, encode

# The only kinds of change: set a document whole, or delete it (idempotent, DAT-07).
PUT = "put"
DELETE = "delete"
KINDS = frozenset({PUT, DELETE})


class Operation:
    """One change, applied to the tables of a file as read (tinyrecord's `Operation`)."""

    def perform(self, tables: Tables) -> None:
        """Applies the change to the tables."""
        raise NotImplementedError

    def wire(self) -> dict[str, Any]:
        """The change as JSON for the planner."""
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class Put(Operation):
    """Sets a document under its ID: creates it, or replaces it whole.

    Attributes:
        table: The table.
        doc_id: The document's ID, chosen by the caller (1 and up).
        document: The document; it must fit into JSON (`encode`).
    """

    table: str
    doc_id: int
    document: Mapping[str, Any]

    def perform(self, tables: Tables) -> None:
        """Sets the document in its table, which is made when missing."""
        tables.setdefault(self.table, {})[str(self.doc_id)] = dict(self.document)

    def wire(self) -> dict[str, Any]:
        """The change as JSON for the planner."""
        return {"op": PUT, "table": self.table, "id": self.doc_id, "document": self.document}


@dataclass(frozen=True, slots=True)
class Delete(Operation):
    """Deletes a document; one that is not there is fine.

    Attributes:
        table: The table.
        doc_id: The document's ID.
    """

    table: str
    doc_id: int

    def perform(self, tables: Tables) -> None:
        """Deletes the document; a table left empty goes with it, as TinyDB keeps none."""
        documents = tables.get(self.table)
        if documents is not None:
            documents.pop(str(self.doc_id), None)
            if not documents:
                del tables[self.table]

    def wire(self) -> dict[str, Any]:
        """The change as JSON for the planner."""
        return {"op": DELETE, "table": self.table, "id": self.doc_id}


@dataclass(slots=True)
class Changeset:
    """The changes of one file, in their order (tinyrecord's `Changeset`).

    Attributes:
        record: The changes.
    """

    record: list[Operation] = field(default_factory=list)

    def append(self, change: Operation) -> None:
        """Adds a change at the end."""
        self.record.append(change)

    def execute(self, tables: Tables) -> None:
        """Applies every change, in order, to the tables of the file as read.

        Applied again, it gives the same tables: every change sets or deletes (idempotent).
        """
        for change in self.record:
            change.perform(tables)

    def wire(self) -> list[dict[str, Any]]:
        """The changes as JSON for the planner."""
        return [change.wire() for change in self.record]


def from_wire(given: object) -> Changeset:
    """The changeset a process sent to the planner.

    Raises:
        DocumentsError: `documents_change_refused`, not a list of changes the planner knows, or
            `documents_not_json`, a document JSON cannot hold.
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
    if not isinstance(table, str) or not table:
        raise DocumentsError("documents_change_refused", detail="no table")
    if not isinstance(doc_id, int) or isinstance(doc_id, bool) or doc_id < 1:
        raise DocumentsError("documents_change_refused", detail="no document ID")
    if entry["op"] == DELETE:
        return Delete(table, doc_id)
    document = entry.get("document")
    if not isinstance(document, dict):
        raise DocumentsError("documents_change_refused", detail="no document")
    return Put(table, doc_id, document)


class AbortSignal(Exception):  # noqa: N818 - tinyrecord's name
    """Ends a transaction without its changes; the block ends quietly."""


def abort() -> None:
    """Drops every change of the transaction; to be called within its block only."""
    raise AbortSignal


class transaction:  # noqa: N801 - tinyrecord's name, used as `with transaction(...)`
    """Records changes and hands them over in one piece when the block ends without an error.

    Args:
        write: Writes the changeset: the planner's client, or the planner's code itself.

    Raises:
        DocumentsError: `documents_not_json` at once, for a document JSON cannot hold; from
            `write` at the end, when the file cannot be written.
    """

    def __init__(self, write: Callable[[Changeset], None]) -> None:
        self.record = Changeset()
        self._write = write

    def put(self, table: str, doc_id: int, document: Mapping[str, Any]) -> None:
        """Sets a document under its ID, whole."""
        if isinstance(doc_id, bool) or doc_id < 1:
            raise ValueError(doc_id)
        encode(document)  # refused here, where the caller is, not in the planner
        self.record.append(Put(table, doc_id, dict(document)))

    def delete(self, table: str, doc_id: int) -> None:
        """Deletes a document; one that is not there is fine."""
        if isinstance(doc_id, bool) or doc_id < 1:
            raise ValueError(doc_id)
        self.record.append(Delete(table, doc_id))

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
