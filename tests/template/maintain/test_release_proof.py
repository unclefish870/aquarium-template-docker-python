"""The proof a release branch needs before its push (release_proof.py)."""

import hashlib
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

import standards_release
from maintain import release_proof

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

VERSION = "1.5.0"


def _git(folder: Path, *args: str, when: int = 1_800_000_000) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    env |= {"GIT_COMMITTER_DATE": f"{when} +0000", "GIT_AUTHOR_DATE": f"{when} +0000"}
    who = ("-c", "user.name=a", "-c", "user.email=a@example.org")
    done = subprocess.run(  # noqa: S603 - git with fixed arguments
        ["git", *who, *args],  # noqa: S607 - git from PATH
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def _write(folder: Path, name: str, text: str) -> None:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _commit(folder: Path, version: str, when: int = 1_800_000_000) -> None:
    _write(folder, "config/build/targets.toml", f'[standards]\nversion = "{version}"\n')
    _git(folder, "add", "-A")
    _git(folder, "commit", "-q", "--allow-empty", "-m", version, when=when)


class Release:
    """A release branch with everything its proof asks for."""

    CHANGED = 1_800_000_000
    TESTED = CHANGED + 100

    def __init__(self, folder: Path) -> None:
        self.root = folder / "template"
        self.root.mkdir()
        _git(self.root, "init", "-q", "-b", "main")
        _write(self.root, ".gitignore", "toolchain/\n")
        _commit(self.root, "1.4.0", self.CHANGED - 100)
        _git(self.root, "tag", "v1.4.0")
        _git(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        _git(self.root, "switch", "-q", "-c", f"release-{VERSION}")
        _commit(self.root, VERSION, self.CHANGED)
        self.updated = self._project(folder / "updated", "1.4.0", VERSION)
        self.made = self._project(folder / "made", VERSION)
        self.attachments = self.root / "toolchain/.release" / f"v{VERSION}"
        sums = ""
        for name in release_proof.ATTACHMENTS:
            _write(self.attachments, f"aquarium-v{VERSION}-{name}", name)
            checksum = hashlib.sha256(name.encode()).hexdigest()
            sums += f"{checksum}  aquarium-v{VERSION}-{name}\n"
        _write(self.attachments, "SHA256SUMS", sums)
        os.utime(self.attachments / "SHA256SUMS", (self.TESTED, self.TESTED))

    def _project(self, folder: Path, *versions: str) -> Path:
        folder.mkdir()
        _git(folder, "init", "-q", "-b", "main")
        for version in versions:
            _commit(folder, version)
        self.green(folder)
        return folder

    def green(self, folder: Path, when: int = TESTED) -> None:
        """`folder` ended a whole `scripts/gates full` green at `when`."""
        _write(folder, ".git/aquarium/full-green", _git(folder, "rev-parse", "HEAD^{tree}") + "\n")
        os.utime(folder / ".git/aquarium/full-green", (when, when))

    def proof(self) -> str:
        """The tree the proof names, or ""."""
        path = self.root / ".git/aquarium/release-green"
        return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The checks the tool ran; they are green."""
    commands: list[str] = []
    monkeypatch.setattr(release_proof, "run_checks", lambda _root, v: commands.append(v))
    return commands


@pytest.fixture
def release(tmp_path: Path) -> Release:
    return Release(tmp_path)


def test_a_release_with_everything_green_gets_its_proof(release: Release, ran: list[str]) -> None:
    release_proof.prove(release.root, VERSION, [release.updated, release.made])
    assert release.proof() == _git(release.root, "rev-parse", "HEAD^{tree}")
    assert ran == [VERSION]


def _uncommitted(release: Release) -> None:
    _write(release.root, "new.txt", "x")


def _other_branch(release: Release) -> None:
    _git(release.root, "switch", "-q", "main")


def _project_uncommitted(release: Release) -> None:
    _write(release.made, "new.txt", "x")


def _project_not_green(release: Release) -> None:
    (release.updated / ".git/aquarium/full-green").unlink()


def _project_changed_after(release: Release) -> None:
    _write(release.made, "new.txt", "x")
    _commit(release.made, VERSION)


def _project_tested_before(release: Release) -> None:
    release.green(release.made, Release.CHANGED - 1)


def _project_of_another_version(release: Release) -> None:
    _commit(release.made, "1.4.1")
    release.green(release.made)


def _none_updated(release: Release) -> None:
    release.updated = release._project(release.root.parent / "third", VERSION)


def _none_made(release: Release) -> None:
    release.made = release._project(release.root.parent / "third", "1.4.0", VERSION)


def _one_project_twice(release: Release) -> None:
    release.made = release.updated


def _no_last_release(release: Release) -> None:
    _git(release.root, "tag", "-d", "v1.4.0")


def _no_attachments(release: Release) -> None:
    (release.attachments / "SHA256SUMS").unlink()


def _attachment_gone(release: Release) -> None:
    (release.attachments / f"aquarium-v{VERSION}-sources.tar").unlink()


def _attachment_damaged(release: Release) -> None:
    _write(release.attachments, f"aquarium-v{VERSION}-sources.tar", "other")


def _attachment_not_listed(release: Release) -> None:
    sums = release.attachments / "SHA256SUMS"
    lines = sums.read_text(encoding="utf-8").splitlines(keepends=True)
    sums.write_text("".join(lines[1:]), encoding="utf-8")
    os.utime(sums, (Release.TESTED, Release.TESTED))


def _attachments_before(release: Release) -> None:
    before = Release.CHANGED - 1
    os.utime(release.attachments / "SHA256SUMS", (before, before))


@pytest.mark.parametrize(
    ("broken", "missing"),
    [
        (_uncommitted, "the release branch has files that are not committed"),
        (_other_branch, "is not checked out"),
        (_project_uncommitted, "files that are not committed"),
        (_project_not_green, "was not green with a whole"),
        (_project_changed_after, "was not green with a whole"),
        (_project_tested_before, "tested before the last change"),
        (_project_of_another_version, "has Aquarium 1.4.1, not 1.5.0"),
        (_none_updated, "no test project was updated from the last release, 1.4.0"),
        (_none_made, "no test project was made from the release branch"),
        (_one_project_twice, "2 different test projects"),
        (_no_last_release, "no release tag"),
        (_no_attachments, "no attachments"),
        (_attachment_gone, "is not there"),
        (_attachment_damaged, "is wrong"),
        (_attachment_not_listed, "does not name the attachments"),
        (_attachments_before, "older than the last change"),
    ],
)
def test_without_one_of_its_parts_there_is_no_proof(
    release: Release, ran: list[str], broken: Callable[[Release], None], missing: str
) -> None:
    _write(release.root, ".git/aquarium/release-green", "an older proof\n")
    broken(release)
    with pytest.raises(release_proof.MissingError, match=missing):
        release_proof.prove(release.root, VERSION, [release.updated, release.made])
    assert release.proof() == ""
    assert ran == []


def test_a_red_check_of_the_branch_leaves_no_proof(release: Release) -> None:
    scripts = {"scripts/gates": '[ "$1" = check ]', "scripts/standards_release.py": ""}
    for name, body in scripts.items():
        _write(release.root, name, f"#!/bin/sh\n{body}\n" if body else "")
        (release.root / name).chmod(0o755)
    _commit(release.root, VERSION, Release.CHANGED)
    with pytest.raises(release_proof.MissingError, match="full --part checks` is not green"):
        release_proof.prove(release.root, VERSION, [release.updated, release.made])
    assert release.proof() == ""


def test_a_change_of_text_alone_keeps_the_tests_of_the_projects(
    release: Release, ran: list[str]
) -> None:
    _write(release.root, "CHANGELOG.md", "later\n")
    _commit(release.root, VERSION, Release.TESTED + 100)
    release_proof.prove(release.root, VERSION, [release.updated, release.made])
    assert release.proof()
    assert ran


def test_the_attachments_are_those_of_a_release() -> None:
    tag = f"v{VERSION}"
    names = [f"aquarium-{tag}-{name}" for name in release_proof.ATTACHMENTS]
    assert [*names, "SHA256SUMS"] == standards_release._attachment_names(tag)


def test_the_command_line_names_what_is_missing(
    release: Release, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(release_proof, "ROOT", release.root)
    assert release_proof.main(["v9.9.9", str(release.updated), str(release.made)]) == 1
    assert "the branch release-9.9.9 is not checked out" in capsys.readouterr().err
