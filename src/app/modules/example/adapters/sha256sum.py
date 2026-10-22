"""Adapter: checksums from the program `sha256sum` of the image, through the tool runner (SEC-02).

The tool adapter of the template (ARC-08): the argument list with `--` before the path, the
output parsed and checked; calling, timeout and errors are the runner's.
"""

import string
from pathlib import Path

from app.kernel.errors import AdapterError
from app.platform.tools import ToolRunner

SHA256SUM = Path("/usr/bin/sha256sum")
_HEX = frozenset(string.hexdigits.lower())


class Sha256sumTool:
    """Computes checksums with `sha256sum`.

    Args:
        runner: Runs external programs.
        tool: The program's absolute path in the image.
    """

    def __init__(self, runner: ToolRunner, tool: Path = SHA256SUM) -> None:
        self._runner = runner
        self._tool = tool

    def digest(self, path: Path) -> str:
        """Returns the SHA-256 of a file.

        Raises:
            ToolNotFoundError: The program is missing.
            ToolExecutionError: The program failed.
            AdapterError: Its output is not what `sha256sum` writes.
        """
        # Absolute: `sha256sum` reads stdin for a file named `-`, even after `--` (SEC-02).
        result = self._runner.run(self._tool, ["--", path.absolute()], item=str(path))
        return parse_digest(result.stdout)


def parse_digest(output: str) -> str:
    """Returns the checksum from the first line of `sha256sum` output.

    The line is `<digest>  <name>`, or `<digest> *<name>` in binary mode; it starts with a
    backslash when the name was escaped.

    Args:
        output: What the program wrote to stdout.

    Returns:
        The checksum in lowercase hexadecimal.

    Raises:
        AdapterError: The output does not start like that.
    """
    line = output.split("\n", 1)[0].removeprefix("\\")
    digest, separator = line[:64], line[64:66]
    if len(digest) != 64 or not _HEX.issuperset(digest) or separator not in {"  ", " *"}:  # noqa: PLR2004
        raise AdapterError("tool_output_invalid", tool="sha256sum")
    return digest
