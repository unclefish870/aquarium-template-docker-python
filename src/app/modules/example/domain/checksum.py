"""Checksum files as `sha256sum` writes and checks them, for the example job `run checksum`."""

from pathlib import Path

SUFFIX = ".sha256"


def sidecar_of(path: Path) -> Path:
    """Returns the checksum file next to a file: `photo.jpg` → `photo.jpg.sha256`."""
    return path.with_name(path.name + SUFFIX)


def is_sidecar(path: Path) -> bool:
    """Tells whether a file is a checksum file itself, which gets none of its own."""
    return path.name.endswith(SUFFIX)


def checksum_line(digest: str, name: str) -> str:
    """Returns one line in the format of `sha256sum`, so that `sha256sum -c` can check the file.

    A name with a backslash or a line break is escaped and the line starts with a backslash, as
    GNU coreutils does it.

    Args:
        digest: The SHA-256 in lowercase hexadecimal.
        name: The file name, without folder: the checksum file lies next to the file.

    Returns:
        The line, with its line break.
    """
    if not any(char in name for char in "\\\n\r"):
        return f"{digest}  {name}\n"
    escaped = name.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")
    return f"\\{digest}  {escaped}\n"
