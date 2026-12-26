"""The variants of the family: each is a whole program, and nothing of another stays in it.

The template holds what the variants share once, and below `variants/<name>/` the files of one alone
(docs/development.md). What only some variants have is a part of `config/build/blocks.toml` with
their names. The setup step settles a program on one variant and takes out what the register names.
These tests settle copies: one on Reef, one on a variant made up here, which has none of the parts
and for which every trace of Reef is foreign. They prove once, for every program, that the register
is complete.
"""

import dataclasses
import json
import re
import shutil
import tomllib
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from typing import Any  # Any (QUA-02): blocks.toml as tomllib reads it

import pytest

import chat_package
import prune
import setup as setup_tool
import update_standards
from app.platform.i18n import load_texts
from blocks import ROOT, copied

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

MADE_UP = "lagoon"
# The rules for every program: they explain what one may lack, and how the parts are marked.
RULES = (".agents/skills/aquarium-", "chat/")
# Files that name parts of Reef in a program of another variant and are written anew after the
# choice, by `scripts/licenses generate`, uv, `scripts/generate_docs.py` and the chat package.
WRITTEN_LATER = (
    "THIRD_PARTY_NOTICES.md",
    "uv.lock",
    *(name for name in prune.repo_files(ROOT) if name.startswith("chat/knowledge-")),
    *prune.GENERATED_LATER,
)


# The one module of Reef the made-up variant does without; nothing shared uses it.
MISSING = "src/app/scribing.py"
OWN = {
    prune.placed(name)
    for name in prune.repo_files(ROOT)
    if name.startswith("variants/reef/src/") and prune.placed(name) != MISSING
}


def _with_made_up_variant(root: Path) -> None:
    """Adds a second variant to the copy at `root`: files of its own, a marked line, a name.

    As every variant it brings the modules the shared code uses, under the names they have in Reef.
    """
    manifest = root / prune.MANIFEST_PATH
    entry = (
        f'\n[variant.{MADE_UP}]\nfiles = ["variants/{MADE_UP}/**"]\n'
        "names = ['(?i:lagoonstore)']\n"
    )
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(text.replace("\n[variant.reef]\n", entry + "\n[variant.reef]\n"), "utf-8")
    for name in OWN:
        own = root / "variants" / MADE_UP / name
        own.parent.mkdir(parents=True, exist_ok=True)
        own.write_text('"""The lagoonstore."""\n', encoding="utf-8")
    shared = root / "src/app/platform/sizes.py"
    marked = f"\nLAGOONSTORE = 1  # aquarium:variant {MADE_UP}\n"
    shared.write_text(shared.read_text(encoding="utf-8") + marked, encoding="utf-8")


def _module_names(root: Path, variant: str, placed: Path) -> list[str]:
    """Regular expressions for the use of each module only `variant` has.

    An import or a path of a module the program at `placed` has as well is none of them.
    """
    folder = f"{prune.VARIANTS_DIR}/{variant}/src/"
    found = []
    for name in prune.repo_files(root):
        if not (name.startswith(folder) and name.endswith(".py")):
            continue
        if (placed / prune.placed(name)).exists():
            continue
        path = PurePosixPath(name.removeprefix(folder)).with_suffix("")
        path = path.parent if path.name == "__init__" else path
        package, module = (re.escape(".".join(part)) for part in (path.parts[:-1], path.parts[-1:]))
        found += [
            rf"\b{package}\.{module}\b",
            rf"\bfrom {package} import (?:\([^)]*|[^\n]*)\b{module}\b",
            rf"\b{re.escape(path.as_posix())}(?:\.py|/)",
        ]
    return found


def _foreign(template: Path, variant: str, program: Path, later: Iterable[str] = ()) -> list[str]:
    """Every file name and line of the program that names a part of `variant`, another's.

    Unlike `prune.find_orphans` it reads every text: nothing of a variant is another's.
    """
    names = prune.load_manifest(template)["variant"][variant]["names"]
    pattern = re.compile("|".join([*names, *_module_names(template, variant, program)]))
    found: list[str] = []
    for file in sorted(set(prune.repo_files(program)) - set(later)):
        text = f"{file}\n{prune.read_text(program / file) or ''}"
        lines: dict[int, str] = {}  # the first name in each
        for match in pattern.finditer(text):  # an import may go over several lines
            number = text.count("\n", 0, match.start())
            lines.setdefault(number, " ".join(match.group().split()))
        found += [f"{file}:{number}: {part}" for number, part in lines.items()]
    return found


@pytest.fixture(scope="module")
def lagoon(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A copy of the template settled on the made-up variant, its template-only parts gone."""
    root = copied(tmp_path_factory.mktemp("lagoon"))
    _with_made_up_variant(root)
    prune.choose_variant(root, MADE_UP)
    only = prune.Selection(template_only=True)
    prune.prune_repository(root, only, dry_run=False, relock=False, regenerate_docs=False)
    return root


@pytest.fixture(scope="module")
def reef(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A copy of the template with the made-up variant beside it, settled on Reef."""
    root = copied(tmp_path_factory.mktemp("reef"))
    _with_made_up_variant(root)
    prune.choose_variant(root, "reef")
    return root


def test_no_part_of_reef_stays_in_a_program_of_another_variant(lagoon: Path) -> None:
    """Code, settings, tests, documents, rules and texts of the interface: no line names one."""
    assert _foreign(ROOT, "reef", lagoon, WRITTEN_LATER) == []


def _parts() -> dict[str, dict[str, Any]]:
    """What only some variants have: the parts, and the blocks with `variants`."""
    manifest = prune.load_manifest(ROOT)
    parts: dict[str, dict[str, Any]] = {
        name: entry for name, entry in manifest["block"].items() if "variants" in entry
    }
    parts.update(manifest["part"])
    return parts


def test_nothing_stays_of_a_part_the_variant_does_not_have(lagoon: Path) -> None:
    """Its files, marked lines, packages, tools, texts and settings (BLK-03)."""
    manifest = prune.load_manifest(ROOT)
    parts = _parts()
    assert set(parts) >= {"rack-cache", "worker-limit", "database-servers", "external-access"}
    gone = prune.lacking(manifest, MADE_UP)
    assert {*gone.blocks, *gone.parts} == set(parts)
    assert prune.find_orphans(lagoon, manifest, gone) == []
    files = prune.repo_files(lagoon)
    assert [name for name in files if prune.file_owner({"core": {}, "part": parts}, name)] == []
    assert [
        f"{name}:{number}: {line}"
        for name in files
        if not name.startswith(("scripts/prune", *RULES))
        for number, line in enumerate((prune.read_text(lagoon / name) or "").splitlines(), 1)
        if re.search(r"aquarium:(?:(?:begin |end )?part|without) \w", line)
    ] == []
    own = prune.load_manifest(lagoon)
    assert "part" not in own
    assert not set(parts) & set(own["block"])
    texts = load_texts(lagoon / "config/frontend/i18n")
    left = {key for table in texts.values() for key in table}
    prefixes = [prefix for part in parts.values() for prefix in part.get("texts", [])]
    assert [key for key in left if any(f"{key}.".startswith(f"{one}.") for one in prefixes)] == []
    assert _packages(lagoon).isdisjoint(
        prune.leaving(manifest, gone, "requirements") | prune.leaving(manifest, gone, "npm")
    )
    assert _tools(lagoon).isdisjoint(prune.leaving(manifest, gone, "toolchain"))


def test_a_program_with_the_parts_has_them_without_a_marker(reef: Path) -> None:
    """Reef has every part: a part is a part of the program like any other there."""
    marked = [
        f"{name}:{number}"
        for name in prune.repo_files(reef)
        if not name.startswith(("tests/template/", "scripts/prune", *RULES))
        for number, line in enumerate((prune.read_text(reef / name) or "").splitlines(), 1)
        if re.search(r"aquarium:(?:(?:begin |end )?part|without) \w", line)
    ]
    assert marked == []
    for name, part in _parts().items():
        assert [glob for glob in part["files"] if not list(reef.glob(glob))] == [], name
    assert _packages(reef) >= {"diskcache", "psycopg", "pymysql", "mcp", "swagger-ui-dist"}
    assert _tools(reef) >= {"libpq5", "oasdiff"}


def _packages(root: Path) -> set[str]:
    """The packages the program names itself, of Python and of npm."""
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    package = json.loads((root / "frontend/package.json").read_text(encoding="utf-8"))
    python = {re.split(r"[=<>~!\[]", item)[0] for item in pyproject["project"]["dependencies"]}
    return python | set(package["dependencies"]) | set(package["devDependencies"])


def _tools(root: Path) -> set[str]:
    """The archived tools and the Debian packages of the image."""
    targets = tomllib.loads((root / prune.TARGETS_PATH).read_text(encoding="utf-8"))
    archived = {entry["tool"] for entry in targets["file"] if entry["kind"] != "source"}
    return archived | set(targets["debian_packages"]["runtime"])


def test_the_files_packages_and_tools_of_reef_are_gone(lagoon: Path) -> None:
    manifest = prune.load_manifest(ROOT)
    names = {prune.placed(name) for name in prune.repo_files(ROOT) if name.startswith("variants/")}
    assert {name for name in names if (lagoon / name).exists()} == OWN
    assert {(lagoon / name).read_text(encoding="utf-8") for name in OWN} == {
        '"""The lagoonstore."""\n'
    }
    assert _packages(lagoon).isdisjoint(manifest["variant"]["reef"]["requirements"])
    assert _tools(lagoon).isdisjoint(manifest["variant"]["reef"]["toolchain"])
    targets = tomllib.loads((lagoon / prune.TARGETS_PATH).read_text(encoding="utf-8"))
    assert targets["standards"]["variant"] == MADE_UP
    assert "sqlite_multiwriter" not in targets
    assert list(prune.load_manifest(lagoon)["variant"]) == [MADE_UP]


def test_a_program_of_reef_has_nothing_of_the_other(reef: Path, tmp_path: Path) -> None:
    both = copied(tmp_path)
    _with_made_up_variant(both)
    left = _foreign(both, MADE_UP, reef)
    assert [line for line in left if not line.startswith("tests/template/")] == []
    assert not (reef / "variants").exists()
    assert prune.recorded_variant(reef) == "reef"
    assert (reef / "src/app/platform/database.py").read_bytes() == (
        ROOT / "variants/reef/src/app/platform/database.py"
    ).read_bytes()


def test_no_trace_of_the_template_s_layout_stays(reef: Path) -> None:
    """No marker of a variant, no path below `variants/`, in what a project keeps."""
    left = [
        f"{name}:{number}"
        for name in prune.repo_files(reef)
        if not name.startswith(("tests/template/", "scripts/maintain/"))
        for number, line in enumerate((prune.read_text(reef / name) or "").splitlines(), 1)
        if re.search(r"aquarium:(begin |end )?variant (reef|layout)|variants/reef", line)
    ]
    assert left == []


def test_the_checksums_of_the_skills_fit_what_the_variant_left_of_them(
    reef: Path, lagoon: Path
) -> None:
    """PRI-06: a skill loses its markers, and in another variant the lines of Reef."""
    rules = Path(".agents/skills/aquarium-data/references/rules-persistence.md")
    assert "aquarium" + ":begin variant reef" in (ROOT / rules).read_text(encoding="utf-8")
    texts = {(root / rules).read_text(encoding="utf-8") for root in (ROOT, reef, lagoon)}
    assert len(texts) == 3
    for root in (reef, lagoon):
        assert update_standards.verify_all_skill_checksums(root) == []


def test_an_update_brings_the_rules_as_the_project_s_variant_has_them(tmp_path: Path) -> None:
    template = copied(tmp_path / "template")
    _with_made_up_variant(template)
    project = prune.copy_files(template, tmp_path / "project")
    prune.choose_variant(project, MADE_UP)
    skill = project / ".agents/skills/aquarium-data"
    before = {path: path.read_bytes() for path in skill.rglob("*") if path.is_file()}
    (skill / "SKILL.md").write_text("an older version\n", encoding="utf-8")

    update_standards.apply_update(project, source=template)

    assert {path: path.read_bytes() for path in skill.rglob("*") if path.is_file()} == before


def test_the_setup_asks_for_nothing_the_variant_lacks(tmp_path: Path) -> None:
    """BLK-02, PLN-05: neither for a block nor for the item of a part, and it keeps none."""
    root = copied(tmp_path)
    _with_made_up_variant(root)
    always, _ = setup_tool.mandatory_items(root)
    assert "external_access" in always
    plan = root / "records/plan.md"

    def problems(variant: str, *kept: str) -> list[str]:
        answers = dict.fromkeys(always, "no") | {
            "variant": variant,
            "testing": "`standard`",
            "network_access": "this machine only",
            "ui_languages": "`en`, `de`",
        }
        del answers["external_access"]
        rows = [f"| `{key}` | - | {answer} |" for key, answer in answers.items()]
        rows += [f"| `{block}` | asked | - |" for block in kept]
        plan.parent.mkdir(exist_ok=True)
        plan.write_text("\n".join(rows) + "\n", encoding="utf-8")
        return [problem.split(" (")[0] for problem in setup_tool.check_start(root, plan)]

    assert problems(MADE_UP, "external-db") == []
    assert problems("reef", "external-db") == [
        f"mandatory item `{key}` is open in {plan}"
        for key in ("external_access", "db_password_way")
    ]
    assert problems(MADE_UP, "external-access") == [
        "the plan keeps the building block `external-access`, which its variant does not have"
    ]


def test_choosing_again_changes_nothing_and_another_variant_is_refused(reef: Path) -> None:
    assert prune.choose_variant(reef, "reef") == []
    with pytest.raises(ValueError, match="the project is the variant reef already"):
        prune.choose_variant(reef, MADE_UP)


def test_a_restored_block_brings_its_part_of_the_variant_s_own_files(tmp_path: Path) -> None:
    """BLK-05: the template keeps the file below `variants/reef/`, the project at its place."""
    template = copied(tmp_path / "template")
    own = "src/app/platform/host.py"
    kept = template / "variants/reef" / own
    marker = "aquarium" + ":block sortable"
    with_block = f"{kept.read_text(encoding='utf-8')}\n\n_SORTED = 1  # {marker}\n"
    kept.write_text(with_block, encoding="utf-8")
    project = prune.copy_files(template, tmp_path / "project")
    prune.choose_variant(project, "reef")
    # The lists in `config/` come back in another order.
    names = [name for name in prune.repo_files(project) if not name.startswith("config/")]
    before = {name: (project / name).read_bytes() for name in names}
    block = prune.Selection(blocks=frozenset({"sortable"}))
    prune.prune_repository(project, block, dry_run=False, relock=False, regenerate_docs=False)
    assert "_SORTED" not in (project / own).read_text(encoding="utf-8")

    prune.restore_repository(project, block, source=template, relock=False, regenerate_docs=False)

    assert (project / own).read_text(encoding="utf-8") == with_block
    assert not (project / "variants").exists()
    assert [name for name in names if (project / name).read_bytes() != before[name]] == []


def test_the_folders_both_source_roots_have_carry_no_init() -> None:
    """ADR 0020: an `__init__.py` there would hide the files of the other root from Python."""
    files = [PurePosixPath(name) for name in prune.repo_files(ROOT)]
    shared = {folder for file in files if file.parts[0] == "src" for folder in file.parents}
    common = {
        folder
        for file in files
        if file.parts[0] == "variants" and file.parts[2:3] == ("src",)
        for folder in PurePosixPath(prune.placed(file.as_posix())).parents
        if folder in shared
    }
    assert PurePosixPath("src/app/platform") in common
    assert [
        file.as_posix()
        for file in files
        if file.name == "__init__.py"
        and PurePosixPath(prune.placed(file.as_posix())).parent in common
    ] == []


@pytest.mark.parametrize(
    ("line", "seen"),
    [
        ("from app.platform import gauge", True),
        ("from app.platform import (\n    files,\n    gauge,\n)", True),
        ("from app.platform.gauge import read", True),
        ("from app.platform.engine.base import Wrapper", True),
        ("import app.platform.gauge", True),
        ("# see src/app/platform/gauge.py", True),
        ("from app.platform import database, files", False),  # the chosen variant has it too
        ("from app.kernel import gauge", False),
        ("gauge = engine = 1", False),
    ],
)
def test_the_use_of_a_module_only_another_variant_has_is_found(
    tmp_path: Path, line: str, *, seen: bool
) -> None:
    root = tmp_path / "template"
    for name in (
        "variants/reef/src/app/platform/gauge.py",
        "variants/reef/src/app/platform/engine/__init__.py",
        "variants/reef/src/app/platform/database.py",
        "src/app/platform/database.py",
    ):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).touch()
    program = tmp_path / "program"
    (program / "src/app/platform").mkdir(parents=True)
    (program / "src/app/platform/database.py").touch()
    (program / "part.py").write_text(f"{line}\n", encoding="utf-8")
    register = root / prune.MANIFEST_PATH
    register.parent.mkdir(parents=True)
    register.write_text("[core]\n[variant.reef]\nnames = []\n", encoding="utf-8")
    assert bool(_foreign(root, "reef", program)) is seen


@pytest.mark.parametrize("header", ["[standards]", "[standards]  # the rules"])
def test_the_variant_is_recorded_or_the_choice_fails(tmp_path: Path, header: str) -> None:
    targets = tmp_path / prune.TARGETS_PATH
    targets.parent.mkdir(parents=True)
    targets.write_text(f'{header}\nversion = "1.0.0"\n', encoding="utf-8")
    prune._record_variant(tmp_path, MADE_UP)
    assert prune.recorded_variant(tmp_path) == MADE_UP
    targets.write_text('[other]\nversion = "1.0.0"\n', encoding="utf-8")
    with pytest.raises(ValueError, match=r"no line \[standards\]"):
        prune._record_variant(tmp_path, MADE_UP)


def test_a_folder_variants_of_the_project_s_own_stays(reef: Path) -> None:
    own = reef / "variants" / "colors" / "red.txt"
    own.parent.mkdir(parents=True)
    own.write_text("red\n", encoding="utf-8")
    try:
        assert prune.choose_variant(reef, "reef") == []
        assert own.is_file()
    finally:
        shutil.rmtree(reef / "variants")


def test_an_unknown_variant_and_a_file_in_the_way_change_nothing(tmp_path: Path) -> None:
    root = copied(tmp_path)
    before = prune.repo_files(root)
    with pytest.raises(ValueError, match="unknown variant 'atol'; there is reef"):
        prune.choose_variant(root, "atol")
    (root / "src/app/platform/database.py").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match=r"shared files stand where .*platform/database\.py"):
        prune.choose_variant(root, "reef")
    assert set(prune.repo_files(root)) == {*before, "src/app/platform/database.py"}


def test_the_setup_refuses_another_variant_and_writes_the_chat_anew(
    tmp_path: Path,
) -> None:
    root = copied(tmp_path)
    _with_made_up_variant(root)
    config = setup_tool.SetupConfig(
        name="p", description="d", owner="o", git_variant="local-only", variant="lagon"
    )
    with pytest.raises(ValueError, match="unknown variant 'lagon'; there is lagoon, reef"):
        setup_tool.apply_setup(root, config, dry_run=True)
    rule = root / ".agents/skills/aquarium-data/SKILL.md"
    rule.write_text(rule.read_text("utf-8") + "\nReef's.  # aquarium:variant reef\n", "utf-8")
    chat_package.write_knowledge(root)
    assert "Reef's.  #" in _knowledge(root)

    for entry in tomllib.loads((root / prune.TARGETS_PATH).read_text("utf-8"))["file"]:
        archived = root / "toolchain" / setup_tool.TOOLCHAIN_FOLDERS[entry["kind"]] / entry["name"]
        archived.parent.mkdir(parents=True, exist_ok=True)
        archived.touch()

    config = dataclasses.replace(config, variant=MADE_UP)
    report = setup_tool.apply_setup(root, config, relock=False, regenerate=False)

    assert report.orphans == []
    with pytest.raises(ValueError, match="the project is the variant lagoon already, never lagon"):
        setup_tool.apply_setup(root, dataclasses.replace(config, variant="lagon"), dry_run=True)
    assert "Reef's.  #" not in _knowledge(root)
    assert (
        chat_package.render_knowledge(root).items()
        <= {path.name: path.read_text("utf-8") for path in (root / "chat").iterdir()}.items()
    )


def _knowledge(root: Path) -> str:
    return "".join(path.read_text("utf-8") for path in (root / "chat").glob("knowledge-*"))
