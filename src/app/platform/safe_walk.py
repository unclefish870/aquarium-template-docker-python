"""The way to a folder that never follows a symbolic link, for the writers of `/config` and `/data`.

Both writers, `ConfigFiles` for `/config` (DAT-05) and the file gateway for `/data` and the external
paths (DAT-01), reach an entry through the same steps: a path relative to their root, refused when
it is absolute, empty or has `..`; then each folder on the way opened with `O_NOFOLLOW`, relative
to the one before. The work happens relative to the last folder's descriptor, so that a folder
swapped for a link meanwhile changes nothing: the descriptor still names the folder that was
opened. A package that takes a path instead of a descriptor gets `fd_path`, the path of an entry
through `/proc/self/fd`, which the kernel resolves through the same open folder.

Only the two writers use this module (a structural test checks it); it creates folders, but never
a file.
"""

import contextlib
import errno
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from app.kernel.errors import PathNotAllowedError

# Folders are readable and writable for the group too, so that any user ID in group 0 can use the
# volume (CTR-13).
FOLDER_MODE = 0o770
_FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_ROOT = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC


def parts(relative: str | PurePosixPath) -> list[str]:
    """The steps of a path relative to a root.

    Raises:
        PathNotAllowedError: The path is absolute, empty or contains `..`.
    """
    path = PurePosixPath(relative)
    steps = [part for part in path.parts if part != "."]
    if path.is_absolute() or not steps or ".." in steps:
        raise PathNotAllowedError("path_not_allowed", path=str(relative))
    return steps


@contextmanager
def folder(
    root: Path, steps: list[str], *, create: bool, name: Callable[[str], str] | None = None
) -> Iterator[int]:
    """The descriptor of a folder below the root, each step opened without following links.

    The root itself may be a link (a volume mounted at a linked path); nothing below it may.

    Args:
        root: The volume or area.
        steps: The folders from the root to the one wanted; empty for the root.
        create: Create missing folders on the way.
        name: Checks the name of a folder about to be created and returns the name to use (the
            file gateway's rule for new names); the name as given when missing.

    Raises:
        NotADirectoryError: A step is a file or a symbolic link.
        FileNotFoundError: A step is missing and `create` is false.
    """
    fd = os.open(root, _ROOT)
    try:
        for part in steps:
            step = _step(fd, part, create=create, new_name=name)
            os.close(fd)
            fd = step
        yield fd
    finally:
        os.close(fd)


def fd_path(fd: int, name: str) -> str:
    """The path of an entry in an open folder, resolved by the kernel through that folder.

    For a package that opens files by path, such as boltons' atomic saver: a folder swapped for a
    link after `folder` opened it is not followed, because `/proc/self/fd/<fd>` is the open folder.
    """
    return f"/proc/self/fd/{fd}/{name}"


def unlink_quietly(name: str, parent: int) -> None:
    """Removes a file in an open folder; a missing one is fine."""
    with contextlib.suppress(FileNotFoundError):
        os.unlink(name, dir_fd=parent)


def _step(
    parent: int, name: str, *, create: bool, new_name: Callable[[str], str] | None = None
) -> int:
    """Opens one folder below another without following a link; creates it when asked."""
    try:
        return os.open(name, _FOLDER, dir_fd=parent)
    except FileNotFoundError:
        if not create:
            raise
    except OSError as error:
        if error.errno == errno.ELOOP:  # a symbolic link on the way
            raise NotADirectoryError(errno.ENOTDIR, "a link, never followed", name) from error
        if not (create and new_name is not None and error.errno == errno.ENAMETOOLONG):
            raise
    # The umask 007 of the program leaves 0770; no chmod, which would clear the setgid bit the
    # folder takes over from the volume (CTR-13). Another process may have created it meanwhile.
    if new_name is not None:
        name = new_name(name)
    with contextlib.suppress(FileExistsError):
        os.mkdir(name, FOLDER_MODE, dir_fd=parent)
    return _step(parent, name, create=False)
