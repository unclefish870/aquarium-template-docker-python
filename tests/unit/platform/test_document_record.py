"""Changes to the documents: set or delete under an ID, recorded, handed over at once (DAT-07)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.kernel.errors import ChangedMeanwhileError
from app.platform.document_record import (
    Changeset,
    Delete,
    Operation,
    Put,
    abort,
    from_wire,
    transaction,
    version_of,
)
from app.platform.documents import DocumentsError, Tables

changes = st.lists(
    st.one_of(
        st.builds(
            Put,
            st.sampled_from(["a", "b"]),
            st.integers(1, 4),
            st.dictionaries(st.text(max_size=3), st.integers(0, 9), max_size=2),
        ),
        st.builds(Delete, st.sampled_from(["a", "b"]), st.integers(1, 4)),
    ),
    max_size=8,
)
versions = st.none() | st.integers(0, 3)
conditional = st.lists(
    st.one_of(
        st.builds(Put, st.sampled_from(["a", "b"]), st.integers(1, 4), st.just({}), versions),
        st.builds(Delete, st.sampled_from(["a", "b"]), st.integers(1, 4), versions),
    ),
    max_size=8,
)


def test_a_changeset_applies_its_changes_in_order_over_several_tables() -> None:
    tables: Tables = {"a": {"1": {"n": 1}, "2": {"n": 2}}}
    changeset = Changeset([Put("a", 1, {"n": 10}), Delete("a", 2), Put("b", 7, {"x": "y"})])
    changeset.execute(tables)
    assert tables == {"a": {"1": {"n": 10}}, "b": {"7": {"x": "y"}}}


@given(changes)
def test_a_changeset_applied_again_changes_nothing_more(record: list[Put | Delete]) -> None:
    once: Tables = {"a": {"1": {"n": 1}}}
    Changeset(list(record)).execute(once)
    twice: Tables = {"a": {"1": {"n": 1}}}
    Changeset(list(record)).execute(twice)
    Changeset(list(record)).execute(twice)
    assert twice == once


def test_deleting_what_is_not_there_is_fine_and_an_emptied_table_goes() -> None:
    tables: Tables = {"a": {"1": {}}}
    Changeset([Delete("a", 1), Delete("a", 1), Delete("z", 3)]).execute(tables)
    assert tables == {}


def test_a_put_replaces_the_whole_document() -> None:
    tables: Tables = {"a": {"1": {"old": 1, "kept": 2}}}
    Changeset([Put("a", 1, {"new": 3})]).execute(tables)
    assert tables == {"a": {"1": {"new": 3}}}


@given(conditional)
def test_a_changeset_travels_as_json(record: list[Put | Delete]) -> None:
    assert from_wire(Changeset(list(record)).wire()).record == record


@pytest.mark.parametrize(
    "entry",
    [
        {"op": "insert", "table": "a", "id": 1, "document": {}},
        {"op": "update", "table": "a", "id": 1, "document": {}},
        {"op": "put", "table": "", "id": 1, "document": {}},
        {"op": "put", "table": "a", "id": 0, "document": {}},
        {"op": "put", "table": "a", "id": True, "document": {}},
        {"op": "put", "table": "a", "id": "1", "document": {}},
        {"op": "put", "table": "a", "id": 1, "document": [1]},
        {"op": "delete", "table": 3, "id": 1},
        {"op": "delete", "table": "a", "id": 1, "version": -1},
        {"op": "put", "table": "a", "id": 1, "document": {}, "version": "2"},
        {"op": "put", "table": "a", "id": 1, "document": {}, "version": False},
        "put",
    ],
)
def test_a_change_the_writer_does_not_know_is_refused(entry: object) -> None:
    with pytest.raises(DocumentsError) as raised:
        from_wire([entry])
    assert raised.value.message_key == "documents_change_refused"


def test_a_change_with_a_version_applies_only_while_the_document_has_it() -> None:
    tables: Tables = {"a": {"1": {"version": 2, "n": 1}}}
    Changeset([Put("a", 1, {"version": 3, "n": 2}, 2)]).execute(tables)
    assert tables == {"a": {"1": {"version": 3, "n": 2}}}
    with pytest.raises(ChangedMeanwhileError) as raised:
        Changeset([Put("a", 1, {"version": 3, "n": 9}, 2), Put("b", 1, {})]).execute(tables)
    assert raised.value.params == {"version": 2, "current": 3}
    assert tables == {"a": {"1": {"version": 3, "n": 2}}}  # none of its changes


def test_a_missing_document_has_version_0() -> None:
    tables: Tables = {}
    Changeset([Put("a", 1, {"version": 1}, 0)]).execute(tables)
    assert tables == {"a": {"1": {"version": 1}}}
    with pytest.raises(ChangedMeanwhileError):
        Changeset([Delete("a", 1, 0)]).execute(tables)
    Changeset([Delete("a", 1, 1)]).execute(tables)
    assert tables == {}
    assert version_of(None) == 0
    assert version_of({"version": True}) == 0


@pytest.mark.parametrize(
    "record",
    [[Put("a", 1, {"version": 3}, 2)], [Delete("a", 1, 2)], [Put("a", 1, {"version": 3}, 2)] * 2],
)
def test_a_conditional_changeset_sent_again_after_its_write_passes(
    record: list[Operation],
) -> None:
    tables: Tables = {"a": {"1": {"version": 2}}}
    Changeset(record).execute(tables)
    after = {name: dict(table) for name, table in tables.items()}
    Changeset(record).execute(tables)  # the writer ended before its answer
    assert tables == after


def test_only_a_list_of_changes_is_taken() -> None:
    with pytest.raises(DocumentsError):
        from_wire({"op": "put"})


def test_a_transaction_hands_its_changes_over_once_at_its_end() -> None:
    written: list[Changeset] = []
    with transaction(written.append) as change:
        change.put("a", 1, {"n": 1})
        change.delete("a", 2)
        assert written == []
    assert [c.wire() for c in written] == [
        [
            {"op": "put", "table": "a", "id": 1, "document": {"n": 1}},
            {"op": "delete", "table": "a", "id": 2},
        ]
    ]


def test_a_transaction_without_changes_writes_nothing() -> None:
    written: list[Changeset] = []
    with transaction(written.append):
        pass
    assert written == []


def test_an_error_in_the_block_writes_nothing_and_goes_on() -> None:
    written: list[Changeset] = []
    with pytest.raises(KeyError), transaction(written.append) as change:
        change.put("a", 1, {"n": 1})
        raise KeyError
    assert written == []


def test_abort_drops_the_changes_quietly() -> None:
    written: list[Changeset] = []
    with transaction(written.append) as change:
        change.put("a", 1, {"n": 1})
        abort()
    assert written == []


def test_a_document_json_cannot_hold_is_refused_where_it_is_put() -> None:
    with transaction(lambda _: None) as change, pytest.raises(DocumentsError) as raised:
        change.put("a", 1, {"n": 2**70})
    assert raised.value.message_key == "documents_not_json"


@pytest.mark.parametrize("doc_id", [0, -1, True])
def test_an_id_is_one_and_up(doc_id: int) -> None:
    with transaction(lambda _: None) as change:
        with pytest.raises(ValueError):
            change.put("a", doc_id, {})
        with pytest.raises(ValueError):
            change.delete("a", doc_id)


def test_the_put_document_is_a_copy() -> None:
    document = {"n": 1}
    with transaction(lambda _: None) as change:
        change.put("a", 1, document)
        document["n"] = 2
        assert change.record.record == [Put("a", 1, {"n": 1})]
