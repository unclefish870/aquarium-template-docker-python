"""Unit tests for Aquarium Core ownership, scripts/core_changed.py and conftest (QUA-14)."""

from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import blocks
import core_changed
import prune

SAMPLE_MANIFEST = {
    "core": {
        "files": [
            "src/app/bootstrap.py",
            "src/app/modules/system/**",
            "tests/unit/kernel/**",
        ]
    },
    "project": {
        "files": [
            "README.md",
            "records/**",
            "src/app/modules/invoices/**",
            "tests/unit/modules/invoices/**",
        ]
    },
    "block": {
        "two-factor": {
            "files": [
                "src/app/modules/accounts/domain/two_factor.py",
                "tests/unit/modules/accounts/test_two_factor.py",
            ]
        }
    },
    "language": {"de": {"files": ["config/frontend/i18n/de.json"]}},
    "pointer": {"claude": {"files": ["CLAUDE.md", ".claude/settings.json"]}},
    "template_only": {"files": ["tests/template/**"]},
}


def test_owner_and_core_owned_distinguish_core_blocks_and_project_files() -> None:
    """BLK-03, QUA-14: core, blocks and UI languages are Core; project and unlisted are not."""
    assert blocks.owner("tests/unit/kernel/test_errors.py") == "core"
    assert blocks.core_owned("tests/unit/kernel/test_errors.py") is True
    assert blocks.owner("src/app/modules/invoices/x.py") is None
    assert blocks.core_owned("src/app/modules/invoices/x.py") is False

    # Every remaining block test in this repository is owned by its block and counts as Core.
    for block_name, entry in blocks.BLOCKS.get("block", {}).items():
        test_globs = [g for g in entry.get("files", []) if g.startswith("tests/") and "*" not in g]
        if test_globs:
            sample = test_globs[0]
            assert blocks.owner(sample) == f"block.{block_name}"
            assert blocks.core_owned(sample) is True
            break

    # Synthetic manifest covering every owner category including [project].
    assert prune.file_owner(SAMPLE_MANIFEST, "src/app/bootstrap.py") == "core"
    assert prune.is_core_owned(SAMPLE_MANIFEST, "src/app/bootstrap.py") is True
    assert prune.file_owner(SAMPLE_MANIFEST, "tests/unit/modules/accounts/test_two_factor.py") == (
        "block.two-factor"
    )
    assert prune.is_core_owned(SAMPLE_MANIFEST, "tests/unit/modules/accounts/test_two_factor.py")
    assert prune.file_owner(SAMPLE_MANIFEST, "config/frontend/i18n/de.json") == "language.de"
    assert prune.is_core_owned(SAMPLE_MANIFEST, "config/frontend/i18n/de.json") is True
    assert prune.file_owner(SAMPLE_MANIFEST, "src/app/modules/invoices/domain/bill.py") == "project"
    assert prune.is_core_owned(SAMPLE_MANIFEST, "src/app/modules/invoices/domain/bill.py") is False
    assert prune.file_owner(SAMPLE_MANIFEST, ".claude/settings.json") == "pointer.claude"
    assert prune.is_core_owned(SAMPLE_MANIFEST, ".claude/settings.json") is False
    assert prune.file_owner(SAMPLE_MANIFEST, "tests/template/test_readme.py") == "template_only"
    assert prune.is_core_owned(SAMPLE_MANIFEST, "tests/template/test_readme.py") is False


@pytest.mark.parametrize(
    ("stdin_text", "expected_code"),
    [
        ("src/app/bootstrap.py\n", 0),
        ("src/app/modules/invoices/x.py\n", 1),
        ("*\n", 0),
        ("", 1),
        ("   \n\n", 1),
        ("src/app/modules/invoices/x.py\ntests/unit/kernel/test_errors.py\n", 0),
    ],
)
def test_core_changed_cli_exits_zero_only_when_aquarium_core_is_touched(
    stdin_text: str, expected_code: int
) -> None:
    """QUA-14: 0 when any path is Aquarium Core or `*`, 1 when only project paths or empty."""
    code = core_changed.main([], root=blocks.ROOT, stdin=io.StringIO(stdin_text))
    assert code == expected_code


def test_project_coverage_includes_lists_only_the_layers_with_code_of_project_modules(
    tmp_path: Path,
) -> None:
    """QUA-10, QUA-14: coverage under AQUARIUM_PROJECT_TESTS_ONLY checks only project modules.

    A pattern that matches no file would make `coverage report` fail with "No data to report".
    """
    modules = tmp_path / "src" / "app" / "modules"
    for name in ("system", "invoices", "customers", "empty"):
        (modules / name).mkdir(parents=True)
        (modules / name / "__init__.py").write_text("", encoding="utf-8")
    for name in (
        "system/domain/rules.py",
        "invoices/domain/bill.py",
        "invoices/application/__init__.py",
        "customers/application/sign_up/steps.py",
    ):
        (modules / name).parent.mkdir(parents=True, exist_ok=True)
        (modules / name).write_text("", encoding="utf-8")
    (modules / "customers" / "domain").mkdir()  # a layer without code yet
    (modules / "not_a_package").mkdir()

    includes = core_changed.project_coverage_includes(tmp_path, SAMPLE_MANIFEST)
    assert includes == [
        "src/app/modules/customers/application/*",
        "src/app/modules/invoices/domain/*",
        "src/app/modules/invoices/application/*",
    ]


def test_markdown_and_registers_alone_do_not_count_as_a_change_of_aquarium_core() -> None:
    """QUA-14: what nearly every step of a project changes leaves Aquarium Core's tests out."""
    manifest = prune.load_manifest(blocks.ROOT)
    not_counted = [
        "docs/cli.md",
        "AGENTS.md",
        "src/app/catalog/commands.py",
        "config/frontend/i18n/en.json",
        "config/build/blocks.toml",
    ]
    counted = ["src/app/bootstrap.py", "pyproject.toml", "uv.lock", "src/app/kernel/errors.py"]
    counted += ["docs/openapi.json", "src/app/catalog/verbs.py"]
    counted += [".agents/skills/aquarium-main/SKILL.md"]

    assert [path for path in not_counted + counted if not prune.is_core_owned(manifest, path)] == []
    assert [path for path in not_counted if core_changed.any_core_changed(manifest, [path])] == []
    assert [path for path in counted if not core_changed.any_core_changed(manifest, [path])] == []
    assert core_changed.any_core_changed(manifest, [*not_counted, "src/app/kernel/errors.py"])


def test_qua_14_names_every_file_that_does_not_count_as_a_change_of_aquarium_core() -> None:
    """QUA-14: the rule names the same files as the code, each as written there."""
    rules = blocks.ROOT / ".agents/skills/aquarium-testing/references/rules-testing.md"
    rule = rules.read_text(encoding="utf-8").split("## QUA-14", 1)[1].split("\n## ", 1)[0]
    assert [glob for glob in core_changed.NOT_COUNTED if f"`{glob}`" not in rule] == []


@pytest.mark.parametrize("manifest", [None, "[core\nfiles = [\n"])
@pytest.mark.parametrize("argv", [[], ["--project-coverage-include"]])
def test_core_changed_cli_ends_with_2_when_it_fails_never_with_unchanged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], manifest: str | None, argv: list[str]
) -> None:
    """QUA-14: a missing or broken blocks.toml must not leave Aquarium Core's tests out (1)."""
    if manifest is not None:
        (tmp_path / "config" / "build").mkdir(parents=True)
        (tmp_path / "config" / "build" / "blocks.toml").write_text(manifest, encoding="utf-8")

    code = core_changed.main(argv, root=tmp_path, stdin=io.StringIO("src/app/kernel/errors.py\n"))

    assert code == 2
    assert capsys.readouterr().err.startswith("core_changed.py: ")


def test_conftest_hook_deselects_core_tests_only_with_env_var(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """QUA-14: AQUARIUM_PROJECT_TESTS_ONLY=1 deselects Core tests, keeping project tests."""
    import conftest  # noqa: PLC0415 - test exercises the root conftest hook directly

    core_item = SimpleNamespace(path=blocks.ROOT / "tests/unit/kernel/test_errors.py")
    project_item = SimpleNamespace(path=blocks.ROOT / "tests/unit/modules/invoices/test_bill.py")
    extra_core: list[object] = (
        [SimpleNamespace(path=blocks.ROOT / "tests/template/test_readme.py")]
        if "template_only" in blocks.BLOCKS
        else []
    )
    deselected_calls: list[list[object]] = []
    fake_config = SimpleNamespace(
        hook=SimpleNamespace(pytest_deselected=lambda items: deselected_calls.append(list(items)))
    )

    monkeypatch.delenv("AQUARIUM_PROJECT_TESTS_ONLY", raising=False)
    items: list[object] = [core_item, project_item, *extra_core]
    conftest.pytest_collection_modifyitems(fake_config, items)  # type: ignore[arg-type]  # fake config
    assert items == [core_item, project_item, *extra_core]
    assert deselected_calls == []

    monkeypatch.setenv("AQUARIUM_PROJECT_TESTS_ONLY", "1")
    items = [core_item, project_item, *extra_core]
    conftest.pytest_collection_modifyitems(fake_config, items)  # type: ignore[arg-type]  # fake config
    assert items == [project_item]
    assert deselected_calls == [[core_item, *extra_core]]


def test_pytest_subprocess_deselects_this_core_test_file_when_env_is_set() -> None:
    """QUA-14: real pytest collection respects AQUARIUM_PROJECT_TESTS_ONLY=1."""
    base_env = {k: v for k, v in os.environ.items() if k != "AQUARIUM_PROJECT_TESTS_ONLY"}
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "--collect-only",
        "-q",
        "-p",
        "no:cacheprovider",
        "tests/unit/scripts/test_core_changed.py",
    ]
    without = subprocess.run(  # noqa: S603 - fixed pytest invocation on this test file
        cmd, cwd=blocks.ROOT, env=base_env, capture_output=True, text=True, check=False
    )
    assert without.returncode == 0

    with_flag = subprocess.run(  # noqa: S603 - fixed pytest invocation on this test file
        cmd,
        cwd=blocks.ROOT,
        env={**base_env, "AQUARIUM_PROJECT_TESTS_ONLY": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert with_flag.returncode == 5
    assert "deselected" in with_flag.stdout
