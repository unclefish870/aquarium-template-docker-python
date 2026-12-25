"""TinyDB for the program's documents: read in every process, written by the scribe (DAT-07).

Part of the base. Everything relational, counters and values that change often belong in SQLite;
working data never comes here (DAT-01). The program's documents live in `/config/documents/`, one
file per group (`<group>.tinydb`), so that a write replaces one group and the readers of the others
keep their caches. The shipped ones are read from reference/seed/reference.tinydb and never written
(DAT-03).

Reading: every process keeps one open instance per file (`Documents.of`). Before each access it
compares the file's inode, modification time and size with those it read; when one changed, it
reads the file again and empties its caches: the query cache of each table (tinydb-smartcache,
mended in `DocumentTable`) and the indexes (`Index`, with sortedcontainers). A reader never writes;
its storage refuses it. The shipped documents are read once.

The caches of every file of a process are one participant of the memory regulator, kind
`documents` (platform/memory_regulator.py, `DocumentsShare`): what they hold is estimated from the
documents' first level, which each cached result copies, and above the budget the query cache or
index used longest ago goes first.

Writing: only through the scribe (platform/document_writer.py), which bundles the changes of every
process into one write per file, under the file's lock, atomically with `fsync` (BAK-02). A change
sets a document under its ID, whole, or deletes it (platform/document_record.py); nothing is
appended or counted up, so that a change sent again after the scribe ended in the middle does no
harm.

The format stays TinyDB's JSON, written by `files.encode_json`: indented by 2, keys sorted, UTF-8
(FMT-03).
"""

import json
import os
import re
import sys
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any, ClassVar, cast

from sortedcontainers import SortedKeyList
from tinydb.queries import QueryLike
from tinydb.storages import Storage
from tinydb.table import Document, Table
from tinydb_smartcache import SmartCacheTable

from app.kernel.errors import AdapterError
from app.platform import memory_share
from app.platform.files import decode_json, encode_json
from app.platform.memory_regulator import DOCUMENTS

# A group's file: `<group>.tinydb` in the documents' folder.
SUFFIX = ".tinydb"
GROUP = re.compile(r"[a-z][a-z0-9_]{0,63}")
# What a document's field holds for the index: its kind first, so that values of different kinds
# never meet in one comparison. Lists, objects and missing fields are not indexed.
_RANKS: tuple[tuple[type, int], ...] = ((bool, 1), (int, 2), (float, 2), (str, 3))
_NOT_READ = (-1, -1, -1)
# The query results each table keeps at most; the memory regulator's budget bounds their bytes.
QUERY_CACHE_SIZE = 128
# What an index takes for each document beside the document's copy: its entry and its key.
_INDEX_ENTRY_BYTES = 160

# Any (QUA-02): documents are schemaless by definition (DAT-07).
type Tables = dict[str, dict[str, dict[str, Any]]]
type Key = tuple[int, Any]
type FileState = tuple[int, int, int]


class DocumentsError(AdapterError):
    """A document file is damaged or cannot be read or written, or a change is no JSON."""


def group_file(folder: Path, group: str) -> Path:
    """The file of a group of documents.

    Raises:
        ValueError: The group is no lowercase name (`GROUP`).
    """
    if not GROUP.fullmatch(group):
        raise ValueError(group)
    return folder / f"{group}{SUFFIX}"


def encode(tables: Mapping[str, Any]) -> bytes:
    """TinyDB's JSON as the scribe writes it: indented by 2, sorted keys, UTF-8, a last newline.

    Raises:
        DocumentsError: `documents_not_json`, a value JSON cannot hold, such as a key that is no
            text or an integer beyond 64 bits.
    """
    try:
        return encode_json(tables, indented=True) + b"\n"
    except TypeError as error:
        raise DocumentsError("documents_not_json", detail=str(error)) from error


def decode(content: bytes, path: Path) -> Tables:
    """The tables of a file's content; an empty file holds none.

    Raises:
        DocumentsError: `documents_damaged`, no JSON or not TinyDB's form.
    """
    if not content.strip():
        return {}
    try:
        tables = decode_json(content)
    except json.JSONDecodeError as error:
        raise DocumentsError("documents_damaged", file=str(path)) from error
    if not _tinydb_form(tables):
        raise DocumentsError("documents_damaged", file=str(path))
    return cast("Tables", tables)


def _tinydb_form(tables: object) -> bool:
    """Tables by name, documents by their numeric ID, each document an object."""
    if not isinstance(tables, dict):
        return False
    return all(
        isinstance(table, dict)
        and all(
            isinstance(k, str) and k.isdigit() and isinstance(d, dict) for k, d in table.items()
        )
        for table in tables.values()
    )


def read_file(path: Path) -> tuple[Tables, FileState | None]:
    """A file's tables and the state they were read in; a missing file holds none.

    Raises:
        DocumentsError: `documents_damaged`, the file cannot be read or is damaged.
    """
    fd, tables, state = _read_open(path)
    if fd is not None:
        os.close(fd)
    return tables, state


def _read_open(path: Path) -> tuple[int | None, Tables, FileState | None]:
    """A file's tables, the state they were read in, and the file still open; `None` if missing.

    The state comes from the open file itself, so that it always belongs to the content read.
    """
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return None, {}, None
    except OSError as error:
        raise DocumentsError("documents_damaged", file=str(path)) from error
    try:
        status = os.fstat(fd)
        with os.fdopen(os.dup(fd), "rb") as file:
            tables = decode(file.read(), path)
    except OSError as error:
        os.close(fd)
        raise DocumentsError("documents_damaged", file=str(path)) from error
    except DocumentsError:
        os.close(fd)
        raise
    return fd, tables, (status.st_ino, status.st_mtime_ns, status.st_size)


def file_state(path: Path) -> FileState | None:
    """Inode, modification time and size of a file; `None` for a missing one."""
    try:
        status = path.stat()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise DocumentsError("documents_damaged", file=str(path)) from error
    return status.st_ino, status.st_mtime_ns, status.st_size


# smartcache brings no types, so mypy sees `Any` as the base class.
class DocumentTable(SmartCacheTable):  # type: ignore[misc]  # smartcache brings no types
    """TinyDB with smartcache, Aquarium edition: TinyDB 4.9's table with a query cache.

    The query cache stays up to date on a change instead of being emptied. tinydb-smartcache 2.0.0
    is written for TinyDB 4.0; with the methods below the table works with 4.9:

    - `insert`, `insert_multiple`, `update` put each document into the cached results with its
      `doc_id`, and `insert_multiple` reads a generator once;
    - `update` takes an updated document out of every cached result and puts it into those it
      matches now, also where a result did not hold it before;
    - `remove` drops documents from the cached results without skipping one;
    - `get` knows `doc_ids` (TinyDB 4.8) and returns a copy;
    - `search` caches only the queries that say they can be cached (`is_cacheable`), and returns
      copies, which a caller may change;
    - `update_multiple` empties the cache, which then fills again.

    The program's readers never change a table (their storage refuses it); the writing methods
    keep the class right for anyone who uses it with a writable storage.
    """

    def insert(self, document: Mapping[str, Any]) -> int:
        """Inserts a document and adds it, with its ID, to the cached results it matches."""
        doc_id = Table.insert(self, document)
        self._add_to_cache([Document(document, doc_id)])
        return doc_id

    def insert_multiple(self, documents: Iterable[Mapping[str, Any]]) -> list[int]:
        """Inserts documents and adds them, with their IDs, to the cached results they match."""
        given = list(documents)
        doc_ids = Table.insert_multiple(self, given)
        self._add_to_cache([Document(d, i) for d, i in zip(given, doc_ids, strict=True)])
        return doc_ids

    def update(
        self,
        fields: Mapping[str, Any] | Callable[[dict[str, Any]], None],
        cond: QueryLike | None = None,
        doc_ids: Iterable[int] | None = None,
    ) -> list[int]:
        """Updates documents and replaces them in the cached results."""
        updated = Table.update(self, fields, cond, doc_ids)  # type: ignore[arg-type]  # TinyDB's own `update` is typed narrower than it takes
        self._drop_from_cache(set(updated))
        found = Table.get(self, doc_ids=list(updated)) if updated else []
        self._add_to_cache(found)
        return updated

    def update_multiple(self, updates: Iterable[tuple[Any, QueryLike]]) -> list[int]:
        """Updates documents by several queries; the cache starts empty again."""
        updated = Table.update_multiple(self, updates)
        self.clear_cache()
        return updated

    def remove(
        self, cond: QueryLike | None = None, doc_ids: Iterable[int] | None = None
    ) -> list[int]:
        """Removes documents and drops them from the cached results."""
        removed = Table.remove(self, cond, doc_ids)
        self._drop_from_cache(set(removed))
        return removed

    def get(
        self,
        cond: QueryLike | None = None,
        doc_id: int | None = None,
        doc_ids: list[int] | None = None,
    ) -> Document | list[Document] | None:
        """One document by query or ID, or several by IDs; a cached query answers from the cache."""
        if doc_id is None and doc_ids is None and cond is not None:
            cached = self._query_cache.get(cond)
            if cached is not None:
                return Document(cached[0], cached[0].doc_id) if cached else None
        get: Callable[..., Document | list[Document] | None] = Table.get  # its overloads
        return get(self, cond, doc_id, doc_ids)

    def search(self, cond: QueryLike) -> list[Document]:
        """The documents a query matches, copies; cached unless the query says it cannot be."""
        cached = self._query_cache.get(cond)
        _counted(hit=cached is not None)
        if cached is not None:
            return [Document(d, d.doc_id) for d in cached]
        found = [doc for doc in self if cond(doc)]
        cacheable: Callable[[], bool] = getattr(cond, "is_cacheable", lambda: True)
        if cacheable():
            self._query_cache[cond] = [Document(d, d.doc_id) for d in found]
        return found

    def _add_to_cache(self, documents: list[Document]) -> None:
        for query in self._query_cache.lru:
            results = self._query_cache.cache.get(query)  # without moving it in the LRU order
            if results is not None:
                results.extend(Document(d, d.doc_id) for d in documents if query(d))

    def _drop_from_cache(self, doc_ids: set[int]) -> None:
        if not doc_ids:
            return
        for query in self._query_cache.lru:
            results = self._query_cache.cache.get(query)
            if results is not None:
                results[:] = [d for d in results if d.doc_id not in doc_ids]


class _Snapshot(Storage):
    """The tables of one file as its reader last read them; writing is refused."""

    def __init__(self, documents: Documents) -> None:
        self._documents = documents

    def read(self) -> Tables:
        return self._documents.snapshot

    def write(self, data: Tables) -> None:  # noqa: ARG002 - TinyDB's interface
        raise DocumentsError("documents_read_only", file=str(self._documents.path))


class Index:
    """Equality and order over one field of one table: a `dict` and a `SortedKeyList`.

    Built from the documents as they are; the reader builds it on first use and drops it when
    the file changes. Text, numbers and truth values are indexed, each kind apart: a range over
    numbers never meets a text.

    Args:
        documents: The table's documents.
        field: The field.
    """

    def __init__(self, documents: Iterable[Document], field: str) -> None:
        self._equal: dict[Key, list[Document]] = {}
        self._sorted: SortedKeyList = SortedKeyList(key=lambda entry: entry[0])
        self.size = 0  # the bytes it holds, estimated
        for document in documents:
            key = index_key(document.get(field))
            if key is None:
                continue
            self._equal.setdefault(key, []).append(document)
            self._sorted.add((key, document))
            self.size += sys.getsizeof(document) + _INDEX_ENTRY_BYTES

    def equal(self, value: object) -> list[Document]:
        """The documents whose field holds the value."""
        key = index_key(value)
        return [] if key is None else list(self._equal.get(key, ()))

    def between(
        self, low: object, high: object, *, inclusive: tuple[bool, bool] = (True, True)
    ) -> list[Document]:
        """The documents whose field lies between two values of one kind, in order."""
        low_key, high_key = index_key(low), index_key(high)
        if low_key is None or high_key is None or low_key[0] != high_key[0]:
            return []
        found = self._sorted.irange_key(low_key, high_key, inclusive=inclusive)
        return [document for _, document in found]

    def ordered(self, *, reverse: bool = False) -> list[Document]:
        """Every indexed document, ordered by the field; equal values keep their order."""
        entries = reversed(self._sorted) if reverse else iter(self._sorted)
        return [document for _, document in entries]


def index_key(value: object) -> Key | None:
    """The key of a value in an index; `None` for one that is not indexed."""
    for kind, rank in _RANKS:
        if isinstance(value, kind):
            return rank, value
    return None


class Documents:
    """One file of documents, open for reading in this process; `Documents.of` gives it.

    Every method takes a lock: a web worker's threads share the instance, and TinyDB is not made
    for threads. What it returns are copies of the documents' first level; their inner lists and
    objects belong to the cache and are not to be changed.

    It keeps the file it read last open: while it does, the file system cannot give that file's
    inode number to a new file, so a new version always has another inode, even when it has the
    same size and its modification time falls into the same tick of the kernel's clock.

    Args:
        path: The file.
        shipped: A shipped file, read once and never again.
    """

    _open: ClassVar[dict[Path, Documents]] = {}
    _open_lock: ClassVar[threading.Lock] = threading.Lock()

    def __init__(self, path: Path, *, shipped: bool = False) -> None:
        self.path = path
        self._shipped = shipped
        self._lock = threading.RLock()
        self._state: FileState | None = _NOT_READ
        self._fd: int | None = None
        self.snapshot: Tables = {}
        self._storage = _Snapshot(self)
        self._tables: dict[str, DocumentTable] = {}
        self._indexes: dict[tuple[str, str], Index] = {}
        # When each table's query cache and each index was used last, for `drop_oldest`.
        self._used: dict[tuple[str, str], float] = {}

    @classmethod
    def of(cls, path: Path, *, shipped: bool = False) -> Documents:
        """The one open instance of a file in this process."""
        with cls._open_lock:
            found = cls._open.get(path)
            if found is None:
                found = cls._open[path] = cls(path, shipped=shipped)
            return found

    @classmethod
    def forget_all(cls) -> None:
        """Closes every open instance, for a process that starts over, such as a test."""
        with cls._open_lock:
            for documents in cls._open.values():
                documents.close()
            cls._open.clear()

    def close(self) -> None:
        """Closes the file it read last; the next access reads it again."""
        with self._lock:
            if self._fd is not None:
                os.close(self._fd)
            self._fd, self._state = None, _NOT_READ

    def get(self, table: str, doc_id: int) -> Document | None:
        """A document by its ID."""
        memory_share.look()
        with self._lock:
            return cast("Document | None", self._table(table).get(doc_id=doc_id))

    def all(self, table: str) -> list[Document]:
        """Every document of a table."""
        memory_share.look()
        with self._lock:
            found: list[Document] = self._table(table).all()
            return found

    def search(self, table: str, cond: QueryLike) -> list[Document]:
        """The documents a TinyDB query matches; repeated queries come from the query cache."""
        memory_share.look()
        with self._lock:
            found: list[Document] = self._table(table).search(cond)
            self._used[(table, "")] = time.monotonic()
            return found

    def equal(self, table: str, field: str, value: object) -> list[Document]:
        """The documents whose field holds the value, through the field's index."""
        memory_share.look()
        with self._lock:
            return _copies(self._index(table, field).equal(value))

    def between(
        self,
        table: str,
        field: str,
        low: object,
        high: object,
        *,
        inclusive: tuple[bool, bool] = (True, True),
    ) -> list[Document]:
        """The documents whose field lies between two values, in order, through the index."""
        memory_share.look()
        with self._lock:
            index = self._index(table, field)
            return _copies(index.between(low, high, inclusive=inclusive))

    def ordered(self, table: str, field: str, *, reverse: bool = False) -> list[Document]:
        """The documents with the field, ordered by it, through the index."""
        memory_share.look()
        with self._lock:
            return _copies(self._index(table, field).ordered(reverse=reverse))

    def tables(self) -> set[str]:
        """The names of the tables in the file."""
        with self._lock:
            self._fresh()
            return set(self.snapshot)

    def _table(self, name: str) -> DocumentTable:
        self._fresh()
        table = self._tables.get(name)
        if table is None:
            table = self._tables[name] = DocumentTable(
                self._storage, name, cache_size=QUERY_CACHE_SIZE
            )
        return table

    def _index(self, table: str, field: str) -> Index:
        self._fresh()
        index = self._indexes.get((table, field))
        _counted(hit=index is not None)
        if index is None:
            documents = self._table(table).all()
            index = self._indexes[(table, field)] = Index(documents, field)
        self._used[(table, field)] = time.monotonic()
        return index

    def cached_bytes(self) -> int:
        """What the query caches and indexes of the file hold, estimated."""
        with self._lock:
            return sum(self._sizes().values())

    def _sizes(self) -> dict[tuple[str, str], int]:
        """The bytes of each query cache (field empty) and each index."""
        sizes = {(table, field): index.size for (table, field), index in self._indexes.items()}
        for name, table in self._tables.items():
            results = table._query_cache.cache.values()  # smartcache's own
            held = sum(sys.getsizeof(d) for found in results for d in found)
            if held:
                sizes[(name, "")] = held
        return sizes

    def drop_oldest(self) -> int:
        """Drops the query cache or index used longest ago; the bytes it held, 0 for none."""
        with self._lock:
            sizes = self._sizes()
            if not sizes:
                return 0
            oldest = min(sizes, key=lambda part: self._used.get(part, 0.0))
            table, field = oldest
            if field:
                del self._indexes[oldest]
            else:
                self._tables[table].clear_cache()
            self._used.pop(oldest, None)
            return sizes[oldest]

    def oldest_use(self) -> float | None:
        """When the part used longest ago was used; `None` while it holds no cache."""
        with self._lock:
            sizes = self._sizes()
            return min((self._used.get(part, 0.0) for part in sizes), default=None)

    def _fresh(self) -> None:
        """Reads the file again when it changed since the last read, and empties the caches."""
        if self._shipped and self._state != _NOT_READ:
            return
        if self._state != _NOT_READ and file_state(self.path) == self._state:
            return
        fd, tables, state = _read_open(self.path)
        if self._shipped and fd is not None:
            os.close(fd)  # read once: nothing to compare later
            fd = None
        if self._fd is not None:
            os.close(self._fd)
        self._fd, self.snapshot, self._state = fd, tables, state
        self._tables.clear()  # their query caches with them
        self._indexes.clear()
        self._used.clear()


def _copies(documents: list[Document]) -> list[Document]:
    return [Document(d, d.doc_id) for d in documents]


_counts_lock = threading.Lock()
_counts = [0, 0]  # hits and misses of the query caches and indexes of this process


def _counted(*, hit: bool) -> None:
    with _counts_lock:
        _counts[0 if hit else 1] += 1


class DocumentsShare(memory_share.Participant):
    """The query caches and indexes of every open file as one participant, kind `documents`."""

    def __init__(self) -> None:
        super().__init__(DOCUMENTS)
        self._limit = memory_share.limit(DOCUMENTS)

    def current_bytes(self) -> int:
        """What the caches of every open file hold, estimated."""
        return sum(documents.cached_bytes() for documents in _open_files())

    def units(self) -> int:
        """1 when the process reads documents."""
        return 1 if _open_files() else 0

    def hits(self) -> tuple[int, int]:
        """Hits and misses of the query caches and the indexes."""
        with _counts_lock:
            return _counts[0], _counts[1]

    def set_limit(self, limit: int) -> None:
        """Takes the new limit and drops what lies above it."""
        self._limit = limit
        self.shrink()

    def shrink(self) -> None:
        """Drops the parts used longest ago, over every file, until the rest fits."""
        files = _open_files()
        total = sum(documents.cached_bytes() for documents in files)
        while total > self._limit:
            used = [(documents.oldest_use(), documents) for documents in files]
            candidates = [(at, documents) for at, documents in used if at is not None]
            if not candidates:
                return
            freed = min(candidates, key=lambda pair: pair[0])[1].drop_oldest()
            if not freed:
                return
            total -= freed


def _open_files() -> list[Documents]:
    with Documents._open_lock:  # the class's own registry
        return list(Documents._open.values())


SHARE = memory_share.join(DocumentsShare())
