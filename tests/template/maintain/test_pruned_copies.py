"""Which copies of the program a change runs before a push (scripts/maintain/pruned_copies.py)."""

from __future__ import annotations

import io
import subprocess
from pathlib import Path

import pytest

import blocks
from maintain import pruned_copies
from maintain.pruned_copies import Copy, due

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

COPIES = pruned_copies.copies(blocks.BLOCKS)
OUTSIDE, ENGLISH, VARIANT, *INTERFACES = COPIES
_LINE = "x = 1  # aquarium" + ":block external-access\n"  # in two halves: no marker of this file
_SHARED = "src/app/entrypoints/web/site.py"
_OWNED = "src/app/entrypoints/mcp/http.py"  # a file of the block external-access


def _due(copy: Copy, texts: dict[str, tuple[str | None, str | None]]) -> tuple[str, ...]:
    return due(copy, texts, blocks.BLOCKS, lambda name: texts[name])


def test_the_copies_and_their_tests_are_those_of_the_template() -> None:
    """Every test that builds a copy belongs to one, and every name is a test there is."""
    collected = subprocess.run(
        ["python", "-m", "pytest", "--collect-only", "-q", "-m", "heavy", "tests/template"],  # noqa: S607 - python from PATH
        cwd=blocks.ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    there = {line for line in collected.splitlines() if "::" in line}
    named = [test for copy in COPIES for test in copy.every]
    assert sorted(named) == sorted(there)


def test_a_line_the_copy_does_not_have_leaves_it_as_it_was() -> None:
    assert _due(OUTSIDE, {_SHARED: ("a\n" + _LINE, "a\n" + _LINE.replace("1", "2"))}) == ()
    assert _due(OUTSIDE, {_OWNED: ("a\n", "b\n")}) == ()


def test_a_line_the_copy_has_runs_its_checks_only_beside_lines_it_lacks() -> None:
    """The program's own tests ran the line; the copy may only miss what stood beside it."""
    assert _due(OUTSIDE, {_SHARED: ("a\n", "b\n")}) == ()
    assert _due(OUTSIDE, {_SHARED: ("a\n" + _LINE, "b\n" + _LINE)}) == OUTSIDE.checks


@pytest.mark.parametrize(
    "texts",
    [
        {_SHARED: ("a\nx = 1\n", "b\n" + _LINE)},  # a line went over the border
        {_SHARED: ("a\n" + _LINE, "a\n"), "src/app/bootstrap.py": ("a\n", "b\n")},
        {_SHARED: (None, "a\n" + _LINE)},
    ],
)
def test_a_border_that_moves_runs_every_test_of_the_copy(
    texts: dict[str, tuple[str | None, str | None]],
) -> None:
    assert _due(OUTSIDE, texts) == (*OUTSIDE.checks, *OUTSIDE.whole)


@pytest.mark.parametrize("name", [*pruned_copies.MACHINERY, "*"])
def test_what_makes_the_copies_runs_all_of_them(name: str) -> None:
    for copy in COPIES:
        assert _due(copy, {name: ("a\n", "b\n")}) == copy.every


def test_a_new_package_checks_what_each_copy_gives_back() -> None:
    assert _due(OUTSIDE, {"uv.lock": ("a\n", "b\n")}) == OUTSIDE.checks
    assert _due(ENGLISH, {"uv.lock": ("a\n", "b\n")}) == ()
    for copy in COPIES:
        every_check = copy.checks_for(interface=True, backend=True)
        assert _due(copy, {"frontend/package-lock.json": ("a\n", "b\n")}) == every_check


@pytest.mark.parametrize(
    ("name", "interface"),
    [
        (_SHARED, False),
        ("config/settings/settings.xml", False),
        ("frontend/src/app/views/AboutView.vue", True),
        ("config/frontend/i18n/en.json", True),
        ("src/app/entrypoints/web/templates/pages/base.html", True),
    ],
)
def test_a_side_of_the_program_runs_the_checks_that_read_it(name: str, *, interface: bool) -> None:
    """The type check of the interface says nothing about Python, and the other way round."""
    line = "x  # aquarium" + ":part rack-cache\n"
    checks = VARIANT.interface if interface else VARIANT.backend
    assert checks
    assert _due(VARIANT, {name: ("a\n" + line, "b\n" + line)}) == checks


def test_a_text_and_the_backend_run_no_copy_of_the_interface() -> None:
    line = "// aquarium" + ":block feedback\n"
    for copy in COPIES:
        assert _due(copy, {"docs/faq.md": ("a\n" + _LINE, "b\n" + _LINE)}) == ()
    for copy in INTERFACES:
        assert _due(copy, {_SHARED: ("a\n" + _LINE, "b\n" + _LINE)}) == ()
    reached = [
        copy
        for copy in INTERFACES
        if _due(copy, {"frontend/src/app/x.ts": ("a\n" + line, "b\n" + line)})
    ]
    assert [copy.checks[0].split("[")[1] for copy in reached] == ["feedback]"]


def test_without_a_green_state_every_copy_runs(capsys: pytest.CaptureFixture[str]) -> None:
    assert pruned_copies.main(["--tree", "HEAD"], stdin=io.StringIO("docs/faq.md\n")) == 0
    every = [test for copy in COPIES for test in copy.every]
    assert capsys.readouterr().out.splitlines() == every


def test_the_texts_before_and_after_come_from_the_git_trees(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The file of a shared folder, before and after, in a repository of its own."""

    def git(*arguments: str) -> str:
        return subprocess.run(  # noqa: S603 - git with fixed arguments
            ["git", "-C", str(tmp_path), *arguments],  # noqa: S607 - git from PATH
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    git("init", "-q")
    trees = []
    for text in ("a\n" + _LINE, "b\n" + _LINE):
        for name, content in {
            _SHARED: text,
            "config/build/blocks.toml": (blocks.ROOT / "config/build/blocks.toml").read_text(
                encoding="utf-8"
            ),
        }.items():
            (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name).write_text(content, encoding="utf-8")
        git("add", "--all")
        trees.append(git("write-tree"))
    base, tree = trees
    arguments = ["--base", base, "--tree", tree]
    assert pruned_copies.main(arguments, root=tmp_path, stdin=io.StringIO(f"{_SHARED}\n")) == 0
    # Neither copy has the block; the others have the line and what stands beside it.
    assert capsys.readouterr().out.splitlines() == [*OUTSIDE.checks, *VARIANT.backend]
