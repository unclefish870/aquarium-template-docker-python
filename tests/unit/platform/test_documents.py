"""The program's documents as every process reads them (DAT-03, DAT-07).

The format (orjson, TinyDB's JSON), the one open instance per file that reads again when the file
changed, the index, and each fault of tinydb-smartcache 2.0.0 with TinyDB 4.9 that `DocumentTable`
mends.
"""

import threading
from collections.abc import Iterator
from importlib.metadata import version
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tinydb import Query, TinyDB
from tinydb.storages import MemoryStorage
from tinydb.table import Table
from tinydb_smartcache import SmartCacheTable

from app.platform import documents as documents_module
from app.platform import memory_share
from app.platform.documents import (
    Documents,
    DocumentsError,
    DocumentTable,
    Index,
    decode,
    encode,
    group_file,
    index_key,
    read_file,
)
from app.platform.memory_regulator import DOCUMENTS

# orjson holds integers of 64 bits; JSON's others are refused before they are written.
json_values = st.recursive(
    st.none()
    | st.booleans()
    | st.integers(min_value=-(2**63), max_value=2**64 - 1)
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text(),
    lambda children: (
        st.lists(children, max_size=3) | st.dictionaries(st.text(max_size=5), children, max_size=3)
    ),
    max_leaves=10,
)


@pytest.fixture(autouse=True)
def _no_open_files() -> Iterator[None]:
    Documents.forget_all()
    yield
    Documents.forget_all()


def _write(path: Path, tables: dict[str, object]) -> None:
    """Replaces a file as the scribe does: a new file renamed into place."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(encode(tables))
    temporary.replace(path)


# -- the format ------------------------------------------------------------------------------


def test_the_format_is_tinydbs_json_indented_by_two_with_sorted_keys() -> None:
    content = encode({"tools": {"1": {"name": "exiftool", "make": "Ä"}}})
    assert content == (
        b'{\n  "tools": {\n    "1": {\n      "make": "\xc3\x84",\n      "name": "exiftool"\n'
        b"    }\n  }\n}\n"
    )


@given(st.dictionaries(st.text(min_size=1, max_size=5), json_values, max_size=4))
def test_any_json_document_round_trips(document: dict[str, object]) -> None:
    tables = {"t": {"1": document}}
    assert decode(encode(tables), Path("d.tinydb")) == tables


@pytest.mark.parametrize("value", [2**64, {1: "a key that is no text"}])
def test_a_value_json_cannot_hold_is_refused(value: object) -> None:
    with pytest.raises(DocumentsError) as raised:
        encode({"t": {"1": {"v": value}}})
    assert raised.value.message_key == "documents_not_json"


@pytest.mark.parametrize(
    "content",
    [b"{", b"[1, 2]", b"\xff", b'{"t": [1]}', b'{"t": {"x": {}}}', b'{"t": {"1": 2}}'],
)
def test_a_damaged_file_is_reported(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "system.tinydb"
    path.write_bytes(content)
    with pytest.raises(DocumentsError) as raised:
        Documents.of(path).all("t")
    assert raised.value.message_key == "documents_damaged"


def test_a_missing_or_empty_file_holds_no_documents(tmp_path: Path) -> None:
    (tmp_path / "empty.tinydb").write_bytes(b"\n")
    for name in ("missing.tinydb", "empty.tinydb"):
        assert Documents.of(tmp_path / name).all("t") == []
    assert read_file(tmp_path / "missing.tinydb") == ({}, None)


def test_a_group_is_a_lowercase_name(tmp_path: Path) -> None:
    assert group_file(tmp_path, "system") == tmp_path / "system.tinydb"
    for wrong in ("System", "../x", "", "a-b", "a" * 65):
        with pytest.raises(ValueError):
            group_file(tmp_path, wrong)


# -- reading ---------------------------------------------------------------------------------


def test_one_instance_per_file_in_a_process(tmp_path: Path) -> None:
    assert Documents.of(tmp_path / "a.tinydb") is Documents.of(tmp_path / "a.tinydb")
    assert Documents.of(tmp_path / "a.tinydb") is not Documents.of(tmp_path / "b.tinydb")


def test_a_reader_sees_a_new_version_of_the_file(tmp_path: Path) -> None:
    path = tmp_path / "system.tinydb"
    _write(path, {"t": {"1": {"n": 1}}})
    documents = Documents.of(path)
    assert documents.search("t", Query().n == 1) == [{"n": 1}]
    _write(path, {"t": {"1": {"n": 2}}, "u": {"4": {"a": True}}})
    assert documents.search("t", Query().n == 1) == []  # the query cache was emptied
    assert documents.get("t", 1) == {"n": 2}
    assert documents.get("u", 4) == {"a": True}
    assert documents.tables() == {"t", "u"}


def test_a_reader_reads_the_file_again_only_when_it_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "system.tinydb"
    _write(path, {"t": {"1": {"n": 1}}})
    reads = []
    original = documents_module._read_open

    def counted(given: Path) -> object:
        reads.append(given)
        return original(given)

    monkeypatch.setattr(documents_module, "_read_open", counted)
    documents = Documents.of(path)
    for _ in range(3):
        assert documents.get("t", 1) == {"n": 1}
    assert len(reads) == 1
    _write(path, {"t": {"1": {"n": 2}}})
    assert documents.get("t", 1) == {"n": 2}
    assert len(reads) == 2


def test_the_shipped_documents_are_read_once(tmp_path: Path) -> None:
    path = tmp_path / "reference.tinydb"
    _write(path, {"t": {"1": {"n": 1}}})
    documents = Documents.of(path, shipped=True)
    assert documents.get("t", 1) == {"n": 1}
    _write(path, {"t": {"1": {"n": 2}}})
    assert documents.get("t", 1) == {"n": 1}


def test_a_reader_never_writes(tmp_path: Path) -> None:
    path = tmp_path / "system.tinydb"
    _write(path, {"t": {"1": {"n": 1}}})
    before = path.read_bytes()
    table = Documents.of(path)._table("t")
    with pytest.raises(DocumentsError) as raised:
        table.insert({"n": 2})
    assert raised.value.message_key == "documents_read_only"
    assert path.read_bytes() == before


def test_what_a_reader_returns_is_a_copy(tmp_path: Path) -> None:
    path = tmp_path / "system.tinydb"
    _write(path, {"t": {"1": {"n": 1}}})
    documents = Documents.of(path)
    found = documents.search("t", Query().n == 1)
    found[0]["n"] = 99
    found.clear()
    assert documents.search("t", Query().n == 1) == [{"n": 1}]
    assert documents.search("t", Query().n == 1)[0].doc_id == 1


def test_a_new_version_has_another_inode_while_a_reader_holds_the_old(tmp_path: Path) -> None:
    """Same size, same tick of the clock: the inode alone tells the versions apart."""
    path = tmp_path / "system.tinydb"
    documents = Documents.of(path)
    for number in range(30):
        _write(path, {"t": {"1": {"n": number % 10}}})
        assert documents.get("t", 1) == {"n": number % 10}


def test_threads_read_one_instance_while_the_file_changes(tmp_path: Path) -> None:
    path = tmp_path / "system.tinydb"
    _write(path, {"t": {"1": {"n": 0}}})
    documents = Documents.of(path)
    errors: list[BaseException] = []
    stop = threading.Event()

    def read() -> None:
        try:
            while not stop.is_set():
                found = documents.equal("t", "n", documents.get("t", 1)["n"])  # type: ignore[index]  # a document as it is stored
                assert len(found) <= 1
        except BaseException as error:
            errors.append(error)

    readers = [threading.Thread(target=read) for _ in range(4)]
    for reader in readers:
        reader.start()
    for number in range(1, 50):
        _write(path, {"t": {"1": {"n": number}}})
    stop.set()
    for reader in readers:
        reader.join()
    assert errors == []


# -- the index -------------------------------------------------------------------------------


def test_the_index_finds_equal_values_and_ranges_in_order(tmp_path: Path) -> None:
    path = tmp_path / "system.tinydb"
    documents_in: dict[str, dict[str, object]] = {
        str(n): {"size": size} for n, size in enumerate([5, 1, 3, 3, "3", None], 1)
    }
    documents_in["7"] = {"other": 1}
    documents_in["8"] = {"size": [3]}
    _write(path, {"t": documents_in})
    documents = Documents.of(path)
    assert [d.doc_id for d in documents.equal("t", "size", 3)] == [3, 4]
    assert [d.doc_id for d in documents.equal("t", "size", "3")] == [5]
    assert [d.doc_id for d in documents.between("t", "size", 2, 5)] == [3, 4, 1]
    assert [d.doc_id for d in documents.between("t", "size", 3, 5, inclusive=(False, True))] == [1]
    assert documents.between("t", "size", 1, "9") == []  # values of two kinds never meet
    assert [d["size"] for d in documents.ordered("t", "size")] == [1, 3, 3, 5, "3"]
    assert [d.doc_id for d in documents.ordered("t", "size", reverse=True)][:1] == [5]
    _write(path, {"t": {"1": {"size": 3}}})
    assert [d.doc_id for d in documents.equal("t", "size", 3)] == [1]  # built anew


def test_the_caches_are_one_participant_of_the_memory_regulator(tmp_path: Path) -> None:
    """CTR-16: what they hold is estimated; above the budget the part used longest ago goes."""
    share = documents_module.SHARE
    hits, misses = share.hits()
    path = tmp_path / "system.tinydb"
    _write(path, {"t": {str(n): {"size": n, "text": "x" * 200} for n in range(1, 101)}})
    documents = Documents.of(path)
    assert share.units() == 1
    assert share.current_bytes() == 0  # nothing cached yet
    documents.equal("t", "size", 3)  # builds the index: a miss
    documents.equal("t", "size", 4)  # uses it: a hit
    documents.search("t", Query().size < 50)  # a miss, then cached
    documents.search("t", Query().size < 50)  # a hit
    assert share.hits() == (hits + 2, misses + 2)
    index_only = documents.cached_bytes()
    assert index_only > 100 * 200 // 10  # a copy of each document's first level, and more
    share.set_limit(10 * 1024 * 1024)
    assert documents.cached_bytes() == index_only  # within the limit nothing goes
    share.set_limit(1)
    assert documents.cached_bytes() == 0  # both went, the index first: used longest ago
    assert [d.doc_id for d in documents.equal("t", "size", 3)] == [3]  # built anew
    share.set_limit(memory_share.limit(DOCUMENTS))


def test_the_part_used_longest_ago_goes_first(tmp_path: Path) -> None:
    path = tmp_path / "system.tinydb"
    _write(path, {"t": {str(n): {"size": n} for n in range(1, 51)}})
    documents = Documents.of(path)
    documents.equal("t", "size", 1)
    documents.search("t", Query().size < 10)
    found = documents.drop_oldest()
    assert found > 0
    assert documents.search("t", Query().size < 10)  # the query cache stayed
    assert documents.oldest_use() is not None
    assert documents.drop_oldest() > 0
    assert documents.oldest_use() is None
    assert documents.drop_oldest() == 0


def test_the_index_keeps_truth_values_apart_from_numbers() -> None:
    assert index_key(True) == (1, True)
    assert index_key(1) == (2, 1)
    assert index_key(1.5) == (2, 1.5)
    assert index_key([1]) is None
    index = Index([], "x")
    assert index.equal({"not": "indexed"}) == []


# -- the faults of tinydb-smartcache 2.0.0 with TinyDB 4.9, and their mends --------------------


def _tables(table_class: type[Table]) -> Table:
    database = TinyDB(storage=MemoryStorage)
    database.table_class = table_class
    return database.table("t")


def test_smartcache_alone_caches_inserted_documents_without_their_id() -> None:
    table = _tables(SmartCacheTable)
    table.search(Query().a >= 1)
    table.insert({"a": 1})
    assert getattr(table.search(Query().a >= 1)[0], "doc_id", None) is None  # the fault


def test_inserted_documents_keep_their_id_in_the_cache() -> None:
    table = _tables(DocumentTable)
    table.insert({"a": 1})
    table.search(Query().a >= 1)
    table.insert({"a": 2})
    table.insert_multiple(iter([{"a": 3}, {"a": 0}]))  # a generator, read once
    assert [(d.doc_id, d["a"]) for d in table.search(Query().a >= 1)] == [(1, 1), (2, 2), (3, 3)]


def test_updated_documents_are_replaced_in_the_cache() -> None:
    table = _tables(DocumentTable)
    table.insert_multiple([{"a": 1}, {"a": 2}, {"a": 3}])
    table.search(Query().a >= 2)
    table.search(Query().b == 1)
    table.update({"a": 5}, Query().a == 1)
    table.update({"b": 1}, doc_ids=[3])
    assert sorted((d.doc_id, d["a"]) for d in table.search(Query().a >= 2)) == [
        (1, 5),
        (2, 2),
        (3, 3),
    ]
    assert [d.doc_id for d in table.search(Query().b == 1)] == [3]


def test_update_multiple_empties_the_cache() -> None:
    table = _tables(DocumentTable)
    table.insert_multiple([{"a": 1}, {"a": 2}])
    table.search(Query().a == 1)
    table.update_multiple([({"a": 9}, Query().a == 1)])
    assert table.search(Query().a == 1) == []


def test_removed_documents_leave_every_cached_result() -> None:
    table = _tables(DocumentTable)
    table.insert_multiple([{"a": 1}, {"a": 1}, {"a": 1}, {"a": 2}])
    table.search(Query().a == 1)
    table.remove(doc_ids=[1, 2])
    assert [d.doc_id for d in table.search(Query().a == 1)] == [3]
    table.remove(Query().a == 1)
    assert table.search(Query().a == 1) == []


def test_get_knows_several_ids_and_answers_a_cached_query_with_a_copy() -> None:
    table = _tables(DocumentTable)
    table.insert_multiple([{"a": 1}, {"a": 2}])
    found_ids = table.get(doc_ids=[1, 2])
    assert [d.doc_id for d in found_ids] == [1, 2]
    table.search(Query().a == 2)
    found = table.get(Query().a == 2)
    assert found is not None
    assert found == {"a": 2}
    assert found.doc_id == 2
    found["a"] = 7
    assert table.get(Query().a == 2) == {"a": 2}
    table.search(Query().a == 9)
    assert table.get(Query().a == 9) is None


def test_a_query_that_cannot_be_cached_is_not() -> None:
    table = _tables(DocumentTable)
    table.insert({"a": 1})
    query = Query().map(lambda document: document).a > 0  # a function may change: no hash
    assert not query.is_cacheable()
    assert table.search(query) == [{"a": 1}]
    assert query not in table._query_cache


def test_the_installed_smartcache_is_the_one_the_mends_are_for() -> None:
    """A newer smartcache may mend these faults itself; then `DocumentTable` is checked again."""

    assert (version("tinydb"), version("tinydb-smartcache")) == ("4.9.0", "2.0.0")
