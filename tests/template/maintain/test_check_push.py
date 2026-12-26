"""The lock before a push (check_push.py): only what was green here goes to GitHub."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from maintain import check_push, session_start

ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = "maker/aquarium-template"
ADDRESS = f"git@github.com:{TEMPLATE}.git"
NOTHING = "0" * 40
ENV = {
    **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}
# `gh` of the test: it answers from a file by its first words, and fails without one.
GH = """#!{python}
import json, pathlib, sys
answers = json.loads(pathlib.Path({answers!r}).read_text(encoding="utf-8"))
with open({asked!r}, "a", encoding="utf-8") as asked:
    asked.write(" ".join(sys.argv[1:]) + "\\n")
key = " ".join(sys.argv[1:3])
if key == "run list" and "--commit" in sys.argv:
    key = "run list --commit"
if key not in answers:
    sys.exit("could not reach GitHub")
sys.stdout.write(json.dumps(answers[key]))
"""


class Clone:
    """A clone of the template with a branch `work`, its green state and a `gh` that answers."""

    def __init__(self, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.path = folder / "clone"
        self.answers = folder / "answers.json"
        self.asked = folder / "asked.txt"
        self.asked.touch()
        (self.path / "config" / "build").mkdir(parents=True)
        (self.path / "config/build/targets.toml").write_text(
            f'[standards]\nversion = "1.4.0"\nrepository = "https://github.com/{TEMPLATE}"\n',
            encoding="utf-8",
        )
        (self.path / "scripts/hooks").mkdir(parents=True)
        shutil.copy(ROOT / "scripts/hooks/pre-push", self.path / "scripts/hooks/pre-push")
        (self.path / "scripts/maintain").mkdir()
        for name in ("__init__.py", "check_push.py", "session_start.py", "guard_command.py"):
            shutil.copy(ROOT / "scripts/maintain" / name, self.path / "scripts/maintain" / name)
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", ADDRESS)
        self.commit("chore: start", "The start.")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("switch", "-q", "-c", "work")
        self.commit("feat: work", "The work.")
        tools = folder / "bin"
        tools.mkdir()
        gh = tools / "gh"
        gh.write_text(
            GH.format(python=sys.executable, answers=str(self.answers), asked=str(self.asked)),
            encoding="utf-8",
        )
        gh.chmod(0o755)
        self.github()
        monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.setattr(check_push, "ROOT", self.path)
        monkeypatch.setattr(session_start, "ROOT", self.path)
        monkeypatch.setattr(session_start, "TARGETS", self.path / "config/build/targets.toml")

    def git(self, *args: str) -> str:
        """What Git answers in the clone."""
        who = ("-c", "user.name=a", "-c", "user.email=a@example.org")
        done = subprocess.run(  # noqa: S603 - git with fixed arguments
            ["git", *who, *args],  # noqa: S607 - git from PATH
            cwd=self.path,
            env=ENV,
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout.strip()

    def commit(self, subject: str, body: str) -> str:
        """A commit that changes something; its ID."""
        with (self.path / "work.txt").open("a", encoding="utf-8") as text:
            text.write(f"{subject}\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", subject, "-m", body)
        return self.git("rev-parse", "HEAD")

    def green(self, name: str = "green") -> None:
        """The state of now is recorded as green."""
        folder = self.path / ".git" / "aquarium"
        folder.mkdir(exist_ok=True)
        tree = self.git("rev-parse", "HEAD^{tree}")
        (folder / name).write_text(f"{tree}\n", encoding="utf-8")

    def github(
        self,
        *,
        pull_request: bool = False,
        going: bool = False,
        main: str = "",
        event: str = "pull_request",
        branch: str = "other",
    ) -> None:
        """What GitHub answers."""
        status = "in_progress" if going else "completed"
        run = {"status": status, "workflowName": "CI", "headBranch": branch, "event": event}
        own = {**run, "status": "in_progress", "event": "dynamic"}
        after = [{"event": "push", "conclusion": main}] if main else []
        answers = {
            "run list": [run, own],
            "run list --commit": after,
            "pr list": [{"number": 7}] if pull_request else [],
        }
        self.answers.write_text(json.dumps(answers), encoding="utf-8")

    def push(self, ref: str = "refs/heads/work", commit: str = "HEAD", to: str = ADDRESS) -> str:
        """Why the push is refused, or "" when it goes out."""
        sha = commit if commit == NOTHING else self.git("rev-parse", commit)
        try:
            check_push.check_push(to, f"refs/heads/x {sha} {ref} {NOTHING}\n")
        except check_push.RefusedError as reason:
            return str(reason)
        return ""

    def run(self, branch: str = "") -> str:
        """Why a new pull request or a run by hand is refused, or ""."""
        try:
            check_push.check_run(branch)
        except check_push.RefusedError as reason:
            return str(reason)
        return ""


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Clone:
    return Clone(tmp_path, monkeypatch)


def test_only_the_state_that_was_green_here_goes_out(clone: Clone) -> None:
    assert "check_push.py ready" in clone.push()
    clone.green("push-green")
    assert clone.push() == ""
    clone.commit("feat: one more", "After the gates.")
    assert "was not green here" in clone.push()


def test_a_release_branch_needs_its_proof_too(clone: Clone) -> None:
    clone.green()
    refused = clone.push("refs/heads/release-1.5.0-rc.1")
    assert "release_proof.py 1.5.0-rc.1 [PROJECT]`" in refused
    clone.green("release-green")
    assert clone.push("refs/heads/release-1.5.0-rc.1") == ""
    clone.commit("docs: one more word", "After the proof.")
    clone.green()
    assert "no proof" in clone.push("refs/heads/release-1.5.0-rc.1")


def test_main_takes_no_push(clone: Clone) -> None:
    clone.green()
    assert "main takes no push" in clone.push("refs/heads/main")
    assert "main takes no push" in clone.push("refs/heads/main", NOTHING)


@pytest.mark.parametrize("tag", ["v1.5", "1.5.0", "v1.5.0-beta.1", "v1.5.0-rc1", "v1.5.0-rc.0"])
def test_a_tag_has_the_form_of_a_release(clone: Clone, tag: str) -> None:
    clone.github(main="success")
    assert "has not the form" in clone.push(f"refs/tags/{tag}", "main")


@pytest.mark.parametrize("tag", ["v1.5.0", "v1.5.0-rc.1"])
def test_a_tag_stands_on_main_with_a_green_run(clone: Clone, tag: str) -> None:
    ref = f"refs/tags/{tag}"
    clone.github(main="success")
    assert "is not on origin/main" in clone.push(ref, "work")
    assert clone.push(ref, "main") == ""
    clone.github(main="failure")
    assert "is not green" in clone.push(ref, "main")
    clone.github()
    assert "is not green" in clone.push(ref, "main")
    clone.github(main="success", going=True)
    assert "a run is going" in clone.push(ref, "main")


def test_a_push_that_starts_tests_waits_for_the_run_that_is_going(clone: Clone) -> None:
    clone.green()
    clone.github(going=True)
    assert clone.push() == ""  # without a pull request it starts none
    clone.github(going=True, pull_request=True)
    assert "a run is going on GitHub (CI on other)" in clone.push()
    clone.github(pull_request=True)
    assert clone.push() == ""


def test_unfinished_work_goes_out_only_where_it_starts_no_tests(clone: Clone) -> None:
    clone.commit("feat: half of it", "What is there.\n\nUnfinished: the page and its tests.")
    clone.github(going=True)
    assert clone.push() == ""
    assert "no proof" in clone.push("refs/heads/release-1.5.0") or "not green" in clone.push(
        "refs/heads/release-1.5.0"
    )
    clone.github(pull_request=True)
    assert "was not green here" in clone.push()
    clone.commit("feat: more", "It is no longer Unfinished: here.")
    clone.github()
    assert "was not green here" in clone.push()


def test_deleted_branches_and_staged_files_go_through_and_nothing_unknown(clone: Clone) -> None:
    assert clone.push("refs/heads/old", NOTHING) == ""
    assert clone.push(f"refs/toolchain/{'a' * 64}") == ""
    assert clone.push(f"refs/toolchain/{'a' * 64}", NOTHING) == ""
    assert "deleted only with the maintainer's yes" in clone.push("refs/tags/v1.4.0", NOTHING)
    assert "neither a branch nor a tag" in clone.push("refs/notes/commits")


@pytest.mark.parametrize("ref", ["refs/heads/work", "refs/tags/v1.5.0"])
def test_without_an_answer_of_github_nothing_goes_out(clone: Clone, ref: str) -> None:
    clone.green()
    clone.answers.write_text("{}", encoding="utf-8")
    assert "could not reach GitHub" in clone.push(ref, "main" if "tags" in ref else "HEAD")


@pytest.mark.parametrize(
    ("address", "own"),
    [
        (f"https://github.com/{TEMPLATE}", True),
        (f"https://github.com/{TEMPLATE}.git/", True),
        (f"ssh://git@github.com/{TEMPLATE.upper()}.git", True),
        (f"git@work-alias:{TEMPLATE}.git", True),
        ("https://github.com/someone/aquarium-template.git", False),
        ("/media/backup/aquarium.git", False),
        ("", False),
    ],
)
def test_the_lock_is_for_the_repository_of_aquarium(clone: Clone, address: str, own: bool) -> None:
    assert check_push.is_template(address) is own
    assert bool(clone.push(to=address)) is own


def test_a_run_needs_the_same_state_here_and_on_github(
    clone: Clone, monkeypatch: pytest.MonkeyPatch
) -> None:
    on_github = {"work": clone.git("rev-parse", "work"), "main": clone.git("rev-parse", "main")}
    ask = check_push.output

    def answers(*command: str) -> str:
        if command[:2] == ("git", "ls-remote"):
            commit = on_github.get(command[-1].removeprefix("refs/heads/"), "")
            return f"{commit}\t{command[-1]}" if commit else ""
        return ask(*command)

    monkeypatch.setattr(check_push, "output", answers)
    assert "was not green here" in clone.run()
    clone.green()
    assert clone.run() == clone.run("work") == ""
    clone.github(going=True)
    assert "a run is going" in clone.run()
    clone.github()
    assert "was not green here" in clone.run("main")
    assert "there is no branch gone" in clone.run("gone")
    clone.commit("feat: not pushed", "Only here.")
    clone.green()
    assert "push it first" in clone.run()
    on_github.pop("work")  # `gh pr create` pushes it itself
    assert clone.run() == ""


@pytest.mark.parametrize(
    ("event", "branch", "waits"),
    [
        ("pull_request", "other", True),
        ("workflow_dispatch", "other", True),
        ("push", "main", True),
        ("push", "v1.5.0", True),
        ("push", "other", False),  # it only plans, and the pull request comes right after it
    ],
)
def test_only_a_run_that_tests_something_is_waited_for(
    clone: Clone, event: str, branch: str, waits: bool
) -> None:
    clone.green()
    clone.github(pull_request=True, going=True, event=event, branch=branch)
    assert ("a run is going" in clone.push()) is waits


def test_a_run_is_refused_when_git_does_not_say_where_it_would_start(clone: Clone) -> None:
    clone.git("remote", "remove", "origin")
    assert "`git remote get-url` failed" in clone.run()


def _hook(clone: Clone, lines: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - the copied hook, a list without shell
        [shutil.which("bash") or "bash", "scripts/hooks/pre-push", "origin", ADDRESS],
        cwd=clone.path,
        env={**ENV, "PATH": os.environ["PATH"], **env},
        input=lines,
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_hook_refuses_before_a_hook_of_ones_own_and_hands_it_the_lines(clone: Clone) -> None:
    personal = clone.path / ".git/hooks/pre-push"
    personal.parent.mkdir(exist_ok=True)
    personal.write_text('#!/bin/sh\ncat > "$(dirname "$0")/ran"\n', encoding="utf-8")
    personal.chmod(0o755)
    lines = f"refs/heads/work {clone.git('rev-parse', 'HEAD')} refs/heads/work {NOTHING}\n"
    # A push hands its own Git variables on; the check must not follow them.
    done = _hook(clone, lines, GIT_DIR=".git", GIT_INDEX_FILE="/nowhere/index")
    assert done.returncode == 1
    assert "push check: refused: work" in done.stderr
    assert "never bypass it" in done.stderr
    assert not (personal.parent / "ran").exists()
    clone.green()
    done = _hook(clone, lines, GIT_DIR=".git", GIT_INDEX_FILE="/nowhere/index")
    assert done.returncode == 0, done.stderr
    assert (personal.parent / "ran").read_text(encoding="utf-8") == lines


def test_one_refused_ref_stops_the_whole_push(clone: Clone) -> None:
    clone.green()
    sha = clone.git("rev-parse", "HEAD")
    lines = "".join(f"refs/heads/work {sha} refs/heads/{to} {NOTHING}\n" for to in ("work", "main"))
    assert _hook(clone, lines).returncode == 1


def test_the_hook_of_a_program_after_the_setup_step_pushes_as_before(clone: Clone) -> None:
    shutil.rmtree(clone.path / "scripts/maintain")
    sha = clone.git("rev-parse", "HEAD")
    done = _hook(clone, f"refs/heads/main {sha} refs/heads/main {NOTHING}\n")
    assert (done.returncode, done.stderr) == (0, "")


def test_the_command_line_says_how_it_is_called(capsys: pytest.CaptureFixture[str]) -> None:
    assert check_push.main([]) == check_push.main(["run", "a", "b"]) == 2
    assert "usage" in capsys.readouterr().err
