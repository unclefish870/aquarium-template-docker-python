"""The rule set and what is generated from it: index, checksums, form, pointers, path hints."""

import shutil
from pathlib import Path

import pytest

import prune
from blocks import ROOT
from maintain import path_hints, pointer_skills, rule_checksums, rule_form, rule_index

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

SKILLS = ROOT / ".agents" / "skills"


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    """The skills, the pointer skills and the path hints in a throwaway repository."""
    root = tmp_path / "repository"
    for folder in (".agents/skills", ".claude", ".github/instructions", ".cursor"):
        shutil.copytree(ROOT / folder, root / folder)
    return root


# --- The index -------------------------------------------------------------------------------


def test_the_index_is_the_one_its_rule_files_give() -> None:
    index = (SKILLS / "aquarium-main" / "references" / "index.md").read_text(encoding="utf-8")
    assert rule_index.render(ROOT) == index
    assert rule_index.main(["--check"]) == 0


@pytest.mark.parametrize(
    ("ids", "written"),
    [
        (["QUA-01", "QUA-02", "QUA-03"], f"QUA-01{rule_index.DASH}QUA-03"),
        (["QUA-02", "QUA-01"], "QUA-01, QUA-02"),
        (["DAT-10", "DAT-16", "DAT-11", "DAT-12"], f"DAT-10{rule_index.DASH}DAT-12, DAT-16"),
    ],
)
def test_the_index_writes_runs_of_three_or_more_as_a_span(ids: list[str], written: str) -> None:
    assert rule_index.spans(ids) == written


def test_a_stale_index_is_found_and_written_anew(
    copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rule_index, "ROOT", copy)
    index = copy / rule_index.INDEX
    index.write_text("stale\n", encoding="utf-8")
    assert rule_index.main(["--check"]) == 1
    assert rule_index.main([]) == 0
    assert index.read_text(encoding="utf-8") == rule_index.render(ROOT)
    index.unlink()
    assert rule_index.main(["--check"]) == 1


# --- The checksums ---------------------------------------------------------------------------


def test_the_checksums_are_the_ones_the_files_give() -> None:
    for skill in sorted(SKILLS.glob("aquarium-*/")):
        assert prune.skill_sums(skill) == (skill / "SHA256SUMS").read_text(encoding="utf-8")
    assert rule_checksums.main(["--check"]) == 0


def test_a_changed_skill_file_is_found_and_its_checksums_written_anew(
    copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rule_checksums, "ROOT", copy)
    skill = copy / ".agents/skills/aquarium-main"
    (skill / "SKILL.md").write_text("changed\n", encoding="utf-8")
    assert rule_checksums.main(["--check"]) == 1
    assert rule_checksums.main([]) == 0
    assert rule_checksums.main(["--check"]) == 0


# --- The form of the rules -------------------------------------------------------------------


def test_every_rule_file_has_the_rule_form_and_the_ids_of_the_outline() -> None:
    report, problems = rule_form.check(ROOT)
    assert problems == []
    assert len(report) == len(list(SKILLS.glob("aquarium-*/references/rules-*.md")))
    assert rule_form.main() == 0


RULE = """## {rule} A rule

**Rule.** It says what.

**Why.** It says why.

**Rejected alternatives.** None.
"""


def test_the_form_check_finds_each_kind_of_problem() -> None:
    known = {"XYZ-01", "XYZ-02"}
    text = RULE.format(rule="XYZ-02") + RULE.format(rule="XYZ-01").replace("**Why.**", "")
    text += "\n**Applies when.** Always.\n\nSee XYZ-09.\n"
    ids, problems = rule_form.file_problems(text, known)
    assert ids == ["XYZ-02", "XYZ-01"]
    assert problems == [
        "the rule IDs do not ascend: XYZ-02, XYZ-01",
        "XYZ-01: **Why.** is missing",
        "XYZ-01: 'Applies when. Always.' instead of leaving it out",
        "names rule IDs that do not exist: XYZ-09",
    ]
    example = "```markdown\n## XYZ-01 An example, no rule\n```\n"
    assert rule_form.file_problems(example + RULE.format(rule="XYZ-02"), known)[0] == ["XYZ-02"]
    unknown = "```markdown\n## XYZ-99 An example, no rule\n```\n" + RULE.format(rule="XYZ-02")
    assert rule_form.file_problems(unknown, known)[1] == []


def test_the_outline_takes_a_last_number_or_a_list(tmp_path: Path) -> None:
    outline = tmp_path / "outline.toml"
    outline.write_text("[rules]\nABC = 3\nXYZ = [1, 3]\n", encoding="utf-8")
    assert rule_form.outline(outline) == {
        "ABC": ["ABC-01", "ABC-02", "ABC-03"],
        "XYZ": ["XYZ-01", "XYZ-03"],
    }
    want = {"XYZ": ["XYZ-01", "XYZ-03"]}
    assert rule_form.prefix_problems(want, {"XYZ": ["XYZ-01", "XYZ-02", "XYZ-02"]}) == [
        "XYZ: missing XYZ-03; not in the outline XYZ-02",
        "XYZ: more than once XYZ-02",
    ]


# --- Pointer skills and path hints -----------------------------------------------------------


def test_the_pointer_skills_are_the_ones_the_skills_give() -> None:
    for name, text in pointer_skills.wanted(ROOT).items():
        assert (ROOT / ".claude/skills" / name / "SKILL.md").read_text(encoding="utf-8") == text
    assert pointer_skills.main(["--check"]) == 0


def test_a_stale_pointer_skill_is_found_and_removed(
    copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pointer_skills, "ROOT", copy)
    (copy / ".claude/skills/aquarium-gone").mkdir()
    (copy / ".claude/skills/aquarium-main/SKILL.md").write_text("changed\n", encoding="utf-8")
    assert pointer_skills.main(["--check"]) == 1
    assert pointer_skills.main([]) == 0
    assert not (copy / ".claude/skills/aquarium-gone").exists()
    assert pointer_skills.main(["--check"]) == 0


def test_the_pointer_skills_leave_other_skills_and_files_and_make_their_folder(
    copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pointer_skills, "ROOT", copy)
    (copy / ".claude/skills/own-skill").mkdir()
    (copy / ".claude/skills/.DS_Store").write_bytes(b"")
    assert pointer_skills.main(["--check"]) == 0
    assert pointer_skills.main([]) == 0
    assert (copy / ".claude/skills/own-skill").is_dir()
    shutil.rmtree(copy / ".claude/skills")
    assert pointer_skills.main(["--check"]) == 1
    assert pointer_skills.main([]) == 0
    assert pointer_skills.main(["--check"]) == 0


def test_the_path_hints_are_the_ones_their_list_gives() -> None:
    for folder, written in path_hints.wanted(path_hints.areas()).items():
        for name, text in written.items():
            assert (ROOT / folder / name).read_text(encoding="utf-8") == text
    assert path_hints.main(["--check"]) == 0


def test_a_stale_path_hint_is_found_and_removed(
    copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(path_hints, "ROOT", copy)
    (copy / ".cursor/rules/aquarium-gone.mdc").write_text("stale\n", encoding="utf-8")
    assert path_hints.main(["--check"]) == 1
    assert path_hints.main([]) == 0
    assert not (copy / ".cursor/rules/aquarium-gone.mdc").exists()
    assert path_hints.main(["--check"]) == 0
    shutil.rmtree(copy / ".cursor")
    assert path_hints.main(["--check"]) == 1
    assert not (copy / ".cursor").exists()


def test_an_area_keeps_its_prefix_and_names_skills_that_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "hints.toml"
    area = '[[area]]\nname = "{name}"\ndescription = "d"\npaths = ["a/**"]\nskills = ["{skill}"]\n'
    source.write_text(area.format(name="frontend", skill="aquarium-ui"), encoding="utf-8")
    with pytest.raises(ValueError, match="starts with aquarium-"):
        path_hints.areas(source)
    source.write_text(area.format(name="aquarium-x", skill="aquarium-none"), encoding="utf-8")
    monkeypatch.setattr(path_hints, "SOURCE", source)
    assert path_hints.main(["--check"]) == 1
