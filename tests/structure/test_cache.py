"""No cache pickles, and every kind of data has its one cache (SEC-04, DAT-18).

The directory of DAT-18 is `DIRECTORY` below: what goes to Halo 1, the blade cache, by the version
that keeps it current and the start of its key. A new kind of data gets its row here first; one of
the project's modules, in tests/support/project_stores.py (QUA-14).

The process's own cache is cachetools with JSON values (platform/cache_blade.py): Django's
LocMemCache, which pickles, never comes back, and a value is built through `get_or_compute`, never
`get_or_set`, which builds it in every thread at once.
"""

import ast
from pathlib import Path

from blocks import ROOT, sources
from project_stores import PROJECT_CACHES

_PLATFORM = ROOT / "src" / "app" / "platform"


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _imported(node: ast.AST) -> list[str]:
    if isinstance(node, ast.ImportFrom):
        return [node.module or ""]
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    return []


_PICKLERS = {"pickle", "pickletools", "copyreg", "marshal", "shelve", "dill", "cloudpickle"}


def test_the_process_s_cache_is_cachetools_with_json_and_never_pickles() -> None:
    texts = {path: path.read_text(encoding="utf-8") for path in sources()}
    locmem = [str(p.relative_to(ROOT)) for p, text in texts.items() if "backends.locmem" in text]
    assert locmem == []
    cachetools = []
    for path, text in texts.items():
        for node in ast.walk(ast.parse(text)):
            if any(m.split(".")[0] == "cachetools" for m in _imported(node)):
                cachetools.append(path.name)
    assert sorted(set(cachetools)) == ["cache_blade.py"]
    local = _tree(_PLATFORM / "cache_blade.py")
    imported = {m.split(".")[0] for node in ast.walk(local) for m in _imported(node)}
    assert not imported & _PICKLERS


# The directory of the caches (DAT-18): every kind of data has exactly one cache, fixed in the code.
# Halo 1, the blade cache: (the version that keeps it current, or `None`, the start of its key) ->
# what it holds; `cached(<kind>, <key>, ...)` and `blade().get_or_compute(<key>, ...)` give it.
DIRECTORY = {
    ("settings", "stored"): "the stored settings",
    ("accounts", "account:"): "an account by its ID",
    ("accounts", "active:"): "an active account by its name",  # aquarium:block external-access
    ("accounts", "role:"): "the role of an account",
    ("accounts", "rights:"): "the commands of a role",  # aquarium:block external-access
    (None, "openapi:"): "the OpenAPI document per language and base",
    # aquarium:begin part rack-cache
    (None, "cache_entries:"): "what the rack cache holds, for the status",
    # aquarium:end part rack-cache
    **PROJECT_CACHES,  # the project's modules (tests/support/project_stores.py, QUA-14)
}
# The generic way to Halo 1, which names no kind of data itself.
_GENERIC = "src/app/platform/versions.py"


def _key_start(node: ast.expr, scope: ast.AST) -> str | None:
    """The fixed start of a key: a text as it is, an f-string up to its first `:`."""
    if isinstance(node, ast.Name):  # `key = f"..."` before the call, in the same function
        assigned = [
            n.value
            for n in ast.walk(scope)
            if isinstance(n, ast.Assign)
            and [ast.unparse(t) for t in n.targets] == [node.id]
            and isinstance(n.value, ast.Constant | ast.JoinedStr)
        ]
        return _key_start(assigned[0], scope) if len(assigned) == 1 else None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr) and node.values:
        first = node.values[0]
        if isinstance(first, ast.Constant) and ":" in str(first.value):
            return str(first.value).split(":", 1)[0] + ":"
    return None


def _kind(node: ast.expr) -> str:
    name = node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "?")
    return str(name).lower()


def _blade_keys(tree: ast.Module) -> list[tuple[str | None, str | None]]:
    """Every (kind, start of the key) a source gives the blade cache."""
    found: list[tuple[str | None, str | None]] = []
    scopes: list[ast.AST] = [
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
    ]
    for scope in scopes or [tree]:
        for node in ast.walk(scope):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            name = ast.unparse(node.func)
            if name.split(".")[-1] == "cached" and len(node.args) >= 2:  # its kind and its key
                found.append((_kind(node.args[0]), _key_start(node.args[1], scope)))
            elif name == "blade().get_or_compute":
                found.append((None, _key_start(node.args[0], scope)))
    return sorted(set(found), key=str)


def _sources() -> dict[str, ast.Module]:
    return {str(path.relative_to(ROOT)): _tree(path) for path in sources()}


def test_every_key_of_the_blade_cache_has_its_row_in_the_directory() -> None:
    found = {
        (name, key)
        for name, tree in _sources().items()
        if name != _GENERIC
        for key in _blade_keys(tree)
    }
    assert sorted((n, k) for n, k in found if k not in DIRECTORY) == []
    assert sorted(set(DIRECTORY) - {key for _, key in found}) == []  # no row without its code


def test_the_directory_checks_find_each_form() -> None:
    source = ast.parse(
        "def a():\n"
        "    cached(ACCOUNTS, f'account:{x}', read)\n"
        "    versions.cached(versions.SETTINGS, 'stored', read)\n"
        "def b():\n"
        "    key = f'openapi:{language}'\n"
        "    blade().get_or_compute(key, build, None)\n"
        "def c():\n"
        "    blade().get_or_compute(made(), build, None)\n"
    )
    assert _blade_keys(source) == sorted(
        {("accounts", "account:"), ("settings", "stored"), (None, "openapi:"), (None, None)},
        key=str,
    )


def test_values_are_built_once_through_get_or_compute_never_get_or_set() -> None:
    found = [
        f"{path.relative_to(ROOT)}:{node.lineno}"
        for path in sources()
        for node in ast.walk(_tree(path))
        if isinstance(node, ast.Attribute) and node.attr in {"get_or_set", "aget_or_set"}
    ]
    assert found == []
