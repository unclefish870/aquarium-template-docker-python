#!/usr/bin/env python3
"""Post-edit formatting and linting hook for AI agent tools (QUA-03, CTR-11).

    python3 scripts/agent_format.py claude|antigravity|gemini [--root <project>]

Reads the hook payload from standard input, identifies the edited file and runs ruff (for Python)
or Biome (for CSS, JavaScript, JSON and TypeScript) on that single file. Inside the dev container
(`AQUARIUM_DEV_CONTAINER=1`) the tool runs directly; on the host it runs inside the existing dev
image without fetching the toolchain or rebuilding the image, and skips silently when Docker is
unavailable, the dev image has not been built yet or Docker does not answer in time. An import or
a variable not used yet is reported, never removed: the next edit may use it.

All of it ends within DEADLINE_SECONDS, and a container that ran out of time is removed, well
before the tools end the hook (30 seconds in .claude/settings.json, .gemini/settings.json and
.agents/hooks.json, which skip silently without a `python3` of 3.9 or newer). A tool stopped out
of time may have been writing the file: it then gets back what the agent wrote.

Uses only the Python 3.9 standard library so it runs directly with the host's `python3`.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# Any (QUA-02): JSON payloads sent by AI agent hooks have tool-specific schemas. Optional: the alias
# Runner is evaluated at run time, where Python 3.9 knows no `X | None`.
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ("claude", "antigravity", "gemini")
PYTHON_SUFFIXES = frozenset({".py", ".pyi"})
BIOME_SUFFIXES = frozenset({".css", ".js", ".json", ".ts"})
SKIPPED_DIRS = frozenset({".git", "playground", "toolchain", "node_modules", ".venv"})
SKIPPED_PREFIXES = (
    "src/app/entrypoints/web/static/build/",
    "src/app/entrypoints/web/static/vendor/",
)
SKIPPED_FILES = frozenset(
    {
        "docs/openapi.json",
        "frontend/package-lock.json",
        "frontend/src/api/generated.ts",
        "uv.lock",
    }
)
# All the work of one call; then at most REMOVE_SECONDS to remove a container that ran out of time.
DEADLINE_SECONDS = 20
# Each question to Docker before the work: whether the dev image is there.
PROBE_SECONDS = 5
REMOVE_SECONDS = 5
# A command killed out of time and the processes it started end at once; its pipes close with them.
REAP_SECONDS = 1
# Rules whose fix would delete what the agent wrote a moment ago: reported, never fixed here.
UNFIXABLE = "F401,F841"


@dataclass(frozen=True)
class CommandResult:
    """Exit code and combined diagnostic output of one formatting/linting pass."""

    returncode: int
    output: str
    timed_out: bool = False


# A command, its folder, its environment and the seconds it may take.
Runner = Callable[[list[str], Path, Optional[dict[str, str]], float], CommandResult]


def _default_runner(
    cmd: list[str], cwd: Path, env: dict[str, str] | None, timeout: float
) -> CommandResult:
    """Runs `cmd`; out of time, it ends it and every process it started, so none writes later."""
    try:
        process = subprocess.Popen(  # noqa: S603 - fixed tool and compose invocations of this hook
            cmd,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
    except OSError:
        return CommandResult(returncode=0, output="")
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _end_all(process)
        return CommandResult(returncode=0, output="", timed_out=True)
    combined = "\n".join(part.strip() for part in (stdout, stderr) if part.strip())
    return CommandResult(returncode=process.returncode, output=combined)


def _end_all(process: subprocess.Popen[str]) -> None:
    """Kills the process and its group, which it leads (`start_new_session`), and reaps it."""
    killpg = getattr(os, "killpg", None)  # none on Windows: the process alone
    with contextlib.suppress(OSError):  # ended meanwhile
        if killpg is None:
            process.kill()
        else:
            killpg(process.pid, signal.SIGKILL)
    with contextlib.suppress(subprocess.TimeoutExpired):  # held open outside the group
        process.communicate(timeout=REAP_SECONDS)


def _extract_mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def extract_edited_path(tool: str, payload: dict[str, Any]) -> str | None:
    """Extracts the edited file path from a tool's PostToolUse/AfterTool JSON payload."""
    if payload.get("error"):
        return None
    if tool == "antigravity":
        args = _extract_mapping(_extract_mapping(payload.get("toolCall")).get("args"))
        for key in ("Path", "TargetFile", "path", "file_path"):
            raw = args.get(key)
            if isinstance(raw, str) and raw.strip():
                return raw.strip()
        return None
    tool_input = _extract_mapping(payload.get("tool_input"))
    for key in ("file_path", "path"):
        raw = tool_input.get(key)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    return None


def target_relative_path(root: Path, raw_path: str) -> str | None:
    """Resolves `raw_path` relative to `root`, returning `None` if outside or missing."""
    base = root.resolve()
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = base / candidate
    try:
        resolved = candidate.resolve(strict=True)
        rel = resolved.relative_to(base).as_posix()
    except (OSError, ValueError):
        return None
    if not resolved.is_file():
        return None
    return rel


def check_kind(rel: str) -> str | None:
    """Returns `'python'`, `'biome'`, or `None` when `rel` should be skipped."""
    path = Path(rel)
    if any(part in SKIPPED_DIRS for part in path.parts):
        return None
    if rel in SKIPPED_FILES or rel.startswith(SKIPPED_PREFIXES):
        return None
    suffix = path.suffix.lower()
    if suffix in PYTHON_SUFFIXES:
        return "python"
    if suffix in BIOME_SUFFIXES:
        return "biome"
    return None


def _inner_command(kind: str, rel: str) -> list[str]:
    if kind == "python":
        return [
            "sh",
            "-c",
            'ruff format --force-exclude "$1" && '
            'ruff check --force-exclude --fix --unfixable "$2" "$1"',
            "agent_format",
            rel,
            UNFIXABLE,
        ]
    return [
        "biome",
        "check",
        "--write",
        "--colors=off",
        "--no-errors-on-unmatched",
        "--files-ignore-unknown=true",
        rel,
    ]


def _compose_files(root: Path) -> list[str]:
    args = ["-f", "compose.dev.yaml"]
    if (root / "toolchain/images/compose.dev.yaml").is_file():
        args.extend(["-f", "toolchain/images/compose.dev.yaml"])
    return args


class _Deadline:
    """The end of the work of one call, `DEADLINE_SECONDS` after it started."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._end = clock() + DEADLINE_SECONDS

    def left(self, most: float = DEADLINE_SECONDS) -> float:
        """The seconds a command may still take, at most `most`; 0 when the time is up."""
        return max(0.0, min(most, self._end - self._clock()))


def _dev_image_ready(root: Path, runner: Runner, deadline: _Deadline) -> bool:
    if not (root / "compose.dev.yaml").is_file():
        return False
    if shutil.which("docker") is None:
        return False
    config = runner(
        ["docker", "compose", *_compose_files(root), "config", "--images", "dev"],
        root,
        None,
        deadline.left(PROBE_SECONDS),
    )
    image = config.output.splitlines()[0].strip() if config.output else ""
    if config.returncode != 0 or config.timed_out or not image or not deadline.left():
        return False
    inspect = ["docker", "image", "inspect", image]
    inspected = runner(inspect, root, None, deadline.left(PROBE_SECONDS))
    return inspected.returncode == 0 and not inspected.timed_out


def _ensure_secrets_dir(root: Path) -> None:
    secrets = root / ".secrets"
    if not secrets.exists():
        secrets.mkdir(mode=0o700, exist_ok=True)


def run_check(  # noqa: PLR0913 - the file, its kind and the three seams of the tests
    root: Path,
    rel: str,
    kind: str,
    *,
    runner: Runner = _default_runner,
    environ: dict[str, str] | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> CommandResult | None:
    """Runs ruff or Biome on `rel`; `None` when skipped: no dev image, or out of time."""
    env = os.environ if environ is None else environ
    inner = _inner_command(kind, rel)
    deadline = _Deadline(clock)
    edited = _Edited(root / rel)
    if env.get("AQUARIUM_DEV_CONTAINER") == "1":
        result = runner(inner, root, None, deadline.left())
        if result.timed_out:
            edited.restore()
            return None
        return result
    if not _dev_image_ready(root, runner, deadline) or not deadline.left():
        return None
    _ensure_secrets_dir(root)
    host_env = dict(env)
    if hasattr(os, "getuid"):
        host_env["AQUARIUM_UID"] = str(os.getuid())
        host_env["AQUARIUM_GID"] = str(os.getgid())
    # A name of its own, so that a run that outlives its time can be removed: `--rm` is the
    # client's, which the timeout ends.
    name = f"agent-format-{os.getpid()}"
    files = _compose_files(root)
    cmd = ["docker", "compose", *files, "run", "--rm", "-T", "--name", name, "dev", *inner]
    result = runner(cmd, root, host_env, deadline.left())
    if result.timed_out:
        runner(["docker", "rm", "-f", name], root, None, REMOVE_SECONDS)
        edited.restore()
        return None
    return result


class _Edited:
    """The file as the agent wrote it, before the tools run on it."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._content: bytes | None = None
        self._mode = 0o644
        with contextlib.suppress(OSError):  # unreadable: the tools cannot change it either
            self._content = path.read_bytes()
            self._mode = path.stat().st_mode & 0o7777

    def restore(self) -> None:
        """Puts back what the agent wrote, unless the file still holds it.

        A tool stopped out of time may have left it half written. A folder that cannot be written
        keeps what is there.
        """
        if self._content is None:
            return
        with contextlib.suppress(OSError):  # gone or unreadable: written anew
            if self._path.read_bytes() == self._content:
                return
        part = self._path.with_name(f".{self._path.name}.agent-format")
        try:
            part.write_bytes(self._content)
            part.chmod(self._mode)
            part.replace(self._path)
        except OSError:
            with contextlib.suppress(OSError):
                part.unlink()


def _parse_payload(raw: str) -> dict[str, Any]:
    if not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _emit_skip(tool: str) -> int:
    if tool == "antigravity":
        sys.stdout.write("{}\n")
    return 0


def _emit_findings(tool: str, rel: str, output: str) -> int:
    message = f"Post-edit check found remaining issues in {rel}:\n{output}".strip()
    if tool == "antigravity":
        notice = (
            f"Edit succeeded, but the post-edit hook found remaining issues in {rel}:\n{output}"
        )
        sys.stdout.write(json.dumps({"overwriteResult": notice.strip()}) + "\n")
        return 0
    sys.stderr.write(message + "\n")
    return 2


def handle_hook(
    tool: str,
    raw_stdin: str,
    *,
    root: Path = ROOT,
    runner: Runner = _default_runner,
    environ: dict[str, str] | None = None,
) -> int:
    """Processes one hook invocation and returns the tool-appropriate exit code."""
    payload = _parse_payload(raw_stdin)
    raw_path = extract_edited_path(tool, payload)
    if raw_path is None:
        return _emit_skip(tool)
    rel = target_relative_path(root, raw_path)
    if rel is None:
        return _emit_skip(tool)
    kind = check_kind(rel)
    if kind is None:
        return _emit_skip(tool)
    result = run_check(root, rel, kind, runner=runner, environ=environ)
    if result is None or result.returncode == 0:
        return _emit_skip(tool)
    return _emit_findings(tool, rel, result.output)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `scripts/agent_format.py`."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("tool", choices=TOOLS, help="AI tool invoking this hook")
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    args = parser.parse_args(argv)
    return handle_hook(args.tool, sys.stdin.read(), root=args.root)


if __name__ == "__main__":
    raise SystemExit(main())
