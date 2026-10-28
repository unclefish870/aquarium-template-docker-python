"""Rules about the repository itself (QUA-13): blocks, paths, pointer and rule files, parity."""

import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tomllib
from collections import Counter
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import pytest
import yaml

from app.bootstrap import Bootstrap
from app.catalog.commands import COMMANDS
from app.entrypoints.application import StartOptions
from app.kernel.paths import AppPaths
from app.platform.i18n import load_texts

ROOT = Path(__file__).resolve().parents[2]
BLOCKS = tomllib.loads((ROOT / "config" / "build" / "blocks.toml").read_text(encoding="utf-8"))
SKILL = ROOT / ".agents" / "skills" / "aquarium"
MARKER = re.compile(r"aquarium:(begin|end) block ([\w-]+)|aquarium:block ([\w-]+)")
POINTER = (
    "# Project instructions\n\n"
    "This project follows AGENTS.md in the repository root. "
    "Read and follow it before doing anything else.\n"
    "Do not add rules here.\n"
)


def _files() -> list[str]:
    """Every file Git would commit, uncommitted ones included."""
    listing = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    names = listing.stdout.decode().split("\0")
    return sorted(
        name
        for name in names
        if name and (ROOT / name).exists() and not name.startswith("playground/")
    )


def _owners() -> dict[str, list[str]]:
    """The file globs per owner: core, template-only, every block and every pointer file."""
    owners = {"core": BLOCKS["core"], "template_only": BLOCKS["template_only"]}
    owners |= {f"block.{name}": block for name, block in BLOCKS["block"].items()}
    owners |= {f"pointer.{name}": pointer for name, pointer in BLOCKS["pointer"].items()}
    return {owner: list(entry.get("files", [])) for owner, entry in owners.items()}


def test_every_file_has_exactly_one_owner() -> None:
    owners = _owners()
    for name in _files():
        path = PurePosixPath(name)
        matches = [
            owner for owner, globs in owners.items() for glob in globs if path.full_match(glob)
        ]
        assert len(set(matches)) == 1, f"{name}: {matches or 'no owner'} (BLK-03)"


def test_every_glob_matches_a_file() -> None:
    files = [PurePosixPath(name) for name in _files()]
    for owner, globs in _owners().items():
        for glob in globs:
            assert any(path.full_match(glob) for path in files), f"{owner}: {glob} matches nothing"


def _text(name: str) -> str | None:
    """The content of a text file, `None` for binary files."""
    try:
        return (ROOT / name).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


def test_block_markers_are_balanced_and_name_real_blocks() -> None:
    for name in _files():
        text = _text(name)
        if text is not None:
            _check_markers(name, text)


def test_core_files_name_blocks_only_on_marked_lines() -> None:
    """QUA-13: removing a block leaves no orphan in the core (BLK-03).

    A block's identifier may stand only on a line marked for that block, or for a block that
    requires it and so goes with it.
    """
    core = _owners()["core"]
    # Generated, the manifest itself, texts, which prune removes by their prefixes, and the rule
    # files, which describe every block and stay unchanged in every project (PRI-06).
    skipped = {
        "docs/cli.md",
        "docs/openapi.json",
        "frontend/src/api/generated.ts",
        "config/build/blocks.toml",
    }
    owners = [
        (identifier, name)
        for name, block in BLOCKS["block"].items()
        for identifier in block.get("identifiers", [])
    ]
    for name in _files():
        path = PurePosixPath(name)
        text = _text(name)
        if (
            text is None
            or name in skipped
            or name.startswith(("config/frontend/i18n/", ".agents/skills/aquarium/"))
        ):
            continue
        if not any(path.full_match(glob) for glob in core):
            continue
        for number, line, marker in _lines_with_markers(text):
            wrong = [
                f"{identifier} ({owner})"
                for identifier, owner in owners
                if identifier in line
                and (marker is None or marker not in _with_dependents({owner}))
            ]
            assert not wrong, f"{name}:{number}: {wrong}, marked {marker}"


def _lines_with_markers(text: str) -> list[tuple[int, str, str | None]]:
    """Every line with the block it is marked for, `None` for an unmarked one."""
    lines: list[tuple[int, str, str | None]] = []
    region: str | None = None
    for number, line in enumerate(text.splitlines(), 1):
        found = {kind or "line": a or b for kind, a, b in MARKER.findall(line)}
        if "begin" in found:
            region = found["begin"]
        elif "end" in found:
            region = None
        else:
            lines.append((number, line, found.get("line", region)))
    return lines


def _check_markers(name: str, text: str) -> None:
    open_block: str | None = None
    for number, line in enumerate(text.splitlines(), 1):
        for kind, region, single in MARKER.findall(line):
            place = f"{name}:{number}"
            assert (region or single) in BLOCKS["block"], place
            if kind == "begin":
                assert open_block is None, f"{place}: nested block"
                open_block = region
            elif kind == "end":
                assert open_block == region, f"{place}: end without begin"
                open_block = None
    assert open_block is None, f"{name}: block {open_block} not closed"


def _without_blocks(text: str, blocks: set[str]) -> str:
    """The text as scripts/prune leaves it: the blocks' marked lines and regions removed."""
    kept, inside = [], None
    for line in text.splitlines(keepends=True):
        found = {kind or "line": region or single for kind, region, single in MARKER.findall(line)}
        if inside is None and found.get("begin") in blocks:
            inside = found["begin"]
        elif inside is not None:
            if found.get("end") == inside:
                inside = None
        elif found.get("line") not in blocks or "line" not in found:
            kept.append(line)
    return "".join(kept)


def _with_dependents(pruned: set[str]) -> set[str]:
    """The blocks that go with these: every block that requires one of them (BLK-03)."""
    pruned = set(pruned)
    while True:
        more = {
            name
            for name, block in BLOCKS["block"].items()
            if name not in pruned
            and any(
                all(alternative.strip() in pruned for alternative in requirement.split("|"))
                for requirement in block.get("requires", [])
            )
        }
        if not more:
            return pruned
        pruned |= more


def _pruned(tmp_path: Path, blocks: set[str]) -> Path:
    """A copy of the repository without the blocks' files and marked lines."""
    globs = [glob for name in blocks for glob in BLOCKS["block"][name].get("files", [])]
    for name in _files():
        if any(PurePosixPath(name).full_match(glob) for glob in globs):
            continue
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        text = _text(name)
        if text is None:
            target.write_bytes((ROOT / name).read_bytes())
        else:
            target.write_text(_without_blocks(text, blocks), encoding="utf-8")
    return tmp_path


PRUNINGS = sorted({tuple(sorted(_with_dependents({name, "example"}))) for name in BLOCKS["block"]})


@pytest.mark.parametrize("blocks", PRUNINGS, ids="+".join)
def test_a_pruned_repository_stays_valid(tmp_path: Path, blocks: tuple[str, ...]) -> None:
    """BLK-05 ahead of scripts/prune: removing blocks, `example` as every project does, leaves
    valid files, no unused import and only known events (QUA-13)."""
    root = _pruned(tmp_path, set(blocks))
    checks: dict[str, Callable[[str], object]] = {
        ".py": ast.parse,
        ".yaml": lambda text: list(yaml.compose_all(text)),  # Compose has tags of its own
        ".toml": tomllib.loads,
        ".json": json.loads,
    }
    for path in sorted(root.rglob("*")):
        check = checks.get(path.suffix)
        if check is not None and path.is_file():
            try:
                check(path.read_text(encoding="utf-8"))
            except Exception as error:
                pytest.fail(f"{path.relative_to(root)}: {error}")
    flakes = subprocess.run(  # noqa: S603 - the dev container's ruff, a list without shell
        [
            shutil.which("ruff") or "ruff",
            "check",
            "--no-cache",
            "--select",
            "F",
            "src",
            "tests",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert flakes.returncode == 0, flakes.stdout
    events = {
        target.id.lower()
        for node in ast.walk(ast.parse((root / "src/app/kernel/events.py").read_text()))
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    config = yaml.safe_load((root / "config/backend/app_config.yaml").read_text())
    if "notifications" not in blocks:
        assert set(config["notifications"]["events"]) <= events


def test_the_npm_packages_of_the_blocks_are_those_of_package_json() -> None:
    """Every direct npm package belongs to the core or a block, so pruning knows when it goes."""
    package = ROOT / "frontend" / "package.json"
    owners = [BLOCKS["core"], *BLOCKS["block"].values()]
    listed = [name for owner in owners for name in owner.get("npm", [])]
    assert len(listed) == len(set(listed))
    declared = json.loads(package.read_text(encoding="utf-8")) if package.is_file() else {}
    direct = {*declared.get("dependencies", {}), *declared.get("devDependencies", {})}
    assert set(listed) == direct


def test_block_text_prefixes_exist() -> None:
    keys = set(load_texts(ROOT / "config" / "frontend" / "i18n")["en"])
    for name, block in BLOCKS["block"].items():
        for prefix in block.get("texts", []):
            assert any(key == prefix or key.startswith(f"{prefix}.") for key in keys), name


def test_no_code_imports_the_playground() -> None:
    for name in _files():
        if not name.endswith(".py"):
            continue
        for node in ast.walk(ast.parse((ROOT / name).read_text(encoding="utf-8"))):
            modules = [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            assert not any(module.split(".")[0] == "playground" for module in modules), name


MODULES = sorted(
    path for path in (ROOT / "src/app/modules").iterdir() if (path / "__init__.py").exists()
)
PURE = [
    ROOT / "src/app/kernel",
    *(module / layer for module in MODULES for layer in ("domain", "application")),
]


@pytest.mark.parametrize("folder", PURE, ids=lambda folder: str(folder.relative_to(ROOT)))
def test_kernel_domain_and_application_use_only_the_standard_library(folder: Path) -> None:
    """ARC-05; which program packages they may import is checked by import-linter."""
    for path in sorted(folder.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            for name in names:
                top = name.split(".")[0]
                assert top == "app" or top in sys.stdlib_module_names, f"{path}: {name}"


def test_every_module_is_in_the_independence_contract() -> None:
    """ARC-04: a new module is bound by the contracts from its first file."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    contracts = pyproject["tool"]["importlinter"]["contracts"]
    independent = next(c["modules"] for c in contracts if c["type"] == "independence")
    assert sorted(independent) == [f"app.modules.{module.name}" for module in MODULES]


def _calls_and_imports(path: Path) -> list[str]:
    names = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names.append(node.module or "")
        elif isinstance(node, ast.Call):
            function = node.func
            if isinstance(function, ast.Name):
                names.append(function.id)
            elif isinstance(function, ast.Attribute) and isinstance(function.value, ast.Name):
                names.append(f"{function.value.id}.{function.attr}")
    return names


@pytest.mark.parametrize(
    ("allowed", "names"),
    [
        # CLI-06: one module writes user output; ruff's T201 does not see print(..., file=...).
        ({"src/app/entrypoints/cli/output.py"}, {"print"}),
        # FMT-12: each parser only in its loader module.
        ({"src/app/platform/files.py"}, {"yaml", "tomllib", "json.loads", "json.load"}),
        ({"src/app/platform/user_settings.py"}, {"defusedxml", "defusedxml.ElementTree"}),
    ],
)
def test_output_and_parsers_stay_in_their_module(allowed: set[str], names: set[str]) -> None:
    for path in sorted((ROOT / "src").rglob("*.py")):
        relative = str(path.relative_to(ROOT))
        found = names & set(_calls_and_imports(path))
        assert relative in allowed or not found, f"{relative}: {sorted(found)}"


def test_json_answers_only_from_the_api_whose_endpoints_all_have_a_schema() -> None:
    """UI-18: no JSON endpoint without a schema. Only the API answers JSON; the integration test
    `test_every_json_endpoint_is_in_the_openapi_document` matches its addresses and the document.
    """
    allowed = {"src/app/entrypoints/web/api.py", "src/app/entrypoints/web/api_answers.py"}
    for path in sorted((ROOT / "src").rglob("*.py")):
        relative = str(path.relative_to(ROOT))
        assert relative in allowed or "JsonResponse" not in path.read_text(encoding="utf-8")


# Lint rules (`noqa: E731`, `"E501"` in pyproject.toml) look like decision numbers.
_LINT_CODE = re.compile(r"noqa: [A-Z0-9, ]*\bE\d{3}\b|\"E\d{3}\"")


def test_no_file_names_a_decision_of_the_templates_makers() -> None:
    """Decision numbers (an E and digits) belong to the template's own records, not to a project."""
    found = []
    for name in _files():
        if name.startswith(
            ("toolchain/", "frontend/package-lock.json", "config/build/targets.toml")
        ):
            continue
        try:
            lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:  # images, archives
            continue
        found += [
            f"{name}:{number}"
            for number, line in enumerate(lines, 1)
            if re.search(r"\bE\d{2,3}\b", _LINT_CODE.sub("", line))
        ]
    assert found == []


def test_no_two_paths_differ_only_in_case() -> None:
    paths = {
        str(parent)
        for name in _files()
        for parent in (PurePosixPath(name), *PurePosixPath(name).parents)
    }
    counts = Counter(path.casefold() for path in paths)
    assert [path for path in paths if counts[path.casefold()] > 1] == []


@pytest.mark.parametrize(
    ("name", "extra"),
    [
        ("CLAUDE.md", "\n@AGENTS.md\n"),
        ("GEMINI.md", ""),
        ("QWEN.md", ""),
        (".github/copilot-instructions.md", ""),
    ],
)
def test_pointer_files_contain_only_the_pointer(name: str, extra: str) -> None:
    assert (ROOT / name).read_text(encoding="utf-8") == POINTER + extra


def test_the_aider_pointer_only_reads_the_instructions() -> None:
    lines = (ROOT / ".aider.conf.yml").read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if not line.startswith("#")] == [
        "read:",
        "  - AGENTS.md",
        "  - .agents/skills/aquarium/SKILL.md",
    ]


def test_the_pointer_skill_holds_no_rules() -> None:
    body = (
        (ROOT / ".claude" / "skills" / "aquarium" / "SKILL.md")
        .read_text(encoding="utf-8")
        .split("\n---\n", 1)[1]
    )
    assert body.strip().endswith("Do not add rules here.")
    assert len(body.strip().splitlines()) <= 6


def test_the_rule_files_match_their_checksums() -> None:
    """PRI-06: projects loosen rules by ADR, never by editing the rule files."""
    listed = {}
    for line in (SKILL / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        listed[name] = digest
    present = {
        str(path.relative_to(SKILL))
        for path in SKILL.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    }
    assert set(listed) == present
    for name, digest in listed.items():
        assert hashlib.sha256((SKILL / name).read_bytes()).hexdigest() == digest, name


def test_the_rules_block_in_agents_md_is_the_skills_summary() -> None:
    def block(path: Path) -> str:
        text = path.read_text(encoding="utf-8")
        return text.split("<!-- aquarium:begin rules-summary ", 1)[1].split("<!-- aquarium:end", 1)[
            0
        ]

    assert block(ROOT / "AGENTS.md") == block(SKILL / "SKILL.md")


def test_every_command_has_its_use_case_and_every_use_case_its_command(tmp_path: Path) -> None:
    """Parity (CLI-01): the CLI reaches every use case; nothing is wired without a command."""
    for name in ("data", "backups"):
        (tmp_path / name).mkdir()
    paths = AppPaths(ROOT, tmp_path / "data", tmp_path / "backups", tmp_path / "secrets")
    app = Bootstrap(paths, {}).start(StartOptions(None, 30))
    assert set(app.actions) == {command.key for command in COMMANDS if not command.session}
    assert set(app.sessions) == {command.key for command in COMMANDS if command.session}
