"""The start check of a session: developing Aquarium or building with it (session_start.py)."""

import json
import re
import tomllib
from pathlib import Path

import pytest

from maintain import session_start

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = "maker/aquarium-template"


@pytest.mark.parametrize(
    ("address", "name"),
    [
        ("https://github.com/maker/aquarium-template", "maker/aquarium-template"),
        ("https://github.com/maker/aquarium-template.git", "maker/aquarium-template"),
        ("git@github.com:someone/aquarium-template.git", "someone/aquarium-template"),
        ("ssh://git@github.com/someone/fork.git\n", "someone/fork"),
        ("https://gitlab.com/maker/aquarium-template", ""),
        ("https://notgithub.com/maker/aquarium-template", ""),
        ("https://www.github.com/maker/aquarium-template", "maker/aquarium-template"),
        ("", ""),
    ],
)
def test_a_github_address_gives_owner_and_repository(address: str, name: str) -> None:
    assert session_start.github_name(address) == name


def test_the_template_is_the_repository_of_the_standards() -> None:
    targets = (
        '[python]\nrepository = "https://github.com/other/one"\n\n'
        '[standards]\nversion = "1.2.1"\nrepository = "https://github.com/maker/aquarium-template"\n'
        '\n[tools]\nrepository = "https://github.com/other/two"\n'
    )
    assert session_start.template_name(targets) == TEMPLATE
    assert session_start.template_name('[other]\nrepository = "https://github.com/foo/bar"\n') == ""
    expected = tomllib.loads((ROOT / "config/build/targets.toml").read_text(encoding="utf-8"))
    assert session_start.own_template() == session_start.github_name(
        expected["standards"]["repository"]
    )


def _github(monkeypatch: pytest.MonkeyPatch, answers: dict[str, object]) -> None:
    """`gh api` answers from `answers` by path, and nothing else."""
    monkeypatch.setattr(session_start, "_gh_json", answers.get)


def test_aquarium_s_own_repository_is_development(monkeypatch: pytest.MonkeyPatch) -> None:
    _github(monkeypatch, {})
    where = session_start.place(TEMPLATE, "git@github.com:Maker/aquarium-template.git")
    assert where == session_start.Place("template", "Maker/aquarium-template", TEMPLATE)


def test_a_fork_is_development_and_its_source_decides(monkeypatch: pytest.MonkeyPatch) -> None:
    address = "https://github.com/someone/aq.git"
    _github(monkeypatch, {"repos/someone/aq": {"fork": True, "source": {"full_name": TEMPLATE}}})
    assert session_start.place(TEMPLATE, address).kind == "fork"
    other = {"fork": True, "source": {"full_name": "someone-else/thing"}}
    _github(monkeypatch, {"repos/someone/aq": other})
    assert session_start.place(TEMPLATE, address).kind == "other"


@pytest.mark.parametrize("address", ["https://github.com/someone/my-program", ""])
def test_a_repository_from_the_template_or_without_a_remote_asks(
    monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    _github(monkeypatch, {"repos/someone/my-program": {"fork": False}})
    where = session_start.place(TEMPLATE, address)
    assert where.kind == "other"
    text = session_start.message(where, session_start.Role("", "", owner=False))
    assert "ask the person once" in text
    assert ("`someone/my-program`" if address else "no remote `origin`") in text


# What GitHub gives as `permissions` of a repository to an account with each right.
_NONE = {"admin": False, "maintain": False, "push": False, "triage": False, "pull": False}
PERMISSIONS: dict[str, dict[str, bool]] = {
    "admin": {key: True for key in _NONE},
    "maintain": {**_NONE, "maintain": True, "push": True, "triage": True, "pull": True},
    "write": {**_NONE, "push": True, "triage": True, "pull": True},
    "triage": {**_NONE, "triage": True, "pull": True},
    "read": {**_NONE, "pull": True},
    "none": _NONE,
}


@pytest.mark.parametrize(
    ("login", "permission", "rules", "owner"),
    [
        ("maker", "admin", "MAINTAINING.md", True),
        ("helper", "write", "MAINTAINING.md", False),
        ("helper", "maintain", "MAINTAINING.md", False),
        ("visitor", "read", "CONTRIBUTING.md", False),
        ("visitor", "triage", "CONTRIBUTING.md", False),
        ("visitor", "none", "CONTRIBUTING.md", False),
    ],
)
def test_the_rights_on_github_decide_the_rules(
    monkeypatch: pytest.MonkeyPatch, login: str, permission: str, rules: str, owner: bool
) -> None:
    github: dict[str, object] = {
        "user": {"login": login},
        f"repos/{TEMPLATE}": {"permissions": PERMISSIONS[permission]},
    }
    _github(monkeypatch, github)
    who = session_start.role(TEMPLATE)
    assert who == session_start.Role(login, permission, owner=owner)
    text = session_start.message(session_start.Place("template", TEMPLATE, TEMPLATE), who)
    assert f"The rules for this work are in {rules}" in text
    assert ("releases, tags and repository settings" in text) is owner
    assert "never run `scripts/setup`" in text


def test_a_repository_github_did_not_tell_about_asks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without `gh`, a fork is not called "no fork"; the agent hears why and asks."""
    _github(monkeypatch, {})
    where = session_start.place(TEMPLATE, "https://github.com/alice/aquarium-template.git")
    assert where == session_start.Place("unknown", "alice/aquarium-template", TEMPLATE)
    text = session_start.message(where, session_start.Role("", "", owner=False))
    assert "did not say whether it is a fork" in text
    assert "ask the person once" in text
    assert "neither" not in text


def test_a_contributor_waits_for_their_person_not_for_the_maintainer() -> None:
    who = session_start.Role("alice", "read", owner=False)
    text = session_start.message(session_start.Place("fork", "alice/aq", TEMPLATE), who)
    assert "the go of the person you work for" in text
    assert "maintainer's go" not in text


@pytest.mark.parametrize(
    ("login", "permission", "rules"),
    [
        ("maker", "admin", "MAINTAINING.md"),  # the owner has admin on their own repository
        ("helper", "", "GitHub did not say which rights the account `helper` has"),
    ],
)
def test_rights_github_did_not_tell_are_never_taken_for_none(
    monkeypatch: pytest.MonkeyPatch, login: str, permission: str, rules: str
) -> None:
    """An account whose rights could not be read is not told it has no write access.

    GitHub gives a repository without `permissions` to a token that may not read them.
    """
    _github(monkeypatch, {"user": {"login": login}, f"repos/{TEMPLATE}": {"full_name": TEMPLATE}})
    who = session_start.role(TEMPLATE)
    assert who.permission == permission
    text = session_start.message(session_start.Place("template", TEMPLATE, TEMPLATE), who)
    assert rules in text
    assert "has no write access" not in text


def test_without_github_the_contributing_rules_apply(monkeypatch: pytest.MonkeyPatch) -> None:
    _github(monkeypatch, {})
    who = session_start.role(TEMPLATE)
    assert who == session_start.Role("", "", owner=False)
    text = session_start.message(session_start.Place("fork", "someone/aq", TEMPLATE), who)
    assert "a fork of Aquarium" in text
    assert "CONTRIBUTING.md, since GitHub did not say" in text
    assert "`gh auth login`" in text


def test_each_tool_gets_the_form_its_hook_takes() -> None:
    claude = json.loads(session_start.hook_output("claude", "text"))
    assert claude == {
        "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "text"}
    }
    assert json.loads(session_start.hook_output("gemini", "text")) == claude
    assert json.loads(session_start.hook_output("antigravity", "text")) == {
        "injectSteps": [{"systemMessage": {"systemMessage": "text"}}]
    }


def test_the_command_line_needs_a_tool(capsys: pytest.CaptureFixture[str]) -> None:
    assert session_start.main(["cursor"]) == 2
    assert "usage" in capsys.readouterr().err


def test_the_command_line_prints_one_line_of_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(session_start, "_drain_stdin", lambda: None)
    monkeypatch.setattr(session_start, "origin_address", lambda: "")
    assert session_start.main(["claude"]) == 0
    out = capsys.readouterr().out
    assert out.count("\n") == 1
    assert "ask the person once" in json.loads(out)["hookSpecificOutput"]["additionalContext"]


def test_every_start_hook_runs_the_check_and_the_setup_step_knows_it() -> None:
    """SET-04: `settings` of `[template_only]` names every start hook.

    The other keys there are the lock before a command (test_guard_command.py).
    """
    blocks = tomllib.loads((ROOT / "config/build/blocks.toml").read_text(encoding="utf-8"))
    entries = [
        entry
        for entry in blocks["template_only"]["settings"]
        if entry["key"][-1] not in {"PreToolUse", "BeforeTool"}
    ]
    tools = {".claude/settings.json": "claude", ".gemini/settings.json": "gemini"}
    tools[".agents/hooks.json"] = "antigravity"
    assert {entry["file"] for entry in entries} == set(tools)
    for entry in entries:
        found = json.loads((ROOT / entry["file"]).read_text(encoding="utf-8"))
        for part in entry["key"]:
            found = found[part]
        command = json.dumps(found)
        assert "scripts/maintain/session_start.py" in command, entry["file"]
        assert re.search(rf'session_start\.py\\?"? {tools[entry["file"]]}\b', command), entry[
            "file"
        ]


def test_the_local_settings_that_turn_the_skills_off_never_reach_a_user() -> None:
    """MAINTAINING.md has maintainers turn the skills off there; committed, it would hit users."""
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".claude/settings.local.json" in ignored
