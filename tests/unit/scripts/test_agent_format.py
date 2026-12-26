"""Unit tests for scripts/agent_format.py (QUA-03, CTR-11)."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

import agent_format as hook


def _make_repo(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "compose.dev.yaml").write_text("services:\n  dev: {}\n", encoding="utf-8")
    (root / "src").mkdir()
    (root / "src/demo.py").write_text("x = 1\n", encoding="utf-8")
    (root / "frontend/src").mkdir(parents=True)
    (root / "frontend/src/demo.ts").write_text("export const x = 1;\n", encoding="utf-8")
    (root / "docs").mkdir()
    (root / "docs/notes.md").write_text("# Notes\n", encoding="utf-8")
    (root / "playground").mkdir()
    (root / "playground/spike.py").write_text("x = 1\n", encoding="utf-8")
    (root / "frontend/src/api").mkdir(parents=True)
    (root / "frontend/src/api/generated.ts").write_text("export const a = 1;\n", encoding="utf-8")
    return root


def test_extracts_path_per_tool_and_skips_failed_tool_calls() -> None:
    assert hook.extract_edited_path("claude", {"tool_input": {"file_path": "src/a.py"}}) == (
        "src/a.py"
    )
    assert hook.extract_edited_path("gemini", {"tool_input": {"path": "src/a.py"}}) == "src/a.py"
    assert (
        hook.extract_edited_path("antigravity", {"toolCall": {"args": {"Path": "/repo/src/a.py"}}})
        == "/repo/src/a.py"
    )
    assert (
        hook.extract_edited_path(
            "antigravity",
            {"error": "write failed", "toolCall": {"args": {"Path": "/repo/src/a.py"}}},
        )
        is None
    )


def test_skips_outside_missing_ignored_and_non_code_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _make_repo(tmp_path / "repo")
    outside = tmp_path / "outside.py"
    outside.write_text("x = 1\n", encoding="utf-8")
    calls: list[list[str]] = []

    def runner(
        cmd: list[str], _cwd: Path, _env: dict[str, str] | None, _timeout: float
    ) -> hook.CommandResult:
        calls.append(cmd)
        return hook.CommandResult(0, "")

    for payload in (
        "",
        "not-json",
        json.dumps({"tool_input": {}}),
        json.dumps({"tool_input": {"file_path": str(outside)}}),
        json.dumps({"tool_input": {"file_path": str(repo / "src/missing.py")}}),
        json.dumps({"tool_input": {"file_path": str(repo / "docs/notes.md")}}),
        json.dumps({"tool_input": {"file_path": str(repo / "playground/spike.py")}}),
        json.dumps({"tool_input": {"file_path": str(repo / "frontend/src/api/generated.ts")}}),
    ):
        assert hook.handle_hook("claude", payload, root=repo, runner=runner, environ={}) == 0

    assert calls == []
    assert capsys.readouterr().out == ""

    rc = hook.handle_hook(
        "antigravity",
        json.dumps({"toolCall": {"args": {"Path": str(outside)}}}),
        root=repo,
        runner=runner,
        environ={},
    )
    assert rc == 0
    assert json.loads(capsys.readouterr().out) == {}


def test_runs_ruff_and_biome_directly_inside_dev_container(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _make_repo(tmp_path / "repo")
    seen: list[list[str]] = []

    def runner(
        cmd: list[str], _cwd: Path, _env: dict[str, str] | None, _timeout: float
    ) -> hook.CommandResult:
        seen.append(cmd)
        return hook.CommandResult(0, "")

    env = {"AQUARIUM_DEV_CONTAINER": "1"}
    py_payload = json.dumps({"tool_input": {"file_path": str(repo / "src/demo.py")}})
    ts_payload = json.dumps({"tool_input": {"file_path": str(repo / "frontend/src/demo.ts")}})

    assert hook.handle_hook("claude", py_payload, root=repo, runner=runner, environ=env) == 0
    assert hook.handle_hook("gemini", ts_payload, root=repo, runner=runner, environ=env) == 0

    assert seen[0][0] == "sh"
    assert seen[0][-2:] == ["src/demo.py", "F401,F841"]
    assert "ruff format --force-exclude" in seen[0][2]
    # An import or a variable the next edit may use is reported, never removed.
    assert 'ruff check --force-exclude --fix --unfixable "$2" "$1"' in seen[0][2]
    assert seen[1][:3] == ["biome", "check", "--write"]
    assert seen[1][-1] == "frontend/src/demo.ts"
    assert capsys.readouterr() == ("", "")


def test_reports_remaining_findings_in_each_tool_format(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _make_repo(tmp_path / "repo")

    def failing(
        _cmd: list[str], _cwd: Path, _env: dict[str, str] | None, _timeout: float
    ) -> hook.CommandResult:
        return hook.CommandResult(1, "src/demo.py:1:1: F401 unused import")

    env = {"AQUARIUM_DEV_CONTAINER": "1"}

    for tool in ("claude", "gemini"):
        payload = json.dumps({"tool_input": {"file_path": str(repo / "src/demo.py")}})
        rc = hook.handle_hook(tool, payload, root=repo, runner=failing, environ=env)
        captured = capsys.readouterr()
        assert rc == 2
        assert captured.out == ""
        assert "F401 unused import" in captured.err

    agy_payload = json.dumps({"toolCall": {"args": {"Path": str(repo / "src/demo.py")}}})
    rc = hook.handle_hook("antigravity", agy_payload, root=repo, runner=failing, environ=env)
    captured = capsys.readouterr()
    assert rc == 0
    body = json.loads(captured.out)
    assert "Edit succeeded" in body["overwriteResult"]
    assert "F401 unused import" in body["overwriteResult"]


def test_host_runs_through_existing_dev_image_without_building(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _make_repo(tmp_path / "repo")
    monkeypatch.setattr(
        shutil, "which", lambda name: "/usr/bin/docker" if name == "docker" else None
    )
    seen: list[list[str]] = []

    def runner(
        cmd: list[str], _cwd: Path, _env: dict[str, str] | None, _timeout: float
    ) -> hook.CommandResult:
        seen.append(cmd)
        if cmd[:2] == ["docker", "compose"] and "config" in cmd:
            return hook.CommandResult(0, "demo-dev:latest\n")
        return hook.CommandResult(0, "")

    payload = json.dumps({"tool_input": {"file_path": "src/demo.py"}})
    assert hook.handle_hook("claude", payload, root=repo, runner=runner, environ={}) == 0

    assert seen[0] == ["docker", "compose", "-f", "compose.dev.yaml", "config", "--images", "dev"]
    assert seen[1] == ["docker", "image", "inspect", "demo-dev:latest"]
    assert seen[2][:7] == ["docker", "compose", "-f", "compose.dev.yaml", "run", "--rm", "-T"]
    assert seen[2][7:10] == ["--name", f"agent-format-{os.getpid()}", "dev"]
    assert not any("build" in part for cmd in seen for part in cmd)
    assert (repo / ".secrets").is_dir()
    assert stat.S_IMODE((repo / ".secrets").stat().st_mode) == 0o700


def test_host_skips_silently_when_docker_or_dev_image_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _make_repo(tmp_path / "repo")
    payload = json.dumps({"toolCall": {"args": {"Path": str(repo / "src/demo.py")}}})

    monkeypatch.setattr(shutil, "which", lambda _name: None)
    assert hook.handle_hook("antigravity", payload, root=repo, environ={}) == 0
    assert json.loads(capsys.readouterr().out) == {}

    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/docker")
    seen: list[list[str]] = []

    def missing_image(
        cmd: list[str], _cwd: Path, _env: dict[str, str] | None, _timeout: float
    ) -> hook.CommandResult:
        seen.append(cmd)
        if "config" in cmd:
            return hook.CommandResult(0, "demo-dev:latest\n")
        return hook.CommandResult(1, "No such image")

    assert hook.handle_hook("claude", payload, root=repo, runner=missing_image, environ={}) == 0
    # Repeat with a Claude payload to verify missing dev image skips before docker compose run.
    claude_payload = json.dumps({"tool_input": {"file_path": str(repo / "src/demo.py")}})
    assert (
        hook.handle_hook("claude", claude_payload, root=repo, runner=missing_image, environ={}) == 0
    )
    assert len(seen) == 2
    assert not any("run" in cmd for cmd in seen)


class _Clock:
    """A clock the fake runners move on."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.mark.parametrize(
    ("slow", "removed"),
    [
        ("config", False),  # Docker does not answer the question for the dev image
        ("inspect", False),
        ("run", True),  # the container outlives the time: it is removed
    ],
)
def test_the_hook_ends_within_its_deadline_and_removes_a_late_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, slow: str, removed: bool
) -> None:
    """CTR-11: never past the tools' limit of 30 seconds; no container stays behind."""
    repo = _make_repo(tmp_path / "repo")
    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/docker")
    clock = _Clock()
    calls: list[tuple[list[str], float]] = []

    def runner(
        cmd: list[str], _cwd: Path, _env: dict[str, str] | None, timeout: float
    ) -> hook.CommandResult:
        calls.append((cmd, timeout))
        step = "run" if "run" in cmd else "config" if "config" in cmd else "inspect"
        if cmd[:2] == ["docker", "rm"]:
            return hook.CommandResult(0, "")
        if step == slow:
            clock.now += timeout
            return hook.CommandResult(0, "", timed_out=True)
        clock.now += 1
        return hook.CommandResult(0, "demo-dev:latest\n" if step == "config" else "")

    result = hook.run_check(repo, "src/demo.py", "python", runner=runner, environ={}, clock=clock)

    assert result is None
    assert clock.now - 1000.0 <= hook.DEADLINE_SECONDS
    assert all(0 < timeout <= hook.DEADLINE_SECONDS for _cmd, timeout in calls)
    assert [timeout for cmd, timeout in calls if "config" in cmd or "inspect" in cmd] == [
        hook.PROBE_SECONDS
    ] * len([cmd for cmd, _timeout in calls if "config" in cmd or "inspect" in cmd])
    removal = (["docker", "rm", "-f", f"agent-format-{os.getpid()}"], hook.REMOVE_SECONDS)
    assert (calls[-1] == removal) == removed
    assert removed or not any("run" in cmd for cmd, _timeout in calls)


def test_the_hook_runs_with_the_time_that_is_left_and_skips_when_none_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CTR-11: the run gets what the questions to Docker left of the deadline, at least a moment."""
    repo = _make_repo(tmp_path / "repo")
    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/docker")
    clock = _Clock()
    timeouts: list[float] = []
    probe = 3.0

    def runner(
        cmd: list[str], _cwd: Path, _env: dict[str, str] | None, timeout: float
    ) -> hook.CommandResult:
        timeouts.append(timeout)
        clock.now += probe
        return hook.CommandResult(0, "demo-dev:latest\n" if "config" in cmd else "")

    assert hook.run_check(repo, "src/demo.py", "python", runner=runner, environ={}, clock=clock)
    assert timeouts == [hook.PROBE_SECONDS, hook.PROBE_SECONDS, hook.DEADLINE_SECONDS - 2 * probe]

    probe = hook.DEADLINE_SECONDS / 2
    clock.now, timeouts[:] = 1000.0, []
    assert (
        hook.run_check(repo, "src/demo.py", "python", runner=runner, environ={}, clock=clock)
        is None
    )
    assert len(timeouts) == 2  # no time left for the run


def test_inside_the_dev_container_a_run_out_of_time_is_skipped(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path / "repo")

    def runner(
        _cmd: list[str], _cwd: Path, _env: dict[str, str] | None, timeout: float
    ) -> hook.CommandResult:
        assert hook.DEADLINE_SECONDS - 1 < timeout <= hook.DEADLINE_SECONDS
        return hook.CommandResult(0, "", timed_out=True)

    env = {"AQUARIUM_DEV_CONTAINER": "1"}
    assert hook.run_check(repo, "src/demo.py", "python", runner=runner, environ=env) is None


@pytest.mark.parametrize("inside", [False, True])
def test_a_tool_stopped_out_of_time_leaves_the_file_as_the_agent_wrote_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, inside: bool
) -> None:
    """CTR-11: killed while it wrote the file, a tool would leave it cut short."""
    repo = _make_repo(tmp_path / "repo")
    script = repo / "src" / "demo.py"
    script.write_text("x = [\n    1,\n]\n", encoding="utf-8")
    script.chmod(0o750)
    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/docker")
    removed: list[list[str]] = []

    def runner(
        cmd: list[str], _cwd: Path, _env: dict[str, str] | None, _timeout: float
    ) -> hook.CommandResult:
        if cmd[:2] == ["docker", "rm"]:
            removed.append(cmd)
            return hook.CommandResult(0, "")
        if "config" in cmd or "inspect" in cmd:
            return hook.CommandResult(0, "demo-dev:latest\n" if "config" in cmd else "")
        script.write_bytes(b"x = [")  # the tool's write, cut short
        return hook.CommandResult(0, "", timed_out=True)

    env = {"AQUARIUM_DEV_CONTAINER": "1"} if inside else {}
    assert hook.run_check(repo, "src/demo.py", "python", runner=runner, environ=env) is None

    assert script.read_text(encoding="utf-8") == "x = [\n    1,\n]\n"
    assert stat.S_IMODE(script.stat().st_mode) == 0o750
    assert [path.name for path in script.parent.iterdir()] == ["demo.py"]
    assert bool(removed) != inside


def _runs(pid: int) -> bool:
    """Whether the process runs: neither gone nor a zombie its new parent has yet to collect."""
    try:
        stat_line = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except FileNotFoundError, ProcessLookupError:  # gone, also while it is read
        return False
    return stat_line.rsplit(")", 1)[1].split()[0] != "Z"


def test_a_command_out_of_time_ends_with_every_process_it_started(tmp_path: Path) -> None:
    """CTR-11: what a tool started in the background never writes after the hook ended."""
    started = tmp_path / "started"
    script = f'sleep 60 & echo $! > "{started}"; wait'

    # Time enough for the shell to start its background process under the load of every test at
    # once: with half a second it was sometimes ended before, and nothing was left to look at.
    result = hook._default_runner(["sh", "-c", script], tmp_path, None, 2.0)

    assert result.timed_out
    assert started.is_file(), "the command was ended before it started its background process"
    left = int(started.read_text(encoding="utf-8"))
    end = time.monotonic() + 5
    while _runs(left):
        assert time.monotonic() < end, "the background process still runs"
        time.sleep(0.05)


def _hook_commands() -> dict[str, tuple[str, float]]:
    """The command and the time limit in seconds of each tool's post-edit hook the project keeps."""
    found: dict[str, tuple[str, float]] = {}
    settings = (
        ("claude", ".claude/settings.json", ("hooks", "PostToolUse"), 1),
        ("gemini", ".gemini/settings.json", ("hooks", "AfterTool"), 1000),
        ("antigravity", ".agents/hooks.json", ("aquarium-format", "PostToolUse"), 1),
    )
    for tool, name, keys, per_second in settings:
        path = hook.ROOT / name
        if not path.is_file():
            continue  # the setup step removed the files of a tool the project does not use
        groups = json.loads(path.read_text(encoding="utf-8"))[keys[0]][keys[1]]
        (handler,) = [
            h for group in groups for h in group["hooks"] if "agent_format" in h["command"]
        ]
        found[tool] = (handler["command"], handler["timeout"] / per_second)
    return found


@pytest.mark.texts
def test_each_hook_leaves_the_tool_time_for_the_deadline_and_the_removal() -> None:
    """CTR-11: the tool never ends the hook before it removed a container that ran late."""
    commands = _hook_commands()
    assert "antigravity" in commands
    late = hook.DEADLINE_SECONDS + hook.REAP_SECONDS + hook.REMOVE_SECONDS + hook.REAP_SECONDS
    assert [tool for tool, (_command, limit) in commands.items() if limit < late + 3] == []


@pytest.mark.texts
def test_each_hook_skips_silently_without_a_python3_of_3_9_or_newer(tmp_path: Path) -> None:
    """CTR-01: a python3 on the host is optional; without one the edit stands as it is."""
    old = tmp_path / "old"
    old.mkdir()
    (old / "python3").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")  # 3.8 or older
    (old / "python3").chmod(0o755)
    current = tmp_path / "current"
    current.mkdir()
    (current / "python3").symlink_to(sys.executable)
    env = {"CLAUDE_PROJECT_DIR": str(hook.ROOT), "GEMINI_PROJECT_DIR": str(hook.ROOT)}
    for tool, (command, _limit) in _hook_commands().items():
        for folder in (tmp_path / "none", old, current):
            done = subprocess.run(  # noqa: S603 - the hook's own command in sh, as the tool runs it
                [shutil.which("sh") or "sh", "-c", command],
                cwd=hook.ROOT,
                env={**env, "PATH": str(folder)},
                input="",
                capture_output=True,
                text=True,
                check=False,
            )
            assert (done.returncode, done.stderr) == (0, ""), (tool, folder.name)
            assert done.stdout == ("{}\n" if tool == "antigravity" else ""), (tool, folder.name)
