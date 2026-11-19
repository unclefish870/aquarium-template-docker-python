"""Only the planner writes the program's documents, and only by setting or deleting (DAT-07).

The readers open a file through `Documents` (platform/documents.py), whose storage refuses every
write. What writes a file is `DocumentFiles` in platform/planner.py: the planner's process uses it,
and a process without a planner uses it itself; the wiring hands it over. The changes are set or
delete a document under its ID (platform/document_record.py), so that a change sent again does no
harm: no insert, which counts an ID up, no update by a function, no counter.
"""

import ast

from blocks import ROOT

SOURCE = ROOT / "src"
# TinyDB and the documents' own format only in the module of the documents.
TINYDB_USERS = {"app/platform/documents.py"}
# The code that writes the documents, and those that may build it.
WRITER = "DocumentFiles"
WRITER_USERS = {"app/platform/planner.py", "app/planning.py", "app/bootstrap.py"}
# Those that may apply a changeset to the tables of a file.
FORMAT_USERS = {"app/platform/planner.py", "app/platform/document_record.py"}


def _modules() -> dict[str, ast.Module]:
    return {
        path.relative_to(SOURCE).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in sorted(SOURCE.rglob("*.py"))
    }


def _imports(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names |= {module} | {f"{module}.{alias.name}" for alias in node.names}
    return names


def test_tinydb_only_in_the_module_of_the_documents() -> None:
    found = [
        name
        for name, tree in _modules().items()
        if any(i == "tinydb" or i.startswith(("tinydb.", "tinydb_")) for i in _imports(tree))
        and name not in TINYDB_USERS
    ]
    assert found == []


def test_only_the_planner_and_the_wiring_use_the_code_that_writes() -> None:
    found = [
        name
        for name, tree in _modules().items()
        if f"app.platform.planner.{WRITER}" in _imports(tree) and name not in WRITER_USERS
    ]
    assert found == []


def test_only_the_planner_applies_changes_to_a_file() -> None:
    reading = {"app.platform.documents.encode", "app.platform.documents.read_file"}
    found = [
        name
        for name, tree in _modules().items()
        if _imports(tree) & reading and name not in FORMAT_USERS
    ]
    assert found == []


def test_a_change_only_sets_or_deletes() -> None:
    tree = _modules()["app/platform/document_record.py"]
    operations = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        and any(isinstance(base, ast.Name) and base.id == "Operation" for base in node.bases)
    }
    assert operations == {"Put", "Delete"}
    recording = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef) and node.name == "transaction"
    )
    methods = {
        node.name
        for node in recording.body
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
    }
    assert methods == {"put", "delete"}


def test_the_check_finds_a_reader_that_imports_tinydb() -> None:
    tree = ast.parse("from tinydb import TinyDB\nimport tinydb_smartcache\n")
    assert {"tinydb", "tinydb_smartcache"} <= _imports(tree)
