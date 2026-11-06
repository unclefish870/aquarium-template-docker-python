"""Backup, verify, list and restore on temporary volumes (backup module, BAK-02 to BAK-09)."""

import io
import json
import sqlite3
import tarfile
import threading
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.kernel.errors import AdapterError, BlockedError, UnsupportedVersionError
from app.kernel.events import Event
from app.kernel.program import ProgramInfo
from app.modules.backup import (
    BackupCheck,
    BackupDamagedError,
    BackupInfo,
    BackupNotFoundError,
    CreateBackup,
    Keep,
    ListBackups,
    RestoreBackup,
    VerifyBackup,
)
from app.modules.backup.adapters.local_data import LocalData
from app.modules.backup.adapters.program_state import MaintenanceFlag, NoRunningJobs
from app.modules.backup.adapters.tar_archives import TarArchiveStore
from app.platform import locks
from app.platform.file_cache import FileCache
from conftest import logged

PROGRAM = ProgramInfo("myprog", "1.4.0", "3.14.8", "x86_64")


class Clock:
    """A clock that stands still unless moved: backups in the same second must not collide."""

    def __init__(self) -> None:
        self.now = datetime(2026, 10, 19, 14, 30, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


class Jobs:
    def __init__(self, *running: int) -> None:
        self.ids = running

    def running(self) -> tuple[int, ...]:
        return self.ids


class Volumes:
    """A data and a backup volume with a database, settings, a log and a lock."""

    def __init__(self, root: Path, *, keep: Keep = Keep(10, 0, 0, 0)) -> None:  # noqa: B008
        self.data, self.backups = root / "data", root / "backups"
        self.backups.mkdir(parents=True)
        (self.data / "settings").mkdir(parents=True)
        (self.data / "logs").mkdir()
        (self.data / "locks").mkdir()
        (self.data / "settings" / "notes.xml").write_text(
            '<settings schemaVersion="1"/>', encoding="utf-8"
        )
        (self.data / "logs" / "app.log").write_text("log", encoding="utf-8")
        (self.data / "locks" / "job-1.lock").write_text("", encoding="utf-8")
        self.database = self.data / "program.sqlite"
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("CREATE TABLE note (text TEXT)")
            connection.execute("INSERT INTO note VALUES ('kept')")
            connection.execute("PRAGMA user_version = 2")
        self.source = LocalData(self.data, self.backups, ("logs", "dumps"), self.data / "locks")
        self.archives = TarArchiveStore(self.backups, self.data, PROGRAM.name)
        self.clock = Clock()
        self.create = CreateBackup(self.source, self.archives, PROGRAM, keep, self.clock)
        self.migrated: list[bool] = []
        self.jobs = Jobs()

    def restore(self) -> RestoreBackup:
        return RestoreBackup(
            self.archives,
            self.source,
            self.create,
            PROGRAM,
            supported={"program.sqlite": 2},
            jobs=self.jobs,
            maintenance=MaintenanceFlag(self.data / "locks"),
            migrate=lambda: self.migrated.append(True),
        )

    def notes(self) -> list[str]:
        with closing(sqlite3.connect(self.database)) as connection, connection:
            return [row[0] for row in connection.execute("SELECT text FROM note")]


@pytest.fixture
def volumes(tmp_path: Path) -> Volumes:
    return Volumes(tmp_path)


def test_a_backup_holds_the_data_without_logs_and_locks(
    volumes: Volumes, events: pytest.LogCaptureFixture
) -> None:
    report = volumes.create()
    assert report.created
    assert report.name == "myprog-1.4.0-backup-2026-10-19T14-30-01Z.tar.gz"
    manifest = volumes.archives.manifest(report.name)
    assert [f.path for f in manifest.files] == ["program.sqlite", "settings/notes.xml"]
    assert manifest.schemas == {"program.sqlite": 2}
    assert manifest.reason == "manual"
    with tarfile.open(volumes.backups / report.name) as tar:
        names = tar.getnames()
        sums = tar.extractfile("SHA256SUMS").read().decode()  # type: ignore[union-attr]
    assert names[:2] == ["manifest.json", "SHA256SUMS"]
    assert sums == manifest.sha256sums()
    created = next(r for r in events.records if r.msg is Event.BACKUP_CREATED)
    assert vars(created)["files"] == 2
    assert sorted(p.name for p in volumes.backups.iterdir()) == [report.name]


def test_a_file_kept_out_is_not_backed_up_and_a_restore_keeps_the_current_one(
    volumes: Volumes,
) -> None:
    key = volumes.data / "web" / "secret_key"
    key.parent.mkdir()
    key.write_text("old key", encoding="utf-8")
    (volumes.data / "web" / "password").write_text("hash", encoding="utf-8")
    volumes.source = LocalData(
        volumes.data, volumes.backups, (), volumes.data / "locks", kept_out=("web/secret_key",)
    )
    volumes.create = CreateBackup(
        volumes.source, volumes.archives, PROGRAM, Keep(10, 0, 0, 0), volumes.clock
    )
    name = volumes.create().name
    assert "web/secret_key" not in [f.path for f in volumes.archives.manifest(name).files]
    key.write_text("new key", encoding="utf-8")
    volumes.restore()(name)
    assert key.read_text(encoding="utf-8") == "new key"
    assert (volumes.data / "web" / "password").read_text(encoding="utf-8") == "hash"


def test_backups_in_the_same_second_get_their_own_names(volumes: Volumes) -> None:
    first, second = volumes.create(), volumes.create()
    assert first.name.endswith("14-30-01Z.tar.gz")
    assert second.name.endswith("14-30-02Z.tar.gz")
    with pytest.raises(AdapterError) as raised:
        volumes.archives.write(first.name, volumes.archives.manifest(first.name), volumes.data)
    assert raised.value.message_key == "backup_exists"


def test_a_name_another_backup_took_meanwhile_moves_to_the_next_second(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BAK-03: two backups in the same second chose the same name; the second one fails no more."""
    first = volumes.create().name
    real = volumes.archives.list
    stale: list[tuple[BackupInfo, ...]] = [()]  # the listing before the first one was written
    monkeypatch.setattr(volumes.archives, "list", lambda: stale.pop() if stale else real())
    second = volumes.create()
    assert second.created
    assert second.name != first
    assert len(list(volumes.backups.glob("*.tar.gz"))) == 2


def test_a_backup_before_an_update_carries_the_version_of_the_data(volumes: Volumes) -> None:
    report = volumes.create(reason="update", version="1.3.2")
    assert report.name == "myprog-1.3.2-backup-2026-10-19T14-30-01Z.tar.gz"
    assert volumes.archives.manifest(report.name).version == "1.3.2"
    assert [b.version for b in volumes.archives.list()] == ["1.3.2"]
    damaged = volumes.create(reason="update", version="1.3-2")  # no version name: the program's
    assert damaged.name.startswith("myprog-1.4.0-backup-")


def test_a_dry_run_names_the_backup_and_writes_nothing(volumes: Volumes) -> None:
    report = volumes.create(dry_run=True)
    assert (report.created, report.files) == (False, 2)
    assert list(volumes.backups.iterdir()) == []


def test_the_clean_up_follows_backup_keep(tmp_path: Path) -> None:
    volumes = Volumes(tmp_path, keep=Keep(2, 0, 0, 0))
    names = []
    for _ in range(3):
        volumes.clock.now += timedelta(minutes=1)
        names.append(volumes.create().name)
    volumes.clock.now += timedelta(minutes=1)
    assert volumes.create(dry_run=True).removed == (names[1],)
    fourth = volumes.create()
    assert set(fourth.removed) == {names[1]}
    listing = ListBackups(volumes.archives, str(volumes.backups))()
    assert [info.name for info in listing.backups] == [fourth.name, names[2]]
    assert [i.name for i in ListBackups(volumes.archives, "")(reverse=True, limit=1).backups] == [
        names[2]
    ]
    assert listing.same_device  # both volumes are in the same temporary folder


def test_the_new_backup_stays_even_when_the_clock_went_back(volumes: Volumes) -> None:
    volumes.clock.now += timedelta(days=1)
    volumes.create()
    volumes.clock.now -= timedelta(days=2)
    report = volumes.create()
    assert report.name not in report.removed
    assert (volumes.backups / report.name).exists()


def test_a_sound_backup_verifies(volumes: Volumes) -> None:
    name = volumes.create().name
    report = VerifyBackup(volumes.archives)(name)
    assert (report.files, report.problems) == (2, ())
    with pytest.raises(BackupNotFoundError):
        VerifyBackup(volumes.archives)("missing.tar.gz")
    with pytest.raises(BackupNotFoundError):
        VerifyBackup(volumes.archives)(f"../backups/{name}")


def _rewrite(archive: Path, change: object, rename: dict[str, str] | None = None) -> None:
    """Rewrites an archive: `change(name, data)` returns new data, `rename` gives new names."""
    with tarfile.open(archive) as tar:
        members = [(m, tar.extractfile(m).read()) for m in tar.getmembers()]  # type: ignore[union-attr]
    with tarfile.open(archive, "w:gz") as tar:
        for member, data in members:
            new = change(member.name, data)  # type: ignore[operator]
            if new is not None:
                member.size = len(new)
                member.name = (rename or {}).get(member.name, member.name)
                tar.addfile(member, io.BytesIO(new))


def test_a_changed_file_fails_verification_and_restore(volumes: Volumes) -> None:
    name = volumes.create().name
    _rewrite(
        volumes.backups / name,
        lambda member, data: b"<x/>" if member.endswith("notes.xml") else data,
    )
    report = VerifyBackup(volumes.archives)(name)
    assert any("notes.xml" in problem for problem in report.problems)
    assert report.exit_status() == 5
    with pytest.raises(BackupDamagedError):
        volumes.restore()(name, dry_run=False)
    assert volumes.notes() == ["kept"]  # nothing was replaced
    with pytest.raises(BackupDamagedError):
        volumes.restore()(name, dry_run=True)
    preview = volumes.restore()(name, dry_run=True, verify=False)  # the web's preview
    assert "settings/notes.xml" in preview.files
    with pytest.raises(BackupDamagedError):
        volumes.restore()(name, verify=False)  # a restore always checks


def test_the_last_check_is_kept_until_the_archive_changes(volumes: Volumes) -> None:
    """DAT-18: the list shows the last check without reading the archive again (file cache)."""
    checks = FileCache(volumes.data / "cache", 1)
    archives = TarArchiveStore(
        volumes.backups, volumes.data, PROGRAM.name, checks=checks, now=volumes.clock
    )
    name = volumes.create().name
    assert archives.list()[0].checked is None
    VerifyBackup(archives)(name)
    assert archives.list()[0].checked == BackupCheck(volumes.clock.now, True, 2, 0)
    _rewrite(
        volumes.backups / name,
        lambda member, data: b"<x/>" if member.endswith("notes.xml") else data,
    )
    assert archives.list()[0].checked is None  # another archive under the same name
    VerifyBackup(archives)(name)
    damaged = archives.list()[0].checked
    assert damaged is not None
    assert (damaged.sound, damaged.problems) == (False, 1)


def test_a_restore_never_trusts_the_kept_check(volumes: Volumes) -> None:
    """DAT-18: a check the cache claims sound, also a forged one, never spares the restore's."""
    checks = FileCache(volumes.data / "cache", 1)
    volumes.archives = TarArchiveStore(
        volumes.backups, volumes.data, PROGRAM.name, checks=checks, now=volumes.clock
    )
    name = volumes.create().name
    VerifyBackup(volumes.archives)(name)
    entry = next((volumes.data / "cache").rglob("*.json"))
    kept = entry.read_text(encoding="utf-8")
    _rewrite(
        volumes.backups / name,
        lambda member, data: b"<x/>" if member.endswith("notes.xml") else data,
    )
    info = (volumes.backups / name).stat()
    key = f"backup-check:{name}:{info.st_size}:{info.st_mtime_ns}:{info.st_ino}"
    checks.set(key, json.loads(kept)["value"])  # forged: the changed archive claims sound
    checked = volumes.archives.list()[0].checked
    assert checked is not None
    assert checked.sound
    with pytest.raises(BackupDamagedError):
        volumes.restore()(name, verify=False)
    assert volumes.notes() == ["kept"]
    # The file cache is never backed up: nothing in it is needed to restore.
    assert not any(f.path.startswith("cache/") for f in volumes.archives.manifest(name).files)


def test_a_truncated_archive_is_damaged(volumes: Volumes) -> None:
    name = volumes.create().name
    path = volumes.backups / name
    path.write_bytes(path.read_bytes()[:200])
    assert VerifyBackup(volumes.archives)(name).problems
    with pytest.raises(BackupDamagedError):
        volumes.archives.manifest(name)


def test_a_restore_brings_back_the_state_and_keeps_a_safety_backup(
    volumes: Volumes, events: pytest.LogCaptureFixture
) -> None:
    name = volumes.create().name
    with closing(sqlite3.connect(volumes.database)) as connection, connection:
        connection.execute("INSERT INTO note VALUES ('later')")
    (volumes.data / "new.txt").write_text("created after the backup", encoding="utf-8")
    preview = volumes.restore()(name, dry_run=True)
    assert not preview.restored
    assert "new.txt" in preview.replaced
    report = volumes.restore()(name)
    assert report.restored
    assert volumes.notes() == ["kept"]
    assert not (volumes.data / "new.txt").exists()
    assert (volumes.data / "logs" / "app.log").exists()  # excluded folders stay
    assert (volumes.data / "locks" / "job-1.lock").exists()
    assert volumes.migrated == [True]
    safety = volumes.archives.manifest(report.safety_backup or "")
    assert safety.reason == "restore"
    assert "new.txt" in [f.path for f in safety.files]
    assert not (volumes.data / "locks" / "maintenance").exists()
    assert Event.BACKUP_RESTORED in [r.msg for r in events.records]
    assert sorted(p.name for p in volumes.data.iterdir()) == [
        "locks",
        "logs",
        "program.sqlite",
        "settings",
    ]


def test_a_restore_is_refused_while_jobs_run(volumes: Volumes) -> None:
    name = volumes.create().name
    volumes.jobs = Jobs(3)
    with pytest.raises(BlockedError):
        volumes.restore()(name)


def test_a_backup_from_a_newer_version_is_refused(volumes: Volumes) -> None:
    with closing(sqlite3.connect(volumes.database)) as connection, connection:
        connection.execute("PRAGMA user_version = 5")
    name = volumes.create().name
    with pytest.raises(UnsupportedVersionError):
        volumes.restore()(name, dry_run=True)


def test_a_failing_switch_puts_the_data_back(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = volumes.create().name
    (volumes.data / "new.txt").write_text("x", encoding="utf-8")
    original = Path.rename
    calls = {"count": 0}

    def flaky(self: Path, target: Path) -> Path:
        calls["count"] += 1
        if calls["count"] == 4:  # after moving the current entries aside, while moving in
            raise OSError(28, "No space left on device")
        return original(self, target)

    monkeypatch.setattr(Path, "rename", flaky)
    with pytest.raises(AdapterError) as raised:
        volumes.restore()(name)
    monkeypatch.undo()
    assert raised.value.message_key == "restore_failed"
    assert (volumes.data / "new.txt").read_text(encoding="utf-8") == "x"
    assert volumes.notes() == ["kept"]
    assert not [p for p in volumes.data.iterdir() if p.name.startswith(".restore-")]


def test_an_entry_that_vanishes_before_it_is_moved_aside_is_no_failure(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SQLite removes the -shm of a database when its last connection closes, also mid-switch."""
    name = volumes.create().name
    side = volumes.data / "program.sqlite-shm"
    listed, moved = LocalData._entries, Path.rename

    def opened_meanwhile(self: LocalData) -> list[Path]:
        side.write_bytes(b"")  # another thread of the process has the database open
        return listed(self)

    def closed_meanwhile(self: Path, target: Path) -> Path:
        side.unlink(missing_ok=True)  # and closes it while the switch moves the first entry
        return moved(self, target)

    restore = volumes.restore()
    monkeypatch.setattr(LocalData, "_entries", opened_meanwhile)
    monkeypatch.setattr(Path, "rename", closed_meanwhile)
    restore(name)
    monkeypatch.undo()
    assert volumes.notes() == ["kept"]
    assert not [p for p in volumes.data.iterdir() if p.name.startswith(".restore-")]


def test_a_full_disk_leaves_no_half_archive(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch, events: pytest.LogCaptureFixture
) -> None:
    def full(*_args: object, **_kwargs: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(tarfile.TarFile, "add", full)
    with pytest.raises(AdapterError) as raised:
        volumes.create()
    assert raised.value.message_key == "backup_unwritable"
    assert list(volumes.backups.iterdir()) == []
    assert Event.BACKUP_FAILED in [r.msg for r in events.records]


def test_without_the_jobs_block_no_job_runs() -> None:
    assert NoRunningJobs().running() == ()


def test_the_backup_events_carry_their_fields(
    volumes: Volumes, events: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = volumes.create(reason="scheduled")
    created = logged(events, Event.BACKUP_CREATED)
    assert int(str(created.pop("ms"))) < 60_000
    assert created == {
        "backup": report.name,
        "reason": "scheduled",
        "files": 2,
        "size": report.size,
        "removed": 0,
    }
    assert report.size == (volumes.backups / report.name).stat().st_size
    monkeypatch.setattr(tarfile.TarFile, "add", _full)
    volumes.clock.now += timedelta(seconds=5)
    with pytest.raises(AdapterError):
        volumes.create(reason="migration")
    assert logged(events, Event.BACKUP_FAILED) == {
        "backup": "myprog-1.4.0-backup-2026-10-19T14-30-06Z.tar.gz",
        "reason": "migration",
        "error": "backup_unwritable",
    }


def _full(*_args: object, **_kwargs: object) -> None:
    raise OSError(28, "No space left on device")


def test_a_restore_is_logged_and_names_the_running_jobs(
    volumes: Volumes, events: pytest.LogCaptureFixture
) -> None:
    name = volumes.create().name
    volumes.clock.now += timedelta(seconds=1)
    report = volumes.restore()(name)
    assert logged(events, Event.BACKUP_RESTORED) == {
        "backup": name,
        "files": 2,
        "safety_backup": report.safety_backup,
    }
    assert (report.version, report.files) == (
        "1.4.0",
        ("program.sqlite", "settings/notes.xml"),
    )
    volumes.jobs = Jobs(3, 5)
    with pytest.raises(BlockedError) as raised:
        volumes.restore()(name)
    assert (raised.value.message_key, raised.value.params) == (
        "restore_jobs_running",
        {"jobs": "3, 5"},
    )


@pytest.mark.parametrize(
    "name", ["", ".", "..", "a/b.tar.gz", "../x.tar.gz", "/storage/backups/x.tar.gz"]
)
def test_only_file_names_in_the_backup_folder_are_accepted(volumes: Volumes, name: str) -> None:
    with pytest.raises(BackupNotFoundError) as raised:
        VerifyBackup(volumes.archives)(name)
    assert (raised.value.message_key, raised.value.params) == ("backup_not_found", {"name": name})


def test_a_list_names_its_folder_and_a_sound_report_succeeds(volumes: Volumes) -> None:
    name = volumes.create().name
    assert ListBackups(volumes.archives, "/storage/backups")().folder == "/storage/backups"
    assert VerifyBackup(volumes.archives)(name).exit_status() == 0


def test_an_encrypted_backup_is_named_so(volumes: Volumes) -> None:
    create = CreateBackup(
        volumes.source, volumes.archives, PROGRAM, Keep(1, 0, 0, 0), volumes.clock, encrypted=True
    )
    assert create(dry_run=True).name.endswith(".tar.gz.enc")


def test_the_snapshot_is_consistent_while_another_connection_writes(volumes: Volumes) -> None:
    ready, done = threading.Event(), threading.Event()

    def writer() -> None:
        connection = sqlite3.connect(volumes.database, isolation_level=None)
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("INSERT INTO note VALUES ('uncommitted')")
            ready.set()
            done.wait(5)
            connection.execute("ROLLBACK")  # the snapshot must never contain it
        finally:
            connection.close()

    thread = threading.Thread(target=writer)
    thread.start()
    ready.wait(5)
    try:
        with volumes.source.snapshot() as snapshot:
            copy = snapshot.folder / "program.sqlite"
            with closing(sqlite3.connect(copy)) as connection:
                assert connection.execute("SELECT text FROM note").fetchall() == [("kept",)]
                assert connection.execute("PRAGMA journal_mode").fetchone() == ("delete",)
            assert snapshot.schemas["program.sqlite"] == 2
    finally:
        done.set()
        thread.join()


def test_a_restore_never_removes_the_archive_it_restores(tmp_path: Path) -> None:
    """BAK-04 with the shipped clean-up: three backups on one day, the oldest restored."""
    volumes = Volumes(tmp_path, keep=Keep(3, 7, 4, 6))
    names = []
    for _ in range(3):
        volumes.clock.now += timedelta(minutes=1)
        names.append(volumes.create().name)
    volumes.clock.now += timedelta(minutes=1)
    report = volumes.restore()(names[0])
    assert report.restored
    assert (volumes.backups / names[0]).exists()


def test_a_damaged_archive_costs_no_safety_backup(volumes: Volumes) -> None:
    name = volumes.create().name
    _rewrite(volumes.backups / name, lambda m, d: b"x" if m.endswith(".xml") else d)
    before = sorted(p.name for p in volumes.backups.iterdir())
    with pytest.raises(BackupDamagedError):
        volumes.restore()(name)
    assert sorted(p.name for p in volumes.backups.iterdir()) == before


def test_a_job_holding_the_data_blocks_a_restore_atomically(volumes: Volumes) -> None:
    name = volumes.create().name
    with (
        locks.held(volumes.data / "locks" / locks.DATA, shared=True),
        pytest.raises(BlockedError) as raised,
    ):
        volumes.restore()(name)
    assert raised.value.message_key == "restore_jobs_running"
    assert volumes.notes() == ["kept"]


def test_a_flag_left_by_a_killed_restore_does_not_block_the_web(volumes: Volumes) -> None:
    folder = volumes.data / "locks"
    flag = MaintenanceFlag(folder)
    (folder / "maintenance").write_text("4242\n", encoding="utf-8")
    assert not flag.is_active()
    with flag.active() as free:
        assert free
        assert flag.is_active()
    (folder / "maintenance").write_text("4242\n", encoding="utf-8")
    volumes.restore()(volumes.create().name)
    assert not (folder / "maintenance").exists()


def test_a_full_disk_while_extracting_leaves_the_data(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = volumes.create().name
    volumes.clock.now += timedelta(seconds=1)
    original = Path.open

    def full(self: Path, *args: Any, **kwargs: Any) -> Any:
        if args[:1] == ("xb",):
            raise OSError(28, "No space left on device")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", full)
    with pytest.raises(AdapterError) as raised:
        volumes.restore()(name)
    monkeypatch.undo()
    assert raised.value.message_key == "restore_failed"
    assert volumes.notes() == ["kept"]
    assert not [p for p in volumes.data.iterdir() if p.name.startswith(".restore-")]


def test_a_switch_a_killed_process_left_is_rolled_back(volumes: Volumes) -> None:
    """BAK-04: the journal names every step; the next start puts the old data back."""
    name = volumes.create().name
    with volumes.source.staging() as folder:
        volumes.archives.extract(name, folder)
        (volumes.data / "new.txt").write_text("after the backup", encoding="utf-8")
        aside = volumes.data / ".restore-old-test"
        aside.mkdir()
        journal = {
            "aside": aside.name,
            "staging": folder.name,
            "old": ["new.txt", "settings", "program.sqlite"],
            "new": ["settings", "program.sqlite"],
        }
        (volumes.data / ".restore-journal").write_text(json.dumps(journal), encoding="utf-8")
        # killed after moving two entries aside and one new entry in
        (volumes.data / "program.sqlite").rename(aside / "program.sqlite")
        (volumes.data / "settings").rename(aside / "settings")
        (folder / "settings").rename(volumes.data / "settings")
    volumes.source.recover()
    assert volumes.notes() == ["kept"]
    assert (volumes.data / "new.txt").exists()
    assert sorted(p.name for p in volumes.data.iterdir()) == [
        "locks",
        "logs",
        "new.txt",
        "program.sqlite",
        "settings",
    ]


def test_recovery_waits_while_the_data_is_in_use(volumes: Volumes) -> None:
    leftover = volumes.data / ".restore-abcd"
    leftover.mkdir()
    with locks.held(volumes.data / "locks" / locks.DATA, shared=True):
        volumes.source.recover()
    assert leftover.exists()
    volumes.source.recover()
    assert not leftover.exists()


def test_recovery_with_nothing_left_never_takes_the_data_lock(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every process starts with it; a job starting at that moment must find the lock free."""

    def taken(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the data lock was taken")

    monkeypatch.setattr(locks, "held", taken)
    volumes.source.recover()


def test_an_archive_member_out_of_the_folder_is_refused(volumes: Volumes) -> None:
    name = volumes.create().name

    def escape(member: str, data: bytes) -> bytes:
        if member == "manifest.json":
            document = json.loads(data)
            document["files"][0]["path"] = "../escaped"
            return json.dumps(document).encode()
        return data

    _rewrite(
        volumes.backups / name,
        escape,
        rename={"data/settings/notes.xml": "data/../escaped"},
    )
    with pytest.raises(BackupDamagedError):
        volumes.archives.extract(name, volumes.data / "target")
    assert not (volumes.data / "escaped").exists()


def test_an_archive_with_a_link_is_refused(volumes: Volumes) -> None:
    name = volumes.create().name
    path = volumes.backups / name
    with tarfile.open(path) as tar:
        members = [(m, tar.extractfile(m).read()) for m in tar.getmembers()]  # type: ignore[union-attr]
    with tarfile.open(path, "w:gz") as tar:
        for member, data in members:
            tar.addfile(member, io.BytesIO(data))
        link = tarfile.TarInfo("data/link")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        tar.addfile(link)
    with pytest.raises(BackupDamagedError):
        volumes.archives.extract(name, volumes.data / "target")


def test_a_damaged_database_is_reported_instead_of_backed_up(volumes: Volumes) -> None:
    """DAT-14: every backup checks the copy of each database with `integrity_check`."""
    with closing(sqlite3.connect(volumes.database)) as connection, connection:
        connection.execute("CREATE TABLE tag (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
        connection.execute("CREATE INDEX tag_name ON tag (name)")
        connection.executemany(
            "INSERT INTO tag (name) VALUES (?)", [(f"t{n:04}",) for n in range(50)]
        )
        connection.execute("PRAGMA journal_mode = DELETE")
        (root,) = connection.execute(
            "SELECT rootpage FROM sqlite_schema WHERE name = 'tag_name'"
        ).fetchone()
        page = connection.execute("PRAGMA page_size").fetchone()[0]
    with volumes.database.open("r+b") as file:  # wipe the index's entries, not its page header
        file.seek(root * page - 300)  # the entries fill the page from its end
        file.write(b"\x00" * 300)
    with pytest.raises(AdapterError) as raised:
        volumes.create()
    assert raised.value.message_key == "backup_database_damaged"
    assert raised.value.params["path"] == str(volumes.database)
