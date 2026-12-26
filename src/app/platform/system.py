"""Facts about the program and the machine: name, version, banner, free space, writable folders."""

import functools
import importlib.metadata
import importlib.resources
import platform
import re
import shutil
import tempfile
from pathlib import Path

from app.kernel.errors import ConfigError
from app.kernel.program import ComponentNotice, ProgramInfo, Standards
from app.platform.documents import Documents, DocumentsError
from app.platform.files import read_toml

# The files next to a SQLite database, counted with it (`part_sizes`).
_COMPANION = re.compile(r"-(wal|shm|mw[.\w]*)$")


def read_program_info(pyproject: Path, targets: Path | None = None) -> ProgramInfo:
    """Reads name, version, description, repository and license of pyproject.toml (PRI-13, SET-10).

    Args:
        pyproject: The file pyproject.toml.
        targets: config/build/targets.toml, whose `[standards]` names the Aquarium template
            (REL-12); without it, or when it is missing, the template stays unnamed.

    Returns:
        The program's facts and the platform it runs on.

    Raises:
        ConfigError: The file is missing or has no name or version.
    """
    project = read_toml(pyproject).get("project", {})
    name, version = project.get("name"), project.get("version")
    if not isinstance(name, str) or not isinstance(version, str):
        raise ConfigError(
            "config_invalid", file=str(pyproject), detail="[project] needs name and version"
        )
    description = project.get("description")
    repository = project.get("urls", {}).get("Repository")
    license_ = project.get("license")
    return ProgramInfo(
        name,
        version,
        platform.python_version(),
        platform.machine(),
        description if isinstance(description, str) else "",
        repository if isinstance(repository, str) else "",
        license_ if isinstance(license_, str) else "",
        _standards(targets),
    )


@functools.cache
def read_banner() -> str:
    """The program's ASCII banner, `src/app/banner.txt`, without its last line break (CLI-05).

    It heads `--version` and the shell in a terminal and the page "About"; it never goes to a log.
    """
    return importlib.resources.files("app").joinpath("banner.txt").read_text("ascii").rstrip("\n")


def read_components(reference_documents: Path) -> tuple[ComponentNotice, ...]:
    """Reads shipped third-party components from the shipped documents (DAT-07, LIC-01).

    Returns an empty tuple when the file is missing or unreadable so the About page stays usable.
    """
    if not reference_documents.is_file():
        return ()
    try:
        rows = Documents.of(reference_documents, shipped=True).all("components")
    except DocumentsError:
        return ()
    order = {
        "aquarium": 0,
        "tool": 1,
        "native": 2,
        "vendored": 3,
        "python": 4,
        "cargo": 5,
        "npm": 6,
        "debian": 7,
    }
    items = [
        ComponentNotice(
            name=str(row.get("name", "")),
            version=str(row.get("version", "")),
            ecosystem=str(row.get("ecosystem", "")),
            license=str(row.get("license", "")),
            inclusion=str(row.get("inclusion", "")),
            kind=str(row.get("kind", "")),
            part_of=str(row.get("part_of", "")),
            source=str(row.get("source", "")),
            notice=str(row.get("notice", "")),
            texts=tuple(str(key) for key in row.get("texts", ()) or ()),
        )
        for row in rows
        if row.get("name")
    ]
    items.sort(key=lambda c: (order.get(c.ecosystem, 9), c.name.lower(), c.version))
    return tuple(items)


def read_notice_texts(reference_documents: Path) -> dict[str, str]:
    """Reads the license texts that compiled-in components share, by id (LIC-05, DAT-07).

    Each text stands once in the shipped documents, and a component names the ones it ships with
    (`ComponentNotice.texts`). Empty when the file is missing or unreadable, as for the components.
    """
    if not reference_documents.is_file():
        return {}
    try:
        rows = Documents.of(reference_documents, shipped=True).all("notice_texts")
    except DocumentsError:
        return {}
    return {str(row["id"]): str(row.get("text", "")) for row in rows if row.get("id")}


def _standards(targets: Path | None) -> Standards:
    if targets is None or not targets.is_file():
        return Standards()
    found = read_toml(targets).get("standards", {})
    return Standards(
        **{
            name: value
            for name in ("version", "repository", "license", "copyright", "variant")
            if isinstance(value := found.get(name), str)
        }
    )


def base_image(targets: Path, architecture: str) -> str:
    """The base image the program's image is built on, by its digest for this architecture (CTR-02).

    An image cannot name its own digest; the base image's is what the build pins, and it tells
    which system libraries the tools found here.

    Args:
        targets: config/build/targets.toml, whose `[base_image]` names it.
        architecture: The machine architecture, for example `x86_64` or `aarch64`.

    Returns:
        For example `debian:13-slim@sha256:…`; empty when the file or the entry is missing.
    """
    if not targets.is_file():
        return ""
    image = read_toml(targets).get("base_image", {})
    name, release = image.get("name"), image.get("release")
    digest = image.get("digest", {}).get(architecture)
    if not all(isinstance(part, str) and part for part in (name, release, digest)):
        return ""
    return f"{name}:{release}@{digest}"


def package_version(name: str) -> str:
    """The installed version of a Python package, empty when it is not installed."""
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return ""


def free_bytes(folder: Path) -> int | None:
    """Returns the free space of the folder's file system, `None` if the folder is missing.

    Args:
        folder: The folder.

    Returns:
        The free bytes, or `None`.
    """
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


def is_writable(folder: Path) -> bool:
    """Tells whether a file can be created and removed in the folder, by trying it.

    Args:
        folder: The folder.

    Returns:
        Whether a file could be created there.
    """
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def same_device(first: Path, second: Path) -> bool:
    """Tells whether two folders are on the same file system, for example /config and /data.

    Args:
        first: A folder.
        second: Another folder.

    Returns:
        Whether both are on one device; `False` if one is missing.
    """
    try:
        return first.stat().st_dev == second.stat().st_dev
    except OSError:
        return False


def part_sizes(folder: Path) -> dict[str, int]:
    """The bytes each top-level entry of a folder takes, for `status` and `/metrics` (DAT-17).

    A SQLite database counts with the files next to it: SQLite's write-ahead log and shared
    memory (`-wal`, `-shm`) and the database engine's log; a folder counts with everything below
    it. Files that vanish meanwhile count as nothing.

    Returns:
        By name, largest first; empty if the folder is missing.
    """
    sizes: dict[str, int] = {}
    try:
        entries = list(folder.iterdir())
    except OSError:
        return sizes
    for entry in entries:
        name = _COMPANION.sub("", entry.name)
        sizes[name] = sizes.get(name, 0) + _size(entry)
    return dict(sorted(sizes.items(), key=lambda item: (-item[1], item[0])))


def _size(entry: Path) -> int:
    try:
        if not entry.is_dir() or entry.is_symlink():
            return entry.lstat().st_size
        return sum(_size(child) for child in entry.iterdir())
    except OSError:
        return 0
