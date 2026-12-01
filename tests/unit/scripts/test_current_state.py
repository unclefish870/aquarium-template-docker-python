"""Checks for `AGENTS.md` section "Current state" (GIT-12, GIT-04, DOC-09, DOC-11)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

import current_state

TEMPLATE_AGENTS = """# AGENTS.md

## 1. About this project

<!-- project-owned -->
- Name: not decided yet \u2013 run the planning workflow
- Purpose: not decided yet \u2013 run the planning workflow
- Built with: Aquarium v1.0.0 (see `[standards]` in `config/build/targets.toml`)

## 8. Project rules

<!-- project-owned -->
None yet.

## 9. Current state

<!-- project-owned -->
- Milestone: not decided yet \u2013 run the planning workflow
- Step: \u2013
- Done: \u2013
- Next: start round (skill `aquarium-planning`)
- Open points: \u2013
"""


def _configured_agents(
    *,
    milestone: str = "M1",
    step: str = "M1-S1 (setup)",
    done: str = "setup applied",
    next_step: str = "M2-S1 (import domain)",
    open_points: str = "-",
) -> str:
    return (
        "# AGENTS.md\n\n"
        "## 1. About this project\n\n"
        "<!-- project-owned -->\n"
        "- Name: ledger\n"
        "- Purpose: Track household expenses.\n"
        "- Built with: Aquarium v1.0.0\n\n"
        "## 8. Project rules\n\n"
        "<!-- project-owned -->\n"
        "None yet.\n\n"
        "## 9. Current state\n\n"
        "<!-- project-owned -->\n"
        f"- Milestone: {milestone}\n"
        f"- Step: {step}\n"
        f"- Done: {done}\n"
        f"- Next: {next_step}\n"
        f"- Open points: {open_points}\n"
    )


def _git(folder: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 - fixed git commands in test repo
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],  # noqa: S607 - git from PATH
        cwd=folder,
        check=True,
        capture_output=True,
    )


def _clean_git_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Strips inherited `GIT_*` variables so throwaway repos never touch the template index."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    # The gates run these tests with their own switch set; a test sets it itself (GIT-12).
    monkeypatch.delenv("AQUARIUM_GATES", raising=False)
    monkeypatch.delenv("AQUARIUM_COMMIT", raising=False)


def _init_repo(
    folder: Path, monkeypatch: pytest.MonkeyPatch, agents_text: str, *, commit: bool = True
) -> Path:
    _clean_git_env(monkeypatch)
    _git(folder, "init", "--quiet")
    agents = folder / "AGENTS.md"
    agents.write_text(agents_text, encoding="utf-8")
    (folder / "src").mkdir(exist_ok=True)
    (folder / "src" / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    if commit:
        _git(folder, "add", "--all")
        _git(folder, "commit", "--quiet", "-m", "chore: initial commit")
    return agents


def test_template_placeholder_state_passes_structure_and_commit_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _init_repo(tmp_path, monkeypatch, TEMPLATE_AGENTS)
    (tmp_path / "src" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    _git(tmp_path, "add", "src/app.py")

    assert current_state.validate_agents_md(TEMPLATE_AGENTS) == []
    assert current_state.check_repository(tmp_path) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("# AGENTS.md\n\n## 1. About this project\n\n- Name: x\n", "missing section"),
        (
            _configured_agents().replace("<!-- project-owned -->\n- Milestone:", "- Milestone:"),
            "project-owned",
        ),
        (
            _configured_agents().replace("- Next: M2-S1 (import domain)\n", ""),
            "missing field `Next:`",
        ),
        (_configured_agents(done=""), "field `Done` is empty"),
        (_configured_agents(milestone="not decided yet"), "template placeholder"),
        (_configured_agents(step="-"), "needs a concrete value"),
    ],
    ids=[
        "missing-section",
        "missing-marker",
        "missing-field",
        "empty-field",
        "placeholder-in-configured",
        "dash-in-step",
    ],
)
def test_structure_validation_rejects_broken_or_incomplete_state(text: str, expected: str) -> None:
    errors = current_state.validate_agents_md(text)
    assert any(expected in error for error in errors), errors


def test_open_points_allows_dash_in_configured_project() -> None:
    assert current_state.validate_agents_md(_configured_agents(open_points="-")) == []
    assert current_state.validate_agents_md(_configured_agents(open_points="\u2013")) == []


def test_configured_project_rejects_step_commit_without_agents_update(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path, monkeypatch, _configured_agents())
    (tmp_path / "src" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    _git(tmp_path, "add", "src/app.py")

    assert current_state.main(["--root", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "GIT-12" in err
    assert "unchanged in this commit" in err


def test_the_gates_check_only_the_form_because_they_stage_everything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B4: scripts/gates stages the whole tree into a temporary index; no commit is made."""
    _init_repo(tmp_path, monkeypatch, _configured_agents())
    (tmp_path / "src" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    _git(tmp_path, "add", "src/app.py")
    assert current_state.check_repository(tmp_path)
    monkeypatch.setenv("AQUARIUM_GATES", "1")
    assert current_state.check_repository(tmp_path) == []


def test_an_amend_compares_with_the_commit_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An amend replaces HEAD: the state it carries counts against the commit before."""
    agents = _init_repo(tmp_path, monkeypatch, _configured_agents())
    agents.write_text(_configured_agents(step="M2-S1", done="import"), encoding="utf-8")
    (tmp_path / "src" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    _git(tmp_path, "add", "--all")
    _git(tmp_path, "commit", "--quiet", "-m", "feat: import")
    (tmp_path / "src" / "forgotten.py").write_text("X = 1\n", encoding="utf-8")
    _git(tmp_path, "add", "src/forgotten.py")
    assert current_state.check_repository(tmp_path)  # a new commit would need a new state
    monkeypatch.setenv("AQUARIUM_COMMIT", "amend")
    assert current_state.check_repository(tmp_path) == []


def test_a_revert_in_progress_and_a_records_only_commit_are_not_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _init_repo(tmp_path, monkeypatch, _configured_agents())
    (tmp_path / "records" / "sessions").mkdir(parents=True)
    (tmp_path / "records" / "sessions" / "2026-11-28.md").write_text("# Session\n", "utf-8")
    _git(tmp_path, "add", "records")
    assert current_state.check_repository(tmp_path) == []

    (tmp_path / "src" / "app.py").write_text("VALUE = 3\n", encoding="utf-8")
    _git(tmp_path, "add", "src/app.py")
    revert_head = tmp_path / ".git" / "REVERT_HEAD"
    revert_head.write_text("0" * 40 + "\n", encoding="utf-8")
    assert current_state.check_repository(tmp_path) == []


def test_a_purpose_that_mentions_the_placeholder_words_is_configured() -> None:
    """B13: only the template's placeholder line keeps a project unconfigured."""
    text = _configured_agents().replace(
        "- Purpose: Track household expenses.",
        "- Purpose: Track costs; the export format is not decided yet.",
    )
    assert not current_state.is_unconfigured(text)
    assert current_state.is_unconfigured(TEMPLATE_AGENTS)


def test_editing_another_section_of_agents_md_does_not_satisfy_current_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agents = _init_repo(tmp_path, monkeypatch, _configured_agents())
    (tmp_path / "src" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    agents.write_text(
        _configured_agents().replace("None yet.", "PR-01: keep modules thin."),
        encoding="utf-8",
    )
    _git(tmp_path, "add", "src/app.py", "AGENTS.md")

    errors = current_state.check_repository(tmp_path)
    assert len(errors) == 1
    assert "unchanged in this commit" in errors[0]


def test_configured_project_passes_when_current_state_is_updated_and_staged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agents = _init_repo(tmp_path, monkeypatch, _configured_agents())
    (tmp_path / "src" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    agents.write_text(
        _configured_agents(milestone="M2", step="M2-S1", done="implemented import"),
        encoding="utf-8",
    )
    _git(tmp_path, "add", "src/app.py", "AGENTS.md")

    assert current_state.main(["--root", str(tmp_path)]) == 0


def test_clean_worktree_playground_merge_and_initial_commit_are_handled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Clean worktree (as in CI): structure checked, no commit diff required.
    _init_repo(tmp_path, monkeypatch, _configured_agents())
    assert current_state.check_repository(tmp_path) == []

    # Playground-only commit (PLN-20): excluded from the Current state commit requirement.
    (tmp_path / "playground" / "spike").mkdir(parents=True)
    (tmp_path / "playground" / "spike" / "README.md").write_text("# Spike\n", encoding="utf-8")
    _git(tmp_path, "add", "playground/spike/README.md")
    assert current_state.check_repository(tmp_path) == []

    # Merge commit in progress (GIT-12): last branch commit already holds the state.
    (tmp_path / "src" / "app.py").write_text("VALUE = 3\n", encoding="utf-8")
    _git(tmp_path, "add", "src/app.py")
    merge_head = tmp_path / ".git" / "MERGE_HEAD"
    merge_head.write_text("0" * 40 + "\n", encoding="utf-8")
    assert current_state.check_repository(tmp_path) == []
    merge_head.unlink()

    # --structure-only ignores staged diff.
    assert current_state.main(["--root", str(tmp_path), "--structure-only"]) == 0


def test_setup_transition_from_template_to_configured_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agents = _init_repo(tmp_path, monkeypatch, TEMPLATE_AGENTS)
    # Filling section 1 without updating section 9 fails.
    broken = TEMPLATE_AGENTS.replace(
        "- Name: not decided yet \u2013 run the planning workflow", "- Name: ledger"
    ).replace("- Purpose: not decided yet \u2013 run the planning workflow", "- Purpose: expenses")
    agents.write_text(broken, encoding="utf-8")
    _git(tmp_path, "add", "AGENTS.md")
    assert current_state.check_repository(tmp_path)

    # Filling both section 1 and section 9 passes.
    agents.write_text(_configured_agents(), encoding="utf-8")
    _git(tmp_path, "add", "AGENTS.md")
    assert current_state.check_repository(tmp_path) == []


def test_initial_commit_without_head_validates_structure_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _init_repo(tmp_path, monkeypatch, _configured_agents(), commit=False)
    _git(tmp_path, "add", "--all")
    assert current_state.check_repository(tmp_path) == []


def test_hook_index_is_untouched_by_test_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = tmp_path / "template-index"
    index.write_bytes(b"untouched")
    monkeypatch.setenv("GIT_INDEX_FILE", str(index))
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_repo(repo, monkeypatch, _configured_agents())
    assert index.read_bytes() == b"untouched"


def test_a_commit_while_an_interactive_rebase_stops_at_edit_is_not_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F5: `git rebase -i` with `edit`, then a commit there; the rebase replays the history."""
    agents = _init_repo(tmp_path, monkeypatch, _configured_agents())
    agents.write_text(_configured_agents(step="M2-S1", done="import"), encoding="utf-8")
    _git(tmp_path, "commit", "--quiet", "-am", "feat: import")
    monkeypatch.setenv("GIT_SEQUENCE_EDITOR", "sed -i 's/^pick/edit/'")
    _git(tmp_path, "rebase", "--quiet", "-i", "HEAD~1")
    (tmp_path / "src" / "app.py").write_text("VALUE = 9\n", encoding="utf-8")
    _git(tmp_path, "add", "src/app.py")
    assert (tmp_path / ".git" / "rebase-merge").is_dir()
    assert current_state.check_repository(tmp_path) == []
