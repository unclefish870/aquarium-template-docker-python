"""Unit tests for scripts/setup.py (SET-01 through SET-13, PLN-19, LIC-01)."""

from __future__ import annotations

import argparse
import dataclasses
import inspect
import json
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

import licenses as license_tool
import prune
import setup as setup_tool
from blocks import ROOT, TEMPLATE


def _copy_repo(target: Path) -> Path:
    """Copies tracked template files into `target` for isolated setup tests."""
    listing = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],  # noqa: S607 - git from PATH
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


def test_every_scope_starts_at_version_zero() -> None:
    assert set(setup_tool.SCOPES) == {
        "walking-skeleton",
        "playground",
        "minimal",
        "single-modules",
        "pre-release",
        "full",
    }
    for scope in setup_tool.SCOPES:
        config = setup_tool.SetupConfig(name="p", description="d", owner="o", scope=scope)
        assert config.resolved_version() == "0.0.0"
    kept = setup_tool.SetupConfig(name="p", description="d", owner="o", version="2.3.1")
    assert kept.resolved_version() == "2.3.1"


def test_a_pre_release_needs_a_project_that_publishes() -> None:
    config = setup_tool.SetupConfig(
        name="p", description="d", owner="o", scope="pre-release", git_variant="local-only"
    )
    with pytest.raises(ValueError, match="pre-release"):
        config.validate()


def _plan(answers: dict[str, str], blocks: dict[str, str], *, german: bool = False) -> str:
    """A plan.md with every always-asked item of PLN-05 answered, these answers overriding."""
    always, _ = setup_tool.mandatory_items(ROOT)
    testing = {"testing": "package standard, no further tests"}
    values = dict.fromkeys(always, "answered") | testing | answers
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


@pytest.mark.texts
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


@pytest.mark.texts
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


@pytest.mark.texts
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


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("English and German", ("en", "de")),
        ("Deutsch und Englisch", ("en", "de")),
        ("English only", ("en",)),
        ("en,de", ("en", "de")),
        ("en, fr", ("en", "fr")),
        ("English, French and Spanish (`en`, `fr`, `es`)", ("en", "fr", "es")),
        ("Englisch, Französisch", ("en", "fr")),
        ("français", ("fr",)),
        ("`pt-br`", ("pt-br",)),
        ("Brazilian Portuguese", ("pt-br",)),
        ("unknown", ()),
        ("English and French (`fr`)", ("en", "fr")),
        ("English (`en`), French (`fr`) in `app`", ("en", "fr")),
        ("German, as in `de.json`", ("de",)),
    ],
)
def test_the_languages_are_read_by_code_or_by_name(answer: str, expected: tuple[str, ...]) -> None:
    """PLN-05, UI-15, DOC-06: any language Django knows, English first, the rest in order."""
    assert setup_tool._plan_languages(answer) == expected


def test_the_working_language_is_one_language() -> None:
    """PLN-02: any language, but exactly one."""
    assert setup_tool._plan_language("Français") == ("fr",)
    assert setup_tool._plan_language("English and German") == ()


@pytest.mark.parametrize("flag", ["en,de", "klingon"])
def test_a_flag_it_cannot_read_is_refused(flag: str) -> None:
    """A flag that names no language, or two for the working language, is an error."""
    with pytest.raises(ValueError, match=r"--working-language .* names no known value"):
        setup_tool._choose(flag, "", setup_tool._plan_language, "working_language")


def _args(**changes: object) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    setup_tool._add_apply_arguments(parser)
    args = parser.parse_args([])
    values = {"owner": "Jane Doe", "description": "A ledger.", "backup_working_data": "no"}
    for key, value in (values | changes).items():
        setattr(args, key, value)
    return args


@pytest.mark.parametrize(
    ("answer", "scope"),
    [
        ("minimal version", "minimal"),
        ("Minimal version (`1.0.0`)", "minimal"),
        ("Minimalversion", "minimal"),
        ("trial: walking skeleton", "walking-skeleton"),
        ("Probe: Durchstich", "walking-skeleton"),
        ("Probe: Spielwiese", "playground"),
        ("single modules: invoices, customers", "single-modules"),
        ("Einzelne Module", "single-modules"),
        ("pre-release (beta)", "pre-release"),
        ("Vorabversion", "pre-release"),
        ("full version", "full"),
        ("Vollversion (1.0.0)", "full"),
        ("full", "full"),
    ],
)
def test_the_scope_is_read_in_any_working_language(answer: str, scope: str) -> None:
    """PLN-19, SET-01: the plan's words, with or without a note, give the scope."""
    assert setup_tool._scope(answer) == scope


def test_a_scope_answer_that_names_none_or_two_is_refused() -> None:
    for answer in ("", "something small", "minimal version, later the full version"):
        config = setup_tool.SetupConfig(
            name="p", description="d", owner="o", scope=setup_tool._scope(answer)
        )
        with pytest.raises(ValueError, match="unknown scope"):
            config.validate()


@pytest.mark.texts
def test_apply_reads_the_plan_and_never_falls_back_without_a_word(tmp_path: Path) -> None:
    """Languages, architecture, license and Git variant from the plan; flags win."""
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
        "ci": "no, local gates only",
        "testing": "Testpaket schwer, dazu Browsertests der Seiten",
        "two_factor": "yes",
    }
    plan.write_text(_plan(answers, {"two-factor": "asked"}), encoding="utf-8")
    config = setup_tool._config_from_args(_args(from_plan=plan), repo)
    assert (config.ci, config.has_ci()) == (False, False)
    assert config.package == "heavy"
    flagged = setup_tool._config_from_args(_args(from_plan=plan, ci="yes", package="light"), repo)
    assert (flagged.has_ci(), flagged.package) == (True, "light")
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
    plan.write_text(_plan(answers | {"ci": "-"}, {"two-factor": "asked"}), encoding="utf-8")
    with pytest.raises(ValueError, match="GitHub CI is unknown"):
        setup_tool._config_from_args(_args(from_plan=plan), repo)
    plan.write_text(_plan(answers | {"testing": "-"}, {"two-factor": "asked"}), encoding="utf-8")
    assert setup_tool._config_from_args(_args(from_plan=plan), repo).package == "standard"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"license": "BSD-3-Clause"}, "no license text"),
        ({"license": "BSD 3 Clause"}, "no SPDX identifier"),
        ({"repository": "https://gitlab.com/jane/ledger"}, "not a GitHub repository"),
        ({"repository": ""}, "needs the GitHub repository"),
        ({"git_variant": "local-only"}, "local only has no repository"),
        ({"ui_languages": ("de",)}, "always English"),
        ({"ui_languages": ("en", "xx")}, "no language code Django knows"),
        ({"ui_languages": ("en", "fr", "fr")}, "named twice"),
        ({"doc_languages": ("de", "en")}, "English first"),
        ({"working_language": "Klingon"}, "no language code"),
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
        dataclasses.replace(config, **changes).validate()  # type: ignore[arg-type]  # keyword arguments from a dict


@pytest.mark.texts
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


@pytest.mark.parametrize(
    ("brought", "expected"),
    [
        (
            "BSD 3-Clause License\n\nCopyright (c) [year], [fullname]\n\nRedistribution and use\n",
            "BSD 3-Clause License\n\nCopyright (c) 2026 Jane Doe\n\nRedistribution and use\n",
        ),
        (
            "Mozilla Public License Version 2.0\n",
            "Copyright (c) 2026 Jane Doe\n\nMozilla Public License Version 2.0\n",
        ),
    ],
)
def test_any_other_license_is_written_from_the_text_the_user_brought(
    tmp_path: Path, brought: str, expected: str
) -> None:
    """LIC-01, SET-09: every license is possible; its full text comes from inbox/."""
    (tmp_path / "inbox").mkdir()
    (tmp_path / "inbox" / "license.txt").write_text(brought, encoding="utf-8")
    config = setup_tool.SetupConfig(
        name="x",
        description="x",
        owner="Jane Doe",
        license="BSD-3-Clause",
        license_file="inbox/license.txt",
        repository="https://github.com/jane/x",
    )
    config.validate()
    setup_tool._write_license(tmp_path, config)
    assert (tmp_path / "LICENSE").read_text(encoding="utf-8") == expected
    missing = dataclasses.replace(config, license_file="inbox/none.txt")
    with pytest.raises(ValueError, match=r"inbox/none\.txt is missing"):
        setup_tool._write_license(tmp_path, missing)


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("MIT (recommended)", "MIT"),
        ("`Apache-2.0`", "Apache-2.0"),
        ("GPL", "GPL-3.0-only"),
        ("proprietary, not open source", "LicenseRef-Proprietary"),
        ("GPL-2.0-only", "GPL-2.0-only"),
        ("BSD-3-Clause", "BSD-3-Clause"),
        ("MPL-2.0", "MPL-2.0"),
        ("LicenseRef-Acme", "LicenseRef-Acme"),
    ],
)
def test_a_license_identifier_with_a_version_is_never_mapped(answer: str, expected: str) -> None:
    assert setup_tool._plan_license(answer) == expected


@pytest.mark.texts
def test_the_license_file_comes_as_a_flag(tmp_path: Path) -> None:
    repo = _project(tmp_path)
    plan = repo / "records" / "plan.md"
    answers = {
        "program_name": "`ledger`",
        "start_kind": "new",
        "working_language": "English",
        "scope": "full",
        "architecture": "x86-64",
        "doc_languages": "English",
        "ui_languages": "English",
        "license": "BSD-3-Clause",
        "permissions": "local only",
    }
    plan.write_text(_plan(answers, {}), encoding="utf-8")
    flags = {"from_plan": plan, "license_file": "inbox/bsd.txt"}
    config = setup_tool._config_from_args(_args(**flags), repo)
    assert (config.license, config.license_file) == ("BSD-3-Clause", "inbox/bsd.txt")
    config.validate()


def test_the_examples_name_the_programs_command_and_keep_what_names_the_template(
    tmp_path: Path,
) -> None:
    """SET-10: the command is the program's; paths, labels, keys and matchers stay."""
    (tmp_path / "docs" / "adr").mkdir(parents=True)
    (tmp_path / "compose.yaml").write_text(
        "#   docker compose exec app aquarium <command> a command\n"
        "      - /run/aquarium:size=33%\n",
        encoding="utf-8",
    )
    (tmp_path / "docs" / "backup.md").write_text(
        "docker exec -i <container> aquarium restore - --dry-run < x.tar.gz\n"
        "`aquarium status`, `aquarium --version` and `aquarium type job 7`\n",
        encoding="utf-8",
    )
    kept = (
        "Built with Aquarium, /opt/aquarium/bin, aquarium.commands, AQUARIUM_UID,\n"
        "aquarium-main, `aquarium sealed 1:` stays, @aquarium path /aquarium\n"
        "<!-- aquarium:begin first-action v1.0.0 -->\n"
    )
    (tmp_path / "docs" / "adr" / "0001.md").write_text(kept, encoding="utf-8")
    config = setup_tool.SetupConfig(name="ledger", description="x", owner="x")
    changed = setup_tool._name_the_command(tmp_path, config)
    assert changed == ["compose.yaml", "docs/backup.md"]
    assert (tmp_path / "compose.yaml").read_text(encoding="utf-8") == (
        "#   docker compose exec app ledger <command> a command\n      - /run/aquarium:size=33%\n"
    )
    assert (tmp_path / "docs" / "backup.md").read_text(encoding="utf-8") == (
        "docker exec -i <container> ledger restore - --dry-run < x.tar.gz\n"
        "`ledger status`, `ledger --version` and `ledger type job 7`\n"
    )
    assert (tmp_path / "docs" / "adr" / "0001.md").read_text(encoding="utf-8") == kept


def test_check_start_flags_template_git_remote(tmp_path: Path) -> None:
    repo = tmp_path / "cloned"
    (repo / "config" / "build").mkdir(parents=True)
    shutil.copyfile(ROOT / "config/build/targets.toml", repo / "config/build/targets.toml")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)  # noqa: S607 - git from PATH
    cmd = [
        "git",
        "remote",
        "add",
        "origin",
        "https://github.com/unclefish870/aquarium-template-docker-python.git",
    ]
    subprocess.run(cmd, cwd=repo, check=True)  # noqa: S603 - a fixed command line of the test
    problems = setup_tool.check_start(repo)
    assert any("template repository" in msg for msg in problems)


def _assert_metadata_and_notices(repo: Path) -> None:
    pp = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
    assert pp["project"]["name"] == "ledger-box"
    assert pp["project"]["version"] == "0.0.0"
    assert pp["project"]["license"] == "Apache-2.0"
    assert pp["tool"]["app"]["docs"]["languages"] == ["en", "de"]
    assert pp["tool"]["app"]["records"]["language"] == "de"
    assert len(pp["tool"]["uv"]["environments"]) == 1
    # SET-10: the program's description, not the template's, beside its name.
    texts = json.loads((repo / "config/frontend/i18n/en.json").read_text(encoding="utf-8"))
    assert texts["program"]["description"] == pp["project"]["description"]

    dockerfile = (repo / "Dockerfile").read_text(encoding="utf-8")
    assert 'org.opencontainers.image.title="ledger-box"' in dockerfile
    assert 'org.opencontainers.image.version="0.0.0"' in dockerfile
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
    # aquarium:begin block external-db
    assert "| psycopg |" not in notices  # aquarium:part database-servers
    # aquarium:end block external-db
    reference = json.loads((repo / license_tool.REFERENCE_PATH).read_text(encoding="utf-8"))
    names = {entry["name"] for entry in reference["components"].values()}
    assert "Aquarium template" in names
    assert "jwcrypto" not in names


def _assert_the_documents_speak_about_the_project(repo: Path) -> None:
    """SET-04, SET-11: what speaks only about the template went with its markers."""
    marker = "aquarium" + ":"
    for path in (repo / "docs").rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert f"{marker}template" not in text, path
        assert f"{marker}begin template" not in text, path
    # The switch between developing Aquarium and building with it goes with its start hooks and
    # the rules for developing Aquarium.
    agents = (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert f"{marker}begin template" not in agents
    assert "## 0. Developing Aquarium" not in agents
    assert "\nbelong to the project.\n\n## 1. About this project\n" in agents
    for settings, key in (
        (".claude/settings.json", ("hooks", "SessionStart")),
        (".claude/settings.json", ("hooks", "PreToolUse")),
        (".gemini/settings.json", ("hooks", "SessionStart")),
        (".gemini/settings.json", ("hooks", "BeforeTool")),
        (".agents/hooks.json", ("aquarium-development",)),
    ):
        if (repo / settings).is_file():
            found = json.loads((repo / settings).read_text(encoding="utf-8"))
            for part in key[:-1]:
                found = found.get(part, {})
            assert key[-1] not in found, settings
    assert "aquarium-format" in (repo / ".agents/hooks.json").read_text(encoding="utf-8")
    for gone in (
        "CONTRIBUTING.md",
        "MAINTAINING.md",
        "maintaining",
        "CODE_OF_CONDUCT.md",
        ".github/pull_request_template.md",
        "scripts/maintain",
        ".github/ISSUE_TEMPLATE",
        "docs/why.md",
        "docs/terms.md",
        "docs/decisions",
    ):
        assert not (repo / gone).exists(), gone
    installation = (repo / "docs" / "installation.md").read_text(encoding="utf-8")
    assert "git clone https://github.com/janedoe/ledger-box.git\ncd ledger-box\n" in installation
    assert "aquarium-template-docker-python" not in installation
    assert "For a project of your own" not in installation
    faq = (repo / "docs" / "faq.md").read_text(encoding="utf-8")
    assert "Atoll" not in faq
    assert "Can I look around" not in faq
    assert "### What does my computer need?" in faq
    assert "in the template only" not in (repo / "docs" / "development.md").read_text(
        encoding="utf-8"
    )


_LEDGER_CLONE = "git clone https://github.com/janedoe/ledger.git\ncd ledger\n"


@pytest.mark.texts
@pytest.mark.parametrize(
    ("variant", "repository", "expected"),
    [
        ("github", "https://github.com/janedoe/ledger/", _LEDGER_CLONE),
        ("local-first", "https://github.com/janedoe/ledger", _LEDGER_CLONE),
        ("local-only", "", "```bash\ncd ~/ledger\n```\n"),
    ],
)
def test_the_installation_names_the_project_s_source(
    tmp_path: Path, variant: str, repository: str, expected: str
) -> None:
    """SET-11, DOC-08: the first steps clone the project, or start in its folder."""
    for rel in ("config/build/targets.toml", "docs/installation.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    config = setup_tool.SetupConfig(
        name="ledger",
        description="A ledger.",
        owner="Jane Doe",
        git_variant=variant,
        repository=repository,
    )
    written = setup_tool._write_install_source(tmp_path, config)
    assert written == (["docs/installation.md"] if TEMPLATE else [])
    text = (tmp_path / "docs/installation.md").read_text(encoding="utf-8")
    if TEMPLATE:
        assert expected in text
        assert "aquarium-template-docker-python" not in text


def _assert_project_owner_and_core_green(repo: Path, report: setup_tool.SetupReport) -> None:
    manifest = prune.load_manifest(repo)
    assert "project" in manifest
    for proj_file in (
        "README.md",
        "SECURITY.md",
        "CHANGELOG.md",
        "docs/user-guide.md",
        "records/plan.md",
        ".github/dependabot.yml",  # REL-02: written by the setup step, the project's own
        "src/app/wiring.py",  # QUA-14: the registers the template ships for the project
        "frontend/src/project/routes.ts",
        "tests/support/project_pages.py",
        "tests/support/project_stores.py",
        "tests/support/project_strategies.py",
        "src/app/banner.txt",
    ):
        assert prune.file_owner(manifest, proj_file) == "project", proj_file
        assert prune.is_core_owned(manifest, proj_file) is False, proj_file
    assert report.core_recorded is True
    core_green = (repo / ".git" / "aquarium" / "core-green").read_text(encoding="utf-8").strip()
    assert len(core_green) == 40
    verify = subprocess.run(  # noqa: S603 - fixed cat-file check
        ["git", "cat-file", "-e", f"{core_green}^{{tree}}"],  # noqa: S607 - git from PATH
        cwd=repo,
        check=False,
    )
    assert verify.returncode == 0
    # REL-11, SET-04: the template's own policy is gone, the project's skeleton takes its place.
    security = (repo / "SECURITY.md").read_text(encoding="utf-8")
    assert "ledger-box" in security
    assert "aquarium-template-docker-python" not in security


@pytest.mark.texts
@pytest.mark.skipif(
    not (ROOT / "frontend" / "node_modules").is_dir(), reason="needs the dev container"
)
@pytest.mark.skipif(not TEMPLATE, reason="sets up a copy of the template; a project is set up")
def test_apply_setup_configures_project_prunes_blocks_and_keeps_aquarium_notice(
    tmp_path: Path,
) -> None:
    repo = _copy_repo(tmp_path / "my-app")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)  # noqa: S607 - git from PATH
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
        working_language="de",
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
    guide = (repo / "docs" / "user-guide.md").read_text(encoding="utf-8")
    assert "## Deutsch" in guide
    assert "### Überblick" in guide
    assert "| [user-guide.md](user-guide.md) |" in (repo / "docs" / "README.md").read_text(
        encoding="utf-8"
    )
    assert (repo / "records" / "plan.md").is_file()
    assert (repo / "records" / "sessions").is_dir()
    assert not (repo / "records" / "conversion").exists()
    agents = (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert "- Name: ledger-box" in agents
    assert "<!-- aquarium:begin rules-summary" in agents
    # QUA-14: the project tests with the package standard; the template itself with complete.
    assert 'package = "standard"' in (repo / "config/build/gates.toml").read_text(encoding="utf-8")
    # With GitHub, the small zone goes into Git; the browsers go to the project's own release.
    assert report.git_files == small
    assert all(f"!/{path}" in (repo / ".gitignore").read_text(encoding="utf-8") for path in small)
    assert (repo / "docs" / "functional-spec.md").is_file()
    assert any("DOC-06" in step for step in report.next_actions)
    _assert_the_documents_speak_about_the_project(repo)
    _assert_project_owner_and_core_green(repo, report)

    (repo / "frontend" / "node_modules").unlink()


@pytest.mark.parametrize(
    ("working", "docs", "glossary"),
    [
        ("de", ("en",), False),
        ("en", ("en", "de"), True),
        ("de", ("de",), True),
        ("en", ("en",), False),
        ("en", ("en", "fr"), True),
        ("fr", ("en",), False),
    ],
)
def test_the_glossary_comes_with_every_documentation_language_besides_english(
    tmp_path: Path, working: str, docs: tuple[str, ...], glossary: bool
) -> None:
    """DOC-07: the glossary serves the translations, whatever language the conversation is in."""
    config = setup_tool.SetupConfig(
        name="x", description="x", owner="Jane Doe", working_language=working, doc_languages=docs
    )
    created = setup_tool._ensure_doc_skeleton(tmp_path, config)
    assert ("docs/glossary.md" in created) is glossary
    assert (tmp_path / "docs" / "glossary.md").is_file() is glossary


@pytest.mark.parametrize(
    ("languages", "first", "last"),
    [(("en",), "## Overview", "## See also"), (("de",), "## Überblick", "## Siehe auch")],
)
def test_a_document_of_the_skeleton_has_the_frame(
    tmp_path: Path, languages: tuple[str, ...], first: str, last: str
) -> None:
    """DOC-03, SET-11: a created document opens with the overview and ends with the way on."""
    config = setup_tool.SetupConfig(
        name="x", description="x", owner="Jane Doe", doc_languages=languages
    )
    setup_tool._ensure_doc_skeleton(tmp_path, config)
    headings = [
        line
        for line in (tmp_path / "docs" / "ui.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("## ")
    ]
    assert headings == [first, last]
    assert "Overview" not in (tmp_path / "SECURITY.md").read_text(encoding="utf-8")


def test_a_document_in_three_languages_has_a_part_for_each() -> None:
    """DOC-06: one part per language by its own name, the new one in English until translated."""
    config = setup_tool.SetupConfig(
        name="x", description="x", owner="Jane Doe", doc_languages=("en", "de", "fr")
    )
    headings = setup_tool.doc_headings(ROOT)
    headings["fr"] = headings["en"] | {"part": "Français"}
    text = setup_tool._doc_text(
        config, setup_tool._DOC_SKELETONS["docs/ui.md"], "docs/ui.md", headings
    )
    assert text.startswith(
        "# Interface · Oberfläche\n\n"
        "> [English](#english) · [Deutsch](#deutsch) · [Français](#français)\n\n## English\n"
    )
    assert "\n---\n\n## Deutsch\n\n### Überblick\n" in text
    assert "\n---\n\n## Français\n\n### Overview\n" in text


def _without_spelling_of_languages(text: str) -> str:
    """`pyproject.toml` as before the setup step wrote its languages into the spelling check.

    These tests also run in a project that is set up: what its own languages leave out would hide
    the mistakes a case expects typos to find, and patterns already there stop the next setup.
    """
    paths = (
        *setup_tool._IN_WORKING_LANGUAGE,
        *setup_tool._DOCUMENTS_IN_DOC_LANGUAGES,
        "docs/glossary.md",
    )
    written = "|".join(re.escape(path) for path in paths)
    text = re.sub(rf'(?m)^    "(?:{written})",.*\n', "", text)
    return re.sub(
        r"(?ms)^extend-ignore-re = \[(?:\n.*?\n)?\]$", "extend-ignore-re = []", text, count=1
    )


def _language_project(tmp_path: Path) -> Path:
    """The files a new language touches, copied from the template (German only when it is there).

    The spelling check starts without the languages of the project the tests run in.
    """
    texts = [path.relative_to(ROOT) for path in (ROOT / setup_tool.I18N_DIR).glob("*.json")]
    for rel in (
        *texts,
        setup_tool.LANGUAGE_LITERAL_PATH,
        setup_tool.SETTINGS_XML_PATH,
        prune.MANIFEST_PATH,
        setup_tool.DOC_HEADINGS_PATH,
        setup_tool.PYPROJECT_PATH,
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    pyproject = tmp_path / setup_tool.PYPROJECT_PATH
    text = _without_spelling_of_languages(pyproject.read_text("utf-8"))
    pyproject.write_text(text, encoding="utf-8")
    return tmp_path


def test_the_dry_run_names_the_ci_whose_concurrency_the_setup_step_changes(
    tmp_path: Path,
) -> None:
    """REL-06: the dry run names ci.yml as the setup step changes it, and writes nothing."""
    ci_file = ROOT / setup_tool.CI_PATH  # not in the copy mutation testing runs in
    template = ci_file.read_text(encoding="utf-8") if ci_file.is_file() else ""
    if "'push-'" not in template:
        pytest.skip("no CI of the template here: a project's, or none")
    ci = tmp_path / setup_tool.CI_PATH
    ci.parent.mkdir(parents=True)
    ci.write_text(template, encoding="utf-8")
    config = setup_tool.SetupConfig(
        name="app", description="d", owner="o", git_variant="github",
        repository="https://github.com/u/app",
    )  # fmt: skip

    def updated() -> list[str]:
        report = setup_tool._fill_dry_run_report(
            tmp_path, config, setup_tool.SetupReport(), {}, regenerate=False
        )
        return report.updated_files

    assert str(setup_tool.CI_PATH) in updated()
    assert ci.read_text(encoding="utf-8") == template
    ci.write_text(prune.project_ci(template), encoding="utf-8")
    assert str(setup_tool.CI_PATH) not in updated()  # a project's already


def _write_in_every_part(path: Path, heading: str, *, several: bool, english: bool) -> None:
    """A mistake below the English heading, words of other languages in each other part.

    With several languages, the notice below the title speaks each of them too (DOC-06). A document
    in one language gets the mistake at its end in English, the words in any other.
    """
    lines = []
    for line in path.read_text("utf-8").splitlines():
        lines.append(line)
        if line == heading:
            lines.append(f"The {_MISTAKE}.")
        elif line.startswith("## ") and several:
            lines.append(_FOREIGN)
        elif line.startswith("# ") and several:
            lines += ["", f"> {_FOREIGN}"]
    if not several:
        lines.append(f"The {_MISTAKE}." if english else _FOREIGN)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# Words of other languages that typos takes for English mistakes, built so that none stands here.
_FOREIGN = " ".join(("Adr" + "esse", "e" + "in", "Attri" + "but", "o" + "der", "Al" + "le")) + "."
_MISTAKE = "adr" + "ess"  # an English mistake typos finds, built so that it stands in no file


@pytest.mark.parametrize(
    ("working", "docs"),
    [("de", ("de",)), ("de", ("en", "fr")), ("fr", ("en", "de")), ("en", ("en",))],
)
def test_the_spelling_check_meets_only_english(
    tmp_path: Path, working: str, docs: tuple[str, ...]
) -> None:
    """QUA-14: typos knows English words only; the setup leaves every other language out of it.

    The records and the playground in another working language (PLN-02), the documents without an
    English part, the glossary, the parts of other languages and the title that names them all
    (DOC-06, DOC-07); a mistake in an English part is still found.
    """
    typos = shutil.which("typos")
    assert typos, "typos is part of the development environment (QUA-14)"
    root = _language_project(tmp_path)
    config = setup_tool.SetupConfig(
        name="x", description="x", owner="Jane Doe", working_language=working, doc_languages=docs
    )
    path = root / setup_tool.PYPROJECT_PATH
    path.write_text(
        setup_tool._spelling_of_languages(root, path.read_text("utf-8"), config), "utf-8"
    )
    created = setup_tool._ensure_doc_skeleton(root, config)
    readme = setup_tool._doc_text(config, ("Overview", "\u00dcberblick", "x", "x"), "README.md")
    created.append("README.md")
    (root / "README.md").write_text(readme, encoding="utf-8")
    english = setup_tool._part_name(setup_tool.doc_headings(root), "en")
    for rel in created:
        _write_in_every_part(
            root / rel, f"## {english}", several=len(docs) > 1, english="en" in docs
        )
    # The glossary is left out whole: its rows hold every language.
    expected = {rel for rel in created if rel != "docs/glossary.md"} if "en" in docs else set()
    for rel in ("records/plan.md", "playground/first/README.md"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(_FOREIGN if working != "en" else "Plan.\n", encoding="utf-8")
    found = subprocess.run(  # noqa: S603 - typos of the environment
        [typos, "--format", "brief"], cwd=root, capture_output=True, text=True, check=False
    ).stdout.splitlines()
    assert all(f"`{_MISTAKE}`" in line for line in found), found
    assert {line.split(":", 1)[0].removeprefix("./") for line in found} == expected
    assert bool(expected) is ("en" in docs)


@pytest.mark.parametrize(
    ("working", "docs"),
    [("de", ("de",)), ("de", ("en",)), ("de", ("en", "de")), ("en", ("en", "de", "fr"))],
)
def test_the_spelling_cases_start_without_the_languages_of_the_project(
    working: str, docs: tuple[str, ...]
) -> None:
    """QUA-14, SET-04: whatever languages a project was set up with, the cases start the same."""
    config = setup_tool.SetupConfig(
        name="x", description="x", owner="Jane Doe", working_language=working, doc_languages=docs
    )
    start = _without_spelling_of_languages((ROOT / setup_tool.PYPROJECT_PATH).read_text("utf-8"))
    installed = setup_tool._spelling_of_languages(ROOT, start, config)
    assert installed != start
    assert _without_spelling_of_languages(installed) == start


def _absent_language(root: Path) -> tuple[str, str]:
    """A language the project has neither for its interface nor its documents, and its name."""
    headings = setup_tool.doc_headings(root)
    code = next(
        code
        for code in ("fr", "nl", "sv", "fi")
        if code not in headings and not (root / setup_tool.I18N_DIR / f"{code}.json").exists()
    )
    return code, setup_tool.language_name(code)


def test_a_new_ui_language_is_wired_like_german(tmp_path: Path) -> None:
    """UI-15, SET-11: texts as a copy of English, the type, the setting, blocks.toml, marked."""
    root = _language_project(tmp_path)
    code, name = _absent_language(root)
    config = setup_tool.SetupConfig(name="x", description="x", owner="o", ui_languages=("en", code))
    assert setup_tool.new_ui_languages(root, config) == [code]
    written = setup_tool._add_ui_languages(root, config)
    assert f"config/frontend/i18n/{code}.json" in written
    texts = {
        path.stem: json.loads(path.read_text("utf-8"))
        for path in (root / setup_tool.I18N_DIR).glob("*.json")
    }
    assert texts[code]["export"] == texts["en"]["export"]
    for language in texts:
        assert texts[language]["vue"]["account"]["languages"][code] == name, language
    # The markers built here: written out whole, they would mark lines of this test.
    begin, end = ("aquarium:" + action + f" language {code}" for action in ("begin", "end"))
    literal = (root / setup_tool.LANGUAGE_LITERAL_PATH).read_text("utf-8")
    assert f'    # {begin}\n    "{code}",\n    # {end}\n]' in literal
    xml = (root / setup_tool.SETTINGS_XML_PATH).read_text("utf-8")
    assert f"<!-- {begin} -->\n      <choice>{code}</choice>\n" in xml
    entry = prune.load_manifest(root)["language"][code]
    assert entry["files"] == [f"config/frontend/i18n/{code}.json"]
    assert entry["texts"] == [f"vue.account.languages.{code}"]
    # The spelling check leaves the translation out, marked like German's.
    spelling = tomllib.loads((root / setup_tool.PYPROJECT_PATH).read_text("utf-8"))
    assert (
        f"config/frontend/i18n/{code}.json" in spelling["tool"]["typos"]["files"]["extend-exclude"]
    )
    marked = "aquarium:" + f"language {code}"
    assert f'    "config/frontend/i18n/{code}.json",  # {marked}\n' in (
        root / setup_tool.PYPROJECT_PATH
    ).read_text("utf-8")
    # Once there, it is no new language; the prune finds its markers.
    assert setup_tool.new_ui_languages(root, config) == []
    removed = prune.without_markers(literal, {("language", code)})
    assert f'"{code}"' not in removed
    assert '"en"' in removed


def test_a_type_on_one_line_takes_a_new_language_as_well(tmp_path: Path) -> None:
    """SET-11: a project with English alone may have `Literal["en"]` on one line, formatted."""
    root = _language_project(tmp_path)
    code, _ = _absent_language(root)
    path = root / setup_tool.LANGUAGE_LITERAL_PATH
    text = path.read_text("utf-8")
    found = setup_tool._LANGUAGE_TYPE.search(text)
    assert found is not None
    path.write_text(text[: found.start(1)] + '"en"' + text[found.end(1) :], encoding="utf-8")
    config = setup_tool.SetupConfig(name="x", description="x", owner="o", ui_languages=("en", code))
    setup_tool._add_ui_languages(root, config)
    assert 'Literal[\n    "en",\n    # aquarium:' in path.read_text("utf-8")


@pytest.mark.parametrize("sections", ["pointer", "pointer|project|template_only"])
def test_a_new_ui_language_finds_its_place_once_the_pointers_are_pruned(
    tmp_path: Path, sections: str
) -> None:
    """SET-11: a set-up project has lost its optional pointers, and may lose more sections later."""
    root = _language_project(tmp_path)
    code, _ = _absent_language(root)
    manifest = root / prune.MANIFEST_PATH
    text = re.sub(
        rf"^\[(?:{sections})[^\]\n]*\]\n(?:(?!\[).*\n)*",
        "",
        manifest.read_text("utf-8"),
        flags=re.M,
    )
    assert "[pointer." not in text
    manifest.write_text(text, encoding="utf-8")
    config = setup_tool.SetupConfig(name="x", description="x", owner="o", ui_languages=("en", code))
    setup_tool._add_ui_languages(root, config)
    loaded = prune.load_manifest(root)
    assert loaded["language"][code]["files"] == [f"config/frontend/i18n/{code}.json"]
    assert set(loaded) == set(tomllib.loads(text)) | {"language"}


def test_a_new_documentation_language_gets_the_english_headings_to_translate(
    tmp_path: Path,
) -> None:
    """DOC-06: config/build/doc_headings.toml gets a table, its part named in the language."""
    root = _language_project(tmp_path)
    code, name = _absent_language(root)
    config = setup_tool.SetupConfig(
        name="x", description="x", owner="o", doc_languages=("en", code)
    )
    assert setup_tool._add_doc_languages(root, config) == [str(setup_tool.DOC_HEADINGS_PATH)]
    headings = setup_tool.doc_headings(root)
    assert headings[code]["part"] == name
    assert headings[code]["frame"] == headings["en"]["frame"]
    assert headings[code]["sections"] == headings["en"]["sections"]
    assert setup_tool._add_doc_languages(root, config) == []


@pytest.mark.texts
def test_a_ui_language_besides_english_and_german_needs_its_step_in_the_plan(
    tmp_path: Path,
) -> None:
    """UI-15, PLN-05: the plan translates the copied texts in a step that names the file."""
    repo = _project(tmp_path)
    plan = repo / "records" / "plan.md"
    answers = {"network_access": "this machine only", "ui_languages": "English, French"}
    plan.write_text(_plan(answers, {}), encoding="utf-8")
    assert setup_tool.check_start(repo, plan) == [
        "the plan has no step that translates the interface into fr: add one to M1 that names "
        "config/frontend/i18n/fr.json (UI-15, PLN-05)"
    ]
    plan.write_text(
        _plan(answers, {})
        + "\n| M1-S2 | translate config/frontend/i18n/fr.json (UI-15) | - | M1-S2-AC1 |\n",
        encoding="utf-8",
    )
    assert setup_tool.check_start(repo, plan) == []


def test_a_setup_run_again_gives_the_project_its_files_from_the_first_run(tmp_path: Path) -> None:
    """BLK-03, SET-01: a setup that stopped wrote the skeleton; the next run still owns it."""
    config = setup_tool.SetupConfig(
        name="app",
        description="d",
        owner="o",
        git_variant="github",
        repository="https://github.com/u/app",
        publishes=True,
        doc_languages=("en", "de"),
    )
    (tmp_path / setup_tool.DEPENDABOT_TEMPLATE).parent.mkdir(parents=True)
    (tmp_path / setup_tool.DEPENDABOT_TEMPLATE).write_text("version: 2\n", encoding="utf-8")
    first = setup_tool._ensure_doc_skeleton(tmp_path, config)
    first += setup_tool._write_dependabot(tmp_path, config)
    assert setup_tool._ensure_doc_skeleton(tmp_path, config) == []  # the run that comes again
    assert setup_tool._write_dependabot(tmp_path, config) == []
    starts = setup_tool._project_starts(tmp_path, config)
    assert sorted(starts) == sorted(first)
    assert {"docs/glossary.md", "SECURITY.md", ".github/dependabot.yml"} <= set(starts)
    manifest = tmp_path / prune.MANIFEST_PATH
    manifest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / prune.MANIFEST_PATH, manifest)
    assert setup_tool._write_project_section(tmp_path, starts, [])
    owners = prune.load_manifest(tmp_path)
    for rel in ("docs/ui.md", "docs/glossary.md", ".github/dependabot.yml"):
        assert prune.file_owner(owners, rel) == "project", rel


def test_a_setup_stops_before_any_change_when_the_license_inventory_would(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SET-01, LIC-05: missing npm packages stop it at the start, not after the prune."""

    def missing(_root: Path) -> None:
        raise license_tool.InventoryError("frontend/node_modules/vue is missing")

    monkeypatch.setattr(license_tool, "collect_shipped", missing)
    config = setup_tool.SetupConfig(
        name="app", description="d", owner="o", git_variant="local-only", publishes=False
    )
    with pytest.raises(license_tool.InventoryError):
        setup_tool.apply_setup(tmp_path, config, dry_run=False, relock=False, regenerate=True)
    assert list(tmp_path.iterdir()) == []


def test_the_created_documents_join_the_map_in_reading_order(tmp_path: Path) -> None:
    """DOC-03: each created document of docs/ gets its row before the rows that come after it."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "README.md").write_text(
        "# Documentation\n\n| Document | What it answers |\n| --- | --- |\n"
        "| [faq.md](faq.md) | a |\n| [architecture.md](architecture.md) | b |\n"
        "| [development.md](development.md) | c |\n| [cli.md](cli.md) | d |\n",
        encoding="utf-8",
    )
    created = ["docs/functional-spec.md", "docs/user-guide.md", "docs/adr/README.md", "SECURITY.md"]
    assert setup_tool._add_to_map(tmp_path, created)
    rows = [
        line.split("](", 1)[0].removeprefix("| [")
        for line in (tmp_path / "docs" / "README.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("| [")
    ]
    assert rows == [
        "user-guide.md",
        "faq.md",
        "functional-spec.md",
        "architecture.md",
        "development.md",
        "adr/",
        "cli.md",
    ]
    assert not setup_tool._add_to_map(tmp_path, created)


def test_a_setup_run_again_completes_the_map_with_the_documents_of_the_first_run(
    tmp_path: Path,
) -> None:
    """DOC-03, SET-01: a setup that stopped after the skeleton, before the map, left the map
    unchanged; the next run finds the documents there, and the dry run and the run add the rows."""
    config = setup_tool.SetupConfig(
        name="app", description="d", owner="o", git_variant="local-only", publishes=False
    )
    map_path = tmp_path / setup_tool.MAP_PATH
    map_path.parent.mkdir(parents=True)
    unchanged = (
        "# Documentation\n\n| Document | What it answers |\n| --- | --- |\n"
        "| [faq.md](faq.md) | a |\n| [architecture.md](architecture.md) | b |\n"
    )
    map_path.write_text(unchanged, encoding="utf-8")
    assert setup_tool._ensure_doc_skeleton(tmp_path, config)  # the run that stopped

    def dry_run_updates() -> list[str]:
        report = setup_tool._fill_dry_run_report(
            tmp_path, config, setup_tool.SetupReport(), {}, regenerate=False
        )
        return report.updated_files

    assert str(setup_tool.MAP_PATH) in dry_run_updates()
    assert map_path.read_text(encoding="utf-8") == unchanged
    assert setup_tool._ensure_doc_skeleton(tmp_path, config) == []  # the run that comes again
    assert setup_tool._complete_map(tmp_path, config)
    text = map_path.read_text(encoding="utf-8")
    for name in ("user-guide.md", "functional-spec.md", "ui.md", "licensing.md", "adr/"):
        assert text.count(f"| [{name}]({name}) |") == 1, name
    assert not setup_tool._complete_map(tmp_path, config)
    assert str(setup_tool.MAP_PATH) not in dry_run_updates()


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
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)  # noqa: S607 - git from PATH
    command = ["git", "check-ignore", "--no-index", *archived, "toolchain/python/x.tar.gz"]
    ignored = subprocess.run(  # noqa: S603 - a fixed command line of the test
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
    tpl_dir = tmp_path / ".agents/skills/aquarium-main/assets/templates"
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


def test_remove_unused_github_files_respects_local_only_and_non_publishing(tmp_path: Path) -> None:
    """REL-11: local-only drops all GitHub files; non-publishing drops release.yml and links."""
    for rel in (
        ".github/workflows/ci.yml",
        ".github/workflows/release.yml",
        ".github/dependabot.yml",
        ".github/zizmor.yml",
    ):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("name: x\n", encoding="utf-8")
    (tmp_path / "config/build").mkdir(parents=True)
    (tmp_path / "config/build/blocks.toml").write_text(
        '[core]\nfiles = [".github/dependabot.yml", ".github/workflows/ci.yml", '
        '".github/workflows/release.yml", ".github/zizmor.yml", "LICENSE"]\n',
        encoding="utf-8",
    )
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/README.md").write_text(
        "repository; how to report a vulnerability is in [SECURITY.md](../SECURITY.md).\n",
        encoding="utf-8",
    )
    (tmp_path / "docs/security.md").write_text(
        "Line.\nHow to report a vulnerability is in `SECURITY.md` in the repository root.\n"
        "\n- [SECURITY.md](../SECURITY.md): how to report a vulnerability.\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text(
        "# App\n\n## Security\n\nPlease report vulnerabilities as described in "
        "[SECURITY.md](SECURITY.md).\n\n## License\n",
        encoding="utf-8",
    )

    non_pub = setup_tool.SetupConfig(
        name="app",
        description="d",
        owner="o",
        git_variant="github",
        repository="https://github.com/u/app",
        publishes=False,
    )
    removed, updated = setup_tool._remove_unused_github_files(tmp_path, non_pub)
    assert removed == [".github/workflows/release.yml"]
    assert not (tmp_path / ".github/workflows/release.yml").exists()
    assert (tmp_path / ".github/workflows/ci.yml").exists()
    assert "SECURITY.md" not in (tmp_path / "docs/README.md").read_text(encoding="utf-8")
    assert "SECURITY.md" not in (tmp_path / "docs/security.md").read_text(encoding="utf-8")
    assert "SECURITY.md" not in (tmp_path / "README.md").read_text(encoding="utf-8")
    assert ".github/workflows/release.yml" not in (tmp_path / "config/build/blocks.toml").read_text(
        encoding="utf-8"
    )
    assert set(updated) == {"docs/README.md", "docs/security.md", "README.md"}

    local = setup_tool.SetupConfig(name="app", description="d", owner="o", git_variant="local-only")
    removed, _ = setup_tool._remove_unused_github_files(tmp_path, local)
    assert removed == [".github/workflows/ci.yml", ".github/dependabot.yml", ".github/zizmor.yml"]
    assert not (tmp_path / ".github").exists()
    blocks_text = (tmp_path / "config/build/blocks.toml").read_text(encoding="utf-8")
    assert ".github/workflows/ci.yml" not in blocks_text
    assert ".github/dependabot.yml" not in blocks_text


def test_without_the_ci_only_its_workflow_goes_and_dependabot_comes_from_the_template(
    tmp_path: Path,
) -> None:
    """REL-06, REL-11, REL-02: `ci` no drops ci.yml; zizmor's settings stay for release.yml."""
    for rel in (".github/workflows/ci.yml", ".github/workflows/release.yml", ".github/zizmor.yml"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("name: x\n", encoding="utf-8")
    template = tmp_path / setup_tool.DEPENDABOT_TEMPLATE
    template.parent.mkdir(parents=True)
    template.write_text("version: 2\n", encoding="utf-8")
    config = setup_tool.SetupConfig(
        name="app",
        description="d",
        owner="o",
        git_variant="github",
        repository="https://github.com/u/app",
        publishes=True,
        ci=False,
    )
    assert setup_tool.unused_github_files(config) == [".github/workflows/ci.yml"]
    removed, _ = setup_tool._remove_unused_github_files(tmp_path, config)
    assert removed == [".github/workflows/ci.yml"]
    assert (tmp_path / ".github/zizmor.yml").is_file()
    assert setup_tool._write_dependabot(tmp_path, config) == [".github/dependabot.yml"]
    assert (tmp_path / ".github/dependabot.yml").read_text(encoding="utf-8") == "version: 2\n"
    assert setup_tool._write_dependabot(tmp_path, config) == []
    neither = dataclasses.replace(config, publishes=False)
    assert ".github/zizmor.yml" in setup_tool.unused_github_files(neither)
    local = dataclasses.replace(config, git_variant="local-only", repository="", ci=True)
    assert not local.has_ci()
    assert setup_tool._write_dependabot(tmp_path / "other", local) == []


def test_the_description_goes_into_the_english_texts_and_the_others_wait_for_the_agent(
    tmp_path: Path,
) -> None:
    """SET-10: the line beside the program's name is its own; the agent translates the rest."""
    (tmp_path / "config/frontend").mkdir(parents=True)
    i18n = tmp_path / "config/frontend/i18n"
    shutil.copytree(ROOT / "config/frontend/i18n", i18n)
    before = (i18n / "en.json").read_text(encoding="utf-8")
    # A second language of its own: an English-only project has none (its pruned copy too).
    (i18n / "de.json").write_text(before, encoding="utf-8")
    config = setup_tool.SetupConfig(name="app", description='Notes, "quoted" \\ and ü.', owner="o")
    setup_tool._write_program_description(tmp_path, config)
    after = (tmp_path / "config/frontend/i18n/en.json").read_text(encoding="utf-8")
    assert json.loads(after)["program"]["description"] == config.description
    assert after.splitlines()[3:] == before.splitlines()[3:]  # nothing else changes
    steps = setup_tool._next_actions(tmp_path, config, setup_tool.SetupReport(), [])
    assert any(
        "program.description" in step and "config/frontend/i18n/de.json" in step for step in steps
    )
    for other in i18n.glob("*.json"):
        if other.name != "en.json":
            other.unlink()
    steps = setup_tool._next_actions(tmp_path, config, setup_tool.SetupReport(), [])
    assert not any("program.description" in step for step in steps)  # English only: nothing waits


def test_the_answer_to_testing_goes_into_the_gates_settings(tmp_path: Path) -> None:
    """QUA-14: the test package the user chose, and nothing beside it."""
    (tmp_path / "config/build").mkdir(parents=True)
    shutil.copyfile(ROOT / "config/build/gates.toml", tmp_path / "config/build/gates.toml")
    config = setup_tool.SetupConfig(name="app", description="d", owner="o", package="light")
    setup_tool._set_gates(tmp_path, config)
    gates = tomllib.loads((tmp_path / "config/build/gates.toml").read_text(encoding="utf-8"))
    assert gates == {"package": "light"}
    with pytest.raises(ValueError, match="package 'short' is not light"):
        dataclasses.replace(config, package="short").validate()


@pytest.mark.parametrize(
    ("answer", "read"),
    [
        ("package heavy", "heavy"),
        ("test package: light; further tests: end-to-end", "light"),
        ("Testpaket `vollständig`", "complete"),
        ("Testpaket: standard, keine weiteren Tests", "standard"),
        ("the package lighter than now", ""),
        ("standard", ""),
        ("complete coverage", ""),
    ],
)
def test_the_testing_answer_is_read_only_from_whole_words(answer: str, read: str) -> None:
    """QUA-14: "lighter" is no "light", and a package counts only where the plan names one."""
    assert setup_tool._plan_package(answer) == read


def test_the_dry_run_names_the_files_it_would_remove_and_removes_none(tmp_path: Path) -> None:
    """REL-11: without the CI and a release, the dry run names ci.yml and release.yml only."""
    for rel in (".github/workflows/ci.yml", ".github/workflows/release.yml"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("name: x\n", encoding="utf-8")
    config = setup_tool.SetupConfig(
        name="app",
        description="d",
        owner="o",
        git_variant="github",
        repository="https://github.com/u/app",
        publishes=False,
        ci=False,
    )

    report = setup_tool._fill_dry_run_report(
        tmp_path, config, setup_tool.SetupReport(), {}, regenerate=False
    )

    assert sorted(report.removed_files) == [
        ".github/workflows/ci.yml",
        ".github/workflows/release.yml",
    ]
    assert ".github/dependabot.yml" in report.created_files
    assert (tmp_path / ".github/workflows/ci.yml").is_file()
    assert (tmp_path / ".github/workflows/release.yml").is_file()
    assert not (tmp_path / ".github/dependabot.yml").exists()


@pytest.mark.texts
@pytest.mark.parametrize(
    ("ci", "publishes", "badges"),
    [
        (True, True, ["CI", "Release"]),
        (False, True, ["Release"]),
        (True, False, ["CI"]),
        (False, False, []),
    ],
)
def test_the_project_readme_shows_a_badge_only_for_a_workflow_it_keeps(
    tmp_path: Path, ci: bool, publishes: bool, badges: list[str]
) -> None:
    """REL-11: no CI badge without the GitHub CI, no release badge without a release."""
    (tmp_path / setup_tool.TEMPLATES_DIR).mkdir(parents=True)
    shutil.copy2(
        ROOT / setup_tool.TEMPLATES_DIR / "project-README.md",
        tmp_path / setup_tool.TEMPLATES_DIR / "project-README.md",
    )
    config = setup_tool.SetupConfig(
        name="app",
        description="An app.",
        owner="o",
        git_variant="github",
        repository="https://github.com/u/app",
        publishes=publishes,
        ci=ci,
    )

    setup_tool._write_project_readme(tmp_path, config)

    readme = (tmp_path / "README.md").read_text(encoding="utf-8")
    shown = [name for name in ("CI", "Release", "License: MIT") if f"[![{name}]" in readme]
    assert shown == [*badges, "License: MIT"]


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv of the dev container")
def test_the_lock_is_made_again_for_the_project_s_name(tmp_path: Path) -> None:
    """SET-03: the build installs with uv.lock frozen; a lock naming the template would stop it."""
    project = (
        '[project]\nname = "{}"\nversion = "{}"\nrequires-python = ">=3.12"\ndependencies = []\n'
    )
    (tmp_path / "pyproject.toml").write_text(project.format("aquarium", "1.0.0"), encoding="utf-8")
    setup_tool._relock_python(tmp_path)
    (tmp_path / "pyproject.toml").write_text(project.format("ledger", "0.0.0"), encoding="utf-8")

    setup_tool._relock_python(tmp_path)

    lock = tomllib.loads((tmp_path / "uv.lock").read_text(encoding="utf-8"))
    assert [(p["name"], p["version"]) for p in lock["package"]] == [("ledger", "0.0.0")]


def test_the_setup_locks_again_after_it_named_the_project() -> None:
    """SET-03: the pruning step locks before the name changes; the setup locks once more after."""
    source = inspect.getsource(setup_tool.apply_setup)

    assert source.index("_update_pyproject(root, config)") < source.index("_relock_python(root)")
