"""The lock before a command of an agent (guard_command.py): what would run counts, not a text."""

import io
import json
import subprocess
import tomllib
from pathlib import Path

import pytest

from maintain import guard_command, session_start

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts

ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = "maker/aquarium-template"
TOOLS = ("claude", "antigravity", "gemini")

REFUSED = [
    "git commit --no-verify -m x",
    "git commit --no-veri -m x",
    "git commit -n -m x",
    "git commit -anm 'fix: x'",
    "git commit -m 'fix: x' -n",
    "git commit \\\n  --no-verify",
    "git push --no-verify origin work",
    "git rebase --no-verify main",
    "git am -n a.patch",
    "git config core.hooksPath /dev/null",
    "git config --global core.hookspath x",
    "git config set core.hooksPath x",
    "git config --unset core.hooksPath",
    "git -c core.hooksPath=/dev/null commit -m x",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=x git commit -m x",
    "git push --tags",
    "git push origin --all",
    "git push --mirror backup",
    "git push --follow-tags",
    "cd /somewhere && git push --tags",
    "git -C /somewhere push --tags",
    "A=1 B='2 3' git push --tags",
    "/usr/bin/git push --tags",
    "if true; then git push --tags; fi",
    "(git push --tags)",
    "echo done; { git push --tags; }",
    "timeout -k 5 60 git push --tags",
    "env -u A B=1 git push --tags",
    "bash -c 'git push --tags'",
    'bash -lc "cd x && git push --tags"',
    "bash <<'END'\ngit push --tags\nEND",
    "eval 'git push --tags'",
    "gh release create v1.5.0",
    "gh release edit v1.5.0 --draft=false",
    "gh release upload v1.5.0 a.tar",
    f"gh -R {TEMPLATE} release create v1.5.0",
    f"gh release -R {TEMPLATE} create v1.5.0",
    "GH_TOKEN=x gh release create v1.5.0",
    'echo "$(gh release create v1.5.0)"',
    "echo `gh release create v1.5.0`",
    "cat <(gh release create v1.5.0)",
    "$HOME/bin/gh release create v1.5.0",
    "$GH release create v1.5.0",
    f"gh api -X POST repos/{TEMPLATE}/releases",
    f"gh api repos/{TEMPLATE}/releases -f tag_name=v1.5.0",
    "gh api --method=PATCH repos/{owner}/{repo}/releases/7 -F draft=false",
    f"gh api -XPATCH /repos/{TEMPLATE}/releases/7",
    f"gh api repos/{TEMPLATE}/git/refs -f ref=refs/tags/v1.5.0 -f sha=a",
    "gh api -X POST repos/:owner/:repo/releases -f tag_name=v1.5.0",
    "gh api graphql -f query='mutation { createRef(input: {name: \"x\"}) { x } }'",
    "gh api graphql -f query='mutation { createPullRequest(input: {title: \"x\"}) { x } }'",
    # A redirection is no word of the command, wherever it stands.
    ">/dev/null git push --tags",
    "2>/dev/null git commit --no-verify -m x",
    "git push &>/dev/null --tags",
    "git push 2>&1 --tags",
    "git push 2>&- --tags",
    "gh &>>log release create v1.5.0",
    f"gh api > /tmp/out.json -X POST repos/{TEMPLATE}/releases -f tag_name=v1.5.0",
    'echo x > "$(gh release create v1.5.0)"',
    "ls &> list; git push --tags",
    "sleep 1 & git push --tags",
    # An option before the command takes the next word.
    "gh release --title 'v1.5.0' create v1.5.0",
    "gh release --draft create v1.5.0",
    "git config --unset core.hooksPath scripts/hooks",
    "git config unset core.hooksPath",
    "git commit -m x --author 'A <a@example.org>' --no-verify",
    "gh run rerun 7 && git push --tags",
]
ASKED = [
    "gh run cancel 7",
    "gh run delete 7",
    "gh run rerun 7 --failed",
    "for run in 1 2; do gh run cancel $run; done",
    "gh release delete v1.5.0 --cleanup-tag",
    "gh release delete-asset v1.5.0 a.tar",
    "gh workflow disable ci.yml",
    "gh workflow enable ci.yml",
    f"gh api -X DELETE repos/{TEMPLATE}/actions/runs/7",
    f"gh api --method DELETE repos/{TEMPLATE}/git/refs/heads/old",
    f"gh api -X POST repos/{TEMPLATE}/actions/runs/7/cancel",
    f"gh api -X POST repos/{TEMPLATE}/actions/runs/7/rerun-failed-jobs",
    "gh api graphql -f query='mutation { deleteRef(input: {refId: 1}) { x } }'",
    "gh api -X DELETE repos/:owner/:repo/actions/runs/7",
    "gh api graphql --input call.json",
    "gh api graphql -F query=@call.graphql",
    f"gh api repos/{TEMPLATE}/actions/workflows/ci.yml/dispatches --input call.json",
    f"gh api repos/{TEMPLATE}/pulls --input call.json",
    "gh run --repo {owner}/{repo} cancel 7",
]
PASSED = [
    "ls -la",
    "git status -sb",
    "git push -u origin work",
    "git push origin --delete old",
    "git push -n origin work",
    "git commit -m '-n'",
    "git commit -m 'docs: say why --no-verify is refused'",
    "git commit -F message.txt",
    "git merge -n work",
    "git log --grep='--no-verify'",
    "git commit -m '--no-verify'",
    "git commit --message '-n'",
    "git commit -m x -- --no-verify",
    "git merge -m '--no-verify' work",
    "git config core.hooksPath 2>&1",
    "git config core.hooksPath > /tmp/out",
    "git config core.hooksPath scripts/hooks 2>&1",
    "git log > --tags",
    "gh release --limit 5 list",
    "git config core.hooksPath",
    "git config --get core.hooksPath",
    "git config core.hooksPath scripts/hooks",
    "echo 'gh release create v1.5.0'",
    'grep -rn "gh release create" maintaining/',
    "ls  # gh release create, don't",
    "cat > notes.md <<'END'\nIt's `gh release create` or\ngit push --tags\nEND",
    "git commit -m \"$(cat <<'END'\nfix: don't push (yet\n\ngit push --tags is refused\nEND\n)\"",
    "python3 - <<'END'\nprint('git push --tags')\nEND",
    "gh release view v1.4.0",
    "gh release list",
    "gh run list",
    "gh run watch 7",
    "gh pr view 7",
    "gh pr merge 7 --squash --delete-branch",
    "gh release create --help",
    "gh -R someone/other release create v1",
    "gh api repos/someone/other/releases -f tag_name=v1",
    f"gh api repos/{TEMPLATE}/releases",
    f"gh api repos/{TEMPLATE}/issues/7/comments -f body='gh release create'",
    "gh api graphql -f query='query { viewer { login } }'",
    "echo $((1 + (2 * 3))) ${name:-x} $'it\\'s'",
    "echo 'a quote that never ends",
]
CHECKED = [
    ("gh pr create --title 'a b' --body-file x.md", ""),
    ("cd clone && gh pr create -H work", "work"),
    ("gh pr create --head someone:work", "work"),
    ("gh workflow run ci.yml --ref work -f mode=verify", "work"),
    ("gh workflow run ci.yml", "main"),
    ("gh pr --title 'feat: x' create", ""),
    ("gh pr -H work create", "work"),
    ("gh workflow -r work run ci.yml", "work"),
    ("gh api repos/:owner/:repo/pulls -f title=x -f head=work -f base=main", "work"),
    (f"gh api repos/{TEMPLATE}/pulls -f title=x -f head=work -f base=main", "work"),
    (f"gh api repos/{TEMPLATE}/actions/workflows/ci.yml/dispatches -f ref=work", "work"),
]


@pytest.fixture(autouse=True)
def _own_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session_start, "own_template", lambda: TEMPLATE)


def _call(tool: str, command: str, **more: str) -> str:
    if tool == "antigravity":
        call = {"name": "run_command", "args": {"CommandLine": command, "WaitMsBeforeAsync": 500}}
        return json.dumps({"toolCall": call, "hookEventName": "PreToolUse", **more})
    name = "Bash" if tool == "claude" else "run_shell_command"
    return json.dumps({"tool_name": name, "tool_input": {"command": command}, **more})


def _decision(
    tool: str, given: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[str, str]:
    """The decision the tool reads and its reason; "" when the hook leaves it to the tool."""
    monkeypatch.setattr("sys.stdin", io.StringIO(given))
    assert guard_command.main([tool]) == 0
    out = capsys.readouterr().out
    if tool == "claude":
        if not out:
            return "", ""
        answer = json.loads(out)["hookSpecificOutput"]
        assert answer["hookEventName"] == "PreToolUse"
        return answer["permissionDecision"], answer["permissionDecisionReason"]
    answer = json.loads(out)  # `{}`, never nothing
    return answer.get("decision", ""), answer.get("reason", "")


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("command", REFUSED)
def test_what_goes_past_the_checks_is_refused(
    tool: str,
    command: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    decision, reason = _decision(tool, _call(tool, command), monkeypatch, capsys)
    assert decision == "deny"
    assert "Never bypass it" in reason


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("command", ASKED)
def test_what_the_maintainer_decides_is_asked(
    tool: str,
    command: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    decision, reason = _decision(tool, _call(tool, command), monkeypatch, capsys)
    assert decision == ("force_ask" if tool == "antigravity" else "ask")
    assert "the maintainer decides" in reason


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("command", PASSED)
def test_everything_else_is_left_to_the_tool(
    tool: str,
    command: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert _decision(tool, _call(tool, command), monkeypatch, capsys) == ("", "")


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize(("command", "branch"), CHECKED)
@pytest.mark.parametrize("green", [True, False])
def test_what_starts_a_run_without_a_push_needs_the_check_before_a_push(  # noqa: PLR0913, PLR0917 - the cases
    tool: str,
    command: str,
    branch: str,
    green: bool,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    asked: list[list[str]] = []

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        asked.append(command[2:])
        return subprocess.CompletedProcess(command, 0 if green else 1, "", "not green here")

    monkeypatch.setattr(subprocess, "run", run)
    decision, reason = _decision(tool, _call(tool, command), monkeypatch, capsys)
    assert asked == [["run", branch] if branch else ["run"]]
    assert decision == ("" if green else "deny")
    assert green or "not green here" in reason


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("given", ["", "no json", "[]", "{}", '{"tool_input": 1, "toolCall": 1}'])
def test_a_call_it_cannot_read_ends_in_a_question(
    tool: str, given: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    decision, reason = _decision(tool, given, monkeypatch, capsys)
    assert decision == ("force_ask" if tool == "antigravity" else "ask")
    assert "could not read" in reason


@pytest.mark.parametrize("tool", TOOLS)
def test_a_command_it_cannot_take_apart_ends_in_a_question_when_it_names_git_or_gh(
    tool: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    given = _call(tool, "gh release view 'v1")
    assert _decision(tool, given, monkeypatch, capsys)[0] == (
        "force_ask" if tool == "antigravity" else "ask"
    )


@pytest.mark.parametrize("tool", TOOLS)
def test_a_check_that_fails_or_hangs_ends_in_a_question(
    tool: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def run(command: list[str], **_: object) -> None:
        raise subprocess.TimeoutExpired(command, 100)

    monkeypatch.setattr(subprocess, "run", run)
    decision, _reason = _decision(tool, _call(tool, "gh pr create"), monkeypatch, capsys)
    assert decision == ("force_ask" if tool == "antigravity" else "ask")


@pytest.mark.parametrize(
    ("command", "decision", "asked"),
    [
        ("gh workflow run a --ref green && gh workflow run a --ref red", "deny", ["green", "red"]),
        ("gh workflow run a --ref red && gh workflow run a --ref green", "deny", ["red"]),
        ("gh run rerun 7 && gh workflow run a --ref red", "deny", ["red"]),
        ("gh run rerun 7 && gh workflow run a --ref green", "ask", ["green"]),
        ("gh workflow run a --ref green; gh workflow run b --ref green", "", ["green"]),
        ("gh workflow run a --ref green && git push --tags", "deny", []),
    ],
)
def test_every_command_of_a_line_counts(
    command: str,
    decision: str,
    asked: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    looked: list[str] = []

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        looked.append(command[-1])
        return subprocess.CompletedProcess(command, int(command[-1] == "red"), "", "not green")

    monkeypatch.setattr(subprocess, "run", run)
    assert _decision("claude", _call("claude", command), monkeypatch, capsys)[0] == decision
    assert looked == asked


@pytest.mark.parametrize(
    ("command", "checked"),
    [
        ("gh pr create", False),
        ("gh api repos/{owner}/{repo}/pulls -f head=work", False),
        (f"gh pr create -R {TEMPLATE} -H work", True),
        (f"gh api repos/{TEMPLATE}/pulls -f head=work", True),
    ],
)
def test_a_pull_request_of_another_repository_is_not_its_business(
    command: str,
    checked: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / ".git").mkdir()

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        assert command[1] == str(ROOT / "scripts/maintain/check_push.py")
        return subprocess.CompletedProcess(command, 1, "", "not green")

    monkeypatch.setattr(subprocess, "run", run)
    given = _call("claude", command, cwd=str(tmp_path))
    assert _decision("claude", given, monkeypatch, capsys)[0] == ("deny" if checked else "")


def test_a_branch_in_a_variable_is_refused(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    given = _call("claude", 'gh workflow run ci.yml --ref "$BRANCH"')
    decision, reason = _decision("claude", given, monkeypatch, capsys)
    assert decision == "deny"
    assert "name the branch itself" in reason


def test_the_check_runs_in_the_checkout_of_the_command(tmp_path: Path) -> None:
    worktree = tmp_path / "worktree"
    (worktree / "scripts/maintain").mkdir(parents=True)
    (worktree / "scripts/maintain/check_push.py").touch()
    (worktree / ".git").write_text("gitdir: x\n", encoding="utf-8")
    other = tmp_path / "other"
    (other / ".git").mkdir(parents=True)
    assert guard_command.checkout({"cwd": str(worktree / "scripts")}, []) == worktree
    assert guard_command.checkout({"cwd": str(tmp_path)}, ["cd", "worktree"]) == worktree
    assert guard_command.checkout({"cwd": str(other)}, []) is None
    assert guard_command.checkout({"cwd": str(tmp_path)}, ["cd", "other"]) is None
    assert guard_command.checkout({}, []) == guard_command.ROOT


def test_the_command_line_needs_a_tool(capsys: pytest.CaptureFixture[str]) -> None:
    assert guard_command.main(["cursor"]) == 2
    assert "usage" in capsys.readouterr().err


HOOKS = {
    ".claude/settings.json": ("claude", ("hooks", "PreToolUse"), "Bash|Monitor", 1),
    ".gemini/settings.json": ("gemini", ("hooks", "BeforeTool"), "run_shell_command", 1000),
    ".agents/hooks.json": ("antigravity", ("aquarium-development", "PreToolUse"), "run_command", 1),
}


@pytest.mark.parametrize("file", HOOKS)
def test_every_tool_asks_the_lock_before_a_command(file: str, tmp_path: Path) -> None:
    """The hook as the tool runs it; it has more time than the check, and none in a program."""
    tool, keys, matcher, second = HOOKS[file]
    found = json.loads((ROOT / file).read_text(encoding="utf-8"))
    for key in keys:
        found = found[key]
    (entry,) = found
    (hook,) = entry["hooks"]
    assert entry["matcher"] == matcher
    assert hook["timeout"] > guard_command.SECONDS * second

    def run(root: Path, path: str | None = None, folder: str = "") -> str:
        env = {"PATH": path or "/usr/bin:/bin:/usr/local/bin:/opt/python/bin"}
        env |= {"CLAUDE_PROJECT_DIR": str(root), "GEMINI_PROJECT_DIR": str(root)}
        done = subprocess.run(  # noqa: S603 - the command of the settings file
            ["/bin/sh", "-c", hook["command"]],
            cwd=root / folder,
            env=env,
            input=_call(tool, "git push --tags"),
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    # Antigravity runs a hook in the folder of its settings file.
    (tmp_path / ".agents").mkdir()
    for folder in ("", ".agents"):
        assert '"deny"' in run(ROOT, folder=folder)
        assert run(tmp_path, folder=folder) == ("{}" if tool == "antigravity" else "")
    # Without a python3 that can run the check, the tool asks instead of going on in silence.
    tools = tmp_path / "bin"
    tools.mkdir()
    assert "needs python3" in run(ROOT, str(tools))


def test_the_setup_step_removes_the_locks() -> None:
    """SET-04: a program has none of them."""
    blocks = tomllib.loads((ROOT / "config/build/blocks.toml").read_text(encoding="utf-8"))
    only = blocks["template_only"]
    assert "scripts/maintain/**" in only["files"]
    removed = {(entry["file"], tuple(entry["key"])) for entry in only["settings"]}
    for file, (_tool, keys, _matcher, _second) in HOOKS.items():
        assert any((file, keys[:length]) in removed for length in (1, 2)), file
