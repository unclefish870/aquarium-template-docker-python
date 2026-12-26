"""Unit tests for Aquarium Core ownership, scripts/core_changed.py and conftest (QUA-14)."""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import tomllib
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
        "docs/openapi.json",
        "frontend/src/api/generated.ts",
        "THIRD_PARTY_NOTICES.md",  # written from the locks; the license audit checks it
        "reference/seed/reference.tinydb",  # aquarium:variant reef
        "config/build/doc_headings.toml",  # a language's headings, which the fast gate checks
    ]
    counted = ["src/app/bootstrap.py", "pyproject.toml", "uv.lock", "src/app/kernel/errors.py"]
    counted += ["config/build/blocks.toml", "frontend/package.json"]  # by content, with the trees
    counted += ["src/app/catalog/verbs.py", "src/app/project_parts.py"]
    counted += [".agents/skills/aquarium-main/SKILL.md"]

    assert [path for path in not_counted + counted if not prune.is_core_owned(manifest, path)] == []
    assert [path for path in not_counted if core_changed.any_core_changed(manifest, [path])] == []
    assert [path for path in counted if not core_changed.any_core_changed(manifest, [path])] == []
    assert core_changed.any_core_changed(manifest, [*not_counted, "src/app/kernel/errors.py"])


@pytest.mark.texts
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
    monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)  # its items carry no markers
    items: list[object] = [core_item, project_item, *extra_core]
    conftest.pytest_collection_modifyitems(fake_config, items)  # type: ignore[arg-type]  # fake config
    assert items == [core_item, project_item, *extra_core]
    assert deselected_calls == []

    monkeypatch.setenv("AQUARIUM_PROJECT_TESTS_ONLY", "1")
    items = [core_item, project_item, *extra_core]
    conftest.pytest_collection_modifyitems(fake_config, items)  # type: ignore[arg-type]  # fake config
    assert items == [project_item]
    assert deselected_calls == [[core_item, *extra_core]]

    deselected_calls.clear()
    monkeypatch.setenv("AQUARIUM_CORE_TESTS_ALSO", "tests/unit/kernel/test_errors.py\nother.py")
    items = [core_item, project_item, *extra_core]
    conftest.pytest_collection_modifyitems(fake_config, items)  # type: ignore[arg-type]  # fake config
    assert items == [core_item, project_item]
    assert deselected_calls == ([extra_core] if extra_core else [])


@pytest.mark.texts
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


def test_the_project_s_own_registers_never_count_as_a_change_of_aquarium_core() -> None:
    """QUA-14: the wiring, renderers, views, pages and banner of the project are its own files."""
    manifest = prune.load_manifest(blocks.ROOT)
    own = [
        "src/app/wiring.py",
        "src/app/entrypoints/cli/render_project.py",
        "frontend/src/project/routes.ts",
        "tests/support/project_pages.py",
        "tests/support/project_stores.py",
        "tests/support/project_strategies.py",
        "src/app/banner.txt",  # drawn with the program's name in the setup milestone (SET-10)
    ]
    assert [prune.file_owner(manifest, path) for path in own] == ["project"] * len(own)
    assert not core_changed.any_core_changed(manifest, own)


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        (["frontend/src/invoices/InvoicesView.vue"], list(core_changed.PAGE_TESTS)),
        (["frontend/src/project/routes.ts"], list(core_changed.PAGE_TESTS)),
        (
            ["tests/support/project_pages.py", "frontend/src/project/routes.ts"],
            list(core_changed.PAGE_TESTS),
        ),
        (["src/app/modules/invoices/x.py", "src/app/wiring.py"], []),
        (["frontend/src/api/generated.ts"], []),  # written for a new command, no page
        (["", "  "], []),
    ],
)
def test_the_project_s_pages_run_the_checks_of_every_page(
    changed: list[str], expected: list[str]
) -> None:
    """QUA-14, UI-14: a changed view of the project runs the browser checks of every page, once."""
    assert core_changed.targeted_tests(changed) == expected


def test_the_cli_prints_the_targeted_tests_only_when_core_is_unchanged(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """QUA-14: on 1 the tests to run anyway, one per line; on 0 nothing (they all run)."""
    code = core_changed.main(
        [], root=blocks.ROOT, stdin=io.StringIO("frontend/src/invoices/InvoicesView.vue\n")
    )
    assert (code, capsys.readouterr().out.split()) == (1, list(core_changed.PAGE_TESTS))
    stdin = io.StringIO("frontend/src/invoices/InvoicesView.vue\nsrc/app/kernel/errors.py\n")
    code = core_changed.main([], root=blocks.ROOT, stdin=stdin)
    assert (code, capsys.readouterr().out) == (0, "")


def _lock(*packages: tuple[str, str]) -> str:
    return "".join(
        f'[[package]]\nname = "{name}"\nversion = "{version}"\n\n' for name, version in packages
    )


def _npm(**packages: str) -> str:
    entries = {"": {"name": "app"}} | {
        f"node_modules/{n}": {"version": v} for n, v in packages.items()
    }
    return json.dumps({"name": "app", "lockfileVersion": 3, "packages": entries})


_PYPROJECT = """[project]
name = "ledger"
version = "1.0.0"
description = "A ledger."
dependencies = ["django==6.0.1", "pyyaml==6.0.4"]

[dependency-groups]
dev = ["pytest==9.0.0"]

[tool.ruff]
line-length = 100

[tool.vulture]
ignore_names = ["handler404"]

[tool.deptry.per_rule_ignores]
DEP002 = ["granian"]

[tool.mypy]
strict = true

[[tool.mypy.overrides]]
module = ["yaml.*"]
ignore_missing_imports = true

[[tool.importlinter.contracts]]
name = "kernel imports nothing of the program (ARC-05)"
type = "forbidden"
source_modules = ["app.kernel"]
forbidden_modules = ["app.modules"]

[[tool.importlinter.contracts]]
name = "modules are independent until the plan declares a dependency (ARC-04)"
type = "independence"
modules = ["app.modules.system", "app.modules.jobs"]
"""

_SETTINGS = """<?xml version="1.0" encoding="utf-8"?>
<definition xmlns="urn:aquarium:settings:1" scopes="system role user">
  <group name="ui" label="settings.group.ui">
    <setting key="ui.language" type="enum" default="en"/>
  </group>
  {own}
</definition>
"""

_DATA_MAP = """[[place]]
name = "core.sqlite"
module = "kernel"
kept = "its tables"
{own}"""

_INVOICES = {"project": {"files": ["src/app/modules/invoices/**"]}}


def _changed(path: str, before: str, after: str) -> bool:
    """Whether `path`, changed from `before` to `after`, still counts for core_changed.py."""
    manifest = SAMPLE_MANIFEST | _INVOICES | {"core": {"files": [path]}}
    kept = core_changed.counted_paths(manifest, [path], lambda _path: (before, after))
    return core_changed.any_core_changed(manifest, kept)


@pytest.mark.parametrize(
    ("before", "after", "counts"),
    [
        (_lock(("django", "6.0.1")), _lock(("django", "6.0.1"), ("weasyprint", "66.0")), False),
        (_lock(("django", "6.0.1")), _lock(("django", "6.0.2")), True),
        (_lock(("django", "6.0.1"), ("six", "1.0")), _lock(("django", "6.0.1")), True),
        (_lock(("django", "6.0.1")), _lock(("django", "6.0.1")), False),
    ],
    ids=[
        "a new package",
        "a package locked before changed",
        "a package locked before left",
        "same",
    ],
)
def test_uv_lock_counts_only_when_a_package_locked_before_changes(
    before: str, after: str, counts: bool
) -> None:
    """QUA-14: a new package leaves Core's tests out; a changed version of any runs them."""
    assert _changed("uv.lock", before, after) is counts


@pytest.mark.parametrize(
    ("before", "after", "counts"),
    [
        (_npm(vue="3.5.0"), _npm(vue="3.5.0", dayjs="1.11.0"), False),
        (_npm(vue="3.5.0"), _npm(vue="3.5.1"), True),
        (_npm(vue="3.5.0", lodash="4.0.0"), _npm(vue="3.5.0"), True),
    ],
    ids=["a new package", "a changed version", "a package that left"],
)
def test_package_lock_counts_only_when_a_package_locked_before_changes(
    before: str, after: str, counts: bool
) -> None:
    """QUA-14: the same rule for the npm packages."""
    assert _changed("frontend/package-lock.json", before, after) is counts


@pytest.mark.parametrize(
    ("old", "new", "counts"),
    [
        ('"pyyaml==6.0.4"]', '"pyyaml==6.0.4", "weasyprint==66.0"]', False),
        (
            'modules = ["app.modules.system", "app.modules.jobs"]',
            'modules = ["app.modules.system", "app.modules.jobs", "app.modules.invoices"]',
            False,
        ),
        ('ignore_names = ["handler404"]', 'ignore_names = ["handler404", "on_invoice"]', False),
        (
            'dev = ["pytest==9.0.0"]',
            'dev = ["pytest==9.0.0"]\nreports = ["openpyxl==3.1.5"]',
            False,
        ),
        ('version = "1.0.0"', 'version = "1.1.0"', False),
        ('"django==6.0.1"', '"django==6.0.2"', True),
        (
            'modules = ["app.modules.system", "app.modules.jobs"]',
            'modules = ["app.modules.system"]',
            True,
        ),
        ("line-length = 100", "line-length = 120", True),
        (
            'forbidden_modules = ["app.modules"]',
            'forbidden_modules = ["app.modules", "app.wiring"]',
            True,
        ),
    ],
    ids=[
        "a new dependency",
        "a new module in the contract",
        "a new name for vulture",
        "a new dependency group",
        "the project's version",
        "a dependency of Core changed",
        "a module left the contract",
        "a setting of a tool",
        "another contract grew",
    ],
)
def test_pyproject_counts_only_beyond_what_a_project_adds_to_its_lists(
    old: str, new: str, counts: bool
) -> None:
    """QUA-14: what a project adds to its lists leaves Core's tests out; other changes run them."""
    assert _changed("pyproject.toml", _PYPROJECT, _PYPROJECT.replace(old, new)) is counts


_GROUP = (
    '<group name="{name}" label="x">'
    '<setting key="{name}.a" type="bool" default="{default}"/></group>'
)


@pytest.mark.parametrize(
    ("before", "after", "counts"),
    [
        ("", _GROUP.format(name="invoices", default="false"), False),
        (
            _GROUP.format(name="invoices", default="false"),
            _GROUP.format(name="invoices", default="true"),
            False,
        ),
        ("", _GROUP.format(name="web", default="false"), True),
        (
            _GROUP.format(name="web", default="false"),
            _GROUP.format(name="web", default="true"),
            True,
        ),
    ],
    ids=[
        "the group of a project module",
        "its setting changed",
        "a group of Core",
        "Core's setting",
    ],
)
def test_settings_xml_counts_only_beyond_the_groups_of_the_project_s_modules(
    before: str, after: str, counts: bool
) -> None:
    """QUA-14, FMT-07: a module's group bears its name; other changes of settings.xml run them."""
    old, new = _SETTINGS.format(own=before), _SETTINGS.format(own=after)
    assert _changed("config/settings/settings.xml", old, new) is counts
    changed_core = new.replace('default="en"', 'default="de"')
    assert _changed("config/settings/settings.xml", old, changed_core)


_PLACE = '[[place]]\nname = "{name}"\nmodule = "{module}"\nkept = "{kept}"\n'


@pytest.mark.parametrize(
    ("own", "counts"),
    [
        (_PLACE.format(name="invoice", module="invoices", kept="forever"), False),
        (_PLACE.format(name="cache/", module="kernel", kept="a day"), True),
    ],
    ids=["a place of a project module", "a place of Core"],
)
def test_data_map_counts_only_beyond_the_places_of_the_project_s_modules(
    own: str, counts: bool
) -> None:
    """QUA-14, DAT-01: a new place of the project's own module leaves Core's tests out."""
    assert (
        _changed("config/build/data_map.toml", _DATA_MAP.format(own=""), _DATA_MAP.format(own=own))
        is counts
    )


@pytest.mark.parametrize(
    ("after", "counts"),
    [
        ("log:\n  level: info\ninvoices:\n  pages: 3\n", False),
        ("log:\n  level: info\nexternal_paths:\n  scans: /mnt/scans\n", False),
        ("log:\n  level: debug\n", True),
    ],
    ids=["a section of a project module", "an external path", "a value of Core"],
)
def test_app_config_counts_only_beyond_the_project_s_sections(after: str, counts: bool) -> None:
    """QUA-14: a module's own section and the external paths leave Core's tests out."""
    assert _changed("config/backend/app_config.yaml", "log:\n  level: info\n", after) is counts


@pytest.mark.parametrize("missing", ["before", "after"])
def test_a_file_that_cannot_be_read_on_one_side_counts(missing: str) -> None:
    """QUA-14: a file of BY_CONTENT that is new, gone or unreadable runs Core's tests."""
    text = _lock(("django", "6.0.1"))
    sides = (None, text) if missing == "before" else (text, None)
    manifest = SAMPLE_MANIFEST | {"core": {"files": ["uv.lock"]}}
    kept = core_changed.counted_paths(manifest, ["uv.lock"], lambda _path: sides)
    assert core_changed.any_core_changed(manifest, kept)


def test_a_broken_register_counts_through_the_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """QUA-14: a register that does not parse fails the run (2), never reads as unchanged."""
    repo = _repository(tmp_path, {"uv.lock": _lock(("django", "6.0.1"))})
    base = _tree(repo)
    (repo / "uv.lock").write_text("[[package\n", encoding="utf-8")
    code = core_changed.main(
        ["--base", base, "--tree", _tree(repo)], root=repo, stdin=io.StringIO("uv.lock\n")
    )
    assert code == 2
    assert capsys.readouterr().err.startswith("core_changed.py: ")


def _repository(root: Path, files: dict[str, str]) -> Path:
    """A Git repository with a blocks.toml whose core owns uv.lock and the given files."""
    manifest = '[core]\nfiles = ["uv.lock", "config/build/blocks.toml"]\n'
    for name, content in {"config/build/blocks.toml": manifest, **files}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(content, encoding="utf-8")
    _git(root, "init", "-q")
    return root


def _git(repo: Path, *args: str) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    done = subprocess.run(  # noqa: S603 - git with fixed arguments
        ["git", *args],  # noqa: S607 - git from PATH
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def _tree(repo: Path) -> str:
    _git(repo, "add", "--all")
    return _git(repo, "write-tree")


def test_the_cli_compares_the_lock_file_of_the_two_trees(tmp_path: Path) -> None:
    """QUA-14: with --base and --tree, a new package alone leaves Core's tests out (1)."""
    repo = _repository(tmp_path, {"uv.lock": _lock(("django", "6.0.1"))})
    base = _tree(repo)
    (repo / "uv.lock").write_text(
        _lock(("django", "6.0.1"), ("weasyprint", "66.0")), encoding="utf-8"
    )
    grown = _tree(repo)
    (repo / "uv.lock").write_text(_lock(("django", "6.0.2")), encoding="utf-8")
    changed = _tree(repo)

    def run(tree: str, *argv: str) -> int:
        return core_changed.main(
            [*argv, "--base", base, "--tree", tree], root=repo, stdin=io.StringIO("uv.lock\n")
        )

    assert (run(grown), run(changed)) == (1, 0)
    assert (
        core_changed.main([], root=repo, stdin=io.StringIO("uv.lock\n")) == 0
    )  # without trees: by path


_DJANGO = (
    '[[package]]\nname = "django"\nversion = "6.0.1"\nsource = {{ registry = "{registry}" }}\n'
)
_DJANGO += 'wheels = [{{ url = "https://x/django.whl", hash = "sha256:{hash}" }}]\n\n'
_SELF = '[[package]]\nname = "ledger"\nversion = "{version}"\nsource = {{ virtual = "." }}\n'
_SELF += "dependencies = [{dependencies}]\n\n"
_PYPI = "https://pypi.org/simple"


_BEFORE = _DJANGO.format(registry=_PYPI, hash="aa") + _SELF.format(version="1.0.0", dependencies="")


@pytest.mark.parametrize(
    ("after", "counts"),
    [
        (_BEFORE, False),
        (_BEFORE.replace(_PYPI, "https://elsewhere/simple"), True),
        (_BEFORE.replace("sha256:aa", "sha256:bb"), True),
        (
            _DJANGO.format(registry=_PYPI, hash="aa")
            + _SELF.format(version="1.1.0", dependencies='{ name = "django" }'),
            False,
        ),
        ('requires-python = "==3.16.*"\n\n' + _BEFORE, True),
    ],
    ids=["same", "another source", "another file", "the project's own entry", "a setting"],
)
def test_uv_lock_counts_anything_of_a_package_locked_before_beside_its_version(
    after: str, counts: bool
) -> None:
    """QUA-14: a package of Core from elsewhere or with other files at the same version counts;
    the project's own entry (its version, what it depends on) never does."""
    assert _changed("uv.lock", _BEFORE, after) is counts


def _npm_entry(**entry: object) -> str:
    vue = {
        "version": "3.5.0",
        "resolved": "https://registry.npmjs.org/vue",
        "integrity": "sha512-a",
    }
    return json.dumps({"lockfileVersion": 3, "packages": {"": {}, "node_modules/vue": vue | entry}})


@pytest.mark.parametrize(
    ("after", "counts"),
    [
        (_npm_entry(dev=True), False),
        (_npm_entry(integrity="sha512-b"), True),
        (_npm_entry(resolved="https://elsewhere/vue"), True),
        (_npm_entry(dependencies={"shared": "1.0.0"}), True),
    ],
    ids=["only who needs it", "other files", "another source", "other dependencies"],
)
def test_package_lock_counts_anything_of_a_package_locked_before_beside_its_version(
    after: str, counts: bool
) -> None:
    """QUA-14: the same for npm; a flag of who needs a package does not change its files."""
    assert _changed("frontend/package-lock.json", _npm_entry(), after) is counts


_PACKAGE = {
    "name": "frontend",
    "private": True,
    "scripts": {"build": "vite build"},
    "dependencies": {"vue": "3.5.0"},
    "devDependencies": {"vitest": "4.0.0"},
}


@pytest.mark.parametrize(
    ("change", "counts"),
    [
        ({"dependencies": {"vue": "3.5.0", "dayjs": "1.11.0"}}, False),
        ({"devDependencies": {"vitest": "4.0.0", "msw": "2.0.0"}}, False),
        ({"name": "ledger", "version": "1.1.0"}, False),
        ({"dependencies": {"vue": "3.5.1"}}, True),
        ({"dependencies": {}}, True),
        ({"scripts": {"build": "vite build --mode x"}}, True),
        ({"overrides": {"vue": "3.4.0"}}, True),
    ],
    ids=[
        "a new package",
        "a new tool",
        "the project's name and version",
        "a package of Core changed",
        "a package of Core left",
        "a script",
        "an override",
    ],
)
def test_package_json_counts_only_beyond_the_packages_a_project_adds(
    change: dict[str, object], counts: bool
) -> None:
    """QUA-14: `npm install --save-exact <package>` alone leaves Core's tests out (G4)."""
    before = json.dumps(_PACKAGE)
    assert _changed("frontend/package.json", before, json.dumps(_PACKAGE | change)) is counts


@pytest.mark.parametrize(
    ("old", "new", "counts"),
    [
        (
            "line-length = 100",
            'line-length = 100\n\n[tool.uv.sources]\ndjango = { path = "x" }',
            True,
        ),
        (
            "line-length = 100",
            'line-length = 100\n\n[[tool.mypy.overrides]]\nmodule = ["app.kernel.*"]\n'
            "ignore_errors = true",
            True,
        ),
        (
            "line-length = 100",
            'line-length = 100\n\n[[tool.mypy.overrides]]\nmodule = ["weasyprint.*"]\n'
            "ignore_missing_imports = true",
            False,
        ),
        (
            "line-length = 100",
            "line-length = 100\n\n[[tool.mypy.overrides]]\n"
            'module = "app.modules.invoices.adapters.*"\n'
            "disallow_any_explicit = false",
            False,
        ),
        (
            'DEP002 = ["granian"]',
            'DEP002 = ["granian"]\nDEP001 = ["django"]',
            True,
        ),
        (
            'DEP002 = ["granian"]',
            'DEP002 = ["granian"]\nDEP003 = ["pydyf"]',
            False,
        ),
    ],
    ids=[
        "a source of a package",
        "mypy off for Core",
        "mypy for another package",
        "mypy for a project module",
        "deptry's missing packages",
        "deptry's transitive packages",
    ],
)
def test_pyproject_counts_what_changes_how_core_is_built_or_checked(
    old: str, new: str, counts: bool
) -> None:
    """QUA-14: what can take Core's packages from elsewhere or switch its checks off counts."""
    assert _changed("pyproject.toml", _PYPROJECT, _PYPROJECT.replace(old, new)) is counts


def test_a_project_module_named_like_a_section_of_core_owns_none_of_it() -> None:
    """QUA-14: a module `src/app/modules/web/` of the project does not hide Core's group `web`."""
    manifest = SAMPLE_MANIFEST | {
        "project": {"files": ["src/app/modules/web/**", *_INVOICES["project"]["files"]]}
    }
    assert core_changed.project_modules(manifest) == {"invoices"}
    old = _SETTINGS.format(own=_GROUP.format(name="web", default="false"))
    new = _SETTINGS.format(own=_GROUP.format(name="web", default="true"))
    kept = core_changed.counted_paths(
        manifest | {"core": {"files": ["config/settings/settings.xml"]}},
        ["config/settings/settings.xml"],
        lambda _path: (old, new),
    )
    assert kept == ["config/settings/settings.xml"]


def test_every_section_of_core_is_a_module_of_core_or_named_in_core_sections() -> None:
    """QUA-14: a new group, section or module of the data map of Core joins CORE_SECTIONS."""
    import yaml  # noqa: PLC0415 - in the dev container

    manifest = prune.load_manifest(blocks.ROOT)
    root = blocks.ROOT / "config"
    names = set(re.findall(r'<group name="([^"]+)"', (root / "settings/settings.xml").read_text()))
    names |= set(yaml.safe_load((root / "backend/app_config.yaml").read_text()))
    data_map = tomllib.loads((root / "build/data_map.toml").read_text())
    names |= {str(place.get("module")) for place in data_map["place"]}
    own = core_changed.project_modules(manifest)
    outside = {
        name
        for name in names - own - core_changed.CORE_SECTIONS
        if not prune.is_core_owned(manifest, f"src/app/modules/{name}/__init__.py")
    }
    assert outside == set()


@pytest.mark.parametrize(
    ("path", "more", "counts"),
    [
        ("src/app/modules/invoices/domain/rates.py", "", False),
        ("src/app/wiring.py", "", False),
        ("src/app/catalog/commands.py", "", False),
        ("src/app/catalog/commands.py", 'adr = "docs/decisions/0004-x.md"\n', True),
        ("src/app/platform/sizes.py", "", True),
    ],
)
def test_facts_in_code_count_only_beyond_the_project_s_own(
    path: str, more: str, counts: bool
) -> None:
    """QUA-14, DAT-15: an entry of the project's own module leaves Core's tests out."""
    register = "config/build/facts_in_code.toml"
    assert _changed(register, "", f'[[fact]]\npath = "{path}"\n{more}') is counts


def test_data_map_counts_beyond_its_places() -> None:
    """QUA-14: a key of data_map.toml other than the places counts."""
    after = "version = 2\n\n" + _DATA_MAP.format(own="")
    assert _changed("config/build/data_map.toml", _DATA_MAP.format(own=""), after)


_MANIFEST = """[core]
files = ["src/app/bootstrap.py"]

[block.example]
files = ["src/app/modules/example/**"]

[project]
files = [{project}]
"""


@pytest.mark.parametrize(
    ("after", "counts"),
    [
        (_MANIFEST.format(project='"src/app/wiring.py", "src/app/modules/invoices/**"'), False),
        (
            _MANIFEST.format(project='"src/app/wiring.py"').replace("bootstrap.py", "kernel/**"),
            True,
        ),
        (
            _MANIFEST.format(project='"src/app/wiring.py"').replace("example/**", "example/x.py"),
            True,
        ),
    ],
    ids=["a module of the project", "the files of Core", "the files of a block"],
)
def test_blocks_toml_counts_beyond_the_files_of_the_project(after: str, counts: bool) -> None:
    """QUA-14, BLK-03: a new module of the project adds its files; any other change counts."""
    before = _MANIFEST.format(project='"src/app/wiring.py"')
    assert _changed("config/build/blocks.toml", before, after) is counts


def test_a_file_blocks_toml_takes_from_core_still_counts(tmp_path: Path) -> None:
    """QUA-14: the owners before the change count too, so blocks.toml cannot hide a change.

    A [project] entry before the blocks' would take the files of the block `example` from it.
    """
    before = _MANIFEST.format(project='"src/app/wiring.py"')
    after = _MANIFEST.format(project='"src/app/wiring.py", "src/app/modules/example/**"')
    repo = _repository(tmp_path, {"src/app/modules/example/x.py": "a = 1\n"})
    (repo / "config/build/blocks.toml").write_text(before, encoding="utf-8")
    base = _tree(repo)
    (repo / "config/build/blocks.toml").write_text(after, encoding="utf-8")
    (repo / "src/app/modules/example/x.py").write_text("a = 2\n", encoding="utf-8")
    tree = _tree(repo)
    changed = "config/build/blocks.toml\nsrc/app/modules/example/x.py\n"

    assert not core_changed.any_core_changed(
        tomllib.loads(after), ["src/app/modules/example/x.py"]
    )  # the new owners alone would hide it
    code = core_changed.main(
        ["--base", base, "--tree", tree], root=repo, stdin=io.StringIO(changed)
    )
    assert code == 0
