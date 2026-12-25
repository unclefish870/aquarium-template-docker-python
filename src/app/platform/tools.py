"""Calling external programs (SEC-02, LIC-03): the one way a program reaches a tool.

The canonical pattern (ARC-08): an adapter of a business module builds the argument list and parses
the output; this runner calls the program by its absolute path, with a timeout, without a shell and
with a clean environment, and turns every failure into `ToolNotFoundError` or `ToolExecutionError`.
A tool that reaches outside the container, such as one that copies over the network, may fail for a
moment: its adapter asks for more `attempts`, and the runner tries it again with growing pauses
(stamina). A local tool fails the same way again and runs once.

Every wrapper also describes its tool for the tool directory (DAT-07): its name, its path, and what
the tool says about itself (`ToolFacts`). `measure` turns that into the entry of the directory at
the start of the program, and keeps the expensive part, asking the tool and hashing its file, in
the kept results under a key of the file as it is (DAT-18): a start measures only tools that
changed.
"""

import hashlib
import logging
import os
import stat
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from app.kernel.errors import AdapterError, ToolExecutionError, ToolNotFoundError
from app.kernel.events import Event
from app.platform import retries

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
        attempts: int = 1,
    ) -> ToolResult:
        """Runs a tool and returns its output.

        Args:
            tool: The tool's absolute path inside the image, never a name looked up in `PATH`.
            arguments: The arguments; file paths after `--` or as absolute paths.
            item: What the tool works on, for the `tool_failed` event, for example a file.
            timeout: Seconds for this call, if it differs from the default.
            attempts: How often the tool runs before its failure counts: more only for a tool
                that reaches outside the container and may fail for a moment, and only for an
                operation that is safe to repeat. Each failed try is logged (`tool_failed`).

        Returns:
            stdout and stderr, decoded as UTF-8; invalid bytes are replaced.

        Raises:
            ToolNotFoundError: The path is not absolute, or no executable file is there.
            ToolExecutionError: The tool failed, could not start or ran longer than the timeout,
                on every try.
        """
        result: ToolResult | None = None
        for attempt in retries.retry_context(
            on=ToolExecutionError, attempts=max(attempts, 1), timeout=None
        ):
            with attempt:
                result = self._once(tool, arguments, item, timeout)
        if result is None:  # stamina ran no try at all
            raise ToolExecutionError("tool_failed", returncode=-1, stderr="", tool=tool.name)
        return result

    def _once(
        self,
        tool: Path,
        arguments: Sequence[str | Path],
        item: str | None,
        timeout: float | None,
    ) -> ToolResult:
        """One run of the tool; see `run`."""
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


@dataclass(frozen=True, slots=True)
class ToolFacts:
    """What a wrapper found out by asking its tool, for the tool directory (DAT-07).

    Attributes:
        version: The version as the tool names it.
        capabilities: What this build of the tool can do, in the wrapper's own words, for example
            the formats it reads; empty when the wrapper tells none apart.
        fits: Whether the wrapper can work with this tool; `False` for example for a version
            below the one it needs. No job that needs the tool starts then.
    """

    version: str
    capabilities: tuple[str, ...] = ()
    fits: bool = True


class ToolWrapper(Protocol):
    """What every wrapper tells about its tool; matched by shape (SEC-02)."""

    @property
    def name(self) -> str:
        """The tool's name in the tool directory, for example `sha256sum`."""
        ...

    @property
    def path(self) -> Path:
        """The tool's absolute path inside the image."""
        ...

    def facts(self) -> ToolFacts:
        """Asks the tool for its version and what it can do.

        Raises:
            AdapterError: The tool failed, or its answer is not what the wrapper expects.
        """
        ...


class FactsCache(Protocol):
    """Where measured facts are kept between starts: the kept results (platform/results.py)."""

    def get(self, key: str) -> object | None:
        """The value under `key`, `None` without one."""
        ...

    def set(self, key: str, value: object) -> None:
        """Stores a value JSON can hold."""
        ...


@dataclass(frozen=True, slots=True)
class MeasuredTool:
    """A tool as the start of the program found it.

    Attributes:
        name: The tool's name.
        path: Where the wrapper expects it.
        state: `ok`; `missing` without an executable file at the path; `failed` when the tool
            could not be asked; `unfit` when the wrapper cannot work with what it found.
        version: The version the tool named; `None` unless it could be asked.
        sha256: The SHA-256 of the program file; `None` unless it could be read.
        capabilities: What the tool can do, sorted.
    """

    name: str
    path: Path
    state: Literal["ok", "missing", "failed", "unfit"]
    version: str | None = None
    sha256: str | None = None
    capabilities: tuple[str, ...] = ()


def measure(wrapper: ToolWrapper, cache: FactsCache | None = None) -> MeasuredTool:
    """Describes the tool of a wrapper as it is now; never raises for a tool that is not usable.

    Asking the tool and hashing its file are skipped when the cache holds both for this very
    file: same path, size, modification time and inode. Only a tool that could be asked is
    cached, so that the next start asks a failed one again.

    Args:
        wrapper: The wrapper of the tool.
        cache: The kept results; `None` measures every time.

    Returns:
        The entry for the tool directory.
    """
    name, path = wrapper.name, wrapper.path
    try:
        found = path.stat() if path.is_absolute() else None
    except OSError:
        found = None
    if found is None or not stat.S_ISREG(found.st_mode) or not os.access(path, os.X_OK):
        return MeasuredTool(name, path, "missing")
    key = f"tool:{name}:{path}:{found.st_size}:{found.st_mtime_ns}:{found.st_ino}"
    kept = _kept(None if cache is None else cache.get(key))
    if kept is None:
        try:
            with path.open("rb") as file:
                digest = hashlib.file_digest(file, "sha256").hexdigest()
        except OSError:
            return MeasuredTool(name, path, "failed")
        try:
            facts = wrapper.facts()
        except AdapterError:  # the runner logged `tool_failed` already
            return MeasuredTool(name, path, "failed", sha256=digest)
        kept = digest, ToolFacts(facts.version, tuple(sorted(facts.capabilities)), facts.fits)
        if cache is not None:
            cache.set(
                key,
                {
                    "sha256": digest,
                    "version": facts.version,
                    "capabilities": list(kept[1].capabilities),
                    "fits": facts.fits,
                },
            )
    digest, facts = kept
    state: Literal["ok", "unfit"] = "ok" if facts.fits else "unfit"
    return MeasuredTool(name, path, state, facts.version, digest, facts.capabilities)


def _kept(value: object) -> tuple[str, ToolFacts] | None:
    """The cached measurement, `None` for no entry or one of another form (DAT-18)."""
    if not isinstance(value, dict):
        return None
    digest, version = value.get("sha256"), value.get("version")
    capabilities, fits = value.get("capabilities"), value.get("fits")
    if not (isinstance(digest, str) and isinstance(version, str) and isinstance(fits, bool)):
        return None
    if not isinstance(capabilities, list) or not all(isinstance(c, str) for c in capabilities):
        return None
    return digest, ToolFacts(version, tuple(capabilities), fits)
