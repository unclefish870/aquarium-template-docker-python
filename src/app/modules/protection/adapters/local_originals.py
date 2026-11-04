"""Adapter: copies of originals on a volume, by default /storage/originals (DAT-12)."""

import hashlib
import secrets
import shutil
from collections.abc import Iterable
from pathlib import Path

from app.kernel.errors import AdapterError
from app.platform.files import atomic_file


class LocalOriginals:
    """Copies files before a change to `<folder>/job-<id>/`, with their times and permissions.

    Args:
        folder: `protection.originals`.
    """

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def keep(self, path: Path, job: int) -> Path | None:
        """Copies the file; `None` if it does not exist."""
        if not path.exists():
            return None
        target = self._folder / f"job-{job}" / f"{secrets.token_hex(4)}-{path.name}"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        except OSError as error:
            raise AdapterError(
                "original_not_kept", path=str(path), folder=str(target.parent)
            ) from error
        return target

    def restore(self, original: Path, path: Path) -> None:
        """Puts the copy back, atomically, with its times and permissions."""
        try:
            with original.open("rb") as source, atomic_file(path) as target:
                shutil.copyfileobj(source, target)
            shutil.copystat(original, path)
        except OSError as error:
            raise AdapterError(
                "original_not_restored", path=str(path), original=str(original)
            ) from error

    def remove(self, path: Path) -> None:
        """Removes a file the job created."""
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            raise AdapterError("file_unwritable", path=str(path)) from error

    def forget(self, jobs: Iterable[int]) -> None:
        """Removes the copies of jobs that are removed themselves (DAT-17).

        Raises:
            AdapterError: A copy cannot be removed; the jobs then stay for the next clean-up.
        """
        for job in jobs:
            folder = self._folder / f"job-{job}"
            try:
                shutil.rmtree(folder)
            except FileNotFoundError:
                continue
            except OSError as error:
                raise AdapterError("file_unwritable", path=str(folder)) from error

    def digest(self, path: Path) -> str | None:
        """Returns the SHA-256 of a file now, `None` if it does not exist."""
        try:
            with path.open("rb") as file:
                return hashlib.file_digest(file, "sha256").hexdigest()
        except FileNotFoundError:
            return None
        except OSError as error:
            raise AdapterError("file_unreadable", path=str(path)) from error
