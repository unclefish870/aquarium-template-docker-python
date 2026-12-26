"""The rack cache never pickles, waits on its locks and knows its users (DAT-18, SEC-04).

diskcache unpickles in four methods of its `Disk`; the program's `SafeJSONDisk` replaces all four
without calling them. These tests read the installed diskcache, so that an update that unpickles
somewhere else stops the gates, and they keep every other `Disk` and every write that could give
up on a lock out of the program. `RACK` below names the files that reach Halo 2, the rack cache; a
new one gets its row here first, one of the project's modules in tests/support/project_stores.py
(QUA-14). What goes to Halo 1 is in test_cache.py.
"""

import ast
from pathlib import Path

import diskcache

from blocks import ROOT, sources
from project_stores import PROJECT_RACK

_UNPICKLING = {"put", "get", "store", "fetch"}
_PLATFORM = ROOT / "src" / "app" / "platform"
_OWN = {"cache_disk.py", "cache_shards.py", "cache_backend.py"}
# The methods of diskcache's `Cache` that read or write; each call in the program waits on a lock.
_OPERATIONS = {"get", "set", "add", "incr", "decr", "delete", "touch", "clear", "pop"}
# How the program reaches the cache: Django's settings name it, `counted` counts in it.
_WAY = {"django_setup.py", "counting.py"}
_WAYS = {"app.platform.cache_backend", "app.platform.counting"}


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
    for path in sources():
        own = path.parent == _PLATFORM and path.name in _OWN
        for node in ast.walk(_tree(path)):
            if not own and any(m.split(".")[0] == "diskcache" for m in _imported(node)):
                outside.append(str(path.relative_to(ROOT)))
            if any(m.startswith("diskcache.recipes") for m in _imported(node)):  # they pickle
                outside.append(f"{path.relative_to(ROOT)}: diskcache.recipes")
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


# The files that reach the rack cache -> what they keep there. The cache's own files (`_OWN`) are
# its code, the settings of Django and the counting the way to it (`_WAY`): no users.
RACK = {
    "src/app/platform/sessions.py": "the sessions",
    "src/app/platform/call_limit.py": "the counts of the API calls",
    # aquarium:begin block external-access
    "src/app/entrypoints/web/outside/clients.py": "the registrations of MCP clients",
    # aquarium:end block external-access
    **PROJECT_RACK,
}


def _reaches_the_rack(tree: ast.Module) -> bool:
    """Whether a source uses Django's cache `default`, the shared counts or the cache's own code."""
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Subscript)
            and ast.unparse(node.value) == "caches"
            and ast.unparse(node.slice).split(".")[-1] != "BLADE"
        ):
            return True
        if isinstance(node, ast.ImportFrom) and node.module in _WAYS:
            return True
    return False


def test_only_the_files_of_the_directory_reach_the_rack_cache() -> None:
    found = {
        str(path.relative_to(ROOT))
        for path in sources()
        if not (path.parent == _PLATFORM and path.name in {*_OWN, *_WAY})
        and _reaches_the_rack(_tree(path))
    }
    assert found == set(RACK)


def test_the_check_of_the_directory_finds_each_way_to_the_cache() -> None:
    assert _reaches_the_rack(ast.parse("caches['default'].get(k)"))
    assert _reaches_the_rack(ast.parse("caches[settings.SESSION_CACHE_ALIAS].get(k)"))
    assert _reaches_the_rack(ast.parse("from app.platform.counting import counted"))
    assert not _reaches_the_rack(ast.parse("caches[versions.BLADE].clear()"))
