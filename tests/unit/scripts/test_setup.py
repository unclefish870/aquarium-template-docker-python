"""Unit tests for scripts/setup.py (SET-01 through SET-13, PLN-19, LIC-01)."""

from __future__ import annotations

import json
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

import setup as setup_tool
from blocks import ROOT


def _copy_repo(target: Path) -> Path:
    """Copies tracked template files into `target` for isolated setup tests."""
    listing = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    for rel in listing.stdout.decode().split("\0"):
        if not rel or rel.startswith("playground/"):
            continue
        src = ROOT / rel
        if not src.is_file():
            continue
        dst = target / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
        shutil.copymode(src, dst)
    return target


def test_scope_versions_cover_all_six_options() -> None:
    expected = {
        "walking-skeleton": "0.1.0",
        "playground": "0.1.0",
        "minimal": "1.0.0",
        "single-modules": "1.0.0",
        "pre-release": "1.0.0-beta.1",
        "full": "1.0.0",
    }
    assert expected == setup_tool.SCOPE_VERSIONS


def test_parse_plan_answers_and_check_start_validate_mandatory_items(tmp_path: Path) -> None:
    repo = tmp_path / "proj"
    (repo / "config" / "build").mkdir(parents=True)
    shutil.copyfile(ROOT / "config/build/targets.toml", repo / "config/build/targets.toml")
    assert setup_tool.check_start(repo) == []

    plan = repo / "records" / "plan.md"
    plan.parent.mkdir(parents=True)
    plan.write_text(
        "# Plan: demo\n\n## Mandatory items\n\n"
        "| Key | Kind | Answer | Origin | Decided by | Reason |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| `working_language` | preference | English | round | user | - |\n"
        "| `start_kind` | preference | new | round | user | - |\n"
        "| `deployment_targets` | fact | plain Docker/Compose | round | user | - |\n"
        "| `architecture` | fact | both | round | user | - |\n"
        "| `ai_tools` | fact | claude | round | user | - |\n"
        "| `scope` | preference | minimal | round | user | - |\n"
        "| `program_name` | preference | demo-app | round | user | - |\n"
        "| `two_factor` | preference | yes | round | user | - |\n"
        "| `license` | expert question | Apache-2.0 | round | user | - |\n"
        "| `working_data` | fact | /data/files | round | user | - |\n"
        "| `backup` | expert question | internal only | round | user | - |\n"
        "| `doc_languages` | preference | en,de | round | user | - |\n"
        "| `ui_languages` | preference | en | round | user | - |\n\n"
        "## Building blocks\n\n"
        "| Block | Kind | Kept for |\n"
        "| --- | --- | --- |\n"
        "| `two-factor` | asked | two_factor |\n"
        "| `sortable` | by need | F-LIST-01 |\n",
        encoding="utf-8",
    )
    answers, blocks = setup_tool.parse_plan_answers(plan)
    assert answers["program_name"] == "demo-app"
    assert blocks == {"two-factor", "sortable"}
    assert setup_tool.check_start(repo, plan) == []

    plan.write_text(
        plan.read_text(encoding="utf-8").replace("Apache-2.0", "<open>"), encoding="utf-8"
    )
    problems = setup_tool.check_start(repo, plan)
    assert any("`license`" in msg for msg in problems)


def test_check_start_flags_template_git_remote(tmp_path: Path) -> None:
    repo = tmp_path / "cloned"
    (repo / "config" / "build").mkdir(parents=True)
    shutil.copyfile(ROOT / "config/build/targets.toml", repo / "config/build/targets.toml")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)  # noqa: S607
    cmd = [
        "git",
        "remote",
        "add",
        "origin",
        "https://github.com/unclefish870/aquarium-template-docker-python.git",
    ]
    subprocess.run(cmd, cwd=repo, check=True)  # noqa: S603
    problems = setup_tool.check_start(repo)
    assert any("template repository" in msg for msg in problems)


def _assert_metadata_and_notices(repo: Path) -> None:
    pp = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
    assert pp["project"]["name"] == "ledger-box"
    assert pp["project"]["version"] == "1.0.0-beta.1"
    assert pp["project"]["license"] == "Apache-2.0"
    assert pp["tool"]["app"]["docs"]["languages"] == ["en", "de"]
    assert len(pp["tool"]["uv"]["environments"]) == 1

    dockerfile = (repo / "Dockerfile").read_text(encoding="utf-8")
    assert 'org.opencontainers.image.title="ledger-box"' in dockerfile
    assert 'org.opencontainers.image.version="1.0.0-beta.1"' in dockerfile
    assert 'org.opencontainers.image.licenses="Apache-2.0"' in dockerfile

    targets = tomllib.loads(
        (repo / "config" / "build" / "targets.toml").read_text(encoding="utf-8")
    )
    assert targets["toolchain"]["repository"] == "janedoe/ledger-box"
    assert targets["toolchain"]["architectures"] == ["x86_64"]
    assert targets["base_image"]["mirror"] == "ghcr.io/janedoe/ledger-box/debian"
    assert targets["standards"]["license"] == "MIT"
    assert "Andreas Manz" in targets["standards"]["copyright"]

    lic = (repo / "LICENSE").read_text(encoding="utf-8")
    assert "Apache License, Version 2.0" in lic
    assert "Copyright (c) 2026 Jane Doe" in lic

    notices = (repo / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "| Aquarium template |" in notices
    assert "Copyright (c) 2026 Andreas Manz [unclefish870]" in notices
    assert "| jwcrypto |" not in notices
    assert "| psycopg |" not in notices
    tinydb = json.loads(
        (repo / "reference" / "seed" / "reference.tinydb").read_text(encoding="utf-8")
    )
    names = {entry["name"] for entry in tinydb["components"].values()}
    assert "Aquarium template" in names
    assert "jwcrypto" not in names


@pytest.mark.skipif(
    not (ROOT / "frontend" / "node_modules").is_dir(), reason="needs the dev container"
)
def test_apply_setup_configures_project_prunes_blocks_and_keeps_aquarium_notice(
    tmp_path: Path,
) -> None:
    repo = _copy_repo(tmp_path / "my-app")
    (repo / "frontend" / "node_modules").symlink_to(ROOT / "frontend" / "node_modules")
    if (ROOT / "toolchain" / ".base-image").is_dir():
        shutil.copytree(ROOT / "toolchain" / ".base-image", repo / "toolchain" / ".base-image")

    config = setup_tool.SetupConfig(
        name="ledger-box",
        description="Personal ledger tracker in a container.",
        owner="Jane Doe",
        scope="pre-release",
        start_kind="new",
        license="Apache-2.0",
        year=2026,
        repository="https://github.com/janedoe/ledger-box",
        architectures=("x86_64",),
        doc_languages=("en", "de"),
        ui_languages=("en",),
        ai_tools=("claude",),
        keep_blocks=frozenset({"two-factor", "sortable"}),
        working_data="CSV statements in /data/files",
        backup_working_data=False,
    )
    report = setup_tool.apply_setup(repo, config, dry_run=False, relock=False, regenerate=True)

    assert {"example", "external-access", "external-db"} <= set(report.pruned_blocks)
    assert not ({"two-factor", "sortable"} & set(report.pruned_blocks))
    assert report.pruned_languages == ["de"]
    assert "gemini" in report.pruned_pointers
    assert "claude" not in report.pruned_pointers
    assert (repo / "CLAUDE.md").is_file()
    assert not (repo / "GEMINI.md").exists()
    assert not (repo / "tests" / "template").exists()
    assert not (repo / "config" / "frontend" / "i18n" / "de.json").exists()

    _assert_metadata_and_notices(repo)

    readme = (repo / "README.md").read_text(encoding="utf-8")
    assert "# ledger-box" in readme
    assert "Apache-2.0" in readme
    assert "MCP server" not in readme
    assert "## Deutsch" in (repo / "docs" / "installation.md").read_text(encoding="utf-8")
    assert (repo / "records" / "plan.md").is_file()
    assert (repo / "records" / "sessions").is_dir()
    agents = (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert "- Name: ledger-box" in agents
    assert "<!-- aquarium:begin rules-summary" in agents

    (repo / "frontend" / "node_modules").unlink()
