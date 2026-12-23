"""Without the block `external-access` nothing of it is left, and the rest stays green (QUA-13).

The first test builds the copy as scripts/prune leaves it without the block (and without
`example`, as every project): the files and marked lines gone, the keys of `package.json` the
block names, the generated documents written anew. It checks what pruning takes out of the lock
files, then runs the copy's unit and structural tests and the checks below with
`AQUARIUM_PRUNED=external-access`.

The checks below run twice: in the template they find every part of the block, in the copy none of
it. No OAuth table, no `/o/` address, no bearer door, no MCP (command, process, port, settings), no
pages for accesses and the API reference; the API answers only through the session.
"""

import inspect
import json
import os
import re
import shutil
import subprocess
import tomllib
from collections.abc import Iterable
from pathlib import Path

import pytest

from app.bootstrap import Bootstrap
from app.catalog.commands import COMMANDS
from blocks import ROOT, check_statically, leaving, pruned, with_dependents
from web_client import WebFactory

BLOCK = "external-access"
PRUNED = os.environ.get("AQUARIUM_PRUNED") == BLOCK
# The cores of the copy's tests: four heavy tests run at a time (scripts/gates).
_SHARE = max(1, (os.cpu_count() or 4) // 4)


def _reach(graph: dict[str, set[str]], roots: Iterable[str]) -> set[str]:
    """Every package the roots pull in, the roots included."""
    seen: set[str] = set()
    waiting = list(roots)
    while waiting:
        name = waiting.pop()
        if name not in seen and name in graph:
            seen.add(name)
            waiting += graph[name]
    return seen


def _python_packages(gone: set[str]) -> tuple[set[str], set[str]]:
    """The runtime packages of uv.lock with all blocks, and without the `gone` ones."""
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    graph = {p["name"]: {d["name"] for d in p.get("dependencies", [])} for p in lock["package"]}
    project = next(
        p for p in lock["package"] if "editable" in p["source"] or "virtual" in p["source"]
    )
    direct = {d["name"] for d in project.get("dependencies", [])}
    return _reach(graph, direct), _reach(graph, direct - leaving(gone, "requirements"))


def _npm_packages(gone: set[str]) -> tuple[set[str], set[str]]:
    """The packages of package-lock.json with all blocks, and without the `gone` ones' packages."""
    lock = json.loads((ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    graph: dict[str, set[str]] = {}
    for path, entry in lock["packages"].items():
        if path:
            name = path.rsplit("node_modules/", 1)[-1]
            graph.setdefault(name, set()).update(entry.get("dependencies", {}))
    root = lock["packages"][""]
    direct = {*root.get("dependencies", {}), *root.get("devDependencies", {})}
    return _reach(graph, direct), _reach(graph, direct - leaving(gone, "npm"))


# A commit's hooks get `GIT_INDEX_FILE` of the template; the copy keeps its own index.
_WITHOUT_GIT = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}


def _run(command: list[str], cwd: Path, **env: str) -> str:
    done = subprocess.run(  # noqa: S603 - the dev container's own programs, a list without shell
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        env={**_WITHOUT_GIT, **env},
    )
    assert done.returncode == 0, (
        f"{' '.join(command)}:\n{done.stdout[-6000:]}\n{done.stderr[-3000:]}"
    )
    return done.stdout


@pytest.mark.heavy  # a copy of the repository with its own run of the unit and structural tests
@pytest.mark.deep  # the template's own matrix: only with the package complete (QUA-14)
# Beyond the copy's own limit of a test (300 s), so that a test of the copy that hangs is reported
# by name, and room for the copy's run on a machine busy with the other heavy tests.
@pytest.mark.timeout(900)
@pytest.mark.skipif(PRUNED, reason="runs in the template, not in its own copy")
@pytest.mark.skipif(
    not (ROOT / "frontend" / "node_modules").is_dir(), reason="needs the dev container"
)
def test_a_program_without_the_block_keeps_nothing_of_it(tmp_path: Path) -> None:
    gone = with_dependents({BLOCK, "example"})
    python, python_left = _python_packages(gone)
    assert {"django-oauth-toolkit", "jwcrypto", "mcp"} <= python - python_left
    assert "uvicorn" not in python  # the override of pyproject.toml keeps it out
    leaves = leaving(gone, "requirements")
    assert python - python_left == leaves & python, "the block's packages and uv.lock disagree"
    # `httpx2` stays: the block of calls to other services owns it as well
    assert {"httpx2", "httpcore2", "h11", "truststore"} <= python_left
    npm, npm_left = _npm_packages(gone)
    assert {"swagger-ui-dist", "@scarf/scarf"} <= npm - npm_left

    root = pruned(tmp_path / "copy", gone)
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert "override-dependencies" not in project["tool"]["uv"]
    pins = {pin.split("==")[0] for pin in project["project"]["dependencies"]}
    assert not pins & {"django-oauth-toolkit", "mcp"}
    manifest = json.loads((root / "frontend" / "package.json").read_text(encoding="utf-8"))
    assert "swagger-ui-dist" not in manifest["dependencies"]
    assert "scarfSettings" not in manifest
    targets = tomllib.loads(
        (root / "config" / "build" / "targets.toml").read_text(encoding="utf-8")
    )
    assert "oasdiff" not in targets["tools"]
    assert not any(e.get("tool") == "oasdiff" for e in targets["file"])
    assert any(e.get("kind") == "source" for e in targets["file"])
    assert any(e.get("kind") == "sbom" for e in targets["file"])
    # what the copy does not build: the interface, which the template's own build stands for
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
            "tests/template/test_pruned_outside.py",
        ],
        root,
        AQUARIUM_PRUNED=BLOCK,
        PYTHONPATH=f"{root / 'src'}",  # the dev container's points at the template's sources
    )


# The checks of both sides: True in the template, False in the copy without the block.
WITH = not PRUNED


def test_the_core_database_has_the_tables_of_the_toolkit_and_the_accesses_only_with_the_block(
    web: WebFactory,
) -> None:
    from django.core.management import call_command  # noqa: PLC0415 - Django set up by `web`
    from django.db import connection  # noqa: PLC0415 - Django set up by `web`

    web()
    tables = set(connection.introspection.table_names())
    assert any(table.startswith("oauth2_provider_") for table in tables) is WITH
    assert ("access" in tables) is WITH
    call_command(
        "makemigrations", "--check", "--dry-run", verbosity=0
    )  # models and migrations agree


def test_the_addresses_of_oauth_are_there_only_with_the_block(
    web: WebFactory,
) -> None:
    from django.urls import URLPattern, URLResolver, get_resolver  # noqa: PLC0415 - Django set up by `web`

    web()

    def routes(patterns: list[URLPattern | URLResolver], prefix: str = "") -> list[str]:
        found = []
        for pattern in patterns:
            route = prefix + str(pattern.pattern)
            found.append(route)
            if isinstance(pattern, URLResolver):
                found += routes(pattern.url_patterns, route)
        return found

    every = routes(get_resolver().url_patterns)
    assert any(route.lstrip("^").startswith("o/") for route in every) is WITH
    assert any("oauth-authorization-server" in route for route in every) is WITH


def test_the_api_takes_a_bearer_token_only_with_the_block(
    web: WebFactory,
) -> None:
    browser = web()
    assert browser.sign_in().status_code == 200
    assert browser.client.get("/api/v1/status").status_code == 200  # the session, always
    stranger = browser.browser()  # last: a refused token counts against the address
    plain = stranger.client.get("/api/v1/status")
    bearer = stranger.client.get("/api/v1/status", HTTP_AUTHORIZATION="Bearer " + "x" * 43)
    assert plain.status_code == 401
    # Without the block a token is no sign-in at all; with it, the door refuses the unknown token.
    same = (bearer.status_code, bearer.json()["error"]) == (
        plain.status_code,
        plain.json()["error"],
    )
    assert same is PRUNED


def test_mcp_is_there_only_with_the_block() -> None:

    names = {command.key for command in COMMANDS}
    assert ("mcp" in names) is WITH
    assert ("dir_access" in names) is WITH
    assert ("mcp_port" in inspect.signature(Bootstrap).parameters) is WITH
    definition = (ROOT / "config" / "settings" / "settings.xml").read_text(encoding="utf-8")
    assert ('key="mcp.' in definition) is WITH
    assert ("8081" in (ROOT / "Dockerfile").read_text(encoding="utf-8")) is WITH
    assert ("8081" in (ROOT / "compose.yaml").read_text(encoding="utf-8")) is WITH
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert ("override-dependencies" in project["tool"]["uv"]) is WITH


def test_the_documents_name_the_doors_from_outside_only_with_the_block() -> None:
    """docs/openapi.json and docs/cli.md from the catalog, docs/mcp.md and the image's labels."""
    document = json.loads((ROOT / "docs" / "openapi.json").read_text(encoding="utf-8"))
    schemes = set(document["components"]["securitySchemes"])
    assert schemes >= {"session", "csrf"}
    assert bool(schemes & {"bearer", "oauth2", "mcp"}) is WITH
    assert ('"/o/token/"' in json.dumps(document)) is WITH
    assert ('"outside"' in json.dumps(document)) is WITH
    reference = (ROOT / "docs" / "cli.md").read_text(encoding="utf-8")
    assert ("### `mcp`" in reference) is WITH
    assert ("### `dir access`" in reference) is WITH
    assert (ROOT / "docs" / "mcp.md").is_file() is WITH
    pointing = [
        path.name
        for path in (ROOT / "docs").glob("*.md")
        if "mcp.md" in path.read_text(encoding="utf-8")
    ]
    assert bool(pointing) is WITH, pointing  # no link to a guide that is gone
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert ("aquarium.mcp=" in dockerfile) is WITH
    assert "aquarium.commands=" in dockerfile  # the labels of the core stay


def test_the_interface_has_the_pages_of_the_block_only_with_it() -> None:
    """The routes of the API reference and of the accesses, and the consent island (UI-03)."""
    router = (ROOT / "frontend" / "src" / "app" / "router.ts").read_text(encoding="utf-8")
    assert ('"/admin/api"' in router) is WITH
    assert ('"/account/accesses"' in router) is WITH
    islands = (ROOT / "frontend" / "src" / "islands" / "main.ts").read_text(encoding="utf-8")
    assert bool(re.search(r"\bconsent:", islands)) is WITH


def test_the_block_s_skill_and_its_pointer_are_there_only_with_the_block() -> None:
    """The skill `aquarium-external-access` is the block's own: it goes with it, and its pointer."""
    skill = "aquarium-external-access"
    assert (ROOT / ".agents" / "skills" / skill / "SKILL.md").is_file() is WITH
    assert (ROOT / ".claude" / "skills" / skill / "SKILL.md").is_file() is WITH
    # The main skill keeps its row, which names the block (the skills never change, PRI-06).
    main = (ROOT / ".agents" / "skills" / "aquarium-main" / "SKILL.md").read_text(encoding="utf-8")
    assert f"`{skill}`" in main
    # The chat knowledge file wraps the block's skill in markers, so pruning strips it cleanly.
    chat_bundle = (ROOT / "chat" / "knowledge-03-quality-and-delivery.md").read_text(
        encoding="utf-8"
    )
    assert (f"# Skill: {skill}" in chat_bundle) is WITH
    assert ("## MCP-01 " in chat_bundle) is WITH
