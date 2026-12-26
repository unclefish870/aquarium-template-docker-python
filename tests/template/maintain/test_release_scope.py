"""What a release would hold and what is still open (scripts/maintain/release_scope.py)."""

import json
import re
import subprocess

import pytest

import blocks
import standards_release
from maintain import release_scope

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

LOG = "git log --first-parent --format=%s v1.10.0..origin/main"
TAGS = "git tag --list v* --merged origin/main"
BLOCKS = "git show origin/main:config/build/blocks.toml"
ISSUES = "gh issue list --state open --limit 1000 --json number,title,labels"


class Shell:
    """Answers commands from a table and keeps every command it was given."""

    def __init__(self, **changed: str) -> None:
        issues = [
            {"number": 12, "title": "docs: b", "labels": [{"name": "docs"}, {"name": "bug"}]},
            {"number": 7, "title": "feat: a", "labels": []},
        ]
        self.answers = {
            TAGS: "v1.9.0\nv1.10.0\nv1.11.0-rc.1\nvnext",
            LOG: "fix(web): c (#33)\nchore: d (#32)\nfix!: b (#31)\nfeat: a (#30)\nno type",
            ISSUES: json.dumps(issues),
            BLOCKS: (
                '[core]\nfiles = ["src/a.py"]\n[block.b]\nfiles = ["src/b/**"]\n'
                "[block.bare]\n[language.de]\nfiles = ['de.json']\n[project]\nfiles = ['own.py']\n"
            ),
        }
        self.answers.update(changed)
        self.given: list[str] = []

    def __call__(self, command: list[str]) -> str:
        """The answer of the table; the files of a comparison for `git diff`, else nothing."""
        line = " ".join(command)
        self.given.append(line)
        if line.startswith("git diff --name-only v1.10.0..origin/main -- "):
            return self.answers.get("git diff", "")
        return self.answers.get(line, "")


def test_the_scope_names_the_changes_by_type_the_core_and_every_open_issue() -> None:
    shell = Shell(**{"git diff": "src/app/a.py\nscripts/gates"})
    assert release_scope.scope(shell) == [
        "Merged on main since v1.10.0: 4 pull requests, 1 other commit",
        "  feat (1)",
        "    feat: a (#30)",
        "  fix (2)",
        "    fix(web): c (#33)",
        "    fix!: b (#31)",
        "  chore (1)",
        "    chore: d (#32)",
        "  other (1)",
        "    no type",
        "Code of Aquarium Core: changed (2 files)",
        "Open issues: 2",
        "  #7 feat: a [no label]",
        "  #12 docs: b [bug, docs]",
    ]
    assert shell.given[0] == "git fetch --quiet origin"  # main as GitHub has it, tags included
    # The files of Aquarium Core as origin/main lists them, whatever is checked out.
    assert (
        "git diff --name-only v1.10.0..origin/main -- :(glob)src/a.py :(glob)src/b/**"
        " :(glob)de.json :(exclude).agents/ :(exclude).claude/skills/ :(exclude)chat/"
        " :(exclude)AGENTS.md"
    ) in shell.given


def test_nothing_new_is_said_as_plainly() -> None:
    assert release_scope.scope(Shell(**{LOG: "", ISSUES: "[]"})) == [
        "Merged on main since v1.10.0: 0 pull requests",
        "Code of Aquarium Core: unchanged",
        "Open issues: 0",
    ]


def test_a_repository_without_a_release_ends_with_a_message() -> None:
    with pytest.raises(SystemExit, match="no release tag"):
        release_scope.scope(Shell(**{TAGS: "v2.0.0-rc.1"}))


def test_a_failing_command_ends_with_its_message(monkeypatch: pytest.MonkeyPatch) -> None:
    done = subprocess.CompletedProcess([], 1, "", "gh: not signed in\n")
    monkeypatch.setattr(subprocess, "run", lambda *_args, **_options: done)
    with pytest.raises(SystemExit, match=re.escape("gh issue list: gh: not signed in")):
        release_scope.run(["gh", "issue", "list"])


def test_git_finds_the_files_of_aquarium_core_as_the_manifest_gives_them() -> None:
    """The tool lets Git match the globs of blocks.toml: the same files as scripts/prune.py."""
    assert release_scope.UPDATED_ALONE == standards_release._UPDATED_ALONE
    paths = release_scope.core_paths((blocks.ROOT / release_scope.MANIFEST).read_text("utf-8"))
    listing = subprocess.run(  # noqa: S603 - git with the pathspecs under test
        ["git", "ls-files", "-co", "--exclude-standard", "-z", "--", *paths],  # noqa: S607
        cwd=blocks.ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    found = {name for name in listing.stdout.split("\0") if (blocks.ROOT / name).is_file()}
    assert found == {
        name
        for name in blocks.files()
        if blocks.core_owned(name) and not name.startswith(release_scope.UPDATED_ALONE)
    }
