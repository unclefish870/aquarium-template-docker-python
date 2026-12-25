"""Write transactions with several writers (DAT-11): every one can run again whole.

Several processes and threads write the databases at the same time. A transaction that lost
against another commit fails at its commit and runs again, so every write transaction runs in
`retrying()` or `retried()` (platform/orm.py), in `Database.transactions()`, or as one statement
that the backend runs again by itself. Django's `atomic()` is opened in platform/orm.py only, and in
the build of the reference database, which writes its new file alone with plain SQLite.

A reader that never ends holds back what the engine folds into the file, and it does not warn:
no query keeps its cursor open while the program works on its rows (`QuerySet.iterator()`); a long
list is read page by page, each page a query of its own. For the same reason a copy through
SQLite's backup API runs in one step (BAK-02): a step-wise one begins anew at every commit of
another connection and never ends while the program writes (`backup(..., pages=...)`).

Every connection through the database engine is opened in `database_engine.opening()` (BAK-04): past
this lock one could go on with a file that a restore replaced, and spoil the new one with its
first commit.
"""

import ast
from pathlib import Path

from blocks import ROOT, sources

# The files that open Django's `atomic()` themselves, and why.
OWN_ATOMIC = {
    "src/app/platform/orm.py": "`retrying()`: the tries of every write transaction",
    "src/app/platform/once_run.py": "a call that may change data: both databases (DAT-11)",
    "src/app/platform/reference/__init__.py": "the build writes its new file alone, plain SQLite",
}
# The loops over the tries of a transaction.
_TRIES = {"retrying", "transactions", "attempts"}


def _sources() -> list[Path]:
    return [path for path in sources() if "migrations" not in path.parts]


def _atomic(source: str) -> list[int]:
    """The lines that name Django's `atomic`: as an attribute, an import or a bare name."""
    found: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if (
            (isinstance(node, ast.Attribute) and node.attr == "atomic")
            or (isinstance(node, ast.Name) and node.id == "atomic")
            or (isinstance(node, ast.ImportFrom) and any(a.name == "atomic" for a in node.names))
        ):
            found.append(node.lineno)
    return sorted(set(found))


def _called(node: ast.AST) -> str:
    """The name of the function a call calls, without its module; empty for anything else."""
    if not isinstance(node, ast.Call):
        return ""
    called = node.func
    return called.attr if isinstance(called, ast.Attribute) else getattr(called, "id", "")


def _yield_in_tries(source: str) -> list[int]:
    """The lines of a `yield` inside a loop over the tries: a `with` cannot run its block again,
    so the second try would end the context manager with "generator didn't stop"."""
    found: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.For) and _called(node.iter) in _TRIES:
            found.extend(
                inner.lineno
                for statement in node.body
                for inner in ast.walk(statement)
                if isinstance(inner, ast.Yield | ast.YieldFrom)
            )
    return sorted(found)


def test_only_the_named_files_open_djangos_atomic() -> None:
    """DAT-11: elsewhere a transaction that lost would end the request instead of running again."""
    found = [
        f"{path.relative_to(ROOT)}:{line}"
        for path in _sources()
        if str(path.relative_to(ROOT)) not in OWN_ATOMIC
        for line in _atomic(path.read_text(encoding="utf-8"))
    ]
    assert found == []


def test_every_named_file_exists() -> None:
    assert [name for name in OWN_ATOMIC if not (ROOT / name).is_file()] == []


def test_the_atomic_check_finds_each_form() -> None:
    source = (
        "from django.db import transaction\n"
        "from django.db.transaction import atomic\n"
        "with transaction.atomic():\n"
        "    pass\n"
        "@atomic\n"
        "def f(): ...\n"
        "for attempt in retrying():\n"
        "    pass\n"
    )
    assert _atomic(source) == [2, 3, 5]


def test_no_transaction_takes_the_lock_of_one_writer() -> None:
    """DAT-11: the engine has none; `BEGIN IMMEDIATE` would only serialize the writers again.

    The external database may be a plain SQLite file (DAT-13), which has that lock: one process
    migrates it at a time.
    """
    plain = "src/app/platform/gateways/relational_gateway/dialects.py"
    found = [
        name
        for path in _sources()
        if (name := str(path.relative_to(ROOT))) != plain
        and any(
            lock in path.read_text(encoding="utf-8")
            for lock in ("BEGIN IMMEDIATE", "BEGIN EXCLUSIVE", "transaction_mode")
        )
    ]
    assert found == []


def test_no_try_of_a_transaction_yields() -> None:
    found = [
        f"{path.relative_to(ROOT)}:{line}"
        for path in _sources()
        for line in _yield_in_tries(path.read_text(encoding="utf-8"))
    ]
    assert found == []


def test_the_yield_check_finds_a_yield_in_the_tries_only() -> None:
    source = (
        "def f():\n"
        "    for attempt in retrying():\n"
        "        with attempt:\n"
        "            yield 1\n"
        "    for attempt in database.transactions():\n"
        "        yield from []\n"
        "    for item in items:\n"
        "        yield item\n"
    )
    assert _yield_in_tries(source) == [4, 6]


def _iterators(source: str) -> list[int]:
    """The lines that call `.iterator()`, Django's way to read a query while working on its rows."""
    return sorted(
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "iterator"
    )


def test_no_query_keeps_its_cursor_open_while_the_program_works() -> None:
    found = [
        f"{path.relative_to(ROOT)}:{line}"
        for path in _sources()
        for line in _iterators(path.read_text(encoding="utf-8"))
    ]
    assert found == []


def test_the_cursor_check_finds_an_iterator() -> None:
    source = (
        "rows = Job.objects.filter(x=1).iterator(chunk_size=100)\nrows = list(Job.objects.all())\n"
    )
    assert _iterators(source) == [1]


def _leaving(block: ast.With) -> list[int]:
    """The lines inside a block that leave it early: `return`, `break`, `yield` (not in a def)."""
    found: list[int] = []
    pending: list[ast.AST] = list(block.body)
    while pending:
        node = pending.pop()
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            continue  # a function defined inside returns from itself
        if isinstance(node, ast.Return | ast.Break | ast.Yield | ast.YieldFrom):
            found.append(node.lineno)
        pending.extend(ast.iter_child_nodes(node))
    return found


def test_no_try_of_a_transaction_returns_inside_its_block() -> None:
    """A `return` inside `with attempt:` ends the block normally, so a commit that lost in
    `__exit__` is only kept as the try's conflict: the caller got the value of a rolled-back try,
    and the loop never ran again (`Attempt.committed`, DAT-11)."""
    found = []
    for path in _sources():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.With) and any(
                "attempt" in ast.unparse(item.context_expr) for item in node.items
            ):
                found += [f"{path.relative_to(ROOT)}:{line}" for line in _leaving(node)]
    assert found == []


def _stepwise(source: str) -> list[int]:
    """The lines that copy a database step by step: `backup()` with `pages` other than -1."""
    found: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        if node.func.attr != "backup":
            continue
        for keyword in node.keywords:
            value = keyword.value
            whole = isinstance(value, ast.UnaryOp) and isinstance(value.operand, ast.Constant)
            if keyword.arg == "pages" and not (whole and value.operand.value == 1):  # type: ignore[attr-defined]  # `whole` checked that it is an `ast.UnaryOp`
                found.append(node.lineno)
        if len(node.args) > 1:  # `pages` as the second argument
            found.append(node.lineno)
    return found


def test_every_copy_through_the_backup_api_runs_in_one_step() -> None:
    found = [
        f"{path.relative_to(ROOT)}:{line}"
        for path in _sources()
        for line in _stepwise(path.read_text(encoding="utf-8"))
    ]
    assert found == []


def test_the_step_check_finds_pages() -> None:
    assert _stepwise("source.backup(target)\n") == []
    assert _stepwise("source.backup(target, pages=-1)\n") == []
    assert _stepwise("source.backup(target, pages=4096)\n") == [1]
    assert _stepwise("source.backup(target, 100)\n") == [1]


# aquarium:begin variant reef
def _names(node: ast.AST) -> bool:
    """Whether the code names a database for multiwriter."""
    return any(_called(inner) == "uri" for inner in ast.walk(node))


def _past_the_lock(source: str) -> list[int]:
    """The lines outside `opening()` that name a database for multiwriter, or use such a name."""
    tree = ast.parse(source)
    held = {
        inner
        for node in ast.walk(tree)
        if isinstance(node, ast.With)
        and any(_called(item.context_expr) == "opening" for item in node.items)
        for inner in ast.walk(node)
    }
    found = {
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _called(node) == "uri" and node not in held
    }
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        inside = list(ast.walk(function))
        names = {
            target.id
            for node in inside
            if isinstance(node, ast.Assign) and _names(node.value)
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        found |= {
            node.lineno
            for node in inside
            if isinstance(node, ast.Name) and node.id in names and node not in held
        }
    return sorted(found)


def test_every_connection_through_multiwriter_is_opened_in_its_lock() -> None:
    """BAK-04: only `database.uri()` names multiwriter's VFS, and only in `opening()`."""
    sources = {str(path.relative_to(ROOT)): path.read_text(encoding="utf-8") for path in _sources()}
    naming = [name for name, source in sources.items() if "vfs=multiwriter" in source]
    assert naming == ["variants/reef/src/app/platform/database.py"]
    found = [
        f"{name}:{line}" for name, source in sources.items() for line in _past_the_lock(source)
    ]
    assert found == []


def test_the_lock_check_finds_a_connection_past_it() -> None:
    source = (
        "def reading(path):\n"
        "    with database_engine.opening(path):\n"
        "        connect(uri(path, created=True))\n"
        "        name = uri(path, created=True)\n"
        "        connect(name)\n"
        "    return connect(name)\n"
        "def other(name):\n"
        "    connect(name)\n"
        "connect(uri(path, created=True))\n"
        "with closing(connect(database.uri(path, created=True))):\n"
        "    pass\n"
    )
    assert _past_the_lock(source) == [6, 9, 10]


# aquarium:end variant reef
