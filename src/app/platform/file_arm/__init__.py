"""The file arm: the only way to the working files on `/data` and in the external paths (DAT-01).

`areas` builds one area for the data volume and one for each external path of `app_config.yaml`;
the modules get them through their ports (`app.kernel.files.FileArea`) and never touch these
folders otherwise. fsspec, boltons and pathvalidate are used here and nowhere else (a structural
test checks it).
"""

import posixpath
from collections.abc import Mapping
from pathlib import Path

from app.kernel.errors import PathNotAllowedError
from app.kernel.files import FileArea
from app.kernel.paths import AppPaths
from app.platform.file_arm.area import MEGABYTE, LocalArea, copy_between

__all__ = ["DATA", "LocalArea", "areas", "copy_between", "locate"]

DATA = "data"


def areas(paths: AppPaths, *, reserve_mb: int) -> dict[Path, LocalArea]:
    """The data volume and the external paths, by the folder each lies in.

    Args:
        paths: The program paths, with the external paths of the settings.
        reserve_mb: The megabytes a large write leaves free (`data.reserve_mb`).
    """
    reserve = reserve_mb * MEGABYTE
    found = {paths.data: LocalArea(DATA, paths.data, own=True, writable=True, reserve=reserve)}
    for name, external in paths.external.items():
        found[external.path] = LocalArea(
            f"external:{name}",
            external.path,
            own=False,
            writable=not external.read_only,
            reserve=reserve,
        )
    return found


def locate[Area: FileArea](areas: Mapping[Path, Area], path: Path) -> tuple[Path, Area, str]:
    """The area an absolute path lies in, its folder and the path relative to it.

    `..` is resolved by the text of the path alone, before the area is chosen; the file arm then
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
