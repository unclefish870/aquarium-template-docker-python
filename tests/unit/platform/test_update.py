"""A new version on old data: backup and copies first, put back if a migration fails (DAT-04)."""

import os
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import pytest

from app.kernel.errors import UpdateFailedError
from app.platform import locks
from app.platform.config_files import ConfigFiles
from app.platform.database import DatabaseError
from app.platform.update import ProgramUpdate


class Backups:
    def __init__(self) -> None:
        self.made = 0
        self.versions: list[str | None] = []

    def __call__(self, version: str | None) -> str:
        self.made += 1
        self.versions.append(version)
        return f"app-{version}-backup-{self.made}.tar.gz"


@pytest.fixture
def config(tmp_path: Path) -> Path:
    return tmp_path


def _update(
    config: Path, backups: Backups, version: str = "2.0.0", *, too_new: bool = False
) -> ProgramUpdate:
    return ProgramUpdate(
        config / "program.version",
        config / "update",
        [config / "core.sqlite", config / "program.sqlite"],
        version,
        backups,
        lock=config / "locks" / "update.lock",
        too_new=lambda: too_new,
        files=ConfigFiles(config),
    )


def _crash(update: ProgramUpdate) -> None:
    """Ends an update as a crash would: the process is gone, and its lock with it."""
    if update._held is not None:
        os.close(update._held)
        update._held = None


def _database(path: Path, value: str) -> None:
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS t (v TEXT)")
        connection.execute("DELETE FROM t")
        connection.execute("INSERT INTO t VALUES (?)", (value,))


def _value(path: Path) -> str:
    with closing(sqlite3.connect(path)) as connection:
        return str(connection.execute("SELECT v FROM t").fetchone()[0])


def test_a_first_start_without_data_backs_up_nothing_and_records_the_version(config: Path) -> None:
    backups = Backups()
    update = _update(config, backups)
    update.begin()
    assert not update.running
    update.finish()
    assert backups.made == 0
    assert (config / "program.version").read_text(encoding="utf-8") == "2.0.0\n"


def test_the_same_version_starts_without_a_backup(config: Path) -> None:
    _database(config / "core.sqlite", "old")
    (config / "program.version").write_text("2.0.0\n", encoding="utf-8")
    backups = Backups()
    _update(config, backups).begin()
    assert backups.made == 0
    assert not (config / "update").exists()


def test_another_version_backs_up_and_copies_before_the_migration(config: Path) -> None:
    _database(config / "core.sqlite", "old")
    (config / "program.version").write_text("1.0.0\n", encoding="utf-8")
    backups = Backups()
    update = _update(config, backups)
    update.begin()
    assert backups.versions == ["1.0.0"]  # the backup holds the data of the previous version
    assert (config / "update" / "core.sqlite").is_file()
    _database(config / "core.sqlite", "migrated")
    update.finish()
    assert not (config / "update").exists()
    assert _value(config / "core.sqlite") == "migrated"
    assert (config / "program.version").read_text(encoding="utf-8") == "2.0.0\n"


def test_data_without_a_recorded_version_counts_as_an_update(config: Path) -> None:
    _database(config / "program.sqlite", "old")
    backups = Backups()
    _update(config, backups).begin()
    assert backups.versions == [None]


def test_a_failed_migration_puts_every_database_back(config: Path) -> None:
    _database(config / "core.sqlite", "old core")
    _database(config / "program.sqlite", "old program")
    (config / "program.version").write_text("1.0.0\n", encoding="utf-8")
    update = _update(config, Backups())
    update.begin()
    _database(config / "core.sqlite", "migrated")
    _database(config / "program.sqlite", "half migrated")
    error = update.fail(DatabaseError("migration_failed", file="x", detail="boom"))
    assert isinstance(error, UpdateFailedError)
    assert error.params == {
        "version": "2.0.0",
        "previous": "1.0.0",
        "backup": "app-1.0.0-backup-1.tar.gz",
        "detail": "migration_failed",
    }
    assert _value(config / "core.sqlite") == "old core"
    assert _value(config / "program.sqlite") == "old program"
    assert not update.running
    assert (config / "program.version").read_text(encoding="utf-8") == "1.0.0\n"


def test_a_database_the_update_created_is_removed_again(config: Path) -> None:
    _database(config / "core.sqlite", "old")
    (config / "program.version").write_text("1.0.0\n", encoding="utf-8")
    update = _update(config, Backups())
    update.begin()
    _database(config / "program.sqlite", "new")
    update.fail(RuntimeError())
    assert not (config / "program.sqlite").exists()


def test_a_start_after_a_crash_in_the_update_puts_the_copies_back_first(config: Path) -> None:
    _database(config / "core.sqlite", "old")
    (config / "program.version").write_text("1.0.0\n", encoding="utf-8")
    crashed = _update(config, Backups())
    crashed.begin()
    _database(config / "core.sqlite", "half migrated")
    _crash(crashed)
    backups = Backups()
    again = _update(config, backups)
    again.begin()
    assert backups.made == 1  # the version still differs: a new backup of the old data
    assert _value(config / "core.sqlite") == "old"


def test_a_failed_backup_leaves_everything_as_it_was(config: Path) -> None:
    _database(config / "core.sqlite", "old")

    def failing(_version: str | None) -> str:
        raise DatabaseError("backup_unwritable", folder="x")

    update = ProgramUpdate(
        config / "program.version",
        config / "update",
        [config / "core.sqlite"],
        "2.0.0",
        failing,
        lock=config / "locks" / "update.lock",
        too_new=lambda: False,
        files=ConfigFiles(config),
    )
    with pytest.raises(DatabaseError):
        update.begin()
    assert not update.running
    assert not (config / "program.version").exists()


def test_a_start_after_a_cut_off_copy_leaves_every_database_as_it_is(config: Path) -> None:
    # Stopped while copying: no list, no rename, a half copy of one database only.
    _database(config / "core.sqlite", "old core")
    _database(config / "program.sqlite", "old program")
    (config / "program.version").write_text("1.0.0\n", encoding="utf-8")
    (config / "update.partial").mkdir()
    (config / "update.partial" / "core.sqlite").write_bytes(b"SQLite format 3\x00 cut off")
    backups = Backups()
    again = _update(config, backups)
    again.begin()
    assert not (config / "update.partial").exists()
    assert _value(config / "core.sqlite") == "old core"
    assert _value(config / "program.sqlite") == "old program"
    assert again.running  # the update starts again, from the data as it was
    assert backups.made == 1


def test_copies_without_their_list_put_back_what_they_have_and_remove_nothing(config: Path) -> None:
    _database(config / "core.sqlite", "migrated")
    _database(config / "program.sqlite", "program")
    (config / "update").mkdir()
    _database(config / "update" / "core.sqlite", "old")
    _update(config, Backups()).begin()
    assert _value(config / "core.sqlite") == "old"
    assert _value(config / "program.sqlite") == "program"


def test_another_process_waits_until_the_update_is_done(config: Path) -> None:
    _database(config / "core.sqlite", "old")
    (config / "program.version").write_text("1.0.0\n", encoding="utf-8")
    update = _update(config, Backups())
    update.begin()  # holds the lock, as `serve` does across its preparing child
    other = _update(config, Backups())
    began = threading.Event()

    def start_other() -> None:
        other.begin()
        began.set()

    thread = threading.Thread(target=start_other)
    thread.start()
    assert not began.wait(0.3)  # it neither takes the copies for a crash's nor puts them back
    assert update.running
    _database(config / "core.sqlite", "migrated")
    update.finish()
    thread.join(5)
    assert began.is_set()
    assert not other.running  # the version is the same now: nothing to do
    assert _value(config / "core.sqlite") == "migrated"


def test_the_lock_is_free_again_without_an_update_and_after_one(config: Path) -> None:
    lock = config / "locks" / "update.lock"
    _update(config, Backups()).begin()
    assert not locks.is_held(lock)
    _database(config / "core.sqlite", "old")
    (config / "program.version").write_text("1.0.0\n", encoding="utf-8")
    update = _update(config, Backups())
    update.begin()
    assert locks.is_held(lock)
    update.fail(RuntimeError())
    assert not locks.is_held(lock)


def test_an_older_version_on_newer_data_backs_up_nothing(config: Path) -> None:
    _database(config / "core.sqlite", "new")
    (config / "program.version").write_text("2.0.0\n", encoding="utf-8")
    backups = Backups()
    update = _update(config, backups, "1.0.0", too_new=True)
    update.begin()
    assert backups.made == 0
    assert not update.running


def test_the_same_update_again_after_a_failure_reuses_its_backup(config: Path) -> None:
    _database(config / "core.sqlite", "old")
    (config / "program.version").write_text("1.0.0\n", encoding="utf-8")
    backups = Backups()
    first = _update(config, backups)
    first.begin()
    first.fail(RuntimeError())
    second = _update(config, backups)
    second.begin()
    assert backups.made == 1  # a restart loop does not push the backup out of the rotation
    error = second.fail(RuntimeError())
    assert error.params["backup"] == "app-1.0.0-backup-1.tar.gz"
    third = _update(config, backups, "2.0.1")  # another version is another update
    third.begin()
    assert backups.made == 2
    third.finish()
    assert not (config / "update.failed").exists()


def test_a_failed_copy_releases_the_lock(config: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _database(config / "core.sqlite", "old")
    (config / "program.version").write_text("1.0.0\n", encoding="utf-8")

    def full(_files: ConfigFiles, _folder: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(ConfigFiles, "make_folder", full)
    update = _update(config, Backups())
    with pytest.raises(OSError):
        update.begin()
    assert not locks.is_held(config / "locks" / "update.lock")
    assert not update.running
    assert [path.name for path in (config / "locks").iterdir()] == ["update.lock"]
