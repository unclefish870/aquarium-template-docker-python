"""Working data only through the file gateway, also for reading (DAT-01).

Reading is legitimate almost everywhere (configuration, /app/reference, /proc), so the check
starts at the source of the paths instead of at every `open()`: the folders of working data,
`AppPaths.data`, `.backups` and `.external`, and `settings.external_paths`, are read only where
the program is wired and in the file gateway, and no other code names a path below `/data`. Whatever
else needs working data gets it from a port whose adapter goes through the gateway.
"""

import ast

from blocks import ROOT

# Where the folders of working data may be read, and why.
ALLOWED = {
    "src/app/bootstrap.py": "the wiring: hands the folders to the file gateway and its users",
    "src/app/wiring.py": "the project's wiring: hands the folders to its modules' file stores",
    "src/app/platform/gateways/file_gateway/__init__.py": "the file gateway: its areas",
    "src/app/kernel/paths.py": "the definition of the paths",
    # Only the volume's free space and whether it can be written, through VolumeProbe; no file.
    "src/app/modules/system/application/use_cases/show_status.py": "the volume figures of status",
}
# Functions elsewhere that may, by module, and why.
ALLOWED_FUNCTIONS = {
    ("src/app/entrypoints/web/serve.py", "paths_variable"): "hands the paths to the children",
    # The fixed folder .work/ for intermediate data beside the data folders (DAT-08).
    ("src/app/platform/scratch.py", "places"): "the third place of large intermediate data",
}
_PATH_FIELDS = {"data", "backups", "external"}
_DATA = "/data"


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _function(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str | None:
    while node in parents:
        node = parents[node]
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            return node.name
    return None


def _owner(value: ast.expr) -> str:
    """The name the attribute is read from: `paths` of `app.paths`, `_paths` of `self._paths`."""
    if isinstance(value, ast.Name):
        return value.id
    return value.attr if isinstance(value, ast.Attribute) else ""


def _docstrings(tree: ast.AST) -> set[ast.AST]:
    found: set[ast.AST] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr):
            found.add(body[0].value)
    return found


def uses(source: str) -> list[tuple[int, str | None, str]]:
    """Each read of a folder of working data and each `/data` path: line, function, what."""
    tree = ast.parse(source)
    parents, docstrings = _parents(tree), _docstrings(tree)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and (
            node.attr == "external_paths"
            or (node.attr in _PATH_FIELDS and _owner(node.value).endswith("paths"))
        ):
            found.append((node.lineno, _function(node, parents), node.attr))
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and (node.value == _DATA or node.value.startswith(_DATA + "/"))
            and node not in docstrings
        ):
            found.append((node.lineno, _function(node, parents), node.value))
    return sorted(found, key=lambda use: use[0])


def test_working_data_is_reached_only_through_the_file_gateway() -> None:
    found = []
    for path in sorted((ROOT / "src").rglob("*.py")):
        name = path.relative_to(ROOT).as_posix()
        if name in ALLOWED or name.startswith("src/app/platform/gateways/file_gateway/"):
            continue
        found += [
            f"{name}:{line}: {what}"
            for line, function, what in uses(path.read_text(encoding="utf-8"))
            if (name, function) not in ALLOWED_FUNCTIONS
        ]
    assert found == []


def test_every_allowed_place_exists() -> None:
    names = [*ALLOWED, *(name for name, _ in ALLOWED_FUNCTIONS)]
    assert [name for name in names if not (ROOT / name).is_file()] == []


def test_the_check_finds_each_way_to_working_data() -> None:
    source = "\n".join(
        [
            "def count(app):",
            "    return list(app.paths.backups.glob('*'))",
            "def read(self):",
            "    return (self._paths.data / 'files').read_text()",
            "def mounts(settings):",
            "    return settings.external_paths",
            "def fixed():",
            "    return open('/data/files/x')",
            "def other(paths, report):",
            "    return report.data, paths.config, '/database', paths.external",
        ]
    )
    assert uses(source) == [
        (2, "count", "backups"),
        (4, "read", "data"),
        (6, "mounts", "external_paths"),
        (8, "fixed", "/data/files/x"),
        (10, "other", "external"),
    ]


def test_a_docstring_may_name_the_data_volume() -> None:
    assert uses('def f():\n    """/data holds the working data."""\n    return 1\n') == []
