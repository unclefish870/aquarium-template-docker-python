"""Unit tests for scripts/finish.py (FIN-01, FIN-06 to FIN-09, BLK-04, STK-02, PLN-15, PLN-20)."""

import ast
import subprocess
from pathlib import Path

# Any (QUA-02): the checks under test and stand-ins that pass on any arguments.
from typing import Any

import pytest

import finish
import finish_secrets
import prune
from blocks import ROOT

BLOCKS = """\
[core]
files = ["config/build/**", "src/core.py", "src/app/banner.txt", "docs/**", "records/**"]

[block.example]
kind = "reference"
about = "The example."
files = ["src/example/**"]

[block.alpha]
kind = "by need"
about = "Alpha."
files = ["src/alpha/**"]
identifiers = ["AlphaWidget"]

[block.beta]
kind = "asked"
about = "Beta."
files = ["src/beta/**"]
identifiers = ["BetaThing"]

[block.gamma]
kind = "by need"
about = "Gamma."
files = ["src/gamma/**"]
requires = ["alpha"]
identifiers = ["GammaTool"]
"""
STACK = """\
# Stack

## STK-02 The purpose table

| Purpose | Tool | Rule | Kind |
| --- | --- | --- | --- |
| Work | tool | rule | base |
| A | tool | rule | building block `alpha` |
| B | tool | rule | building block `beta` |

## STK-03 Next
"""
PLAN = """\
# Plan: demo

## Mandatory items

| Key | Kind | Answer | Origin | Decided by | Reason |
| --- | --- | --- | --- | --- | --- |
| `permissions` | preference | local first, then GitHub | round | user | - |

## Building blocks

| Block | Kind | Kept for |
| --- | --- | --- |
| `alpha` | by need | F-LIST-01 |
| `beta` | asked | backup |

## Suggestions

| Date | Suggestion | From | Decision |
| --- | --- | --- | --- |
| 2026-11-01 | Use a second chart | agent | rejected |
| 2026-11-02 | Add a pager | user | |
"""
INDEX = """\
# Inbox index

| Item | Received | Relevant | Incorporated where | In `processed/` |
| --- | --- | --- | --- | --- |
| `notes.txt` | 2026-11-01 | yes | plan | yes |
| logo.png | 2026-11-02 | no | - | yes |
"""


def _write(root: Path, name: str, text: str, mode: int | None = None) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if mode is not None:
        path.chmod(mode)
    return path


def _project(root: Path) -> Path:
    """A small project: manifest, plan, purpose table, the files that must stay and the records."""
    _write(root, "config/build/blocks.toml", BLOCKS)
    _write(root, "config/build/targets.toml", "[standards]\n")
    _write(root, ".agents/skills/aquarium-stack/references/rules-stack.md", STACK)
    _write(root, ".agents/skills/aquarium-main/SKILL.md", "skill\n")
    _write(root, "records/plan.md", PLAN)
    _write(root, "records/inbox-index.md", INDEX)
    for name in ("AGENTS.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "uv.lock", "docs/README.md"):
        _write(root, name, "x\n")
    _write(root, "frontend/package-lock.json", "{}\n")
    _write(root, "src/app/banner.txt", "demo\n")
    return root


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)  # noqa: S603, S607 - git from PATH, fixed arguments


def _findings(check: Any, root: Path, *extra: Any) -> list[str]:
    report = finish.Report()
    check(root, report, *extra)
    return report.findings


def test_a_project_without_a_plan_has_no_block_status(tmp_path: Path) -> None:
    root = _project(tmp_path)
    (root / "records" / "plan.md").unlink()
    assert finish.block_status(root) is None
    assert any("PLN-10" in text for text in _findings(finish.check_blocks, root))


@pytest.mark.texts
def test_blocks_the_plan_does_not_keep_are_unused_and_the_reference_goes(tmp_path: Path) -> None:
    root = _project(tmp_path)
    status = finish.block_status(root)
    assert status is not None
    assert status.reference == ("example",)
    assert status.unused == ("gamma",)
    assert status.removable() == ("example", "gamma")
    assert status.missing == ()


@pytest.mark.texts
def test_a_block_a_kept_block_requires_stays_even_when_the_plan_omits_it(tmp_path: Path) -> None:
    root = _project(tmp_path)
    plan = root / "records" / "plan.md"
    updated = plan.read_text(encoding="utf-8").replace("`alpha`", "`gamma`")
    plan.write_text(updated, encoding="utf-8")
    status = finish.block_status(root)
    assert status is not None
    assert status.unused == ()
    assert "alpha" not in status.removable()


@pytest.mark.texts
def test_a_planned_block_that_is_gone_is_named(tmp_path: Path) -> None:
    root = _project(tmp_path)
    plan = root / "records" / "plan.md"
    plan.write_text(
        plan.read_text(encoding="utf-8").replace(
            "| `beta` | asked | backup |\n",
            "| `beta` | asked | backup |\n| `delta` | by need | F-X |\n",
        ),
        encoding="utf-8",
    )
    status = finish.block_status(root)
    assert status is not None
    assert status.missing == ("delta",)
    assert any(
        "planned block(s) gone: delta" in text for text in _findings(finish.check_blocks, root)
    )


@pytest.mark.texts
def test_a_by_need_block_nothing_uses_is_unverified_until_a_file_names_it(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _write(root, "src/alpha/widget.py", "class AlphaWidget: ...\n")
    tag = "aquarium"
    marker_open = f"# {tag}:begin block alpha\n"
    marker_close = f"# {tag}:end block alpha\n"
    _write(root, "src/core.py", f"{marker_open}use(AlphaWidget)\n{marker_close}")
    _write(root, "tests/test_alpha.py", "AlphaWidget\n")
    status = finish.block_status(root)
    assert status is not None
    assert status.unverified == ("alpha",)
    _write(root, "src/view.py", "page = AlphaWidget()\n")
    status = finish.block_status(root)
    assert status is not None
    assert status.unverified == ()


def test_the_purpose_table_misses_a_block_without_a_row(tmp_path: Path) -> None:
    root = _project(tmp_path)
    assert any("gamma" in text for text in _findings(finish.check_purpose_table, root))
    assert finish.purpose_blocks(root) == ["alpha", "beta"]


def test_the_structural_tests_run_in_the_project_and_a_failure_is_a_finding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path)
    _write(root, "tests/structure/test_blocked_tools.py", "")
    calls: list[list[str]] = []

    def fake(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        assert kwargs["cwd"] == root
        return subprocess.CompletedProcess(command, 1, "FAILED tests/structure/x\n", "")

    monkeypatch.setattr(subprocess, "run", fake)
    findings = _findings(finish.check_structure_tests, root)
    assert len(findings) == 1
    assert "FAILED tests/structure/x" in findings[0]
    assert calls[0][-1] == "tests/structure/test_blocked_tools.py"


def test_comments_that_wait_for_work_are_found_but_texts_with_the_word_are_not(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    _write(root, "src/a.py", "x = 1  # TODO later\ny = 'TODO is only a word'\n")
    _write(root, "frontend/src/b.ts", "// FIXME broken\nconst z = 1;\n")
    _write(root, "src/static/vendor/lib.min.js", "// TODO in a vendor file\n")
    assert finish.waiting_comments(root) == ["frontend/src/b.ts:1", "src/a.py:1"]


def test_every_suggestion_left_in_the_plan_is_open(tmp_path: Path) -> None:
    root = _project(tmp_path)
    # B19: a decided suggestion moves to the decisions too; a row without its decision cell counts.
    _write(root, "records/plan.md", PLAN + "| 2026-11-03 | Dark charts | user |\n")
    assert finish.open_suggestions(root) == [
        "Use a second chart (rejected)",
        "Add a pager (no decision)",
        "Dark charts (no decision)",
    ]
    assert any("Add a pager" in text for text in _findings(finish.check_clean, root))


def test_the_clean_up_finds_template_leftovers_the_template_banner_and_missing_stays(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    (root / "LICENSE").unlink()
    _write(root, "src/app/banner.txt", "  A Q U A R I U M\n")
    _write(root, "tests/template/test_x.py", "")
    text = "\n".join(_findings(finish.check_clean, root))
    assert "template-only files" in text
    assert "must stay, but missing: LICENSE" in text
    assert "banner.txt still shows the template's picture" in text


def test_the_playground_has_to_be_empty_or_missing(tmp_path: Path) -> None:
    root = _project(tmp_path)
    assert _findings(finish.check_playground, root) == []
    (root / "playground").mkdir()
    assert _findings(finish.check_playground, root) == []
    _write(root, "playground/design/README.md", "x\n")
    assert "playground/ is not empty (design)" in _findings(finish.check_playground, root)[0]


def test_the_inbox_is_asked_about_once_after_every_item_is_indexed(tmp_path: Path) -> None:
    root = _project(tmp_path)
    assert _findings(finish.check_inbox, root) == []
    _write(root, "inbox/new.pdf", "x\n")
    _write(root, "inbox/processed/notes.txt", "x\n")
    _write(root, "inbox/processed/logo.png", "x\n")
    text = "\n".join(_findings(finish.check_inbox, root))
    assert "not worked through: new.pdf" in text
    assert "not in records/inbox-index.md: new.pdf" in text
    with pytest.raises(ValueError, match="not worked through"):
        finish.delete_inbox(root)
    assert (root / "inbox").is_dir()
    (root / "inbox" / "new.pdf").unlink()
    findings = _findings(finish.check_inbox, root)
    assert len(findings) == 1
    assert "ask the user once" in findings[0]
    assert sorted(finish.delete_inbox(root)) == ["logo.png", "notes.txt"]
    assert not (root / "inbox").exists()
    assert _findings(finish.check_inbox, root) == []


def test_a_secret_with_open_rights_that_leaked_is_a_finding_without_the_value(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    _write(root, ".dockerignore", "**/.secrets/\n")
    _write(root, ".secrets/token", "correct-horse-battery-staple\n", mode=0o644)
    _write(root, ".secrets/service_pin", "short\n", mode=0o600)
    _write(root, "src/config.py", "KEY = 'correct-horse-battery-staple'\n")
    report = finish.Report()
    finish_secrets.check_secrets(root, report)
    text = "\n".join(report.findings)
    assert ".secrets/token has mode 0644" in text
    assert ".secrets/token -> src/config.py" in text
    assert "correct-horse" not in text
    assert "service_pin" not in text
    assert ".secrets/ holds 2 entr" in report.notes[0]


def test_secrets_must_be_ignored_by_git_and_by_docker(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _git(root, "init", "-q")
    _write(root, ".secrets/key", "long-enough-secret\n", mode=0o600)
    text = "\n".join(_findings(finish_secrets.check_secrets, root))
    assert ".secrets/key is not ignored by Git" in text
    assert ".secrets/ is not in .dockerignore" in text
    _write(root, ".gitignore", ".secrets/\n")
    _write(root, ".dockerignore", "**/.secrets/\n")
    assert _findings(finish_secrets.check_secrets, root) == []
    assert _findings(finish_secrets.check_secrets, tmp_path / "other") == []


@pytest.mark.parametrize(
    ("answer", "variant"),
    [
        ("local only", "local"),
        ("Local first, then GitHub (fresh start)", "local-first"),
        ("full GitHub", "github"),
        ("nur lokal", "local"),
        ("lokal zuerst, dann GitHub", "local-first"),
        ("GitHub", "github"),
        ("<open>", None),
    ],
)
def test_the_variant_comes_from_the_answer_to_permissions(answer: str, variant: str | None) -> None:
    assert finish.permissions_variant(answer) == variant


@pytest.mark.texts
def test_the_records_hold_no_credentials_and_leave_git_for_the_github_variants(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    for name in ("requirements.md", "decisions.md", "standards-feedback.md", "README.md"):
        _write(root, f"records/{name}", "x\n")
    _write(root, "records/reports/final-report-2026-12-15.md", "done\n")
    _write(root, "records/sessions/one.md", "contact: jane@private.org\ntoken = abcdefghijkl\n")
    _git(root, "init", "-q")
    _git(root, "add", "records")
    findings = "\n".join(_findings(finish.check_records, root))
    assert "records/ is still in Git" in findings
    assert "records/ is not in .gitignore" in findings
    assert "credentials in the records" not in findings
    strong, weak = finish.credentials_in_records(root)
    assert strong == []
    assert weak == [
        "records/sessions/one.md:1 (e-mail address)",
        "records/sessions/one.md:2 (credential?)",
    ]
    _write(root, "records/sessions/two.md", "key ghp_" + "a" * 24 + "\n")
    with pytest.raises(ValueError, match="credentials in the records"):
        finish.apply_records(root, "github")
    (root / "records" / "sessions" / "two.md").unlink()
    done = finish.apply_records(root, "github")
    assert len(done) == 2
    assert (
        subprocess.run(
            ["git", "ls-files", "records"],  # noqa: S607 - git from PATH
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        == ""
    )
    assert "/records/" in (root / ".gitignore").read_text(encoding="utf-8")
    assert finish.apply_records(root, "github") == ["records/ is out of Git already"]
    assert finish.apply_records(root, "local") == ["records/ stays in Git (local only)"]
    assert _findings(finish.check_records, root, "github") == []


def test_incomplete_records_and_a_missing_report_are_findings(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _write(root, "records/reports/M1-report.md", "milestone\n")
    findings = "\n".join(_findings(finish.check_records, root, "local"))
    assert "records/requirements.md" in findings
    assert "no final report in records/reports/" in findings
    assert "pass --variant" not in findings


@pytest.mark.texts
def test_blocks_are_removed_through_prune_with_the_lock_files_following(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _project(tmp_path)
    seen: list[tuple[prune.Selection, bool, bool]] = []

    def fake(
        _root: Path, selection: prune.Selection, *, dry_run: bool, relock: bool, **_: Any
    ) -> prune.PruneReport:
        seen.append((selection, dry_run, relock))
        return prune.PruneReport(blocks=sorted(selection.blocks))

    monkeypatch.setattr(prune, "prune_repository", fake)
    assert finish.main(["--root", str(root), "blocks", "--remove"]) == 0
    assert finish.main(["--root", str(root), "blocks", "--remove", "--dry-run", "alpha"]) == 0
    assert finish.main(["--root", str(root), "clean", "--apply"]) == 0
    assert seen[0][0].blocks == frozenset({"example", "gamma"})
    assert (seen[0][1], seen[0][2]) == (False, True)
    assert seen[1][0].blocks == frozenset({"alpha"})
    assert (seen[1][1], seen[1][2]) == (True, False)
    assert seen[2][0].blocks == frozenset({"example"})


@pytest.mark.texts
def test_check_collects_every_finding_and_exits_one_until_nothing_is_open(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    assert finish.main(["--root", str(root), "check", "--no-tests", "--variant", "local"]) == 1
    captured = capsys.readouterr()
    assert "BLK-04" in captured.err
    assert "SET-03" in captured.err
    assert "STK-02" in captured.err
    assert "note: FIN-08" in captured.out


def test_inbox_secrets_and_records_commands_report_their_state(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path)
    assert finish.main(["--root", str(root), "inbox"]) == 0
    assert finish.main(["--root", str(root), "secrets"]) == 0
    _write(root, "inbox/processed/notes.txt", "x\n")
    _write(root, "inbox/processed/logo.png", "x\n")
    assert finish.main(["--root", str(root), "inbox"]) == 1
    assert "processed: notes.txt" in capsys.readouterr().out
    assert finish.main(["--root", str(root), "inbox", "--delete"]) == 0
    assert not (root / "inbox").exists()
    assert finish.main(["--root", str(root), "records", "--apply", "--variant", "local"]) == 0


@pytest.mark.texts
def test_the_shell_wrapper_refuses_secrets_inside_the_dev_container() -> None:
    wrapper = ROOT / "scripts" / "finish"
    result = subprocess.run(  # noqa: S603 - a fixed command line of the test
        [str(wrapper), "secrets"],
        cwd=ROOT,
        env={"PATH": "/usr/bin:/bin", "AQUARIUM_DEV_CONTAINER": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "run scripts/finish secrets on the host" in result.stderr


@pytest.mark.texts
def test_a_block_the_code_uses_is_never_removed_for_missing_in_the_plan(tmp_path: Path) -> None:
    """B10: restored in the build but not entered in the plan: a finding, not a removal."""
    root = _project(tmp_path)
    _write(root, "src/gamma/tool.py", "class GammaTool: ...\n")
    _write(root, "src/view.py", "GammaTool()\n")
    status = finish.block_status(root)
    assert status is not None
    assert status.unplanned == ("gamma",)
    assert "gamma" not in status.removable()
    assert any(
        "uses block(s) the plan does not keep: gamma" in text
        for text in _findings(finish.check_blocks, root)
    )


def test_the_armor_and_the_key_names_of_a_secret_file_are_no_leak(tmp_path: Path) -> None:
    """B11: a PEM or JSON secret shares its frame with every such file; its value counts."""
    root = _project(tmp_path)
    _write(root, ".dockerignore", "**/.secrets/\n")
    begin = "-----BEGIN PRIVATE" + " KEY-----"  # split, or gitleaks takes this test for a key
    pem = f"{begin}\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\n-----END PRIVATE KEY-----\n"
    _write(root, ".secrets/deploy_key.pem", pem, mode=0o600)
    _write(
        root,
        ".secrets/account.json",
        '{\n  "type": "service_account",\n  "key": "s3cr3t-Value-42"\n}\n',
        mode=0o600,
    )
    _write(
        root,
        "tests/test_signing.py",
        f'KEY = b"{begin}"\nKIND = "service_account"\n',
    )
    assert _findings(finish_secrets.check_secrets, root) == []
    _write(
        root,
        "src/leak.py",
        'TOKEN = "s3cr3t-Value-42"\nPART = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASC"\n',
    )
    findings = "\n".join(_findings(finish_secrets.check_secrets, root))
    assert ".secrets/account.json -> src/leak.py" in findings
    assert ".secrets/deploy_key.pem -> src/leak.py" in findings
    assert "s3cr3t" not in findings


def test_the_secrets_check_runs_on_a_host_with_python_3_9() -> None:
    """B6: the host's python3 runs it; only the standard library and the syntax of 3.9."""
    path = ROOT / "scripts" / "finish_secrets.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 9))
    imported = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        node.module.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }
    assert imported <= {
        "__future__",
        "argparse",
        "os",
        "re",
        "stat",
        "subprocess",
        "sys",
        "pathlib",
        "typing",
    }
    assert not any(isinstance(node, ast.Match) for node in ast.walk(tree))
