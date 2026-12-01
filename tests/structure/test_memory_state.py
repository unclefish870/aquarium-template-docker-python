"""No shared mutable state in a process's memory (ARC-01, QUA-13).

The program runs in several processes; what must hold for all users lives in the database. In
`entrypoints/` and `modules/` a module-level name may be changed at run time only when it is listed
below with its reason: a cache of data that can be read again, or the wiring of one process.
"""

import ast
from pathlib import Path

from conftest import ROOT

# Module-level names that are changed at run time, by file, with the reason.
ALLOWED = {
    ("src/app/entrypoints/watcher.py", "_UNENDED"): (
        "probe processes of this watcher that outlived their close, kept until the kernel ends "
        "them, so that none is dropped while it runs; nothing about users or data"
    ),
    ("src/app/entrypoints/web/startup.py", "_KEYED"): (
        "the database files for which the secret key was handed to Django's settings in this "
        "process, like the settings themselves"
    ),
    ("src/app/entrypoints/web/tasks.py", "_queue"): (
        "the queue of the one program Django was set up for in this process, like Django's "
        "settings; nothing about users or jobs is kept in it"
    ),
}

_MUTATING = frozenset(
    {
        "append", "extend", "insert", "remove", "pop", "popitem", "clear", "update",
        "setdefault", "add", "discard", "appendleft", "extendleft", "sort", "reverse",
    }
)  # fmt: skip


def _module_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else []
        if isinstance(node, ast.AnnAssign):
            targets = [node.target]
        names |= {t.id for t in targets if isinstance(t, ast.Name)}
    return names


def _changed(tree: ast.Module, names: set[str]) -> set[str]:
    """The module-level names that a function changes."""
    found: set[str] = set()
    functions = (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef))
    for function in functions:
        own = _locals(function)
        for node in ast.walk(function):
            found |= _names_changed(node, names - own)
            if isinstance(node, ast.Global):
                found |= set(node.names) & names
    return found


def _names_changed(node: ast.AST, names: set[str]) -> set[str]:
    """The names a statement or call changes in place: `x[k] = v`, `x.a = v`, `x.append(v)`."""
    targets: list[ast.expr] = []
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, ast.AugAssign | ast.AnnAssign):
        targets = [node.target]
    bases = [t.value for t in targets if isinstance(t, ast.Subscript | ast.Attribute)]
    call = isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    if call and node.func.attr in _MUTATING:  # type: ignore[attr-defined]  # `call` checked that it is an `ast.Attribute`
        bases.append(node.func.value)  # type: ignore[attr-defined]  # `call` checked that it is an `ast.Attribute`
    return {b.id for b in bases if isinstance(b, ast.Name) and b.id in names}


def _locals(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """The names a function has of its own, which hide the module's."""
    own = {a.arg for a in (*function.args.args, *function.args.kwonlyargs)}
    for node in ast.walk(function):
        if isinstance(node, ast.Assign):
            own |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        elif isinstance(node, ast.AnnAssign | ast.For) and isinstance(node.target, ast.Name):
            own.add(node.target.id)
    return own


def test_no_module_level_state_is_changed_at_run_time() -> None:
    paths = [p for f in ("entrypoints", "modules") for p in (ROOT / "src/app" / f).rglob("*.py")]
    found = []
    for path in sorted(paths):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        relative = str(path.relative_to(ROOT))
        changed = _changed(tree, _module_names(tree))
        found += [f"{relative}: {n}" for n in sorted(changed) if (relative, n) not in ALLOWED]
    assert found == [], "module-level state changed at run time (ARC-01): " + ", ".join(found)


def test_every_allowed_name_still_exists_and_is_changed() -> None:
    for (relative, name), reason in ALLOWED.items():
        tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
        assert name in _changed(tree, _module_names(tree)), f"{relative}: {name} ({reason})"


def test_the_check_finds_each_kind_of_change(tmp_path: Path) -> None:
    source = """
seen = []
cache = {}
count = 0
table = {"a": 1}

def remember(item):
    seen.append(item)

def store(key, value):
    cache[key] = value

def bump():
    global count
    count += 1

def read(key):
    table = {}
    table.update(x=1)
    return table.get(key)
"""
    tree = ast.parse(source)
    assert _changed(tree, _module_names(tree)) == {"seen", "cache", "count"}
    assert tmp_path.exists()
