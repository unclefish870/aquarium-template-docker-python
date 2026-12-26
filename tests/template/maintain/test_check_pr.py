"""A pull request to Aquarium: title, branch and description (scripts/maintain/check_pr.py)."""

import json
import subprocess
from pathlib import Path

import pytest

from maintain import check_pr

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

BODY = """\
Intro lines before the sections are fine.

## What and why

Issue forms, so that a report arrives with what is needed.

## Changes

- three forms and their settings

## Checks

- `scripts/gates full` on x86-64 and ARM64
- the unit and structural tests of the tools

## Notes

More sections may follow.
"""


def test_a_pull_request_by_the_rules_passes() -> None:
    assert check_pr.problems("feat: add issue forms", "issue-forms", BODY) == []


def test_a_second_variant_makes_the_section_on_variants_a_duty() -> None:
    title, both = "feat: add issue forms", ["cove", "reef"]
    assert check_pr.problems(title, "issue-forms", BODY, ["reef"]) == []
    missing = check_pr.problems(title, "issue-forms", BODY, both)
    assert [problem.split(":")[1] for problem in missing] == [
        " ## Variants says nothing about Cove",
        " ## Variants says nothing about Reef",
    ]
    said = BODY + "\n## Variants\n\n- Cove: not affected, it has no log\n- Reef: changed, the log\n"
    assert check_pr.problems(title, "issue-forms", said, both) == []
    assert check_pr.problems("fix(reef): fold the log", "fold-log", said, both) == []
    assert check_pr.problems("fix(cove): fold the log", "fold-log", said, both) == [
        "title: the scope cove, but reef changes too"
    ]


def test_a_release_has_its_own_branch_and_title() -> None:
    title = "chore(release): prepare v1.2.2"
    assert check_pr.problems(title, "release-1.2.2", BODY) == []
    assert any("release branch" in p for p in check_pr.problems("feat: x", "release-1.2.2", BODY))
    assert any("release-1.2.2" in p for p in check_pr.problems(title, "release-notes", BODY))
    assert any("release-1.2.2" in p for p in check_pr.problems(title, "release-1.2.3", BODY))


@pytest.mark.parametrize(
    ("title", "problem"),
    [
        ("Feat: Add forms.", "the subject is not"),
        ("feat: Add forms", "starts in lowercase"),
        ("Merge branch 'main' into forms", "not the subject of a merge"),
        ("feat: add forms for " + "E" + "1016", "decision number"),
        ("feat: ok\n\nextra line", "one line"),
        ('Revert "feat: add forms"', "not the subject of a merge"),
    ],
)
def test_a_title_against_the_rules_is_refused(title: str, problem: str) -> None:
    assert any(problem in found for found in check_pr.problems(title, "issue-forms", BODY))


@pytest.mark.parametrize(
    ("branch", "problem"),
    [
        ("main", "never from main"),
        ("Issue_Forms", "lowercase words with hyphens"),
        ("m3-issue-forms", "a milestone or a step"),
        ("issue-forms-s2a", "a milestone or a step"),
        ("languages-s1f", "a milestone or a step"),
        ("m14-s2", "a milestone or a step"),
        ("m" + "w7c-tests", "a milestone or a step"),
        ("", "lowercase words with hyphens"),
    ],
)
def test_a_branch_against_the_rules_is_refused(branch: str, problem: str) -> None:
    assert any(problem in found for found in check_pr.problems("feat: add forms", branch, BODY))


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        (BODY.replace("## What and why", "## Why"), "missing sections: ## What and why"),
        (
            BODY.replace("## Changes", "## Swap").replace("## What and why", "## Changes"),
            "missing sections: ## What and why",
        ),
        ("## Changes\n\n- a\n\n## What and why\n\nb\n\n## Checks\n\n- c\n", "in the order"),
        (BODY.replace("- three forms and their settings", ""), "## Changes is empty"),
        (BODY.replace("- the unit", "the unit"), "is a list"),
        (BODY.replace("- the unit and structural tests", "- the README tests"), "only reads"),
        (BODY.replace("the unit", "American English and the unit"), "only reads"),
        (BODY + "\nGenerated" + " with [Claude Code](https://example.org)\n", "an AI tool"),
        (BODY + "\nDas ist " + "nicht fertig.\n", "German"),
        (
            BODY.replace("- `scripts/gates full`", "- `pytest tests/structure/test_readme.py`"),
            "only reads",
        ),
        (BODY + "\n## Checks\n\n- typos\n", "## Checks comes twice"),
    ],
)
def test_a_description_against_the_rules_is_refused(body: str, problem: str) -> None:
    assert any(problem in found for found in check_pr.problems("feat: add forms", "forms", body))


@pytest.mark.parametrize("branch", ["fix-s3-backup", "fix-m1-build", "s3-upload", "md5-check"])
def test_a_word_that_looks_like_a_step_is_no_step(branch: str) -> None:
    """S3 storage and an Apple M1 are things a branch names, not steps of a plan."""
    assert check_pr.branch_problems(branch) == []


def test_a_check_that_proves_a_change_to_a_text_check_counts() -> None:
    """A pull request that changes the check for American English names the test of it."""
    line = "- `pytest tests/structure/test_repository.py` (American English check)"
    body = BODY.replace("- the unit and structural tests of the tools", line)
    assert check_pr.problems("fix: say period", "fix-period", body) == []


TEMPLATE = Path(__file__).resolve().parents[3] / ".github" / "pull_request_template.md"


def test_the_template_is_refused_until_it_is_filled_in() -> None:
    """The template's hints count as nothing: an untouched template has empty sections."""
    template = TEMPLATE.read_text(encoding="utf-8")
    assert check_pr.body_problems(template) == [
        f"description: {heading} is empty" for heading in check_pr.SECTIONS
    ]


def test_a_filled_in_template_passes_with_its_hints_left_in() -> None:
    filled = TEMPLATE.read_text(encoding="utf-8")
    for heading, text in zip(
        check_pr.SECTIONS,
        ("Closes #12.", "- the start hook", "- `scripts/gates fast`"),
        strict=True,
    ):
        filled = filled.replace(f"{heading}\n", f"{heading}\n\n{text}\n", 1)
    assert check_pr.problems("feat: add the start hook", "start-hook", filled) == []


def test_a_heading_inside_a_code_block_is_no_section() -> None:
    body = BODY.replace("- three forms", "```text\n## What and why\n```\n\n- three forms")
    assert check_pr.problems("feat: add forms", "forms", body) == []


def test_a_check_may_go_on_over_an_indented_line() -> None:
    body = BODY.replace("on x86-64 and ARM64", "on x86-64\n  and on ARM64")
    assert check_pr.problems("feat: add forms", "forms", body) == []


def test_the_command_line_checks_a_pull_request_to_come(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    body = tmp_path / "body.md"
    body.write_text(BODY, encoding="utf-8")
    args = ["--title", "feat: add forms", "--branch", "forms", "--body-file", str(body)]
    assert check_pr.main(args) == 0
    assert check_pr.main(["--title", "feat: x", "--branch", "main", "--body-file", str(body)]) == 1
    assert "pull request: branch:" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        check_pr.main(["--title", "feat: x"])
    assert check_pr.main(["--title", "", "--branch", "forms", "--body-file", str(body)]) == 1
    assert "pull request: title:" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="No such file or directory"):
        check_pr.main(["--title", "feat: x", "--branch", "x", "--body-file", str(tmp_path / "no")])


def test_a_missing_gh_ends_with_a_message(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*_args: object, **_kwargs: object) -> None:
        raise FileNotFoundError(2, "No such file or directory")

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(SystemExit, match=r"^gh: No such file or directory$"):
        check_pr.main(["--pr", "1"])


def test_the_command_line_asks_github_for_a_pull_request(monkeypatch: pytest.MonkeyPatch) -> None:
    answer = {"title": "feat: add forms", "headRefName": "forms", "body": BODY}

    def gh(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        assert command[:4] == ["gh", "pr", "view", "33"]
        return subprocess.CompletedProcess(command, 0, json.dumps(answer), "")

    monkeypatch.setattr(subprocess, "run", gh)
    assert check_pr.main(["--pr", "33"]) == 0
