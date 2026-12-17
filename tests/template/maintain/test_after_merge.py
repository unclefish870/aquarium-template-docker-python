"""After the merge: checked first, then main up to date and the branch gone (after_merge.py)."""

import json

import pytest

from maintain import after_merge

MERGE = "a" * 40
TIP = "b" * 40


class Shell:
    """Answers commands from a table and keeps every command it was given."""

    def __init__(self, **changed: str) -> None:
        self.answers = {
            "git status --porcelain": "",
            "gh pr view forms --json state,number,mergeCommit": json.dumps(
                {"state": "MERGED", "number": 33, "mergeCommit": {"oid": MERGE}}
            ),
            "git fetch --prune origin": "",
            f"git rev-list --parents -n 1 {MERGE}": f"{MERGE} {'c' * 40} {TIP}",
            "git rev-parse refs/heads/forms": TIP,
            f"git branch --remotes --contains {TIP} --list origin/main": "  origin/main",
            "git rev-parse --short HEAD": "67efd7e",
            "git ls-remote --heads origin forms": "",
        }
        self.answers.update(changed)
        self.given: list[str] = []

    def __call__(self, command: list[str]) -> str:
        """The answer of the table, or nothing."""
        line = " ".join(command)
        self.given.append(line)
        return self.answers.get(line, "")


def test_a_merged_branch_is_cleaned_up() -> None:
    assert after_merge.checks("forms", Shell()) == []
    shell = Shell()
    done = after_merge.clean_up("forms", remote=False, sh=shell)
    assert done == ["main at 67efd7e, the same as origin/main", "local branch forms deleted"]
    assert shell.given == [
        "git switch --quiet main",
        "git merge --ff-only --quiet origin/main",
        "git rev-parse --short HEAD",
        "git branch -d forms",
        "git ls-remote --heads origin forms",
    ]


@pytest.mark.parametrize(
    ("changed", "problem"),
    [
        ({"git status --porcelain": " M a.py"}, "the working tree has changes"),
        (
            {
                "gh pr view forms --json state,number,mergeCommit": json.dumps(
                    {"state": "OPEN", "number": 33, "mergeCommit": None}
                )
            },
            "#33 of forms is open, not merged",
        ),
        (
            {f"git rev-list --parents -n 1 {MERGE}": f"{MERGE} {TIP}"},
            "not merged by a merge commit",
        ),
        ({f"git branch --remotes --contains {TIP} --list origin/main": ""}, "not in origin/main"),
    ],
)
def test_nothing_is_changed_while_a_check_fails(changed: dict[str, str], problem: str) -> None:
    shell = Shell(**changed)
    found = after_merge.checks("forms", shell)
    assert any(problem in line for line in found)
    assert not any(line.startswith(("git switch", "git branch -d")) for line in shell.given)


@pytest.mark.parametrize("branch", ["main", ""])
def test_main_itself_is_never_cleaned_up(branch: str) -> None:
    assert "name the merged branch" in after_merge.checks(branch, Shell())[0]


def test_a_branch_still_on_github_goes_only_with_remote() -> None:
    on_github = {"git ls-remote --heads origin forms": f"{TIP}\trefs/heads/forms"}
    kept = after_merge.clean_up("forms", remote=False, sh=Shell(**on_github))
    assert kept[-1] == "branch forms is still on GitHub; --remote deletes it"
    shell = Shell(**on_github)
    gone = after_merge.clean_up("forms", remote=True, sh=shell)
    assert gone[-1] == "branch forms deleted on GitHub"
    assert "git push --quiet origin --delete forms" in shell.given
