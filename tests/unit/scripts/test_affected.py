"""Unit tests for scripts/affected.py: which tests a change of tests runs again (QUA-14)."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

import affected

FILES = {
    "tests/conftest.py": 'pytest_plugins = ["shown"]\n',
    "tests/support/shown.py": "from ports import free\n",
    "tests/support/ports.py": "",
    "tests/support/servers.py": "",
    "tests/support/started.py": "",
    "tests/support/forgotten.py": "",
    "tests/support/middle.py": "from servers import x\n",
    "tests/fakes/clock.py": "",
    "tests/unit/test_a.py": "from fakes.clock import Clock\n",
    "tests/integration/test_b.py": 'import servers\nSTART = "tests/support/started.py"\n',
    "tests/integration/test_c.py": "from middle import x\n\npytestmark = pytest.mark.heavy\n",
    "tests/integration/test_d.py": '"""Says servers and started.py only here."""\n',
    "tests/e2e/storage": "# tests/integration/test_c.py\npytest tests/integration/test_b.py\n",
    "tests/browser/test_e.py": "from middle import x\n\npytestmark = pytest.mark.heavy\n",
    "variants/reef/tests/unit/test_f.py": "import servers\n\npytestmark = pytest.mark.heavy\n",
}


@pytest.fixture
def root(tmp_path: Path) -> Path:
    for name, content in FILES.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return tmp_path


def _chosen(root: Path, capsys: pytest.CaptureFixture[str], part: str, *changed: str) -> list[str]:
    assert affected.main([part], root=root, stdin=io.StringIO("\n".join(changed) + "\n")) == 0
    return capsys.readouterr().out.splitlines()


@pytest.mark.parametrize(
    ("part", "changed", "expected"),
    [
        # a test module: itself, in the parts that hold it
        ("integration", ["tests/integration/test_b.py"], ["tests/integration/test_b.py"]),
        ("browser", ["tests/integration/test_b.py"], ["none"]),
        ("programs", ["tests/integration/test_b.py"], ["none"]),  # it has no `heavy` test
        ("programs", ["tests/integration/test_c.py"], ["tests/integration/test_c.py"]),
        ("integration", ["tests/unit/test_a.py"], ["none"]),
        # a helper: every module that uses it, directly, by its path or through another helper
        ("integration", ["tests/support/started.py"], ["tests/integration/test_b.py"]),
        (
            "integration",
            ["tests/support/servers.py"],
            ["tests/integration/test_b.py", "tests/integration/test_c.py"],
        ),
        ("browser", ["tests/support/servers.py"], ["tests/browser/test_e.py"]),
        (
            "programs",
            ["tests/support/servers.py"],
            ["tests/integration/test_c.py", "variants/reef/tests/unit/test_f.py"],
        ),
        # the parts of the image that run test modules: those their script names, not in a comment
        ("image-storage", ["tests/support/servers.py"], ["tests/integration/test_b.py"]),
        ("image-storage", ["tests/integration/test_c.py"], ["none"]),
        ("image-database", ["tests/support/servers.py"], ["none"]),  # a program without it
        # a test that is gone, alone
        ("integration", ["tests/integration/test_gone.py"], ["none"]),
    ],
)
def test_a_change_of_tests_runs_them_and_what_uses_them(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    part: str,
    changed: list[str],
    expected: list[str],
) -> None:
    assert _chosen(root, capsys, part, *changed) == expected


@pytest.mark.parametrize(
    "changed",
    [
        "*",
        "src/app/x.py",
        "config/build/targets.toml",
        "a_new_kind.file",
        "tests/conftest.py",
        "tests/support/shown.py",  # conftest.py takes it in for every test
        "tests/support/ports.py",  # ... and this one through it
        "tests/support/forgotten.py",  # nobody names it
        "tests/data/new.bin",
    ],
)
def test_whatever_is_not_certain_runs_the_whole_part(
    root: Path, capsys: pytest.CaptureFixture[str], changed: str
) -> None:
    """QUA-14: in doubt all, also when a certain change comes with it."""
    for part in affected.PARTS:
        assert _chosen(root, capsys, part, "tests/unit/test_a.py", changed) == ["all"], part


def test_every_helper_of_the_tests_is_found_by_its_users() -> None:
    """The helpers there are: each runs its users or all, never nothing for the whole program."""
    helpers = [
        path.relative_to(affected.ROOT).as_posix()
        for folder in affected.test_folders(affected.ROOT)
        for path in folder.rglob("*.py")
        if not path.name.startswith("test_") and path.name != "__init__.py"
    ]
    assert len(helpers) > 20
    known = affected.sources(affected.ROOT)
    for helper in helpers:
        modules = affected.reached([helper], known)
        assert modules is None or modules, helper


def test_a_text_that_uses_a_file_holds_its_name_as_it_is() -> None:
    """Only a text that holds the name is taken apart (`uses`); one that builds it is not found."""
    files = [
        path.relative_to(affected.ROOT).as_posix()
        for folder in affected.test_folders(affected.ROOT)
        for path in folder.rglob("*")
        if path.is_file() and path.suffix != ".pyc"
    ]
    names = {name for one in files for name in affected.names_of(one)}
    missed = {
        path: sorted(name for name in names & affected.words(text) if name not in text)
        for path, text in affected.sources(affected.ROOT).items()
    }
    assert {path: left for path, left in missed.items() if left} == {}
