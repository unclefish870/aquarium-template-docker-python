"""After the merge: checked first, then main up to date and the branch gone (after_merge.py)."""

import json
import subprocess

import pytest

from maintain import after_merge

MERGE = "a" * 40
TIP = "b" * 40
HEAD = "67efd7e" + "d" * 33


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
            "git rev-list --count origin/main..refs/heads/main": "0",
            "git rev-parse HEAD": HEAD,
            "git rev-parse origin/main": HEAD,
            "git ls-remote --heads origin refs/heads/forms": "",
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
        "git rev-parse HEAD",
        "git rev-parse origin/main",
        "git branch -d -- forms",
        "git ls-remote --heads origin refs/heads/forms",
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
        ({"git rev-list --count origin/main..refs/heads/main": "1"}, "origin/main lacks"),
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
    on_github = {"git ls-remote --heads origin refs/heads/forms": f"{TIP}\trefs/heads/forms"}
    kept = after_merge.clean_up("forms", remote=False, sh=Shell(**on_github))
    assert kept[-1] == "branch forms is still on GitHub; --remote deletes it"
    shell = Shell(**on_github)
    assert after_merge.checks("forms", shell, remote=True) == []
    gone = after_merge.clean_up("forms", remote=True, sh=shell)
    assert gone[-1] == "branch forms deleted on GitHub"
    assert "git push --quiet --delete origin refs/heads/forms" in shell.given


def test_a_branch_on_github_with_commits_after_the_merge_stays() -> None:
    """Another computer pushed to the branch after the merge; --remote never loses that."""
    later = "e" * 40
    shell = Shell(
        **{
            "git ls-remote --heads origin refs/heads/forms": f"{later}\trefs/heads/forms",
            f"git branch --remotes --contains {later} --list origin/main": "",
        }
    )
    found = after_merge.checks("forms", shell, remote=True)
    assert found == [
        f"forms on GitHub ({later[:7]}) has commits that origin/main lacks: it stays there"
    ]
    assert after_merge.checks("forms", shell) == []  # without --remote it is not touched


def test_only_the_branch_of_exactly_that_name_counts_on_github() -> None:
    nested = {"git ls-remote --heads origin refs/heads/forms": f"{TIP}\trefs/heads/nested/forms"}
    done = after_merge.clean_up("forms", remote=True, sh=Shell(**nested))
    assert done == ["main at 67efd7e, the same as origin/main", "local branch forms deleted"]


def test_main_that_did_not_move_to_origin_main_stops_the_clean_up() -> None:
    shell = Shell(**{"git rev-parse origin/main": "f" * 40})
    with pytest.raises(SystemExit, match="not moved"):
        after_merge.clean_up("forms", remote=False, sh=shell)
    assert not any(line.startswith("git branch -d") for line in shell.given)


def test_a_missing_git_or_gh_ends_with_a_message(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*_args: object, **_kwargs: object) -> None:
        raise FileNotFoundError(2, "No such file or directory")

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(SystemExit, match=r"^gh: No such file or directory$"):
        after_merge.run(["gh", "pr", "view"])


@pytest.mark.parametrize("branch", ["-d", "--force"])
def test_a_branch_named_like_an_option_is_refused(branch: str) -> None:
    assert "name the merged branch" in after_merge.checks(branch, Shell())[0]
