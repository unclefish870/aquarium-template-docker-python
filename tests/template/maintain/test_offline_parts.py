"""The parts of the host tools that need no network and no Docker: Tabler, pictures, probes.

The tools themselves run on the host: the Tabler reference with the network and `gh`, the
pictures and the probe project with Docker. Here their pure parts are checked, and that the
reference they wrote is the one their lists give.
"""

import argparse
import os
import re
import subprocess
import urllib.error
from pathlib import Path

import pytest

from blocks import ROOT
from maintain import probe_project, readme_pictures, tabler_reference

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

REFERENCE = ROOT / "docs" / "reference" / "tabler"
MARK = "aquarium" + ":"


# --- The Tabler reference --------------------------------------------------------------------


def test_every_page_of_the_list_is_in_the_reference_with_its_note() -> None:
    pages = tabler_reference.pages()
    assert pages, "the list names no page"
    for page, note in pages.items():
        text = (REFERENCE / f"{page.removeprefix('ui/')}.md").read_text(encoding="utf-8")
        assert f"> **In Aquarium:** {note}\n" in text, page
        assert "{" + "components}" not in note and "{" + "forms}" not in note


def test_the_reference_readme_is_the_one_its_list_gives() -> None:
    readme = (REFERENCE / "README.md").read_text(encoding="utf-8")
    found = re.search(r"core` (\S+) \(tag `(\S+)`, commit `(\w+)`", readme)
    assert found is not None
    rows = [line for line in readme.splitlines() if line.startswith("| [")]
    assert len(rows) == len(tabler_reference.pages())
    version, tag, commit = found.groups()
    assert tabler_reference.readme(version, tag, commit, rows) == readme


def test_a_page_loses_its_front_matter_and_its_mdx_statements() -> None:
    page = (
        '---\ntitle: "Buttons"\norder: 2\n---\nimport X from "y"\nexport const a = 1\n'
        "Text.\n```jsx\nimport Kept from 'z'\n```\n"
    )
    assert (
        tabler_reference.strip_mdx(page)
        == "# Buttons\n\nText.\n```jsx\nimport Kept from 'z'\n```\n"
    )
    assert tabler_reference.strip_mdx("# Own title\n") == "# Own title\n"


def test_an_indented_code_block_keeps_its_statements() -> None:
    text = "- a list item:\n\n  ```js\n  import x from 'y'\n  ```\nimport z from 'w'\n"
    assert (
        tabler_reference.strip_mdx(text)
        == "- a list item:\n\n  ```js\n  import x from 'y'\n  ```\n"
    )


def test_gh_ends_with_a_message_when_it_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise subprocess.CalledProcessError(1, ["gh"], stderr="HTTP 401: Bad credentials")

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(SystemExit, match="Bad credentials"):
        tabler_reference.gh("repos/x/y")


def test_a_failed_fetch_leaves_the_reference_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend/package.json").write_text(
        '{"dependencies": {"@tabler/core": "1.0.0"}}', encoding="utf-8"
    )
    reference = tmp_path / tabler_reference.TARGET
    reference.mkdir(parents=True)
    (reference / "README.md").write_text("the old reference\n", encoding="utf-8")

    def fetch(url: str) -> str:
        if url.endswith("LICENSE"):
            return "MIT\n"
        raise urllib.error.URLError("timed out")

    monkeypatch.setattr(tabler_reference, "ROOT", tmp_path)
    monkeypatch.setattr(tabler_reference, "gh", lambda _path: {"sha": "0" * 40})
    monkeypatch.setattr(tabler_reference, "docs_build", lambda _commit: "https://docs.example")
    monkeypatch.setattr(tabler_reference, "pages", lambda: {"ui/one": "a note"})
    monkeypatch.setattr(tabler_reference, "fetch", fetch)
    with pytest.raises(SystemExit, match="unchanged"):
        tabler_reference.main()
    assert [path.name for path in reference.parent.iterdir()] == ["tabler"]
    assert [path.name for path in reference.iterdir()] == ["README.md"]


def test_a_page_of_the_reference_has_its_head_and_note() -> None:
    text = tabler_reference.page_text("# T\n", "Use X.", "@tabler/core@1.8.2", "c" * 40, "src")
    assert text.startswith(
        "<!-- Tabler documentation, @tabler/core@1.8.2 (commit cccccccccccc), src"
    )
    assert "MIT license, see LICENSE" in text and text.endswith(
        "> **In Aquarium:** Use X.\n\n# T\n"
    )


# --- The pictures ----------------------------------------------------------------------------


def test_the_terminal_keeps_colors_and_marks_and_drops_the_rest() -> None:
    text = "\x1b[1;31mError:\x1b[0m bad <cmd>\x1b[2K\x1b[38;2;1;2;3mrgb\x1b[0m\x1b[2mdim\x1b[0m"
    assert readme_pictures.ansi_to_html(text) == (
        '<span class="bold" style="color: #ec7b7b">Error:</span> bad &lt;cmd&gt;'
        '<span style="color: rgb(1, 2, 3)">rgb</span><span class="dim">dim</span>'
    )


def test_the_drawings_carry_their_parts() -> None:
    banner = readme_pictures.banner_svg()
    assert 'id="art"' in banner and ">Aquarium</text>" in banner
    colors = readme_pictures.Palette("#1", "#2", "#3", "#4", "#5", "#6", "#7")
    tank = readme_pictures.tank_svg(colors)
    assert all(label[2] in tank for label in readme_pictures.TANK_LABELS)
    assert 'fill="#6" stroke="#7"' in tank


def test_the_pictures_of_a_run_are_copied_only_together(tmp_path: Path) -> None:
    work, target = tmp_path / "work", tmp_path / "readme"
    work.mkdir()
    (work / "one.png").write_bytes(b"1")
    (work / "two.png").write_bytes(b"2")
    readme_pictures._copy_pictures(work, target)
    assert sorted(path.name for path in target.iterdir()) == ["one.png", "two.png"]


def test_the_data_folder_is_one_the_container_can_write(tmp_path: Path) -> None:
    data = readme_pictures._data_folder(f"test-{tmp_path.name}")
    try:
        assert data.is_dir() and data.stat().st_mode & 0o777 == 0o777
    finally:
        data.rmdir()


@pytest.mark.parametrize("picture", ["social", "drafts", "workbench"])
def test_a_picture_that_is_not_shipped_needs_its_folder(picture: str) -> None:
    with pytest.raises(SystemExit):
        readme_pictures.main([picture])


# --- The probe project -----------------------------------------------------------------------


def _git(root: Path, *args: str) -> None:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(["git", *args], cwd=root, env=env, check=True, capture_output=True)  # noqa: S603, S607 - git from PATH, fixed arguments


def test_the_probe_takes_the_files_git_sees_and_finds_their_markers(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "docs").mkdir(parents=True)
    (source / "docs" / "a.md").write_text(
        # Built from parts, so the markers of the repository do not count these.
        f"<!-- {MARK}begin block backup -->\nx\n<!-- {MARK}end block backup -->\n"
        f"y <!-- {MARK}language de -->\n",
        encoding="utf-8",
    )
    (source / "ignored.log").write_text("no\n", encoding="utf-8")
    (source / ".gitignore").write_text("*.log\n", encoding="utf-8")
    _git(source, "init", "-q")
    probe = tmp_path / "probe"
    probe.mkdir()
    assert probe_project.copy_tree(source, probe) == 2
    assert sorted(path.name for path in probe.rglob("*") if path.is_file()) == [
        ".gitignore",
        "a.md",
    ]
    assert probe_project.markers(source) == {("block", "backup"), ("language", "de")}


def test_the_probe_finds_the_parts_that_speak_only_about_the_template(tmp_path: Path) -> None:
    """A probe is set up, so the template's own parts are gone there and go in a transfer."""
    source = tmp_path / "source"
    source.mkdir()
    (source / "AGENTS.md").write_text(
        f"# A\n<!-- {MARK}begin template -->\n## 0. Developing\n<!-- {MARK}end template -->\nb\n",
        encoding="utf-8",
    )
    _git(source, "init", "-q")
    assert ("template", "") in probe_project.markers(source)


def test_a_probe_never_replaces_the_repository_or_a_folder_of_its_own(tmp_path: Path) -> None:
    """--to may name any folder; only a probe, an empty or a new one is built into."""
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    for folder in (root, tmp_path, root / "src"):
        assert "the repository" in probe_project.replaceable(folder, root)
    own = tmp_path / "project"
    (own / "notes").mkdir(parents=True)
    assert "is no probe" in probe_project.replaceable(own, root)
    (own / ".git").mkdir()
    (own / probe_project.PROBE_MARK).write_text("a probe\n", encoding="utf-8")
    assert probe_project.replaceable(own, root) == ""
    assert probe_project.replaceable(tmp_path / "new", root) == ""
    (tmp_path / "file").write_text("no folder\n", encoding="utf-8")
    assert "is a file" in probe_project.replaceable(tmp_path / "file", root)


def test_the_probe_s_git_is_never_tied_to_the_repository_it_came_from(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GIT_INDEX_FILE", "/elsewhere/index")
    monkeypatch.setenv("GIT_DIR", "/elsewhere/.git")
    env = probe_project._environment(AQUARIUM_DEV_NO_BUILD="1")
    assert "GIT_INDEX_FILE" not in env and "GIT_DIR" not in env
    assert env["AQUARIUM_DEV_NO_BUILD"] == "1"


def test_the_probe_is_set_up_with_fixed_answers() -> None:
    options = argparse.Namespace(
        doc_languages="en",
        ui_languages="en,de",
        encryption=True,
        external_access="no",
        external_db=False,
        package="heavy",
    )
    answers = probe_project.setup_answers("probe-a", "owner", options)
    pairs = dict(zip(answers[::2], answers[1::2], strict=True))
    assert pairs["--repository"] == "https://github.com/owner/probe-a"
    assert pairs["--backup-encryption"] == "yes" and pairs["--external-db"] == "no"
    assert pairs["--package"] == "heavy"
    assert pairs["--ui-languages"] == "en,de" and pairs["--external-access"] == "no"
