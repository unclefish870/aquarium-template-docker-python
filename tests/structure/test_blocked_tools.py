"""No blocked tool is used (STK-07): config/build/blocked.toml against what the program uses.

The Python imports in `src/`, `scripts/` and `tests/`, the packages of `frontend/package.json`, the
import paths of the interface's sources and the attributes in its components and in the Django
templates. A hit names the reason and what the package uses instead.
"""

import ast
import json
import re
import tomllib
from fnmatch import fnmatchcase

# Any (QUA-02): TOML as tomllib reads it.
from typing import Any

# reads the texts of the repository, or starts a program that may (QUA-14)
import pytest

from blocks import ROOT, files, placed, text

pytestmark = pytest.mark.texts

BLOCKED: list[dict[str, Any]] = tomllib.loads(
    (ROOT / "config" / "build" / "blocked.toml").read_text(encoding="utf-8")
)["blocked"]
STACK = ROOT / ".agents" / "skills" / "aquarium-stack" / "references" / "rules-stack.md"
KINDS = ("python", "npm", "imports", "text")
_SOURCES = (".ts", ".vue", ".scss")
# An import path in TypeScript, Vue and Sass, after `from`, `import`, `import(`, `@use`, `@forward`.
_IMPORT = re.compile(
    r"""(?:\bfrom|\bimport\(?|@use|@forward|@import)\s*["'](?:pkg:)?([^"']+)["']"""
)


def _hit(entry: dict[str, Any], what: str) -> str:
    return f"{what}: {entry['reason']}; instead: {entry['instead']}"


# The bridges of STK-06 are the only files allowed to import `requests` or classic `httpx`.
_OUTGOING_BRIDGES: dict[str, set[str]] = {
    "src/app/platform/outgoing_requests.py": {"requests"},
    "tests/unit/platform/test_outgoing_requests.py": {"requests"},
    "src/app/platform/outgoing_httpx.py": {"httpx"},
    "tests/unit/platform/test_outgoing_httpx.py": {"httpx"},
}


def python_hits(name: str, source: str) -> list[str]:
    """The blocked modules a Python file imports."""
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module.split(".")[0])
    allowed = _OUTGOING_BRIDGES.get(name, set())
    return [
        _hit(entry, f"{name} imports {module}")
        for entry in BLOCKED
        for module in sorted((modules - allowed) & set(entry.get("python", [])))
    ]


def npm_hits(packages: list[str]) -> list[str]:
    """The blocked packages among those of package.json."""
    return [
        _hit(entry, f"frontend/package.json has {package}")
        for entry in BLOCKED
        for package in packages
        if any(fnmatchcase(package, pattern) for pattern in entry.get("npm", []))
    ]


def _begins(path: str, start: str) -> bool:
    """Whether the path is `start` or leads into it: `bootstrap/js`, not `bootstrap-vue-next`."""
    return path == start or (path.startswith(start) and path[len(start)] in "/.")


def source_hits(name: str, source: str, *, imports: bool = True) -> list[str]:
    """The blocked import paths and attributes in a source of the interface or a Django template."""
    paths = _IMPORT.findall(source) if imports else []
    hits = [
        _hit(entry, f"{name} imports {path}")
        for entry in BLOCKED
        for path in paths
        if any(_begins(path, start) for start in entry.get("imports", []))
    ]
    words = set(re.findall(r"[\w-]+", source))
    return hits + [
        _hit(entry, f"{name} uses {word}")
        for entry in BLOCKED
        for word in sorted(words & set(entry.get("text", [])))
    ]


def test_every_entry_names_its_reason_what_to_use_instead_and_how_it_shows() -> None:
    table = STACK.read_text(encoding="utf-8").split("\n## STK-07 ")[1].split("\n**Why.**")[0]
    reasons = {
        line.split("|")[1].strip()
        for line in table.splitlines()
        if line.startswith("| ") and not line.startswith(("| Reason", "| ---"))
    }
    assert len(reasons) > 1
    for entry in BLOCKED:
        assert entry["reason"] in reasons, entry
        assert entry["instead"].strip(), entry
        assert set(entry) <= {"reason", "instead", *KINDS}, entry
        assert any(entry.get(kind) for kind in KINDS), entry
    assert {entry["reason"] for entry in BLOCKED} == reasons


def test_no_python_file_imports_a_blocked_module() -> None:
    hits = [
        hit
        for name in files()
        if placed(name).startswith(("src/", "scripts/", "tests/")) and name.endswith(".py")
        for hit in python_hits(name, text(name) or "")
    ]
    assert hits == []


def test_no_blocked_package_is_in_package_json() -> None:
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    assert npm_hits([*package["dependencies"], *package["devDependencies"]]) == []


def test_no_source_of_the_interface_uses_a_blocked_part_or_attribute() -> None:
    hits = [
        hit
        for name in files()
        if name.startswith(("frontend/src/", "frontend/build/")) and name.endswith(_SOURCES)
        for hit in source_hits(name, text(name) or "")
    ]
    assert hits == []


def test_no_django_template_uses_a_blocked_attribute() -> None:
    hits = [
        hit
        for name in files()
        if placed(name).startswith("src/")
        and "/templates/" in name
        and name.endswith((".html", ".txt"))
        for hit in source_hits(name, text(name) or "", imports=False)
    ]
    assert hits == []


def test_the_check_finds_each_kind_and_leaves_the_packages_tools_alone() -> None:
    assert len(python_hits("a.py", "import celery.app\nfrom rest_framework import views\n")) == 2
    assert python_hits("a.py", "from . import schedule\nimport django.tasks\n") == []
    assert len(npm_hits(["axios", "@tailwindcss/vite", "bootstrap"])) == 3
    assert npm_hits(["bootstrap-vue-next", "@formkit/auto-animate", "@tabler/core"]) == []
    blocked = (
        'import "@tabler/core/dist/js/tabler.min.js";\n'
        'import { createPopper } from "@popperjs/core";\n'
        '@use "pkg:@tabler/core/scss/tabler-vendors";\n'
        'const lazy = import("bootstrap/js/dist/modal");\n'
        '<div data-bs-toggle="modal" data-bs-theme-primary="blue"></div>\n'
    )
    assert len(source_hits("a.vue", blocked)) == 6
    allowed = (
        'import { BButton } from "bootstrap-vue-next";\n'
        '@forward "pkg:@tabler/core/scss/helpers/index";\n'
        '<html data-bs-theme="dark"></html>\n'
    )
    assert source_hits("a.vue", allowed) == []
    assert "instead: Django under Granian" in python_hits("a.py", "import flask\n")[0]


# aquarium:begin block external-access
def lock_packages(lock: str) -> set[str]:
    """The names of the packages in a uv.lock."""
    return {package["name"] for package in tomllib.loads(lock)["package"]}


def test_uvicorn_stays_out_of_the_lock() -> None:
    """The MCP SDK requires Uvicorn; an override in pyproject.toml keeps it out (STK-07, MCP-05)."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "uvicorn; sys_platform == 'never'" in project["tool"]["uv"]["override-dependencies"]
    assert "uvicorn" not in lock_packages((ROOT / "uv.lock").read_text(encoding="utf-8"))


# aquarium:end block external-access
