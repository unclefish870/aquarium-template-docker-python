"""The variants of the family: each is a whole program, and nothing of another stays in it.

The template holds what the variants share once, and below `variants/<name>/` the files of one alone
(docs/development.md). The setup step settles a program on one of them. These tests settle copies:
one on Reef, one on a variant made up here, for which every trace of Reef is foreign.
"""

import dataclasses
import json
import re
import shutil
import tomllib
from collections import Counter
from pathlib import Path, PurePosixPath

import pytest

import chat_package
import prune
import setup as setup_tool
from blocks import ROOT, copied

MADE_UP = "lagoon"
# Files that name parts of Reef in a program of another variant and are written anew after the
# choice, by `scripts/licenses generate`, uv, `scripts/generate_docs.py` and the chat package.
WRITTEN_LATER = (
    "THIRD_PARTY_NOTICES.md",
    "uv.lock",
    *(name for name in prune.repo_files(ROOT) if name.startswith("chat/knowledge-")),
    *prune.GENERATED_LATER,
)
# The documents, rules and skills that still name Reef's own parts: by file, how many lines. While
# Reef is the only variant nobody can choose another, so they describe the one there is. The list
# may only become shorter, and with a second variant it must be empty: then nothing of Reef may
# reach a program of the other.
KNOWN = Path(__file__).with_name("variant_texts.json")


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


@pytest.fixture(scope="module")
def lagoon(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, prune.Settled]:
    """A copy of the template settled on the made-up variant, its template-only parts gone."""
    root = copied(tmp_path_factory.mktemp("lagoon"))
    _with_made_up_variant(root)
    settled = prune.choose_variant(root, MADE_UP)
    only = prune.Selection(template_only=True)
    prune.prune_repository(root, only, dry_run=False, relock=False, regenerate_docs=False)
    return root, settled


@pytest.fixture(scope="module")
def reef(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, prune.Settled]:
    """A copy of the template with the made-up variant beside it, settled on Reef."""
    root = copied(tmp_path_factory.mktemp("reef"))
    _with_made_up_variant(root)
    return root, prune.choose_variant(root, "reef")


def test_no_part_of_reef_stays_in_a_program_of_another_variant(
    lagoon: tuple[Path, prune.Settled],
) -> None:
    """Code, settings, tests and texts of the interface: not one line names a part of Reef."""
    root, settled = lagoon
    left = prune.find_foreign_parts(root, settled.foreign, WRITTEN_LATER)
    counted = Counter(line.split(":", 1)[0] for line in left)
    known = json.loads(KNOWN.read_text(encoding="utf-8"))
    more = [
        line for line in left if counted[line.split(":", 1)[0]] > known.get(line.split(":")[0], 0)
    ]
    assert more == []
    now = json.dumps(dict(sorted(counted.items())), indent=2)
    assert dict(counted) == known, f"fewer lines than listed; {KNOWN.name} becomes:\n{now}"


def test_only_documents_may_still_name_reef() -> None:
    known = json.loads(KNOWN.read_text(encoding="utf-8"))
    assert [
        name
        for name in known
        if not re.match(r"(\.agents|\.claude|chat|docs|reference)/|AGENTS\.md$", name)
    ] == []
    assert [name for name in known if not name.endswith(".md")] == []
    if len(prune.variant_names(prune.load_manifest(ROOT))) > 1:
        assert known == {}, "with a second variant every text is shared, marked or a variant's own"


def test_the_files_packages_and_tools_of_reef_are_gone(lagoon: tuple[Path, prune.Settled]) -> None:
    root, _ = lagoon
    manifest = prune.load_manifest(ROOT)
    names = {prune.placed(name) for name in prune.repo_files(ROOT) if name.startswith("variants/")}
    assert {name for name in names if (root / name).exists()} == OWN
    assert {(root / name).read_text(encoding="utf-8") for name in OWN} == {
        '"""The lagoonstore."""\n'
    }
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    kept = {re.split(r"[=<>~!\[]", item)[0] for item in pyproject["project"]["dependencies"]}
    assert kept.isdisjoint(manifest["variant"]["reef"]["requirements"])
    targets = tomllib.loads((root / prune.TARGETS_PATH).read_text(encoding="utf-8"))
    tools = {entry["tool"] for entry in targets["file"] if "tool" in entry}
    assert tools.isdisjoint(manifest["variant"]["reef"]["toolchain"])
    assert targets["standards"]["variant"] == MADE_UP
    assert "sqlite_multiwriter" not in targets
    assert list(prune.load_manifest(root)["variant"]) == [MADE_UP]


def test_a_program_of_reef_has_nothing_of_the_other(reef: tuple[Path, prune.Settled]) -> None:
    root, settled = reef
    left = prune.find_foreign_parts(root, settled.foreign, ())
    assert [line for line in left if not line.startswith("tests/template/")] == []
    assert not (root / "variants").exists()
    assert prune.recorded_variant(root) == "reef"
    assert (root / "src/app/platform/database.py").read_bytes() == (
        ROOT / "variants/reef/src/app/platform/database.py"
    ).read_bytes()


def test_no_trace_of_the_template_s_layout_stays(reef: tuple[Path, prune.Settled]) -> None:
    """No marker of a variant, no path below `variants/`, in what a project keeps."""
    root, _ = reef
    left = [
        f"{name}:{number}"
        for name in prune.repo_files(root)
        if not name.startswith(("tests/template/", "scripts/maintain/"))
        for number, line in enumerate((prune.read_text(root / name) or "").splitlines(), 1)
        if re.search(r"aquarium:(begin |end )?variant (reef|layout)|variants/reef", line)
    ]
    assert left == []


def test_choosing_again_changes_nothing_and_another_variant_is_refused(
    reef: tuple[Path, prune.Settled],
) -> None:
    root, _ = reef
    assert prune.choose_variant(root, "reef") == prune.Settled()
    with pytest.raises(ValueError, match="the project is the variant reef already"):
        prune.choose_variant(root, MADE_UP)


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
    foreign = {"reef": "|".join(prune._module_names(root, "reef"))}
    program = tmp_path / "program"
    program.mkdir()
    (program / "part.py").write_text(f"{line}\n", encoding="utf-8")
    assert bool(prune.find_foreign_parts(program, foreign, ())) is seen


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


def test_a_folder_variants_of_the_project_s_own_stays(reef: tuple[Path, prune.Settled]) -> None:
    root, _ = reef
    own = root / "variants" / "colors" / "red.txt"
    own.parent.mkdir(parents=True)
    own.write_text("red\n", encoding="utf-8")
    try:
        assert prune.choose_variant(root, "reef") == prune.Settled()
        assert own.is_file()
    finally:
        shutil.rmtree(root / "variants")


def test_an_unknown_variant_and_a_file_in_the_way_change_nothing(tmp_path: Path) -> None:
    root = copied(tmp_path)
    before = prune.repo_files(root)
    with pytest.raises(ValueError, match="unknown variant 'atol'; there is reef"):
        prune.choose_variant(root, "atol")
    (root / "src/app/platform/database.py").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match=r"shared files stand where .*platform/database\.py"):
        prune.choose_variant(root, "reef")
    assert set(prune.repo_files(root)) == {*before, "src/app/platform/database.py"}


def test_the_setup_refuses_another_variant_names_what_is_left_and_writes_the_chat_anew(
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

    # A module only Reef has, under a name its `names` do not know, and a shared file that uses it.
    (root / "variants/reef/src/app/platform/gauge.py").write_text("LEVEL = 1\n", "utf-8")
    (root / "src/app/platform/reading.py").write_text("from app.platform import gauge\n", "utf-8")

    for entry in tomllib.loads((root / prune.TARGETS_PATH).read_text("utf-8"))["file"]:
        archived = root / "toolchain" / setup_tool.TOOLCHAIN_FOLDERS[entry["kind"]] / entry["name"]
        archived.parent.mkdir(parents=True, exist_ok=True)
        archived.touch()

    config = dataclasses.replace(config, variant=MADE_UP)
    report = setup_tool.apply_setup(root, config, relock=False, regenerate=False)

    assert any(line.startswith("src/app/platform/reading.py:1:") for line in report.orphans)
    with pytest.raises(ValueError, match="the project is the variant lagoon already, never lagon"):
        setup_tool.apply_setup(root, dataclasses.replace(config, variant="lagon"), dry_run=True)
    assert "Reef's.  #" not in _knowledge(root)
    assert (
        chat_package.render_knowledge(root).items()
        <= {path.name: path.read_text("utf-8") for path in (root / "chat").iterdir()}.items()
    )


def _knowledge(root: Path) -> str:
    return "".join(path.read_text("utf-8") for path in (root / "chat").glob("knowledge-*"))
