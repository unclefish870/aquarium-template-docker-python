"""Adapter: copies of originals in an area of the file gateway, by default /data/originals (DAT-12).

The files a job changes and the folder of the copies (`protection.originals`) both lie in areas
of the file gateway, `/data` or an external path; every copy and every restore goes through it, so
that it is atomic and never follows a link. A copy keeps the original's modification time, and a
restore gives it back.
"""

import hashlib
import secrets
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath

from app.kernel.errors import AdapterError, PathNotAllowedError
from app.kernel.files import FileArea, FileMissingError
from app.platform.gateways.file_gateway import copy_between, locate


class LocalOriginals:
    """Copies files before a change to `<folder>/job-<id>/`, with their modification times.

    Args:
        areas: The areas of the file gateway by the folder each lies in.
        folder: `protection.originals`, inside one of the areas.
    """

    def __init__(self, areas: Mapping[Path, FileArea], folder: Path) -> None:
        self._areas = areas
        self._folder = folder

    def keep(self, path: Path, job: int) -> Path | None:
        """Copies the file; `None` if it does not exist."""
        _, area, relative = locate(self._areas, path)
        try:
            area.info(relative)
        except FileMissingError:
            return None  # a file the job creates: nothing to keep
        try:
            root, copies, below = locate(self._areas, self._folder)
        except PathNotAllowedError as error:  # `protection.originals` lies in no area
            raise AdapterError(
                "original_not_kept", path=str(path), folder=str(self._folder / f"job-{job}")
            ) from error
        target = PurePosixPath(below, f"job-{job}", f"{secrets.token_hex(4)}-{path.name}")
        try:
            copy_between(area, relative, copies, target, new_only=True, keep_times=True)
        except FileMissingError:
            return None  # removed meanwhile, or a link, which is never followed
        except AdapterError as error:
            raise AdapterError(
                "original_not_kept", path=str(path), folder=str(root.joinpath(target.parent))
            ) from error
        return root.joinpath(target)

    def restore(self, original: Path, path: Path) -> None:
        """Puts the copy back, atomically, with its modification time."""
        _, copies, source = locate(self._areas, original)
        _, area, relative = locate(self._areas, path)
        try:
            copy_between(copies, source, area, relative, keep_times=True)
        except (AdapterError, FileMissingError) as error:
            raise AdapterError(
                "original_not_restored", path=str(path), original=str(original)
            ) from error

    def remove(self, path: Path) -> None:
        """Removes a file the job created."""
        _, area, relative = locate(self._areas, path)
        area.delete(relative)

    def forget(self, jobs: Iterable[int]) -> None:
        """Removes the copies of jobs that are removed themselves (DAT-17).

        In an external path, which is never cleaned up as a tree, the copies are removed one by
        one and the empty job folders stay.

        Raises:
            AdapterError: A copy cannot be removed; the jobs then stay for the next clean-up.
        """
        try:
            _, copies, below = locate(self._areas, self._folder)
        except PathNotAllowedError:
            return  # a folder in no area holds no copies: `keep` never wrote there
        for job in jobs:
            folder = PurePosixPath(below, f"job-{job}")
            try:
                copies.delete_tree(folder)
                continue
            except PathNotAllowedError:
                pass  # an external path: file by file
            try:
                for copy in list(copies.files_below(folder)):
                    copies.delete(copy.path)
            except FileMissingError:
                continue

    def digest(self, path: Path) -> str | None:
        """Returns the SHA-256 of a file now, `None` if it does not exist."""
        _, area, relative = locate(self._areas, path)
        try:
            with area.read(relative) as file:
                digest = hashlib.sha256()
                while piece := file.read(1024 * 1024):
                    digest.update(piece)
                return digest.hexdigest()
        except FileMissingError:
            return None
