"""Adapter: the config volume, as a backup copies it and a restore replaces it (BAK-02, BAK-04)."""

import contextlib
import dataclasses
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import stat
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path

from app.kernel.errors import AdapterError
from app.modules.backup.application.ports.backup_ports import Snapshot
from app.modules.backup.domain.archive import ManifestFile
from app.platform import locks
from app.platform.config_files import ConfigFiles
from app.platform.database import reading
from app.platform.files import parse_json
from app.platform.volumes import PROBE_PREFIX

# Never backed up or replaced: lock files belong to the running processes (`serve` holds
# .instance.lock).
# The outbox and inbox hold archives on their way; a backup of them would hold itself. The
# update's folders belong to an update of this installation: restored, `update/` would put its
# old copies over the restored databases at the next start (platform/update.py).
ALWAYS_EXCLUDED = frozenset(
    {
        ".instance.lock",
        "locks",
        "outbox",
        "inbox",
        "update",
        "update.partial",
        "update.failed",
        "work",
    }
)
_RESTORE_PREFIX = ".restore-"
_JOURNAL = f"{_RESTORE_PREFIX}journal"
# The folders a backup is assembled in; one left by a killed process is removed after a day.
STAGING_PREFIX = ".staging-"
# SQLite's and the database engine's own files beside a database (DAT-11); the
# snapshot of the database contains their content.
_SQLITE_COMPANIONS = re.compile(r".+-(wal|shm|journal|mw[.\w]*)$")  # aquarium:variant reef
_SQLITE_HEADER = b"SQLite format 3\x00"
# How long a backup may wait for a writer, as the program's own connections do.
_BUSY_SECONDS = 30
# A staging folder this old belongs to no running backup any more.
_STALE_SECONDS = 24 * 60 * 60


class LocalData:
    """Everything the program owns on /config, except logs, caches and temporary files.

    Args:
        config: The writer of the config volume (platform/config_files.py).
        staging: Where a snapshot is assembled before it is archived: the outbox on /config,
            so that a backup is made whole while /data may be away (the outbox is never backed
            up).
        exclude: Top-level folders and files left out (`backup.exclude`).
        locks: The lock folder; a recovery runs only while nothing else uses the data.
        kept_out: Files below /config left out of backups, such as the web interface's secret key
            (`web.backup_key`); a restore keeps their current version.
        handed_over: The staging folders of a restore handed over for its switch, which a
            recovery leaves alone (platform/restore_handover.py).
    """

    def __init__(  # noqa: PLR0913 - one per place a restore uses
        self,
        config: ConfigFiles,
        staging: Path,
        exclude: tuple[str, ...],
        locks: Path,
        *,
        kept_out: tuple[str, ...] = (),
        handed_over: Callable[[], frozenset[str]] = frozenset,
    ) -> None:
        self._writer = config
        self._config = config.root
        self._staging = staging
        self._exclude = ALWAYS_EXCLUDED | set(exclude)
        self._locks = locks
        self._kept_out = frozenset(kept_out)
        self._handed_over = handed_over

    @contextmanager
    def snapshot(self) -> Iterator[Snapshot]:
        """Copies the data into a staging folder; SQLite through its backup API."""
        folder = self._staging / f"{STAGING_PREFIX}{secrets.token_hex(4)}"
        try:
            folder.mkdir(parents=True)
            files, schemas = [], {}
            for path in self._files():
                relative = path.relative_to(self._config).as_posix()
                target = folder / relative
                copied, version = _copy(path, target)
                if not copied:
                    continue  # removed since it was listed, for example a finished job's file
                if version is not None:
                    schemas[relative] = version
                files.append(ManifestFile(relative, target.stat().st_size, _sha256(target)))
            yield Snapshot(folder, tuple(files), schemas)
        except OSError as error:
            path = error.filename or self._config
            raise AdapterError("backup_unreadable", path=str(path)) from error
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def size(self) -> tuple[int, int]:
        """Returns the number and total size of the files a backup copies.

        A file that goes between the listing and the look at its size counts as nothing: the
        snapshot leaves it out as well.
        """
        sizes: list[int] = []
        for path in self._files():
            with contextlib.suppress(FileNotFoundError):
                sizes.append(path.stat().st_size)
        return len(sizes), sum(sizes)

    def current(self) -> tuple[str, ...]:
        """Returns the files a restore replaces or removes."""
        return tuple(path.relative_to(self._config).as_posix() for path in self._files())

    def staging(self) -> Path:
        """Makes an empty folder on /config to restore into, so that the switch is a rename."""
        return self._writer.make_folder(f"{_RESTORE_PREFIX}{secrets.token_hex(4)}")

    def discard(self, folder: Path) -> None:
        """Removes a staging folder below /config; a missing one is fine."""
        if folder.parent == self._config and folder.name.startswith(_RESTORE_PREFIX):
            self._writer.remove_tree(folder.name)

    def replace(self, folder: Path, commit: Callable[[], object] | None = None) -> None:
        """Moves the current entries aside and the restored ones in, with a journal.

        The journal names every step before the first one is taken. On an error, or after the
        process was killed in between (`recover`), the switch is rolled back from it: the
        original entries are deleted only once the new ones are all in place and `commit` has
        run. A failing `commit` rolls the switch back as well and raises its own error.

        Raises:
            AdapterError: A step failed; the data is as before, or the next start puts it back.
        """
        files = self._writer
        for relative in sorted(self._kept_out):  # not in the backup: the current one stays
            current, restored = self._config / relative, folder / relative
            if current.is_file() and not restored.exists():
                mode = stat.S_IMODE(current.stat().st_mode)  # such as the key's 0640
                files.copy(current, files.relative(restored), mode=mode)
        aside = f"{_RESTORE_PREFIX}old-{secrets.token_hex(4)}"
        journal = _Journal(
            aside,
            folder.name,
            [entry.name for entry in self._entries()],
            sorted(entry.name for entry in folder.iterdir()),
        )
        try:
            files.make_folder(aside)
            files.write(_JOURNAL, journal.text().encode("utf-8"))
            for name in journal.old:
                # SQLite removes a database's -wal and -shm when its last connection closes, also
                # between the listing and here: what is gone needs no moving aside.
                with contextlib.suppress(FileNotFoundError):
                    files.move(name, f"{aside}/{name}")
            journal = self._late_companions(journal)
            for name in journal.new:
                files.move(f"{folder.name}/{name}", name)
        except OSError as error:
            try:
                self._roll_back(journal)
            except OSError as second:  # the journal stays; the next start finishes the roll-back
                raise AdapterError("restore_interrupted", detail=str(second)) from error
            raise AdapterError("restore_failed", detail=str(error)) from error
        if commit is not None:
            try:
                commit()
            except BaseException as error:  # also an interruption: /config must match the rest
                try:
                    self._roll_back(journal)
                except OSError as second:
                    raise AdapterError("restore_interrupted", detail=str(second)) from error
                raise
        files.remove(_JOURNAL, missing_ok=False)
        files.remove_tree(aside)

    def recover(self) -> None:
        """Rolls back a switch a killed process left half done, and removes leftovers (BAK-04).

        Runs only while no other process uses the data: not during a restore or a job. Every
        process starts with it, so it looks first without the lock; taking the data's lock for
        nothing would make a job starting at the same moment fail (`restore_running`).
        """
        old = time.time() - _STALE_SECONDS
        kept = self._handed_over()
        if not self._left_over(old, kept):
            return
        with locks.held(self._locks / locks.DATA, wait=False) as alone:
            if not alone:
                return
            if self._journal.exists():
                self._roll_back(_Journal.parse(self._journal.read_text(encoding="utf-8")))
            for entry in self._config.glob(f"{_RESTORE_PREFIX}*"):
                if entry.name not in kept:
                    self._writer.remove_tree(entry.name)
            self._writer.remove(self._writer.relative(self._locks / "maintenance"))
            for entry in self._stale(old):
                _remove(entry)

    def _left_over(self, old: float, kept: frozenset[str]) -> bool:
        """Whether a killed restore left anything behind."""
        return (
            any(e.name not in kept for e in self._config.glob(f"{_RESTORE_PREFIX}*"))
            or (self._locks / "maintenance").exists()
            or any(self._stale(old))
        )

    def _stale(self, old: float) -> list[Path]:
        found = []
        for entry in self._staging.glob(f"{STAGING_PREFIX}*"):
            with contextlib.suppress(FileNotFoundError):  # another process removed it meanwhile
                if entry.stat().st_mtime < old:
                    found.append(entry)
        return found

    @property
    def _journal(self) -> Path:
        return self._config / _JOURNAL

    def _late_companions(self, journal: _Journal) -> _Journal:
        """Moves aside a -wal or -shm made between the listing and the moves; returns the plan.

        A process that began to read a database in that moment made them anew. They belong to
        the database that went aside, never beside the restored one, which would take their pages
        for its own; the journal names them first, so that a roll-back puts them back. None comes
        later: the database is gone from its place, and a connection never creates a missing one.
        """
        files = self._writer
        late = sorted(
            entry.name
            for entry in self._entries()
            if _SQLITE_COMPANIONS.fullmatch(entry.name) and entry.name not in journal.old
        )
        if not late:
            return journal
        journal = dataclasses.replace(journal, old=[*journal.old, *late])
        files.write(_JOURNAL, journal.text().encode("utf-8"))
        for name in late:
            with contextlib.suppress(FileNotFoundError):
                files.move(name, f"{journal.aside}/{name}")
        return journal

    def _roll_back(self, journal: _Journal) -> None:
        """Takes out what was moved in and puts back what was moved aside."""
        files, aside = self._writer, self._config / journal.aside
        for name in journal.new:
            if (aside / name).exists() or name not in journal.old:
                files.remove_tree(name)
        for name in journal.old:
            if (aside / name).exists():
                files.move(f"{journal.aside}/{name}", name)
        files.remove_tree(journal.staging)
        files.remove_tree(journal.aside)
        files.remove(_JOURNAL)

    def _entries(self) -> list[Path]:
        """The top-level entries that belong to the backup.

        Not the probe of a process that starts meanwhile (platform/volumes.py): moved aside by a
        restore, it would make that process refuse to start.
        """
        passing = (_RESTORE_PREFIX, PROBE_PREFIX)
        return [
            entry
            for entry in sorted(self._config.iterdir())
            if entry.name not in self._exclude and not entry.name.startswith(passing)
        ]

    def _files(self) -> Iterator[Path]:
        """Every regular file to back up, sorted; links, SQLite companions and temp files out."""
        for entry in self._entries():
            candidates = [entry] if not entry.is_dir() else _walk(entry)
            for path in candidates:
                if (
                    _backed_up(path)
                    and path.relative_to(self._config).as_posix() not in self._kept_out
                ):
                    yield path


@dataclass(frozen=True, slots=True)
class _Journal:
    """The plan of a switch: the folders it uses and the entries it moves."""

    aside: str
    staging: str
    old: list[str]
    new: list[str]

    def text(self) -> str:
        return json.dumps(
            {"aside": self.aside, "staging": self.staging, "old": self.old, "new": self.new}
        )

    @classmethod
    def parse(cls, text: str) -> _Journal:
        document = parse_json(text)
        return cls(document["aside"], document["staging"], document["old"], document["new"])


def _walk(folder: Path) -> Iterator[Path]:
    for root, folders, files in os.walk(folder):
        folders.sort()
        for name in sorted(files):
            yield Path(root, name)


def _backed_up(path: Path) -> bool:
    name = path.name
    temporary = name.startswith(".") and name.endswith(
        ".tmp"
    )  # half-written (platform/config_files.py)
    companion = _SQLITE_COMPANIONS.fullmatch(name) is not None
    return path.is_file() and not path.is_symlink() and not temporary and not companion


def _copy(path: Path, target: Path) -> tuple[bool, int | None]:
    """Copies one file; a database through the backup API, with its schema version.

    Returns:
        Whether the file still existed, and the schema version of a database.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        if _is_sqlite(path):
            return True, _copy_database(path, target)
        shutil.copy2(path, target)
    except FileNotFoundError:
        return False, None
    return True, None


def _is_sqlite(path: Path) -> bool:
    """SQLite by its header, whatever the file is called."""
    with path.open("rb") as file:
        return file.read(len(_SQLITE_HEADER)) == _SQLITE_HEADER


def _copy_database(source: Path, target: Path) -> int:
    """Copies a database consistently and returns its schema version (BAK-02, BAK-03).

    The copy is checked with `integrity_check` (DAT-14): a damaged database is reported instead of
    being kept as if it were a good backup.
    """
    try:
        with (
            closing(reading(source, timeout=_BUSY_SECONDS)) as reader,
            closing(sqlite3.connect(target)) as copy,
        ):
            reader.backup(copy)  # in one step: a step-wise copy restarts at every commit
            copy.execute("PRAGMA journal_mode = DELETE")
            problems = [row[0] for row in copy.execute("PRAGMA integrity_check")]
            version = int(copy.execute("PRAGMA user_version").fetchone()[0])
    except sqlite3.Error as error:
        raise AdapterError("backup_unreadable", path=str(source)) from error
    if problems != ["ok"]:
        raise AdapterError("backup_database_damaged", path=str(source), detail=problems[0])
    return version


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
