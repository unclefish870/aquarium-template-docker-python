"""The only writer of the config volume `/config` (DAT-05, CTR-13).

Everything the program creates, changes, moves or removes below `/config` goes through one
`ConfigFiles`, with paths relative to the volume. A path that leaves it (absolute, `..`) is
refused, and no step ever follows a symbolic link: each folder on the way is opened with
`O_NOFOLLOW`, and the work happens relative to it. A file is written atomically: a temporary
file in the same folder, `fsync`, then renamed into place (or linked, when it must be new), then
the folder is synced, so that a power loss leaves the old or the new content, never a part.
Before a large write the free space is checked against a reserve (`config.reserve_mb`), so that
`/config` never fills up to the point where the databases fail.

Not through here, by name (a structural test lists them): the SQLite databases, which Django and
the platform open themselves, the log files (platform/log.py) and the lock files
(platform/locks.py), which hold no content.
"""

import errno
import os
import secrets
import shutil
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import IO

from app.kernel.errors import AdapterError, PathNotAllowedError
from app.platform import safe_walk
from app.platform.sizes import size_text

# Files are readable and writable for the group too, so that any user ID in group 0 can use the
# volume; folders likewise (`safe_walk.FOLDER_MODE`, CTR-13).
FILE_MODE = 0o660
# A write of at least this size checks the free space first.
MEGABYTE = 1024 * 1024
LARGE = MEGABYTE
# The free space kept when nothing else is set.
RESERVE = 100 * 1024 * 1024
_NEW = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
_APPEND = os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC


class ConfigFiles:
    """Writes below one folder, normally `/config`.

    Args:
        root: The volume.
        reserve: The free bytes that a large write must leave.
    """

    def __init__(self, root: Path, *, reserve: int = RESERVE) -> None:
        self._volume = root
        self._prefix: tuple[str, ...] = ()
        self._reserve = reserve

    @property
    def root(self) -> Path:
        """The folder the relative paths start from."""
        return self._volume.joinpath(*self._prefix)

    def below(self, relative: str | PurePosixPath) -> ConfigFiles:
        """A writer for one folder of the volume, such as `cache`, for the module that owns it.

        Its paths are relative to that folder and never leave it; each step is still opened
        from the volume without following links, and the reserve is the volume's.
        """
        writer = ConfigFiles(self._volume, reserve=self._reserve)
        writer._prefix = (*self._prefix, *safe_walk.parts(relative))
        return writer

    def path(self, relative: str | PurePosixPath) -> Path:
        """The absolute path of an entry, for reading; refused when it leaves the volume.

        Raises:
            PathNotAllowedError: The path is absolute or contains `..`.
        """
        return self.root.joinpath(*safe_walk.parts(relative))

    def relative(self, path: Path) -> PurePosixPath:
        """The path relative to the volume of an absolute one below it, such as `AppPaths.logs`.

        Raises:
            PathNotAllowedError: The path is not below the volume.
        """
        if not path.is_absolute() or not path.is_relative_to(self.root):
            raise PathNotAllowedError("path_not_allowed", path=str(path))
        relative = PurePosixPath(path.relative_to(self.root).as_posix())
        safe_walk.parts(relative)
        return relative

    def status(self, relative: str | PurePosixPath) -> os.stat_result | None:
        """Size and times of a regular file; `None` if there is none, or a link in its place.

        One look instead of `is_file()` and then `stat()`: another process may remove or move the
        file between the two.
        """
        *folders, name = self._steps(relative)
        try:
            with self._folder(folders, create=False) as parent:
                found = os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError, NotADirectoryError:
            return None
        return found if stat.S_ISREG(found.st_mode) else None

    def write(
        self,
        relative: str | PurePosixPath,
        content: bytes,
        *,
        mode: int = FILE_MODE,
        exclusive: bool = False,
    ) -> None:
        """Writes a file atomically; missing folders are created.

        Args:
            relative: The file, relative to the volume.
            content: The new content.
            mode: The file's permissions.
            exclusive: Never replace an existing file, not even one created meanwhile.

        Raises:
            FileExistsError: `exclusive` and the file exists.
            AdapterError: `config_volume_full`, a large content does not fit beside the reserve.
        """
        with self.writing(relative, mode=mode, exclusive=exclusive, size=len(content)) as file:
            file.write(content)

    @contextmanager
    def writing(
        self,
        relative: str | PurePosixPath,
        *,
        mode: int = FILE_MODE,
        exclusive: bool = False,
        size: int = 0,
    ) -> Iterator[IO[bytes]]:
        """A temporary file that becomes the file when the block ends without an error.

        For content written piece by piece, such as a dump; see `write`.

        Args:
            relative: The file, relative to the volume.
            mode: The file's permissions.
            exclusive: Never replace an existing file.
            size: The expected size, for the check of the free space; 0 when unknown.

        Returns:
            A context with the open binary file; on an error the temporary file is removed.
        """
        *folders, name = self._steps(relative)
        if size >= LARGE:
            self.ensure_space(size)
        with self._folder(folders, create=True) as parent:
            temporary = f".{name}.{secrets.token_hex(4)}.tmp"
            fd = os.open(temporary, _NEW, mode, dir_fd=parent)
            try:
                os.fchmod(fd, mode)  # whatever the umask
                with os.fdopen(fd, "wb") as file:
                    yield file
                    file.flush()
                    os.fsync(file.fileno())
                if exclusive:
                    os.link(
                        temporary, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False
                    )
                    os.unlink(temporary, dir_fd=parent)
                else:
                    os.replace(temporary, name, src_dir_fd=parent, dst_dir_fd=parent)
                os.fsync(parent)
            except BaseException:
                safe_walk.unlink_quietly(temporary, parent)
                raise

    @contextmanager
    def appending(self, relative: str | PurePosixPath, *, size: int = 0) -> Iterator[IO[bytes]]:
        """An existing file, open at its end: what the block writes is kept whole or not at all.

        For a file that grows piece by piece, such as an upload. When the block ends without an
        error the file is synced; on an error it is cut back to its size before the block. The
        stream is unbuffered, so that nothing is written after the cut.

        Args:
            relative: The file, relative to the volume; never followed if it is a link.
            size: The bytes about to be written, for the check of the free space; 0 when unknown.

        Raises:
            FileNotFoundError: The file is missing.
            IsADirectoryError: It is no regular file.
            AdapterError: `config_volume_full`, the bytes do not fit beside the reserve.
        """
        *folders, name = self._steps(relative)
        if size >= LARGE:
            self.ensure_space(size)
        with self._folder(folders, create=False) as parent:
            fd = os.open(name, _APPEND, dir_fd=parent)
            with os.fdopen(fd, "ab", buffering=0) as file:
                before = os.fstat(fd)
                if not stat.S_ISREG(before.st_mode):
                    raise IsADirectoryError(errno.EISDIR, "not a regular file", name)
                try:
                    yield file
                    os.fsync(fd)
                except BaseException:
                    os.ftruncate(fd, before.st_size)
                    raise

    def copy(self, source: Path, relative: str | PurePosixPath, *, mode: int = FILE_MODE) -> None:
        """Copies a regular file atomically into the volume, with its modification time.

        Args:
            source: The file to copy, never followed if it is a link.
            relative: The copy, relative to the volume.
            mode: The copy's permissions.
        """
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as original:
            info = os.fstat(original.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise IsADirectoryError(errno.EISDIR, "not a regular file", str(source))
            with self.writing(relative, mode=mode, size=info.st_size) as copy:
                shutil.copyfileobj(original, copy, 1024 * 1024)
        os.utime(
            self.path(relative), ns=(info.st_atime_ns, info.st_mtime_ns), follow_symlinks=False
        )

    def make_folder(self, relative: str | PurePosixPath) -> Path:
        """Creates a folder and the folders above it; an existing one is fine.

        Returns:
            Its absolute path.
        """
        with self._folder(self._steps(relative), create=True):
            pass
        return self.path(relative)

    def move(self, source: str | PurePosixPath, target: str | PurePosixPath) -> None:
        """Renames an entry within the volume; an existing target file is replaced.

        Raises:
            FileNotFoundError: The source is missing.
        """
        *source_folders, source_name = self._steps(source)
        *target_folders, target_name = self._steps(target)
        with (
            self._folder(source_folders, create=False) as old,
            self._folder(target_folders, create=True) as new,
        ):
            os.rename(source_name, target_name, src_dir_fd=old, dst_dir_fd=new)
            os.fsync(new)
            if old != new:
                os.fsync(old)

    def link(self, source: str | PurePosixPath, target: str | PurePosixPath) -> None:
        """A second name for a file within the volume (a hard link); an existing target stays.

        Raises:
            FileNotFoundError: The source is missing.
        """
        *source_folders, source_name = self._steps(source)
        *target_folders, target_name = self._steps(target)
        with (
            self._folder(source_folders, create=False) as old,
            self._folder(target_folders, create=True) as new,
        ):
            try:
                os.link(
                    source_name,
                    target_name,
                    src_dir_fd=old,
                    dst_dir_fd=new,
                    follow_symlinks=False,
                )
            except FileExistsError:
                return
            os.fsync(new)

    def remove(self, relative: str | PurePosixPath, *, missing_ok: bool = True) -> None:
        """Removes a file; a link is removed itself, never what it points to.

        Raises:
            FileNotFoundError: The file is missing and `missing_ok` is false.
            IsADirectoryError: It is a folder; see `remove_tree`.
        """
        *folders, name = self._steps(relative)
        try:
            with self._folder(folders, create=False) as parent:
                os.unlink(name, dir_fd=parent)
        except FileNotFoundError:
            if not missing_ok:
                raise

    def remove_empty(self, relative: str | PurePosixPath) -> None:
        """Removes a folder only if nothing is in it; one that is in use or gone is fine."""
        *folders, name = self._steps(relative)
        try:
            with self._folder(folders, create=False) as parent:
                os.rmdir(name, dir_fd=parent)
        except OSError as error:
            if error.errno not in {errno.ENOTEMPTY, errno.EEXIST, errno.ENOENT}:
                raise

    def remove_tree(self, relative: str | PurePosixPath) -> None:
        """Removes a folder with everything in it; a missing one is fine.

        Links inside are removed, never followed (`shutil.rmtree` with the folder's descriptor).
        """
        *folders, name = self._steps(relative)
        try:
            with self._folder(folders, create=False) as parent:
                info = os.stat(name, dir_fd=parent, follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    shutil.rmtree(name, dir_fd=parent)
                else:
                    os.unlink(name, dir_fd=parent)
        except FileNotFoundError:
            return

    def free(self) -> int:
        """The bytes still free on the volume for the program's user."""
        info = os.statvfs(self._volume)
        return info.f_bavail * info.f_frsize

    def ensure_space(self, size: int) -> None:
        """Refuses a write of `size` bytes that would eat into the reserve.

        Raises:
            AdapterError: `config_volume_full`, with the folder and the sizes needed and free.
        """
        free = self.free()
        if free - size < self._reserve:
            raise AdapterError(
                "config_volume_full",
                folder=str(self.root),
                needed=size_text(size + self._reserve),
                free=size_text(free),
            )

    def _steps(self, relative: str | PurePosixPath) -> list[str]:
        """The steps from the volume to an entry: this writer's folder, then the path."""
        return [*self._prefix, *safe_walk.parts(relative)]

    @contextmanager
    def _folder(self, parts: list[str], *, create: bool) -> Iterator[int]:
        """The descriptor of a folder below the volume, each step opened without following links.

        Raises:
            NotADirectoryError: A step is a file or a symbolic link (`O_NOFOLLOW`).
            FileNotFoundError: A step is missing and `create` is false.
        """
        with safe_walk.folder(self._volume, parts, create=create) as fd:
            yield fd
