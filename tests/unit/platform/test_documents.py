"""TinyDB with atomic writes; the shipped documents are read-only (DAT-03, DAT-07)."""

import ast
import multiprocessing
import tempfile
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.platform.documents import DocumentsError, opened
from fakes.documents import add

LOCKS = Path(tempfile.gettempdir()) / "test-documents-locks"

json_values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(),
    lambda children: (
        st.lists(children, max_size=3) | st.dictionaries(st.text(max_size=5), children, max_size=3)
    ),
    max_leaves=10,
)


def test_documents_are_stored_and_read_back(tmp_path: Path) -> None:
    path = tmp_path / "program.tinydb"
    with opened(path, LOCKS) as database:
        database.table("tool_output").insert({"tool": "exiftool", "raw": {"Make": "Ä"}})
    with opened(path, LOCKS) as database:
        assert database.table("tool_output").all() == [{"tool": "exiftool", "raw": {"Make": "Ä"}}]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["program.tinydb"]


@given(st.dictionaries(st.text(min_size=1, max_size=5), json_values, max_size=4))
def test_any_json_document_round_trips(document: dict[str, object]) -> None:
    with (
        tempfile.TemporaryDirectory() as folder,
        opened(Path(folder) / "d.tinydb", Path(folder)) as database,
    ):
        doc_id = database.insert(document)
        assert database.get(doc_id=doc_id) == document


def test_a_missing_or_empty_file_is_an_empty_database(tmp_path: Path) -> None:
    (tmp_path / "empty.tinydb").write_text("", encoding="utf-8")
    for name in ("missing.tinydb", "empty.tinydb"):
        with opened(tmp_path / name, read_only=True) as database:
            assert database.all() == []


def test_the_shipped_documents_cannot_be_changed(tmp_path: Path) -> None:
    path = tmp_path / "reference.tinydb"
    with opened(path, LOCKS) as database:
        database.insert({"a": 1})
    before = path.read_bytes()
    with pytest.raises(DocumentsError) as raised, opened(path, read_only=True) as database:
        database.insert({"b": 2})
    assert raised.value.message_key == "documents_read_only"
    assert path.read_bytes() == before


@pytest.mark.parametrize("content", ["{", "[1, 2]", "\udcff"])
def test_a_damaged_file_is_reported(tmp_path: Path, content: str) -> None:
    path = tmp_path / "program.tinydb"
    path.write_bytes(content.encode("utf-8", "surrogateescape"))
    with pytest.raises(DocumentsError) as raised, opened(path, LOCKS) as database:
        database.all()
    assert raised.value.message_key == "documents_damaged"


def test_an_unwritable_folder_is_reported(tmp_path: Path) -> None:
    folder = tmp_path / "locked"
    folder.mkdir()
    folder.chmod(0o500)
    try:
        with (
            pytest.raises(DocumentsError) as raised,
            opened(folder / "d.tinydb", LOCKS) as database,
        ):
            database.insert({"a": 1})
    finally:
        folder.chmod(0o700)
    assert raised.value.message_key == "documents_unwritable"


def test_writers_in_two_processes_lose_no_update(tmp_path: Path) -> None:
    path = tmp_path / "program.tinydb"
    context = multiprocessing.get_context("forkserver")
    writers = [context.Process(target=add, args=(str(path), str(tmp_path), 30)) for _ in range(2)]
    for writer in writers:
        writer.start()
    for writer in writers:
        writer.join()
    with opened(path, read_only=True) as database:
        assert len(database.all()) == 60


def test_a_writer_needs_its_lock_folder(tmp_path: Path) -> None:
    with pytest.raises(ValueError), opened(tmp_path / "program.tinydb"):
        pass


# The modules that may write the program's documents (DAT-07): only one way, the start, a migration
# or an administrator's command through the queue. A project adds that one module here.
WRITERS: frozenset[str] = frozenset(
    {"app/modules/system/adapters/tinydb_tool_directory.py"}  # the start: the tool directory
)


def test_only_the_one_writer_opens_the_documents_for_writing() -> None:
    root = Path(__file__).resolve().parents[3] / "src"
    writers = set()
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for call in ast.walk(tree):
            if not (isinstance(call, ast.Call) and _name(call.func) == "opened"):
                continue
            read_only = any(
                k.arg == "read_only" and isinstance(k.value, ast.Constant) and k.value.value is True
                for k in call.keywords
            )
            if not read_only:
                writers.add(path.relative_to(root).as_posix())
    assert writers <= WRITERS


def _name(node: ast.expr) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""
