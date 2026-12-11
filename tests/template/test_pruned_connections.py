"""Without the block `external-connections` the program calls nothing outside (QUA-13, UI-20).

`external-access` requires the block, so a program without it has neither (BLK-02): the copy is
the template without both, and without `example`, as every project. The first test builds it as
scripts/prune would, checks the lock file and the imports (`httpx2` stays, as the steward sends
every request with it to the program's own workers over their Unix sockets, DAT-11; in the copy
nothing else imports it), then runs the copy's unit and structural tests and the checks below
with `AQUARIUM_PRUNED=external-connections`.

The checks below run twice: in the template they find every part of the block, in the copy none
of it. No one way out, no tables of connections and webhooks, no commands, no worker round of the
webhooks, no page "Connections". A program with the block but without `external-access` is the
copy of tests/template/test_pruned_outside.py.
"""

import ast
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from app.catalog.commands import COMMANDS
from app.entrypoints.web.site import WebParts
from blocks import BLOCKS, ROOT, check_statically, leaving, pruned, with_dependents
from web_client import WebFactory

BLOCK = "external-connections"
PRUNED = os.environ.get("AQUARIUM_PRUNED") == BLOCK
WITH = not PRUNED
# The cores of the copy's tests: four heavy tests run at a time (scripts/gates).
_SHARE = max(1, (os.cpu_count() or 4) // 4)
# What `httpx2` pulls in; the core keeps it for the steward, which sends to its own workers.
HTTP = {"httpx2", "httpcore2", "h11", "truststore"}
# The one module of the core that imports it (tests/structure/test_data_worlds.py).
STEWARD = "src/app/entrypoints/web/steward.py"


def _reach(graph: dict[str, set[str]], roots: set[str]) -> set[str]:
    seen: set[str] = set()
    waiting = list(roots)
    while waiting:
        name = waiting.pop()
        if name not in seen and name in graph:
            seen.add(name)
            waiting += graph[name]
    return seen


# A commit's hooks get `GIT_INDEX_FILE` of the template; the copy keeps its own index.
_WITHOUT_GIT = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}


def _run(command: list[str], cwd: Path, **env: str) -> None:
    done = subprocess.run(  # noqa: S603 - the dev container's own programs, a list without shell
        command, cwd=cwd, capture_output=True, text=True, check=False, env={**_WITHOUT_GIT, **env}
    )
    assert done.returncode == 0, (
        f"{' '.join(command)}:\n{done.stdout[-6000:]}\n{done.stderr[-3000:]}"
    )


@pytest.mark.heavy  # a copy of the repository with its own run of the unit and structural tests
@pytest.mark.deep  # the template's own matrix: only at the depth thorough (QUA-14)
# Beyond the copy's own limit of a test (300 s), so that a test of the copy that hangs is reported
# by name, and room for the copy's run on a machine busy with the other heavy tests.
@pytest.mark.timeout(900)
@pytest.mark.skipif(PRUNED, reason="runs in the template, not in its own copy")
@pytest.mark.skipif(
    not (ROOT / "frontend" / "node_modules").is_dir(), reason="needs the dev container"
)
def test_a_program_without_the_block_calls_nothing_outside(tmp_path: Path) -> None:
    gone = with_dependents({BLOCK, "example"})
    assert "external-access" in gone  # it requires the block
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    graph = {p["name"]: {d["name"] for d in p.get("dependencies", [])} for p in lock["package"]}
    project = next(
        p for p in lock["package"] if "editable" in p["source"] or "virtual" in p["source"]
    )
    direct = {d["name"] for d in project.get("dependencies", [])}
    left = _reach(graph, direct - leaving(gone, "requirements"))
    assert left >= HTTP  # the steward's
    assert set(BLOCKS["block"][BLOCK].get("requirements", [])) <= leaving(gone, "requirements")

    root = pruned(tmp_path / "copy", gone)
    pins = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    runtime_pins = {pin.split("==")[0] for pin in pins["project"]["dependencies"]}
    dev_pins = {pin.split("==")[0] for pin in pins["dependency-groups"]["dev"]}
    assert "httpx2" in runtime_pins
    assert "requests" not in runtime_pins
    assert not ({"httpx", "httpcore"} & dev_pins)
    assert not (root / "src" / "app" / "platform" / "outgoing.py").exists()
    assert not (root / "src" / "app" / "platform" / "outgoing_requests.py").exists()
    assert not (root / "src" / "app" / "platform" / "outgoing_httpx.py").exists()
    importing = [
        path.relative_to(root).as_posix()
        for path in sorted((root / "src").rglob("*.py"))
        if "httpx2" in _imported(path)
    ]
    assert importing == [STEWARD]  # toward its own workers only: no way out
    (root / "src" / "app" / "entrypoints" / "web" / "static" / "build" / "vue").mkdir(parents=True)
    _run(["git", "init", "-q"], root)
    _run(
        [shutil.which("python") or "python", "scripts/generate_docs.py"],
        root,
        PYTHONPATH=f"{root / 'src'}:{root / 'scripts'}",
    )
    check_statically(root)
    _run(
        [
            shutil.which("pytest") or "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "-n",
            str(_SHARE),
            "-m",
            "not heavy and not serial",
            "tests/unit",
            "tests/structure",
            "tests/template/test_pruned_connections.py",
        ],
        root,
        AQUARIUM_PRUNED=BLOCK,
        PYTHONPATH=f"{root / 'src'}",  # the dev container's points at the template's sources
    )


def _imported(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_the_core_database_has_the_tables_of_connections_only_with_the_block(
    web: WebFactory,
) -> None:
    from django.db import connection  # noqa: PLC0415 - Django set up by `web`

    web()
    tables = set(connection.introspection.table_names())
    own = {"connection", "webhook", "webhook_delivery"}
    assert (own <= tables) is WITH
    assert bool(own & tables) is WITH


def test_the_commands_the_worker_and_the_one_way_are_there_only_with_the_block() -> None:

    names = {command.key for command in COMMANDS}
    assert ({"dir_connection", "new_webhook"} <= names) is WITH
    assert ("deliver_webhooks" in WebParts.__dataclass_fields__) is WITH
    assert (ROOT / "src" / "app" / "platform" / "outgoing.py").exists() is WITH
    config = (ROOT / "config" / "backend" / "app_config.yaml").read_text(encoding="utf-8")
    assert ("\nconnections:" in config) is WITH
    reference = (ROOT / "docs" / "cli.md").read_text(encoding="utf-8")
    assert ("### `dir connection`" in reference) is WITH


def test_the_interface_has_the_page_only_with_the_block() -> None:
    router = (ROOT / "frontend" / "src" / "app" / "router.ts").read_text(encoding="utf-8")
    assert ('"/admin/connections"' in router) is WITH
