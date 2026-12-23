"""The file gateway: the only way to the working files on `/data` and the external paths (DAT-01).

`areas` builds one area for the data volume and one for each external path of `app_config.yaml`;
the modules get them through their ports (`app.kernel.files.FileArea`) and never touch these
folders otherwise. fsspec, boltons and pathvalidate are used here and nowhere else (a structural
test checks it).
"""

import posixpath
import time
from collections.abc import Callable, Collection, Mapping
from pathlib import Path
from typing import Protocol

from app.kernel.errors import PathNotAllowedError
from app.kernel.files import FileArea
from app.kernel.paths import AppPaths
from app.platform.gateways.file_gateway.area import MEGABYTE, PART_SECONDS, LocalArea, copy_between
from app.platform.gateways.file_gateway.tool_files import StagedToolFiles

__all__ = [
    "DATA",
    "Area",
    "LocalArea",
    "StagedToolFiles",
    "StaleParts",
    "areas",
    "copy_between",
    "locate",
    "remove_parts",
]

DATA = "data"


class Area(FileArea, Protocol):
    """An area of the file gateway as the program holds it: the port, and its clean-up (DAT-17)."""

    def remove_parts(self, before: float, *, skip: Collection[Path] = ()) -> int:
        """Removes the part files that killed writes left behind; how many."""
        ...


def areas(paths: AppPaths, *, reserve_mb: int) -> dict[Path, Area]:
    """The data volume and the external paths, by the folder each lies in.

    An external path that names a connection is a remote area, which `remote_areas` adds once
    the connections are wired; it is left out here.

    Args:
        paths: The program paths, with the external paths of the settings.
        reserve_mb: The megabytes a large write leaves free (`data.reserve_mb`).
    """
    reserve = reserve_mb * MEGABYTE
    found: dict[Path, Area] = {
        paths.data: LocalArea(DATA, paths.data, own=True, writable=True, reserve=reserve)
    }
    for name, external in paths.external.items():
        if external.connection:
            continue
        found[external.path] = LocalArea(
            f"external:{name}",
            external.path,
            own=False,
            writable=not external.read_only,
            reserve=reserve,
        )
    return found


def remove_parts(areas: Mapping[Path, Area], now: float) -> int:
    """Removes the part files of killed writes from every writable area, once a day old (DAT-17).

    The only thing the clean-up ever removes from the working data: the file gateway's own part
    files (`.<name>.<8 hexadecimal digits>.part`), never a file of the user or of the program's
    work.

    Args:
        areas: The data volume and the external paths, by their folders.
        now: The current time in seconds since the epoch.

    Returns:
        How many files were removed.
    """
    before = now - PART_SECONDS
    return sum(
        area.remove_parts(before, skip=[other for other in areas if other != root])
        for root, area in areas.items()
    )


class StaleParts:
    """The step of the clean-up that removes old part files: at its first call, then once a day.

    It walks every folder of the working data, which may be a large share of a NAS, and a part
    file must be a day old before it goes: more often would only keep the disks busy.

    Args:
        areas: The data volume and the external paths, by their folders.
        clock: The current time in seconds since the epoch, for the age of a part file.
        timer: A clock that never goes back, for the day between two walks.
    """

    def __init__(
        self,
        areas: Mapping[Path, Area],
        *,
        clock: Callable[[], float] = time.time,
        timer: Callable[[], float] = time.monotonic,
    ) -> None:
        self._areas = areas
        self._clock = clock
        self._timer = timer
        self._due: float | None = None

    def __call__(self) -> int:
        """Returns how many part files were removed now; 0 between two walks."""
        moment = self._timer()
        if self._due is not None and moment < self._due:
            return 0
        self._due = moment + PART_SECONDS
        return remove_parts(self._areas, self._clock())


def locate[Area: FileArea](areas: Mapping[Path, Area], path: Path) -> tuple[Path, Area, str]:
    """The area an absolute path lies in, its folder and the path relative to it.

    `..` is resolved by the text of the path alone, before the area is chosen; the file gateway then
    reaches the entry without following links. The innermost area wins, so that an external path
    mounted below `/data` is its own area.

    Raises:
        PathNotAllowedError: The path is relative or lies in no area.
    """
    if not path.is_absolute():
        raise PathNotAllowedError("path_not_allowed", path=str(path))
    normal = Path(posixpath.normpath(path))
    for root in sorted(areas, key=lambda root: len(root.parts), reverse=True):
        if normal.is_relative_to(root):
            return root, areas[root], normal.relative_to(root).as_posix()
    raise PathNotAllowedError("path_not_allowed", path=str(path))
