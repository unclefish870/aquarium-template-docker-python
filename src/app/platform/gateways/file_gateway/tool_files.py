"""Files of an area for an external program, which opens only local paths (SEC-02, DAT-01).

A tool cannot open a file of a remote area: its path is only a name inside the program. So the
file gateway hands every file to a tool, and takes every result from it (the port `ToolFiles`):

- a file of a local area or a mounted share is given as it lies there, without a copy;
- a file of a remote area is copied to a private place first, under its own name, so that the tool
  sees its ending; a name that not every file system takes becomes `file` with that ending;
- a result is always written to a private place and enters its area as one atomic write of the
  gateway, with the area's own checks (rights, name, free space); a tool that fails, is stopped or
  leaves no regular file changes nothing in the area.

The private place is a folder only the program's user may open, held by its process, in the first
place of intermediate data with room (`platform/scratch.py`, DAT-08): `/tmp`, `/config/work/`,
`/data/.work/`. A copy never eats into what its place keeps free; it goes on in the next place when
others filled the first one meanwhile. The folder is gone after the `with`, also after an error;
the upkeep removes the one of a killed process. Only files of areas come here: a secret never does,
a tool gets it through its wrapper.
"""

import shutil
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from app.kernel.errors import AdapterError, PathNotAllowedError
from app.kernel.files import (
    FileArea,
    FileExistsAlreadyError,
    FileInfo,
    FileMissingError,
    FilePath,
    LocalFile,
    ToolResultFile,
)
from app.kernel.scratch import ScratchFullError
from app.platform import scratch
from app.platform.gateways.file_gateway.area import LocalArea, chunks, copy_between
from app.platform.gateways.file_gateway.names import new_name
from app.platform.sizes import size_text


class _PlaceFullError(Exception):
    """The place reached what it keeps free while the copy was written."""


class StagedToolFiles:
    """`ToolFiles` with private copies in the places of intermediate data.

    Args:
        places: The places, in the order they are tried.
        usage: The disk's total, used and free bytes; tests pass their own.
    """

    def __init__(
        self,
        places: Sequence[scratch.Place],
        usage: Callable[[Path], tuple[int, int, int]] = shutil.disk_usage,
    ) -> None:
        self._places = tuple(places)
        self._usage = usage

    @contextmanager
    def source(self, area: FileArea, path: FilePath) -> Iterator[LocalFile]:
        """The file as a local path for the `with`: its own, or that of a private copy."""
        if isinstance(area, LocalArea):
            yield LocalFile(area.local_path(path))
            return
        info = area.info(path)
        if info.folder:
            raise FileMissingError("file_missing", path=str(path))
        for place in self._with_room(info.size):
            with scratch.held_folder(place) as folder:
                try:
                    copy = self._copied(area, path, info, place, folder)
                except _PlaceFullError:
                    continue  # others filled it meanwhile: once more in the next place
                yield copy
                return
        raise self._full(info.size)

    @contextmanager
    def result(
        self, area: FileArea, path: FilePath, *, size: int, new_only: bool = False
    ) -> Iterator[ToolResultFile]:
        """A local path a tool writes to; after the `with` its file is in the area."""
        _refuse_early(area, path, new_only=new_only)
        place = next(self._with_room(size), None)
        if place is None:
            raise self._full(size)
        with scratch.held_folder(place) as folder:
            name = _staged_name(path)
            made = ToolResultFile(LocalFile(folder / name))
            yield made
            staged = LocalArea("work", folder, own=True, writable=False)
            try:
                with staged.read(name):
                    pass  # there, a regular file and no link
            except FileMissingError as error:
                raise AdapterError("tool_result_missing", path=str(path)) from error
            made.written = copy_between(staged, name, area, path, new_only=new_only)

    def _with_room(self, size: int) -> Iterator[scratch.Place]:
        """The places with room for `size` bytes, each measured when its turn comes."""
        return (place for place in self._places if scratch.room(place, self._usage) >= size)

    def _copied(
        self, area: FileArea, path: FilePath, info: FileInfo, place: scratch.Place, folder: Path
    ) -> LocalFile:
        """Copies the file into the folder, with its modification time.

        Raises:
            _PlaceFullError: The place has no room for the rest.
        """

        def measured(pieces: Iterator[bytes]) -> Iterator[bytes]:
            for piece in pieces:
                if scratch.room(place, self._usage) < len(piece):
                    raise _PlaceFullError
                yield piece

        name = _staged_name(path)
        staged = LocalArea("work", folder, own=True, writable=True)
        with area.read(path) as original:
            staged.write(name, measured(chunks(original)), modified=info.modified)
        return LocalFile(folder / name)

    def _full(self, size: int) -> ScratchFullError:
        most = max((scratch.room(place, self._usage) for place in self._places), default=0)
        return ScratchFullError("scratch_full", needed=size_text(size), free=size_text(most))


def _refuse_early(area: FileArea, path: FilePath, *, new_only: bool) -> None:
    """Refuses a result the area would not take, before the tool works for it.

    Raises:
        PathNotAllowedError: The area is read-only, the path is a folder, or a name in it is not
            valid for a new file or folder.
        FileExistsAlreadyError: `new_only` and the file exists.
    """
    if not area.writable:
        raise PathNotAllowedError("path_not_allowed", path=str(path))
    try:
        there = area.info(path)
    except FileMissingError:
        _refuse_new_names(area, PurePosixPath(path))
        return
    if there.folder:
        raise PathNotAllowedError("path_not_allowed", path=str(path))
    if new_only:
        raise FileExistsAlreadyError("file_exists", path=str(path))


def _refuse_new_names(area: FileArea, path: PurePosixPath) -> None:
    """Checks the names of a missing file and of the missing folders above it."""
    new_name(path.name)
    for folder in path.parents[:-1]:  # the last one is the area itself
        try:
            area.info(folder)
        except FileMissingError:
            new_name(folder.name)
        else:
            return


def _staged_name(path: FilePath) -> str:
    """The name of the copy: the file's own, else `file` with its ending, else `file`."""
    original = PurePosixPath(path)
    for name in (original.name, f"file{original.suffix}"):
        try:
            return new_name(name)
        except PathNotAllowedError:
            continue
    return "file"
