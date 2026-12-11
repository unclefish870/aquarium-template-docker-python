"""No cache pickles, and every kind of data has its one cache (SEC-04, DAT-18).

The directory of DAT-18 is `DIRECTORY` and `RACK` below: what goes to Halo 1, the blade cache,
by the version that keeps it current and the start of its key, and which files reach Halo 2, the
rack cache. A new kind of data gets its row here first; one of the project's modules, in
tests/support/project_stores.py (QUA-14).

diskcache unpickles in four methods of its `Disk`; the program's `SafeJSONDisk` replaces all four
without calling them. These tests read the installed diskcache, so that an update that unpickles
somewhere else stops the gates, and they keep every other `Disk` and every write that could give
up on a lock out of the program. The process's own cache is cachetools with JSON values
(platform/cache_blade.py): Django's LocMemCache, which pickles, never comes back, and a value is
built through `get_or_compute`, never `get_or_set`, which builds it in every thread at once.
"""

import ast
from pathlib import Path

import diskcache

from blocks import ROOT
from project_stores import PROJECT_CACHES, PROJECT_RACK

_UNPICKLING = {"put", "get", "store", "fetch"}
_PLATFORM = ROOT / "src" / "app" / "platform"
_OWN = {"cache_disk.py", "cache_shards.py", "cache_backend.py"}
# The methods of diskcache's `Cache` that read or write; each call in the program waits on a lock.
_OPERATIONS = {"get", "set", "add", "incr", "decr", "delete", "touch", "clear", "pop"}


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _owners(tree: ast.Module) -> dict[ast.AST, str]:
    """The function around every node, with its class: `Disk.get`, `""` outside any."""
    owners: dict[ast.AST, str] = {}
    for node in ast.walk(tree):  # parents before their children
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                outer = node.name if isinstance(node, ast.ClassDef) else owners.get(node, "")
                owners[child] = f"{outer}.{child.name}".lstrip(".")
            else:
                owners[child] = owners.get(node, "")
    return owners


def _pickle_uses(path: Path) -> set[tuple[str, str, str]]:
    tree = _tree(path)
    owners = _owners(tree)
    return {
        (path.name, owners.get(node, ""), node.attr)
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id in {"pickle", "pickletools"}
    }


def test_diskcache_unpickles_only_in_the_methods_safe_json_disk_replaces() -> None:
    package = Path(diskcache.__file__).parent
    found = set().union(*(_pickle_uses(path) for path in sorted(package.glob("*.py"))))
    unpickling = {(name, where) for name, where, _ in found}
    allowed = {("core.py", f"Disk.{name}") for name in _UNPICKLING}
    # Outside any function only the default protocol in DEFAULT_SETTINGS, which nothing reads here.
    outside = {attribute for _, where, attribute in found if where == ""}
    assert outside == {"HIGHEST_PROTOCOL"}
    assert unpickling - {("core.py", "")} <= allowed, sorted(unpickling - allowed)
    assert ("core.py", "Disk.get") in unpickling  # still where this test looks for it


def _calls_diskcache_s(node: ast.AST) -> bool:
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return node.func.id == "super"
    return isinstance(node, ast.Attribute) and ast.unparse(node.value) == "Disk"


def test_safe_json_disk_replaces_all_four_and_never_calls_diskcache_s() -> None:
    tree = _tree(_PLATFORM / "cache_disk.py")
    (disk,) = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SafeJSONDisk"]
    methods = {n.name: n for n in disk.body if isinstance(n, ast.FunctionDef)}
    assert set(methods) >= _UNPICKLING
    for name in _UNPICKLING:
        assert not any(_calls_diskcache_s(n) for n in ast.walk(methods[name])), name


def _imported(node: ast.AST) -> list[str]:
    if isinstance(node, ast.ImportFrom):
        return [node.module or ""]
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    return []


def test_diskcache_is_used_only_by_the_rack_cache_and_only_with_safe_json_disk() -> None:
    outside = []
    disks = []
    for path in sorted((ROOT / "src").rglob("*.py")):
        own = path.parent == _PLATFORM and path.name in _OWN
        for node in ast.walk(_tree(path)):
            if not own and any(m.split(".")[0] == "diskcache" for m in _imported(node)):
                outside.append(str(path.relative_to(ROOT)))
            if isinstance(node, ast.keyword) and node.arg == "disk":
                disks.append(ast.unparse(node.value))
            if isinstance(node, ast.alias) and node.name in {"JSONDisk", "FanoutCache"}:
                outside.append(f"{path.relative_to(ROOT)}: {node.name}")
    assert outside == []
    assert disks == ["SafeJSONDisk"]


def _waits(call: ast.Call) -> bool:
    retry = [keyword for keyword in call.keywords if keyword.arg == "retry"]
    return bool(retry) and isinstance(retry[0].value, ast.Constant) and retry[0].value.value is True


def test_every_cache_operation_waits_on_a_lock() -> None:
    """`retry=True`: diskcache's `FanoutCache` would drop a write or miss a read on a lock."""
    missing = [
        f"{name}:{node.lineno} {ast.unparse(node)}"
        for name in sorted(_OWN)
        for node in ast.walk(_tree(_PLATFORM / name))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in _OPERATIONS
        and ast.unparse(node.func.value) == "shard"
        and not _waits(node)
    ]
    assert missing == []


_PICKLERS = {"pickle", "pickletools", "copyreg", "marshal", "shelve", "dill", "cloudpickle"}


def test_the_process_s_cache_is_cachetools_with_json_and_never_pickles() -> None:
    files = sorted((ROOT / "src").rglob("*.py"))
    sources = {path: path.read_text(encoding="utf-8") for path in files}
    locmem = [str(p.relative_to(ROOT)) for p, text in sources.items() if "backends.locmem" in text]
    assert locmem == []
    cachetools = []
    for path, text in sources.items():
        for node in ast.walk(ast.parse(text)):
            if any(m.split(".")[0] == "cachetools" for m in _imported(node)):
                cachetools.append(path.name)
            if any(m.startswith("diskcache.recipes") for m in _imported(node)):
                cachetools.append(f"{path.name}: diskcache.recipes")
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
    (None, "cache_entries:"): "what the rack cache holds, for the status",
    **PROJECT_CACHES,  # the project's modules (tests/support/project_stores.py, QUA-14)
}
# Halo 2, the rack cache: the files that reach it -> what they keep there. The cache's own files
# (`_OWN`) are its code, not its users.
RACK = {
    "src/app/platform/sessions.py": "the sessions",
    "src/app/platform/call_limit.py": "the counts of the API calls",
    # aquarium:begin block external-access
    "src/app/entrypoints/web/outside/clients.py": "the registrations of MCP clients",
    # aquarium:end block external-access
    **PROJECT_RACK,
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


def _reaches_the_rack(tree: ast.Module) -> bool:
    """Whether a source uses Django's cache `default` or the rack cache's own functions."""
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Subscript)
            and ast.unparse(node.value) == "caches"
            and ast.unparse(node.slice).split(".")[-1] != "BLADE"
        ):
            return True
        if isinstance(node, ast.ImportFrom) and node.module == "app.platform.cache_backend":
            return True
    return False


def _sources() -> dict[str, ast.Module]:
    return {
        str(path.relative_to(ROOT)): _tree(path)
        for path in sorted((ROOT / "src").rglob("*.py"))
        if not (path.parent == _PLATFORM and path.name in _OWN)
    }


def test_every_key_of_the_blade_cache_has_its_row_in_the_directory() -> None:
    found = {
        (name, key)
        for name, tree in _sources().items()
        if name != _GENERIC
        for key in _blade_keys(tree)
    }
    assert sorted((n, k) for n, k in found if k not in DIRECTORY) == []
    assert sorted(set(DIRECTORY) - {key for _, key in found}) == []  # no row without its code


def test_only_the_files_of_the_directory_reach_the_rack_cache() -> None:
    found = {name for name, tree in _sources().items() if _reaches_the_rack(tree)}
    assert found == set(RACK)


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
    assert _reaches_the_rack(ast.parse("caches['default'].get(k)"))
    assert _reaches_the_rack(ast.parse("caches[settings.SESSION_CACHE_ALIAS].get(k)"))
    assert _reaches_the_rack(ast.parse("from app.platform.cache_backend import counted"))
    assert not _reaches_the_rack(ast.parse("caches[versions.BLADE].clear()"))


def test_values_are_built_once_through_get_or_compute_never_get_or_set() -> None:
    found = [
        f"{path.relative_to(ROOT)}:{node.lineno}"
        for path in sorted((ROOT / "src").rglob("*.py"))
        for node in ast.walk(_tree(path))
        if isinstance(node, ast.Attribute) and node.attr in {"get_or_set", "aget_or_set"}
    ]
    assert found == []
