"""Unit tests for scripts/setup.py (SET-01 through SET-13, PLN-19, LIC-01)."""

from __future__ import annotations

import argparse
import dataclasses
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


def _plan(answers: dict[str, str], blocks: dict[str, str], *, german: bool = False) -> str:
    """A plan.md with every always-asked item of PLN-05 answered, these answers overriding."""
    always, _ = setup_tool.mandatory_items(ROOT)
    values = dict.fromkeys(always, "answered") | answers
    heads = ("Pflichtpunkte", "Bausteine") if german else ("Mandatory items", "Building blocks")
    rows = "".join(
        f"| `{key}` | preference | {value} | round | user | - |\n" for key, value in values.items()
    )
    kept = "".join(f"| `{block}` | {kind} | - |\n" for block, kind in blocks.items())
    return (
        f"# Plan: demo\n\n## {heads[0]}\n\n| Key | Kind | Answer | Origin | Decided by | Reason |\n"
        f"| --- | --- | --- | --- | --- | --- |\n{rows}\n## {heads[1]}\n\n"
        f"| Block | Kind | Kept for |\n| --- | --- | --- |\n{kept}"
    )


def _project(tmp_path: Path) -> Path:
    repo = tmp_path / "proj"
    for rel in ("config/build/targets.toml", "config/build/blocks.toml", setup_tool.PLANNING_RULES):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, repo / rel)
    (repo / "records").mkdir()
    return repo


def test_check_start_asks_for_every_mandatory_item_of_pln_05(tmp_path: Path) -> None:
    """PLN-05, PLN-06: the keys come from the rule's table, not from a list of the script."""
    repo = _project(tmp_path)
    assert setup_tool.check_start(repo) == []
    plan = repo / "records" / "plan.md"
    answers = {"two_factor": "yes", "external_access": "no", "network_access": "home network"}
    plan.write_text(_plan(answers, {"two-factor": "asked"}), encoding="utf-8")
    problems = setup_tool.check_start(repo, plan)
    # Reachable beyond this machine: the proxy and HTTPS are asked too.
    assert problems == [
        f"mandatory item `{key}` is open in {plan} (PLN-05)" for key in ("reverse_proxy", "https")
    ]
    plan.write_text(
        _plan(answers | {"external_access": "<open>"}, {"two-factor": "asked"}), encoding="utf-8"
    )
    assert any("`external_access` is open" in msg for msg in setup_tool.check_start(repo, plan))


def test_the_plan_is_read_by_its_keys_also_in_german(tmp_path: Path) -> None:
    """PLN-10: the plan is written in the working language; rows are found by their keys."""
    repo = _project(tmp_path)
    plan = repo / "records" / "plan.md"
    plan.write_text(
        _plan({"program_name": "`demo-app`"}, {"two-factor": "gefragt"}, german=True),
        encoding="utf-8",
    )
    answers, blocks = setup_tool.parse_plan_answers(plan, repo)
    assert answers["program_name"] == "`demo-app`"
    assert blocks == {"two-factor"}


def test_a_block_table_that_contradicts_its_answer_is_reported(tmp_path: Path) -> None:
    """BLK-02: the asked block follows the answer to its item."""
    repo = _project(tmp_path)
    plan = repo / "records" / "plan.md"
    plan.write_text(
        _plan({"two_factor": "no", "network_access": "this machine only"}, {"two-factor": "asked"}),
        encoding="utf-8",
    )
    assert setup_tool.check_start(repo, plan) == [
        "`two_factor` is no, but the block table keeps `two-factor` (BLK-02)"
    ]


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("x86-64 and ARM64", ("x86_64", "aarch64")),
        ("both (expert question)", ("x86_64", "aarch64")),
        ("beide", ("x86_64", "aarch64")),
        ("ARM64 (Raspberry Pi)", ("aarch64",)),
        ("x86-64", ("x86_64",)),
        ("unknown", ()),
    ],
)
def test_the_architecture_answer_names_one_or_both(answer: str, expected: tuple[str, ...]) -> None:
    assert setup_tool._plan_architectures(answer) == expected


def _args(**changes: object) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    setup_tool._add_apply_arguments(parser)
    args = parser.parse_args([])
    values = {"owner": "Jane Doe", "description": "A ledger.", "backup_working_data": "no"}
    for key, value in (values | changes).items():
        setattr(args, key, value)
    return args


def test_apply_reads_the_plan_and_never_falls_back_without_a_word(tmp_path: Path) -> None:
    """A4: languages, architecture, license and Git variant from the plan; flags win."""
    repo = _project(tmp_path)
    plan = repo / "records" / "plan.md"
    answers = {
        "program_name": "`ledger`",
        "start_kind": "neues Programm",
        "working_language": "Deutsch",
        "scope": "minimal version",
        "architecture": "x86-64 and ARM64",
        "doc_languages": "English and German",
        "ui_languages": "English only",
        "license": "MIT (recommended)",
        "permissions": "full GitHub, https://github.com/jane/ledger.app, release yes",
        "two_factor": "yes",
    }
    plan.write_text(_plan(answers, {"two-factor": "asked"}), encoding="utf-8")
    config = setup_tool._config_from_args(_args(from_plan=plan), repo)
    assert config.architectures == ("x86_64", "aarch64")
    assert (config.doc_languages, config.ui_languages) == (("en", "de"), ("en",))
    assert (config.license, config.start_kind, config.working_language) == ("MIT", "new", "de")
    assert config.git_variant == "github"
    assert config.resolved_repo_slug() == "jane/ledger.app"
    assert "two-factor" in config.keep_blocks
    config.validate()

    for missing, message in (
        ({"owner": None}, "copyright owner"),
        ({"backup_working_data": None}, "--backup-working-data"),
        ({"description": None}, "--description"),
    ):
        with pytest.raises(ValueError, match=message):
            setup_tool._config_from_args(_args(from_plan=plan, **missing), repo).validate()
    plan.write_text(
        _plan(answers | {"permissions": "answered"}, {"two-factor": "asked"}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="Git variant is unknown"):
        setup_tool._config_from_args(_args(from_plan=plan), repo)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"license": "BSD-3-Clause"}, "no license text"),
        ({"repository": "https://gitlab.com/jane/ledger"}, "not a GitHub repository"),
        ({"repository": ""}, "needs the GitHub repository"),
        ({"git_variant": "local-only"}, "local only has no repository"),
        ({"ui_languages": ("de",)}, "always English"),
    ],
)
def test_a_setup_it_cannot_carry_out_is_refused(changes: dict[str, object], message: str) -> None:
    config = setup_tool.SetupConfig(
        name="ledger",
        description="A ledger.",
        owner="Jane Doe",
        repository="https://github.com/jane/ledger",
    )
    with pytest.raises(ValueError, match=message):
        dataclasses.replace(config, **changes).validate()  # type: ignore[arg-type]


@pytest.mark.parametrize("license_id", setup_tool.LICENSE_CHOICES)
def test_license_writes_the_full_text_with_the_owners_line(tmp_path: Path, license_id: str) -> None:
    """LIC-01, SET-09: the whole license text, never a pointer to it."""
    (tmp_path / setup_tool.LICENSES_DIR).mkdir(parents=True)
    for name in setup_tool.LICENSE_CHOICES:
        shutil.copyfile(
            ROOT / setup_tool.LICENSES_DIR / f"{name}.txt",
            tmp_path / setup_tool.LICENSES_DIR / f"{name}.txt",
        )
    config = setup_tool.SetupConfig(name="x", description="x", owner="Jane Doe", license=license_id)
    setup_tool._write_license(tmp_path, config)
    text = (tmp_path / "LICENSE").read_text(encoding="utf-8")
    assert "Copyright (c) 2026 Jane Doe" in text
    assert "{" not in text
    words = {
        "MIT": "Permission is hereby granted",
        "Apache-2.0": "END OF TERMS AND CONDITIONS",
        "GPL-3.0-only": "END OF TERMS AND CONDITIONS",
        "AGPL-3.0-only": "Remote Network Interaction",
        "LicenseRef-Proprietary": "All rights reserved",
    }
    assert words[license_id] in text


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
    assert targets["toolchain"]["images"] == "registry"  # SET-08: the mirrors of the project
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
    small = _copy_archived(repo, small_only=True)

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
    assert report.orphans == []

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
    assert not (repo / "records" / "conversion").exists()
    agents = (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert "- Name: ledger-box" in agents
    assert "<!-- aquarium:begin rules-summary" in agents
    # With GitHub, the small zone goes into Git; the browsers go to the project's own release.
    assert report.git_files == small
    assert all(f"!/{path}" in (repo / ".gitignore").read_text(encoding="utf-8") for path in small)
    assert (repo / "docs" / "functional-spec.md").is_file()
    assert (repo / "SECURITY.md").is_file()
    assert any("DOC-06" in step for step in report.next_actions)

    (repo / "frontend" / "node_modules").unlink()


def _copy_archived(repo: Path, *, small_only: bool) -> list[str]:
    """Copies the archived toolchain files the setup keeps in Git; returns their paths."""
    targets = tomllib.loads((ROOT / "config/build/targets.toml").read_text(encoding="utf-8"))
    paths = []
    for entry in setup_tool._archived_files(targets):
        if small_only and int(str(entry["size"])) >= setup_tool.SMALL_FILE:
            continue
        rel = f"toolchain/{setup_tool.TOOLCHAIN_FOLDERS[str(entry['kind'])]}/{entry['name']}"
        if not (ROOT / rel).is_file():
            pytest.skip(f"needs the local toolchain ({rel})")
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).symlink_to(ROOT / rel)
        paths.append(rel)
    return sorted(paths)


def test_local_only_keeps_every_archived_file_in_git_and_names_no_repository(
    tmp_path: Path,
) -> None:
    """SET-07, SET-10, A8/A9: no release of the template, no address of the template."""
    repo = tmp_path / "proj"
    for rel in ("config/build/targets.toml", "pyproject.toml", "Dockerfile", ".gitignore"):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, repo / rel)
    archived = _copy_archived(repo, small_only=False)
    config = setup_tool.SetupConfig(
        name="ledger", description="A ledger.", owner="Jane Doe", git_variant="local-only"
    )
    config.validate()
    assert setup_tool._decouple_targets(repo, config) == archived
    setup_tool._update_pyproject(repo, config)
    setup_tool._update_dockerfile_labels(repo, config)

    targets_text = (repo / "config/build/targets.toml").read_text(encoding="utf-8")
    assert 'release = "toolchain-' not in targets_text
    targets = tomllib.loads(targets_text)
    assert targets["toolchain"]["repository"] == "local/ledger"
    # SET-08: the images live as files; the mirrors stay the template's until an upload.
    assert targets["toolchain"]["images"] == "local"
    steps = setup_tool._next_actions(repo, config, setup_tool.SetupReport(), [])
    assert any("scripts/mirror_images --save" in step for step in steps)
    ignore = (repo / ".gitignore").read_text(encoding="utf-8")
    assert all(f"!/{path}" in ignore for path in archived)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)  # noqa: S607
    command = ["git", "check-ignore", "--no-index", *archived, "toolchain/python/x.tar.gz"]
    ignored = subprocess.run(  # noqa: S603
        command,
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    # Only the file that is not archived stays ignored.
    assert ignored.stdout.split() == ["toolchain/python/x.tar.gz"]
    assert (
        "urls"
        not in tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    )
    dockerfile = (repo / "Dockerfile").read_text(encoding="utf-8")
    assert "aquarium-template-docker-python" not in dockerfile
    assert 'org.opencontainers.image.source=""' in dockerfile
    # A second run writes the same block once.
    setup_tool._track_in_git(repo, archived)
    assert (repo / ".gitignore").read_text(encoding="utf-8").count("written by scripts/setup") == 1


def test_complete_records_includes_conversion_templates_when_requested(tmp_path: Path) -> None:
    tpl_dir = tmp_path / ".agents/skills/aquarium/assets/templates"
    tpl_dir.mkdir(parents=True)
    for name in (
        "records-README.md",
        "requirements.md",
        "plan.md",
        "decisions.md",
        "inbox-index.md",
        "standards-feedback.md",
        "conversion-inventory.md",
        "conversion-deviation-report.md",
    ):
        (tpl_dir / name).write_text(f"# {name}\n", encoding="utf-8")
    created = setup_tool._complete_records(tmp_path, include_conversion=True)
    assert "records/conversion/inventory.md" in created
    assert "records/conversion/deviation-report.md" in created
    assert (tmp_path / "records/conversion/screens").is_dir()
