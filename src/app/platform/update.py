"""A new version on old data: back up, migrate, and put the data back if that fails (DAT-04).

The container never learns that an update comes; Docker only sends SIGTERM. So the program
records its version in `/config` and compares it at every start. When it differs and data is there,
it first makes a backup (reason `update`), then copies its databases into `/config/update.partial/`
with the list of the databases that were there, and renames that folder to `/config/update/` once
every copy is complete. Then it migrates. Only when every database is migrated, in this process or
in a child of `serve`, is the new version recorded and the copies removed. When a migration fails,
the copies go back and a database the previous version did not have is removed, so that the
previous version still finds its data.

One process at a time: the update lock is held from the comparison to the end of the update, by
`serve` across its preparing child; another process waits for it. A start that finds
`/config/update/` left by a crash puts the copies back first; an `update.partial/` it finds was cut
off before the migration began and is only removed, the databases are untouched. A version that is
older than its data starts no update and makes no backup: the migration refuses it. After a failed
update, `/config/update.failed` names the two versions and the backup, so that trying the same
update again does not back up again and push the backup that holds the data out of the rotation.
"""

import logging
import os
import sqlite3
from collections.abc import Callable, Sequence
from contextlib import closing
from pathlib import Path

from app.kernel import background
from app.kernel.errors import AppError, UpdateFailedError
from app.kernel.events import Event
from app.platform import database_engine, locks
from app.platform.config_files import ConfigFiles
from app.platform.database import reading

logger = logging.getLogger(__name__)

# In the folder of the copies: the version they were made from, for the message of a failed
# update, and the names of the databases that were there before the update.
_FROM = "from-version"
_EXISTED = "databases"
# The lines of `update.failed`: the version before, this version, the backup.
_FAILED_LINES = 3
# How long putting the copies back waits for processes that still close a database.
_CLOSE_SECONDS = 30.0


class ProgramUpdate:
    """Guards the migrations of one start against a failed update.

    Args:
        version_file: Where the version that last started on this config volume is recorded.
        folder: Where the copies of the databases wait until the update is done.
        databases: The database files a migration may change.
        current: The version of this program.
        backup: Makes the backup before the update and returns its name; it gets the version
            the data belongs to, `None` when that is unknown (BAK-03).
        lock: The update lock, held from the comparison to the end of an update.
        too_new: Whether the data is newer than this version knows; then nothing is backed up,
            and the migration refuses the data.
        files: The writer of the config volume, which holds all of these files.
        close: Closes this process's connections to the databases before the copies go back:
            the database engine keeps a database's commits in its log beside the file while any
            process has it open, and that log would come over the copy again (DAT-11).
    """

    def __init__(  # noqa: PLR0913 - the files and the two checks of one update
        self,
        version_file: Path,
        folder: Path,
        databases: Sequence[Path],
        current: str,
        backup: Callable[[str | None], str],
        *,
        lock: Path,
        too_new: Callable[[], bool],
        files: ConfigFiles,
        close: Callable[[], None] = lambda: None,
    ) -> None:
        self._files = files
        self._close = close
        self._version_file = version_file
        self._folder = folder
        self._partial = folder.with_name(f"{folder.name}.partial")
        self._failed = folder.with_name(f"{folder.name}.failed")
        self._databases = tuple(databases)
        self._current = current
        self._backup = backup
        self._lock = lock
        self._too_new = too_new
        self._backup_name = ""
        self._held: int | None = None

    @property
    def running(self) -> bool:
        """An update has begun and is not finished or rolled back yet."""
        return self._folder.is_dir()

    def begin(self) -> None:
        """Compares the versions; on a change of data that exists, backs up and copies first.

        Waits while another process updates the data. Without an update, the lock is released
        again at once; with one, it is held until `finish` or `fail`.

        Raises:
            AppError: The backup or a copy failed; nothing was migrated.
        """
        self._held = locks.take(self._lock, wait=True)
        try:
            if self._partial.exists():  # cut off while copying: the databases are untouched
                self._files.remove_tree(self._files.relative(self._partial))
            if self.running:
                self._put_back("left over")
            previous = _read(self._version_file)
            if previous == self._current or not self._holds_data() or self._too_new():
                self._release()
                return
            self._backup_name = self._failed_before(previous) or self._backup(previous)
            self._copy_all(previous)
        except BaseException:
            self._release()
            raise
        logger.info(
            Event.UPDATE_STARTED,
            extra={"from_version": previous or "?", "version": self._current,
                   "backup": self._backup_name},
        )  # fmt: skip

    def finish(self) -> None:
        """Records this version as the one the data belongs to; the copies are no longer needed."""
        try:
            self._files.write(
                self._files.relative(self._version_file), f"{self._current}\n".encode()
            )
            self._files.remove(self._files.relative(self._failed))
            if self.running:
                self._files.remove_tree(self._files.relative(self._folder))
                logger.info(Event.UPDATE_FINISHED, extra={"version": self._current})
        finally:
            self._release()

    def fail(self, error: BaseException | str) -> UpdateFailedError:
        """Puts the copies back after a failed migration and returns the error to raise.

        Args:
            error: Why the migration failed, or a description when it failed in another process.

        Returns:
            The error naming both versions and the backup; the caller raises it.
        """
        try:
            previous = _read(self._folder / _FROM) or "?"
            if isinstance(error, str):
                detail = error
            else:
                detail = error.message_key if isinstance(error, AppError) else type(error).__name__
            self._put_back(detail)
            failed = f"{previous}\n{self._current}\n{self._backup_name}\n"
            self._files.write(self._files.relative(self._failed), failed.encode())
        finally:
            self._release()
        return UpdateFailedError(
            "update_failed",
            version=self._current,
            previous=previous,
            backup=self._backup_name or "?",
            detail=detail,
        )

    def _holds_data(self) -> bool:
        return any(database.exists() for database in self._databases)

    def _failed_before(self, previous: str | None) -> str | None:
        """The backup of a failed update between the same two versions; it holds the data."""
        lines = (_read(self._failed) or "").splitlines()
        if len(lines) == _FAILED_LINES and lines[:2] == [previous or "?", self._current]:
            return lines[2] or None
        return None

    def _copy_all(self, previous: str | None) -> None:
        """Copies every database, then makes the copies the update's in one step."""
        partial, files = self._files.relative(self._partial), self._files
        files.make_folder(partial)
        existed = [database for database in self._databases if database.exists()]
        for database in existed:
            _copy(database, self._partial / database.name, live=True)
        files.write(partial / _FROM, (previous or "").encode())
        names = "".join(f"{database.name}\n" for database in existed)
        files.write(partial / _EXISTED, names.encode())
        files.move(partial, self._files.relative(self._folder))

    def _put_back(self, reason: str) -> None:
        """Puts the copies back while no process has a database open (DAT-11).

        What the database engine kept beside each database belongs to the failed migration and goes
        first; then the copy is written over the file.
        """
        listed = _read(self._folder / _EXISTED)
        # Without its list the folder cannot tell what the update created: then nothing goes.
        existed = None if listed is None else set(listed.splitlines())
        self._close()
        background.nudge()  # this process's writers close theirs: a restore runs meanwhile
        with database_engine.exclusive(self._databases, wait=_CLOSE_SECONDS, again=self._close):
            for database in self._databases:
                copy = self._folder / database.name
                created = existed is not None and database.name not in existed
                if not copy.exists() and not created:
                    continue
                for part in _companions(database):
                    self._files.remove(self._files.relative(part))
                if copy.exists():
                    _copy(copy, database, live=False)
                else:  # created by the update
                    self._files.remove(self._files.relative(database))
        self._files.remove_tree(self._files.relative(self._folder))
        logger.error(Event.UPDATE_ROLLED_BACK, extra={"version": self._current, "reason": reason})

    def _release(self) -> None:
        if self._held is not None:
            os.close(self._held)
            self._held = None


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _copy(source: Path, target: Path, *, live: bool) -> None:
    """Copies a database through SQLite's backup API in one step.

    Args:
        source: The database to copy.
        target: Where the copy goes.
        live: The source is one of the program's databases, read through the database engine
            (DAT-11): its newest commits may still be in the database engine's log; a copy is plain
            SQLite.
    """
    opened = reading(source) if live else sqlite3.connect(source)
    with closing(opened) as reader, closing(sqlite3.connect(target)) as writer:
        reader.backup(writer)


def _companions(database: Path) -> tuple[Path, ...]:
    """The files SQLite and the database engine keep next to a database."""
    named = (database.with_name(database.name + suffix) for suffix in ("-wal", "-shm"))
    return (
        *named,
        *database.parent.glob(database.name + "-mw*"),  # aquarium:variant reef
    )
