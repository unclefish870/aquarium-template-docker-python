"""The example module's file store on the file gateway: `/data`, external paths (DAT-01, SEC-03).

The commands of the example module take absolute paths as the user types them. This adapter finds
the area a path lies in, the data volume or an external path, and speaks to it only in paths
relative to it, so that the file gateway's guarantees hold: never outside the area, never through a
link. `/config` is no area: the program's inside is not working data. `..` is resolved by the
text of the path alone, before the area is chosen; the backups below `/data/backups` are read but
never written here.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from app.kernel.errors import PathNotAllowedError
from app.kernel.files import FileArea, FileInfo, LocalFile, ToolFiles
from app.kernel.files import FileMissingError as AreaMissingError
from app.modules.example.domain.file_entry import FileEntry, FileMissingError, SavedFile
from app.platform.gateways.file_gateway import locate

_BACKUPS = "backups"
_PIECE = 1 << 20


class AreaFileStore:
    """Reads the areas of the file gateway, and writes checksum files there.

    Args:
        areas: The areas by the folder each lies in: the data volume first, then the external
            paths.
        data: The data volume's folder, whose `backups/` is never written here.
        tool_files: Gives an external program the files of the areas.
    """

    def __init__(self, areas: Mapping[Path, FileArea], data: Path, tool_files: ToolFiles) -> None:
        self._areas = areas
        self._data = data
        self._tool_files = tool_files

    def entry(self, path: Path) -> FileEntry:
        """Returns one file or folder.

        Raises:
            PathNotAllowedError: The path lies outside every area.
            FileMissingError: Nothing exists at the path.
        """
        root, area, relative = self._find(path)
        with _missing(path, "file_missing"):
            return _entry(root, area.info(relative))

    def children(self, folder: Path) -> list[FileEntry]:
        """Returns the files and folders directly inside a folder.

        Raises:
            PathNotAllowedError: The folder lies outside every area.
            FileMissingError: The folder does not exist or is a file.
        """
        root, area, relative = self._find(folder)
        with _missing(folder, "folder_missing"):
            return [_entry(root, child) for child in area.children(relative)]

    def files_below(self, folder: Path) -> Iterator[Path]:
        """Returns every file below a folder, sorted, links left out.

        Raises:
            PathNotAllowedError: The folder lies outside every area.
            FileMissingError: The folder does not exist or is a file.
        """
        root, area, relative = self._find(folder)
        with _missing(folder, "folder_missing"):
            for info in area.files_below(relative):
                yield root.joinpath(info.path)

    def read_text(self, path: Path) -> str | None:
        """Returns a text file's content, `None` if it does not exist.

        Raises:
            PathNotAllowedError: The path lies outside every area.
        """
        _, area, relative = self._find(path)
        try:
            with area.read(relative) as file:
                return file.read().decode("utf-8", errors="replace")
        except AreaMissingError:
            return None

    def write_text(self, path: Path, text: str) -> None:
        """Writes a text file atomically.

        Raises:
            PathNotAllowedError: The path lies outside the writable areas, or in the backups.
        """
        _, area, relative = self._writable(path)
        area.write(relative, text.encode("utf-8"))

    def save(self, path: Path, content: BinaryIO, size: int) -> SavedFile:
        """Writes a new file from a stream, piece by piece; an existing one is never replaced.

        The checksum comes from the file gateway's writing, which reads every piece anyway.

        Raises:
            PathNotAllowedError: The path lies outside the writable areas, in the backups, or
                its name is not valid for a new file.
            FileExistsAlreadyError: A file exists at the path.
        """
        root, area, relative = self._writable(path)
        pieces = iter(lambda: content.read(_PIECE), b"")
        written = area.write(relative, pieces, new_only=True, size=size)
        return SavedFile(_entry(root, area.info(relative)), written.sha256)

    def move(self, path: Path, to: Path) -> None:
        """Moves a file within its area: copied to its new place first, then removed.

        A rename would replace a file that came to the new place meanwhile; an interruption in
        between leaves both files, never none.

        Raises:
            PathNotAllowedError: A path lies outside the writable areas, in the backups, or in
                another area.
            FileMissingError: The file does not exist or is a folder.
            FileExistsAlreadyError: A file exists at the new path.
        """
        root, area, relative = self._writable(path)
        other, _, target = self._writable(to)
        if other != root:
            raise PathNotAllowedError("path_not_allowed", path=str(to))
        with _missing(path, "file_missing"):
            area.copy(relative, target, new_only=True)
        area.delete(relative)

    @contextmanager
    def reading(self, path: Path, start: int) -> Iterator[BinaryIO]:
        """Opens a file positioned at `start`, never through a link.

        Raises:
            PathNotAllowedError: The path lies outside every area.
            FileMissingError: It does not exist, is a folder or a link.
        """
        _, area, relative = self._find(path)
        with _missing(path, "file_missing"), area.read(relative, start=start) as file:
            yield file

    @contextmanager
    def for_tool(self, path: Path) -> Iterator[LocalFile]:
        """A file as an external program can open it; a copy when its area is remote.

        Raises:
            PathNotAllowedError: The path lies outside every area.
            FileMissingError: It does not exist, is a folder or a link.
            AdapterError: No place has room for the copy.
        """
        _, area, relative = self._find(path)
        with _missing(path, "file_missing"), self._tool_files.source(area, relative) as file:
            yield file

    def _writable(self, path: Path) -> tuple[Path, FileArea, str]:
        root, area, relative = self._find(path)
        if root == self._data and PurePosixPath(relative).parts[:1] == (_BACKUPS,):
            raise PathNotAllowedError("path_not_allowed", path=str(path))
        return root, area, relative

    def _find(self, path: Path) -> tuple[Path, FileArea, str]:
        """The area a user's path lies in, and the path relative to it."""
        return locate(self._areas, path)


@contextmanager
def _missing(path: Path, key: str) -> Iterator[None]:
    """Turns the file gateway's `FileMissingError` into the module's, with the user's path."""
    try:
        yield
    except AreaMissingError as error:
        raise FileMissingError(key, path=str(path)) from error


def _entry(root: Path, info: FileInfo) -> FileEntry:
    return FileEntry(
        path=root.joinpath(info.path), size=info.size, modified=info.modified, folder=info.folder
    )
