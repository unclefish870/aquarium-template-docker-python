"""The notes of a release: each change names its account and pull request (check_release_notes)."""

import subprocess
from pathlib import Path

import pytest

from maintain import check_release_notes

PULL = "https://github.com/owner/aquarium/pull"
NOTES = f"""\
**Release kind:** `patch` — fixes

## What's Changed

### Code changes

- Copy `scripts/hooks/` by running the update; no account here.

### Added

- Let projects add languages by @owner in [#28]({PULL}/28)

### Fixed

- **core:** Fix the checks by @owner in [#26]({PULL}/26)

## New Contributors

- @someone made their first contribution in [#27]({PULL}/27)

## Updating an existing project

- a step by step list, free
"""


@pytest.fixture
def groups() -> set[str]:
    return check_release_notes.groups()


def test_the_groups_are_those_of_cliff_and_other(groups: set[str]) -> None:
    assert {"Added", "Fixed", "Maintenance", "Other"} <= groups
    assert "Code changes" not in groups


def test_notes_by_the_rules_pass(groups: set[str]) -> None:
    assert check_release_notes.problems(NOTES, groups) == []


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (f"by @owner in [#28]({PULL}/28)", "by A Name in [`38295a2`](https://example.org)"),
        (f"by @owner in [#26]({PULL}/26)", "by @owner"),
        (f"@someone made their first contribution in [#27]({PULL}/27)", "A Name made it"),
    ],
)
def test_a_line_without_account_or_pull_request_is_refused(
    groups: set[str], old: str, new: str
) -> None:
    found = check_release_notes.problems(NOTES.replace(old, new), groups)
    assert len(found) == 1 and "names no account or no pull request" in found[0]


def test_the_first_release_writes_its_sections_by_hand(groups: set[str]) -> None:
    notes = "**Release kind:** `first` — the first\n\n## What's Changed\n\n### Added\n\n- All.\n"
    assert check_release_notes.problems(notes, groups) == []


def test_a_trace_in_the_notes_is_refused(groups: set[str]) -> None:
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


def test_a_bot_of_github_is_an_account(groups: set[str]) -> None:
    """Dependabot's pull requests name `@dependabot[bot]`, as standards_release.py writes it."""
    notes = NOTES.replace("by @owner in [#26]", "by @dependabot[bot] in [#26]").replace(
        "@someone made", "@dependabot[bot] made"
    )
    assert check_release_notes.problems(notes, groups) == []


@pytest.mark.parametrize("notes", ["", "## Highlights\n\n- something\n"])
def test_notes_without_their_kind_or_changes_are_refused(groups: set[str], notes: str) -> None:
    found = check_release_notes.problems(notes, groups)
    assert found == ["the notes have no '**Release kind:**' or no '## What's Changed'"]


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
