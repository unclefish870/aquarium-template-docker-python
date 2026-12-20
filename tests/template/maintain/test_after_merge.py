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
        pr_view = json.dumps(
            {
                "state": "MERGED",
                "number": 33,
                "mergeCommit": {"oid": MERGE},
                "headRefOid": TIP,
                "headRefName": "forms",
            }
        )
        self.answers = {
            "git status --porcelain": "",
            "gh pr view forms --json state,number,mergeCommit,headRefOid,headRefName": pr_view,
            "gh pr view 33 --json state,number,mergeCommit,headRefOid,headRefName": pr_view,
            "gh pr view 33 --json headRefName": json.dumps({"headRefName": "forms"}),
            "git fetch --prune origin": "",
            f"git rev-list --parents -n 1 {MERGE}": f"{MERGE} {'c' * 40}",
            f"git branch --remotes --contains {MERGE} --list origin/main": "  origin/main",
            "git for-each-ref --format=%(objectname)\t%(refname) refs/heads/forms": (
                f"{TIP}\trefs/heads/forms"
            ),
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
        "git for-each-ref --format=%(objectname)\t%(refname) refs/heads/forms",
        "git branch -D -- forms",
        "git ls-remote --heads origin refs/heads/forms",
    ]


@pytest.mark.parametrize(
    ("changed", "problem"),
    [
        ({"git status --porcelain": " M a.py"}, "the working tree has changes"),
        (
            {
                "gh pr view forms --json state,number,mergeCommit,headRefOid,headRefName": (
                    json.dumps(
                        {
                            "state": "OPEN",
                            "number": 33,
                            "mergeCommit": None,
                            "headRefOid": TIP,
                            "headRefName": "forms",
                        }
                    )
                )
            },
            "#33 of forms is open, not merged",
        ),
        (
            {
                "gh pr view 33 --json state,number,mergeCommit,headRefOid,headRefName": json.dumps(
                    {
                        "state": "MERGED",
                        "number": 33,
                        "mergeCommit": {"oid": MERGE},
                        "headRefOid": TIP,
                        "headRefName": "main",
                    }
                )
            },
            "invalid head branch 'main'",
        ),
        (
            {f"git rev-list --parents -n 1 {MERGE}": f"{MERGE} {'c' * 40} {TIP}"},
            "not merged by squash and merge",
        ),
        (
            {f"git branch --remotes --contains {MERGE} --list origin/main": ""},
            "not in origin/main",
        ),
        (
            {
                "git for-each-ref --format=%(objectname)\t%(refname) refs/heads/forms": (
                    f"{'e' * 40}\trefs/heads/forms"
                )
            },
            "differs from merged PR head",
        ),
        ({"git rev-list --count origin/main..refs/heads/main": "1"}, "origin/main lacks"),
    ],
)
def test_nothing_is_changed_while_a_check_fails(changed: dict[str, str], problem: str) -> None:
    shell = Shell(**changed)
    ref = "33" if any("view 33 " in key for key in changed) else "forms"
    found = after_merge.checks(ref, shell)
    assert any(problem in line for line in found)
    assert not any(line.startswith(("git switch", "git branch -D")) for line in shell.given)


def test_pr_mode_succeeds_after_delete_branch_and_still_reports_replies_due(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """After `--squash --delete-branch`, the local branch is gone and replies still run."""
    shell = _issue_shell("reporter", [], ref="33")
    shell.answers["git for-each-ref --format=%(objectname)\t%(refname) refs/heads/forms"] = (
        f"{TIP}\trefs/heads/forms/nested"
    )
    monkeypatch.setattr(after_merge, "run", shell)
    assert after_merge.main(["--pr", "33"]) == 0
    out = capsys.readouterr().out
    assert "main at 67efd7e, the same as origin/main" in out
    assert "local branch forms already deleted" in out
    assert "reply due: issue #12 of @reporter is fixed by #33" in out
    assert not any(line.startswith("git branch -D") for line in shell.given)


@pytest.mark.parametrize("argv", [["--pr", "33", "forms"], ["--pr", "0"]])
def test_conflicting_or_non_positive_pr_arguments_fail(argv: list[str]) -> None:
    with pytest.raises(SystemExit):
        after_merge.main(argv)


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
        f"forms on GitHub ({later[:7]}) differs from merged PR head ({TIP[:7]}): it stays there"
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
    assert not any(line.startswith("git branch -D") for line in shell.given)


def test_a_missing_git_or_gh_ends_with_a_message(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*_args: object, **_kwargs: object) -> None:
        raise FileNotFoundError(2, "No such file or directory")

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(SystemExit, match=r"^gh: No such file or directory$"):
        after_merge.run(["gh", "pr", "view"])


@pytest.mark.parametrize("branch", ["-d", "--force"])
def test_a_branch_named_like_an_option_is_refused(branch: str) -> None:
    assert "name the merged branch" in after_merge.checks(branch, Shell())[0]


def _issue_shell(
    author: str | None,
    comments: list[dict[str, object]],
    state: str = "closed",
    *,
    ref: str = "forms",
) -> Shell:
    """A merged pull request #33 that closed issue #12; `ada` maintains, everyone else reads.

    gh itself runs the filters of jq: the shell answers what they give. `None` is a deleted
    account, which GitHub gives without a user.
    """
    closed_by = (
        "gh api graphql -F owner={owner} -F name={repo} -F number=33"
        f" -f query={after_merge.CLOSED_BY} --jq {after_merge.OWN_ISSUES}"
    )
    written = "\n".join(f"{c['created_at']}\t{c['user'] or ''}" for c in comments)
    answers = {
        f"gh pr view {ref} --json number,mergedAt": json.dumps(
            {"number": 33, "mergedAt": "2026-12-17T20:00:00Z"}
        ),
        closed_by: "12",
        "gh api repos/{owner}/{repo}/issues/12": json.dumps(
            {"user": author and {"login": author}, "state": state}
        ),
        "gh api --paginate repos/{owner}/{repo}/issues/12/comments?per_page=100"
        f" --jq {after_merge.COMMENTS}": written,
    }
    for login, permission in (("ada", "write"), ("reporter", "read"), ("owner", "admin")):
        answers[
            f"gh api repos/{{owner}}/{{repo}}/collaborators/{login}/permission --jq .permission"
        ] = permission
    return Shell(**answers)


def test_a_fixed_issue_of_someone_else_waits_for_its_reply() -> None:
    found = after_merge.replies_due("forms", _issue_shell("reporter", []))
    assert found == [
        "issue #12 of @reporter is fixed by #33: thank them, say what was fixed and the release"
        " it ships with (MAINTAINING.md)"
    ]
    still_open = after_merge.replies_due("forms", _issue_shell("reporter", [], state="open"))
    assert still_open == [
        "issue #12 of @reporter is fixed by #33: thank them, say what was fixed and the release"
        " it ships with, then close it (MAINTAINING.md)"
    ]


@pytest.mark.parametrize(
    ("author", "comments"),
    [
        ("owner", []),  # a maintainer's own issue needs no reply
        ("ada", []),
        ("reporter", [{"user": "ada", "created_at": "2026-12-17T20:05:00Z"}]),
    ],
)
def test_no_reply_is_due_for_a_maintainer_or_after_one(
    author: str, comments: list[dict[str, object]]
) -> None:
    assert after_merge.replies_due("forms", _issue_shell(author, comments)) == []


@pytest.mark.parametrize(
    "comment",
    [
        {"user": "ada", "created_at": "2026-12-17T19:00:00Z"},  # before the merge
        {"user": "reporter", "created_at": "2026-12-17T20:05:00Z"},  # not a maintainer
    ],
)
def test_only_a_maintainer_answering_after_the_merge_counts_as_the_reply(
    comment: dict[str, object],
) -> None:
    assert len(after_merge.replies_due("forms", _issue_shell("reporter", [comment]))) == 1


def test_a_deleted_account_is_neither_a_maintainer_nor_a_crash() -> None:
    comments: list[dict[str, object]] = [{"user": None, "created_at": "2026-12-17T20:05:00Z"}]
    assert after_merge.replies_due("forms", _issue_shell("reporter", comments)) != []
    found = after_merge.replies_due("forms", _issue_shell(None, []))
    assert found[0].startswith("issue #12 of @ghost is fixed by #33")


def test_only_the_issues_of_this_repository_and_every_page_of_comments_count() -> None:
    assert "repository{nameWithOwner}" in after_merge.CLOSED_BY
    assert "select(.repository.nameWithOwner == $repo.nameWithOwner)" in after_merge.OWN_ISSUES
    shell = _issue_shell("reporter", [])
    after_merge.replies_due("forms", shell)
    assert any(line.startswith("gh api --paginate ") for line in shell.given)
