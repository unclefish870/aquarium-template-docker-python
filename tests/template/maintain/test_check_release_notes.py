"""The page of a release: its fixed form, and who made each change (check_release_notes)."""

import subprocess
from pathlib import Path

import pytest

from maintain import check_release_notes

PULL = "https://github.com/owner/aquarium/pull"
NOTES = f"""\
![Aquarium](https://github.com/owner/aquarium/raw/v1.2.2/.github/readme/aquarium-banner.png)

**Release kind:** `patch` — fixes

## Highlights

Projects can add languages.

## What's Changed

### Security

- **A hole:** closed.

### Code changes

- Copy `scripts/hooks/` by running the update; no account here.

```bash
# a comment in a block of code
## is no heading
```

### Added

- Let projects add languages by @owner in [#28]({PULL}/28)

### Fixed

- **core:** Fix the checks by @owner in [#26]({PULL}/26)

## New Contributors

- @someone made their first contribution in [#27]({PULL}/27)

**Full Changelog:** https://github.com/owner/aquarium/compare/v1.2.1...v1.2.2

All versions: [CHANGELOG.md](https://github.com/owner/aquarium/blob/v1.2.2/CHANGELOG.md)

## Updating an existing project

- a step by step list, free

## Attachments

## Verify

## Release checks
"""


@pytest.fixture
def groups() -> list[str]:
    return check_release_notes.groups()


def test_the_groups_are_those_of_cliff_in_its_order_and_other(groups: list[str]) -> None:
    assert groups == [
        "Added", "Fixed", "Performance", "Changed", "Documentation", "Build and CI", "Tests",
        "Maintenance", "Other",
    ]  # fmt: skip


def test_notes_by_the_rules_pass(groups: list[str]) -> None:
    assert check_release_notes.problems(NOTES, groups) == []
    nobody_new = NOTES.replace("## New Contributors\n", "").replace(
        f"- @someone made their first contribution in [#27]({PULL}/27)\n", ""
    )
    assert check_release_notes.problems(nobody_new, groups) == []


ORDER = "are not once and in this order"
START = "does not start with the banner, the kind and the highlights alone"
HEADINGS = "but only these headings exist, each once and in this order: Security, Migration, Code"


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("## Attachments\n", "", "missing part: ## Attachments"),
        ("## Release checks\n", "## Checks\n", "unknown part: ## Checks"),
        ("## Verify\n", "## Verify\n\n# Title\n", "unknown part: # Title"),
        ("## Attachments\n\n## Verify\n", "## Verify\n\n## Attachments\n", ORDER),
        ("## Verify\n", "## Verify\n\n## Verify\n", ORDER),
        ("**Full Changelog:** ", "Changes: ", "missing part: **Full Changelog:** "),
        ("![Aquarium](", "<!-- a mark -->\n\n![Aquarium](", START),
        ("**Release kind:**", "This release carries everything.\n\n**Release kind:**", START),
        ("## Highlights", "Read this first.\n\n## Highlights", START),
        ("Projects can", "Aquarium is a template. Projects can", "never tells what Aquarium is"),
        ("### Added", "### New features", HEADINGS),
        ("### Added", "### Maintenance", HEADINGS),
        ("### Fixed", "### Added", HEADINGS),
        ("### Security", "### Added", HEADINGS),
        ("Projects can", "### News\n\nProjects can", "a heading outside What's Changed: ### News"),
    ],
)
def test_a_page_of_another_form_is_refused(
    groups: list[str], old: str, new: str, problem: str
) -> None:
    assert old in NOTES
    found = check_release_notes.problems(NOTES.replace(old, new, 1), groups)
    assert any(problem in line for line in found), found


def test_the_subject_of_a_commit_stands_as_it_is(groups: list[str]) -> None:
    """Nobody can change it any more; what is written for the page never tells what Aquarium is."""
    subject, written = "Let projects add languages", "**A hole:** closed."
    notes = NOTES.replace(subject, "Say that Aquarium is a template")
    assert check_release_notes.problems(notes, groups) == []
    first = notes.replace("`patch`", "`first`")
    for page in (first, NOTES.replace(written, "Aquarium is an open template.")):
        found = check_release_notes.problems(page, groups)
        assert len(found) == 1 and "never tells what Aquarium is" in found[0], found


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (f"by @owner in [#28]({PULL}/28)", "by A Name in [`38295a2`](https://example.org)"),
        (f"by @owner in [#26]({PULL}/26)", "by @owner"),
        (f"@someone made their first contribution in [#27]({PULL}/27)", "A Name made it"),
    ],
)
def test_a_line_without_account_or_pull_request_is_refused(
    groups: list[str], old: str, new: str
) -> None:
    found = check_release_notes.problems(NOTES.replace(old, new), groups)
    assert len(found) == 1 and "names no account or no pull request" in found[0]


def test_the_first_release_writes_its_sections_by_hand(groups: list[str]) -> None:
    notes = NOTES.replace("`patch`", "`first`").replace(f" by @owner in [#28]({PULL}/28)", ".")
    assert check_release_notes.problems(notes, groups) == []


def test_a_trace_in_the_notes_is_refused(groups: list[str]) -> None:
    found = check_release_notes.problems(NOTES + "\nAs in " + "E" + "952.\n", groups)
    assert found and "decision number" in found[0]


def test_the_command_line_reads_a_file_or_a_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    notes = tmp_path / "notes.md"
    notes.write_text(NOTES, encoding="utf-8")
    assert check_release_notes.main([str(notes)]) == 0

    def gh(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        assert command[:4] == ["gh", "release", "view", "v1.2.2"]
        return subprocess.CompletedProcess(command, 0, NOTES.replace("by @owner", "by A"), "")

    monkeypatch.setattr(subprocess, "run", gh)
    assert check_release_notes.main(["--tag", "v1.2.2"]) == 1
    assert "release notes: line" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        check_release_notes.main([])


def test_a_bot_of_github_is_an_account(groups: list[str]) -> None:
    """Dependabot's pull requests name `@dependabot[bot]`, as standards_release.py writes it."""
    notes = NOTES.replace("by @owner in [#26]", "by @dependabot[bot] in [#26]").replace(
        "@someone made", "@dependabot[bot] made"
    )
    assert check_release_notes.problems(notes, groups) == []


def test_an_empty_page_is_no_release(groups: list[str]) -> None:
    found = check_release_notes.problems("", groups)
    assert "missing part: **Release kind:** `" in found
    assert "missing part: ## What's Changed" in found


def test_a_missing_gh_or_file_ends_with_a_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(*_args: object, **_kwargs: object) -> None:
        raise FileNotFoundError(2, "No such file or directory")

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(SystemExit, match=r"^gh: No such file or directory$"):
        check_release_notes.main(["--tag", "v1.2.2"])
    with pytest.raises(SystemExit, match="No such file or directory"):
        check_release_notes.main([str(tmp_path / "none.md")])
