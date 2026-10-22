"""Calling external programs (SEC-02, LIC-03), building block `tool-adapter`.

The canonical pattern (ARC-08): an adapter of a business module builds the argument list and parses
the output; this runner calls the program by its absolute path, with a timeout, without a shell and
with a clean environment, and turns every failure into `ToolNotFoundError` or `ToolExecutionError`.
"""

import logging
import os
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.kernel.errors import ToolExecutionError, ToolNotFoundError
from app.kernel.events import Event

logger = logging.getLogger(__name__)

# The stderr of a failed tool in its message and in the log (LOG-06).
STDERR_LIMIT = 500
# What a tool sees of the environment: no secret that the program read from a variable (SEC-05).
_ENVIRONMENT = ("TZ",)


@dataclass(frozen=True, slots=True)
class ToolResult:
    """The output of a tool that succeeded."""

    stdout: str
    stderr: str


class ToolRunner:
    """Runs external programs.

    Args:
        timeout: Seconds after which a tool is stopped (`tools.timeout_seconds`).
        environ: The process environment; only `TZ` is passed on.
    """

    def __init__(self, timeout: float, environ: Mapping[str, str] | None = None) -> None:
        self._timeout = timeout
        environ = os.environ if environ is None else environ
        self._environment = {
            "PATH": "/usr/bin:/bin",
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "HOME": "/tmp",  # noqa: S108 - the container's tmpfs, the only writable home
            **{name: environ[name] for name in _ENVIRONMENT if name in environ},
        }

    def run(
        self,
        tool: Path,
        arguments: Sequence[str | Path],
        *,
        item: str | None = None,
        timeout: float | None = None,
    ) -> ToolResult:
        """Runs a tool and returns its output.

        Args:
            tool: The tool's absolute path inside the image, never a name looked up in `PATH`.
            arguments: The arguments; file paths after `--` or as absolute paths.
            item: What the tool works on, for the `tool_failed` event, for example a file.
            timeout: Seconds for this call, if it differs from the default.

        Returns:
            stdout and stderr, decoded as UTF-8; invalid bytes are replaced.

        Raises:
            ToolNotFoundError: The path is not absolute, or no executable file is there.
            ToolExecutionError: The tool failed, could not start or ran longer than the timeout.
        """
        if not tool.is_absolute() or not os.access(tool, os.X_OK) or tool.is_dir():
            raise ToolNotFoundError("tool_not_found", tool=str(tool))
        command = [str(tool), *map(str, arguments)]
        seconds = self._timeout if timeout is None else timeout
        try:
            completed = subprocess.run(  # noqa: S603 - argument list, absolute path, no shell
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=seconds,
                check=False,
                env=self._environment,
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as error:
            stderr = _text(error.stderr)
            self._failed(tool, None, stderr, item)
            raise ToolExecutionError(
                "tool_timeout", returncode=-1, stderr=stderr, tool=tool.name, seconds=seconds
            ) from error
        except OSError as error:
            self._failed(tool, None, str(error), item)
            raise ToolExecutionError(
                "tool_failed", returncode=-1, stderr=str(error), tool=tool.name
            ) from error
        if completed.returncode != 0:
            stderr = completed.stderr[:STDERR_LIMIT]
            self._failed(tool, completed.returncode, stderr, item)
            raise ToolExecutionError(
                "tool_failed", returncode=completed.returncode, stderr=stderr, tool=tool.name
            )
        return ToolResult(completed.stdout, completed.stderr)

    @staticmethod
    def _failed(tool: Path, returncode: int | None, stderr: str, item: str | None) -> None:
        logger.warning(
            Event.TOOL_FAILED,
            extra={
                "tool": str(tool),
                "returncode": returncode,
                "stderr": stderr[:STDERR_LIMIT],
                "item": item,
            },
        )


def _text(output: bytes | str | None) -> str:
    if output is None:
        return ""
    if isinstance(output, bytes):
        return output.decode("utf-8", "replace")[:STDERR_LIMIT]
    return output[:STDERR_LIMIT]
