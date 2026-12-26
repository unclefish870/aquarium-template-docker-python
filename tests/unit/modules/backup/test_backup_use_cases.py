"""Backup, verify, list and restore on temporary volumes (backup module, BAK-02 to BAK-09)."""

import dataclasses
import hashlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
import threading
import zlib
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

# Any (QUA-02): stand-ins that pass on any arguments.
from typing import Any

import pytest

from app.catalog.schema import from_json, to_json
from app.kernel.errors import (
    AdapterError,
    BlockedError,
    ConfigError,
    DomainError,
    UnsupportedVersionError,
)
from app.kernel.events import Event
from app.kernel.program import ProgramInfo
from app.modules.backup import (
    BackupCheck,
    BackupDamagedError,
    BackupInfo,
    BackupNotFoundError,
    BackupOtherKeyError,
    CreateBackup,
    DeliverBackups,
    ExternalPart,
    ExternalSnapshot,
    ListBackups,
    ManifestFile,
    RestoreBackup,
    RestoreFinding,
    RestoreReport,
    VerifyBackup,
)
from app.modules.backup.adapters import tar_archives
from app.modules.backup.adapters.local_data import LocalData
from app.modules.backup.adapters.program_state import MaintenanceFlag, NoRunningJobs
from app.modules.backup.adapters.switching import RestoreSwitching
from app.modules.backup.adapters.tar_archives import TarArchiveStore
from app.modules.backup.application.ports.backup_ports import PendingRestore
from app.platform import locks, restore_handover
from app.platform.config_files import ConfigFiles
from app.platform.database import uri
from app.platform.gateways.file_gateway import LocalArea
from app.platform.outbox import Outbox
from app.platform.restore_handover import CALLER, Handover
from app.platform.results import FILE as RESULTS
from app.platform.results import KeptResults
from app.platform.signing import KEY_FILE, SigningKey
from app.platform.volumes import PROBE_PREFIX
from conftest import logged
from kept_results import results_in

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

    def __init__(self, root: Path, *, keep: int = 10) -> None:
        self.config, self.backups = root / "config", root / "backups"
        self.backups.mkdir(parents=True)
        (self.config / "settings").mkdir(parents=True)
        (self.config / "logs").mkdir()
        (self.config / "locks").mkdir()
        (self.config / "settings" / "notes.xml").write_text(
            '<settings schemaVersion="1"/>', encoding="utf-8"
        )
        (self.config / "logs" / "app.log").write_text("log", encoding="utf-8")
        (self.config / "locks" / "job-1.lock").write_text("", encoding="utf-8")
        self.database = self.config / "core.sqlite"
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("CREATE TABLE note (text TEXT)")
            connection.execute("INSERT INTO note VALUES ('kept')")
            connection.execute("PRAGMA user_version = 2")
        self.source = LocalData(
            ConfigFiles(self.config),
            self.config / "outbox",
            ("logs",),
            self.config / "locks",
            kept_out=(str(KEY_FILE), str(RESULTS)),
        )
        self.key = SigningKey(lambda: None, ConfigFiles(self.config))
        self.archives = _store(self.config, self.backups, signer=self.key)
        self.clock = Clock()
        self.keep = keep
        self.create = CreateBackup(self.source, self.archives, PROGRAM, keep, self.clock)
        self.migrated: list[bool] = []
        self.jobs = Jobs()
        self.external: ExternalTables | None = None

    def with_external(self, external: ExternalTables) -> ExternalTables:
        """The program has its own external database from now on."""
        self.external = external
        self.create = CreateBackup(
            self.source, self.archives, PROGRAM, self.keep, self.clock, external=external
        )
        return external

    def restore(
        self, *, strict: bool = False, checks: tuple[Any, ...] = (), check_seconds: float = 60.0
    ) -> RestoreBackup:
        return RestoreBackup(
            self.archives,
            self.source,
            self.create,
            PROGRAM,
            supported={"core.sqlite": 2},
            jobs=self.jobs,
            maintenance=MaintenanceFlag(ConfigFiles(self.config).below("locks")),
            key=self.key,
            strict=strict,
            migrate=lambda: self.migrated.append(True),
            external=self.external,
            switching=RestoreSwitching(
                self.config,
                self.config.parent / "run",
                self.config / "locks" / ".instance.lock",
                (self.database,),
                close=lambda: None,
                encode=_encoded,
                decode=_decoded,
            ),
            checks=checks,
            check_seconds=check_seconds,
            clock=CLOCK,
        )

    def notes(self) -> list[str]:
        with closing(sqlite3.connect(self.database)) as connection, connection:
            return [row[0] for row in connection.execute("SELECT text FROM note")]


def _encoded(report: RestoreReport) -> tuple[int, str]:
    return 0, json.dumps(to_json(report, 1))


def _decoded(result: str) -> RestoreReport:
    return from_json(RestoreReport, json.loads(result))


@dataclass(frozen=True)
class Compared:
    """A module's answer in its own type, with the fields of `ComparedFiles`."""

    checked: int = 2
    missing: int = 0
    changed: int = 0
    unrecorded: int = 0
    examples: tuple[str, ...] = ()
    command: str = "check photo"


class Check:
    """A registered check that answers, or fails, and counts its runs and the times it got."""

    def __init__(self, name: str, answer: Compared | None, *, takes: float = 0.0) -> None:
        self.name = name
        self._answer = answer
        self._takes = takes
        self.runs = 0
        self.until: list[float] = []

    def __call__(self, until: float) -> Compared:
        self.runs += 1
        self.until.append(until)
        CLOCK.now += self._takes
        if CLOCK.now > until:
            raise TimeoutError("the time of the checks after the restore is up")
        if self._answer is None:
            raise OSError("the share is away")
        return self._answer


class _Clock:
    """Seconds that only go forward, which the checks above move on."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


CLOCK = _Clock()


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
    assert [f.path for f in manifest.files] == ["core.sqlite", "settings/notes.xml"]
    assert manifest.schemas == {"core.sqlite": 2}
    assert manifest.reason == "manual"
    with tarfile.open(volumes.backups / report.name) as tar:
        names = tar.getnames()
        text = tar.extractfile("manifest.json").read()  # type: ignore[union-attr]  # a regular file of the archive
        sums = tar.extractfile("SHA256SUMS").read().decode()  # type: ignore[union-attr]  # a regular file of the archive
    assert names[:4] == ["manifest.json", "SHA256SUMS", "SHA256SUMS.sig", "backup_signing.pub"]
    assert sums == manifest.sha256sums(text)
    assert "keys/backup_signing.key" not in names  # never in a backup (BAK-03)
    created = next(r for r in events.records if r.msg is Event.BACKUP_CREATED)
    assert vars(created)["files"] == 2
    assert sorted(p.name for p in volumes.backups.iterdir()) == [report.name]


def test_the_probe_of_a_starting_process_is_no_data_of_a_backup_or_a_restore(
    volumes: Volumes,
) -> None:
    """CTR-13: every start checks the volume with a file of its own, also beside a backup.

    Copied, it would come back with every restore; moved aside by one, the start would be refused.
    """
    probe = volumes.config / f"{PROBE_PREFIX}x1y2"
    probe.write_bytes(bytes(16))
    name = volumes.create().name
    files = [f.path for f in volumes.archives.manifest(name).files]
    assert files == ["core.sqlite", "settings/notes.xml"]
    assert volumes.source.size()[0] == len(files)
    assert probe.name not in volumes.source.current()
    volumes.restore()(name)
    assert probe.exists()


def test_a_file_that_goes_while_the_backup_measures_counts_as_nothing(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another process may remove its file between the listing and the look at its size."""
    before = volumes.source.size()
    listed = LocalData._files

    def one_gone(self: LocalData) -> Iterator[Path]:
        yield from listed(self)
        yield volumes.config / "gone.txt"

    monkeypatch.setattr(LocalData, "_files", one_gone)
    assert volumes.source.size() == before
    assert volumes.create().created


def test_an_archive_delivered_during_a_list_is_listed_all_the_same(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The delivery moves the local copy to `sent/`, also while another process lists."""
    name = volumes.create().name
    (volumes.backups / name).unlink()  # only the local copy is left
    outbox = volumes.config / "outbox" / "backups"
    (outbox / "sent" / name).rename(outbox / name)

    def then_delivered(listed: Callable[[Outbox], tuple[str, ...]]) -> Callable[[Outbox], Any]:
        def names(self: Outbox) -> tuple[str, ...]:
            found = listed(self)
            if (outbox / name).exists():
                (outbox / name).rename(outbox / "sent" / name)
            return found

        return names

    monkeypatch.setattr(Outbox, "waiting", then_delivered(Outbox.waiting))
    monkeypatch.setattr(Outbox, "sent", then_delivered(Outbox.sent))
    assert [(info.name, info.waiting) for info in volumes.archives.list()] == [(name, False)]


def test_an_archive_delivered_before_its_download_begins_is_sent_all_the_same(
    volumes: Volumes,
) -> None:
    """The answer opens the file only once it is sent; the worker may deliver it before."""
    name = volumes.create().name
    content = (volumes.backups / name).read_bytes()
    (volumes.backups / name).unlink()
    outbox = volumes.config / "outbox" / "backups"
    (outbox / "sent" / name).rename(outbox / name)
    download = volumes.archives.download(name)
    (outbox / name).rename(outbox / "sent" / name)
    with download.read(5, None) as file:
        assert file.read() == content[5:]


def test_a_file_kept_out_is_not_backed_up_and_a_restore_keeps_the_current_one(
    volumes: Volumes,
) -> None:
    key = volumes.config / "web" / "secret_key"
    key.parent.mkdir()
    key.write_text("old key", encoding="utf-8")
    (volumes.config / "web" / "password").write_text("hash", encoding="utf-8")
    volumes.source = LocalData(
        ConfigFiles(volumes.config),
        volumes.backups,
        (),
        volumes.config / "locks",
        kept_out=("web/secret_key",),
    )
    volumes.create = CreateBackup(volumes.source, volumes.archives, PROGRAM, 10, volumes.clock)
    name = volumes.create().name
    assert "web/secret_key" not in [f.path for f in volumes.archives.manifest(name).files]
    key.write_text("new key", encoding="utf-8")
    volumes.restore()(name)
    assert key.read_text(encoding="utf-8") == "new key"
    assert (volumes.config / "web" / "password").read_text(encoding="utf-8") == "hash"


def test_backups_in_the_same_second_get_their_own_names(volumes: Volumes) -> None:
    first, second = volumes.create(), volumes.create()
    assert first.name.endswith("14-30-01Z.tar.gz")
    assert second.name.endswith("14-30-02Z.tar.gz")
    with pytest.raises(AdapterError) as raised:
        volumes.archives.write(first.name, volumes.archives.manifest(first.name), volumes.config)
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
    volumes = Volumes(tmp_path, keep=2)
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
    report = VerifyBackup(volumes.archives, volumes.key)(name)
    assert (report.files, report.problems) == (2, ())
    with pytest.raises(BackupNotFoundError):
        VerifyBackup(volumes.archives, volumes.key)("missing.tar.gz")
    with pytest.raises(BackupNotFoundError):
        VerifyBackup(volumes.archives, volumes.key)(f"../backups/{name}")


def _rewrite(archive: Path, change: object, rename: dict[str, str] | None = None) -> None:
    """Rewrites an archive: `change(name, data)` returns new data, `rename` gives new names."""
    with tarfile.open(archive) as tar:
        members = [(m, tar.extractfile(m).read()) for m in tar.getmembers()]  # type: ignore[union-attr]  # a regular file of the archive
    with tarfile.open(archive, "w:gz") as tar:
        for member, data in members:
            new = change(member.name, data)  # type: ignore[operator]  # a parametrized function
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
    report = VerifyBackup(volumes.archives, volumes.key)(name)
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
    """DAT-18: the list shows the last check without reading the archive again."""
    checks = results_in(volumes.config)
    archives = _store(
        volumes.config, volumes.backups, signer=volumes.key, checks=checks, now=volumes.clock
    )
    name = volumes.create().name
    assert archives.list()[0].checked is None
    VerifyBackup(archives, volumes.key)(name)
    assert archives.list()[0].checked == BackupCheck(volumes.clock.now, True, 2, 0)
    _rewrite(
        volumes.backups / name,
        lambda member, data: b"<x/>" if member.endswith("notes.xml") else data,
    )
    assert archives.list()[0].checked is None  # another archive under the same name
    VerifyBackup(archives, volumes.key)(name)
    damaged = archives.list()[0].checked
    assert damaged is not None
    assert (damaged.sound, damaged.problems) == (False, 1)


def test_an_archive_put_in_place_with_the_same_size_and_time_counts_as_unchecked(
    volumes: Volumes,
) -> None:
    """BAK-03: `cp -p` or `rsync -t` keep size and time; the inode tells the file apart."""
    checks = results_in(volumes.config)
    archives = _store(
        volumes.config, volumes.backups, signer=volumes.key, checks=checks, now=volumes.clock
    )
    name = volumes.create().name
    VerifyBackup(archives, volumes.key)(name)
    assert archives.list()[0].checked is not None
    path = volumes.backups / name
    copy = path.with_name("copy")
    shutil.copy2(path, copy)
    copy.replace(path)  # same content, size and time, another file
    assert archives.list()[0].checked is None


def test_a_restore_never_trusts_the_kept_check(volumes: Volumes) -> None:
    """DAT-18: a kept check that claims sound, also a forged one, never spares the restore's."""
    checks = results_in(volumes.config)
    volumes.archives = _store(
        volumes.config, volumes.backups, signer=volumes.key, checks=checks, now=volumes.clock
    )
    name = volumes.create().name
    VerifyBackup(volumes.archives, volumes.key)(name)
    key = "backup-check:{0}:{1.st_size}:{1.st_mtime:.6f}:{1.st_ino}"
    kept = checks.get(key.format(name, (volumes.backups / name).stat()))
    assert kept is not None
    _rewrite(
        volumes.backups / name,
        lambda member, data: b"<x/>" if member.endswith("notes.xml") else data,
    )
    # forged: the changed archive claims sound
    checks.set(key.format(name, (volumes.backups / name).stat()), kept)
    checked = volumes.archives.list()[0].checked
    assert checked is not None
    assert checked.sound
    with pytest.raises(BackupDamagedError):
        volumes.restore()(name, verify=False)
    assert volumes.notes() == ["kept"]
    # The kept results are never backed up: nothing in them is needed to restore.
    volumes.clock.now += timedelta(seconds=1)
    later = volumes.create().name
    assert (volumes.config / RESULTS).exists()
    assert str(RESULTS) not in {f.path for f in volumes.archives.manifest(later).files}


def test_a_truncated_archive_is_damaged(volumes: Volumes) -> None:
    name = volumes.create().name
    path = volumes.backups / name
    path.write_bytes(path.read_bytes()[:200])
    assert VerifyBackup(volumes.archives, volumes.key)(name).problems
    with pytest.raises(BackupDamagedError):
        volumes.archives.manifest(name)


def test_a_restore_brings_back_the_state_and_keeps_a_safety_backup(
    volumes: Volumes, events: pytest.LogCaptureFixture
) -> None:
    name = volumes.create().name
    with closing(sqlite3.connect(volumes.database)) as connection, connection:
        connection.execute("INSERT INTO note VALUES ('later')")
    (volumes.config / "new.txt").write_text("created after the backup", encoding="utf-8")
    preview = volumes.restore()(name, dry_run=True)
    assert not preview.restored
    assert "new.txt" in preview.replaced
    report = volumes.restore()(name)
    assert report.restored
    assert volumes.notes() == ["kept"]
    assert not (volumes.config / "new.txt").exists()
    assert (volumes.config / "logs" / "app.log").exists()  # excluded folders stay
    assert (volumes.config / "locks" / "job-1.lock").exists()
    assert volumes.migrated == [True]
    safety = volumes.archives.manifest(report.safety_backup or "")
    assert safety.reason == "restore"
    assert "new.txt" in [f.path for f in safety.files]
    assert not (volumes.config / "locks" / "maintenance").exists()
    assert Event.BACKUP_RESTORED in [r.msg for r in events.records]
    assert sorted(p.name for p in volumes.config.iterdir()) == [
        "core.sqlite",
        "inbox",  # where a restore fetched the archive to; never backed up
        "keys",  # the signing key stays, it never was in the backup
        "locks",
        "logs",
        "outbox",  # the backups on their way to /data and the local copy; never backed up
        "settings",
    ]


def test_a_restore_is_refused_while_jobs_run(volumes: Volumes) -> None:
    name = volumes.create().name
    volumes.jobs = Jobs(3)
    with pytest.raises(BlockedError):
        volumes.restore()(name)
    with pytest.raises(BlockedError):  # checking the whole archive waits too
        volumes.restore()(name, dry_run=True)


def test_the_preview_of_an_archive_shows_who_signed_it_while_jobs_run(volumes: Volumes) -> None:
    """BAK-04: only reading the archive's head; the restore itself still waits for the jobs."""
    name = volumes.create().name
    volumes.jobs = Jobs(3)
    preview = volumes.restore()(name, dry_run=True, verify=False)
    assert (preview.name, preview.signer) == (name, volumes.key.fingerprint())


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
    (volumes.config / "new.txt").write_text("x", encoding="utf-8")
    original = ConfigFiles.move
    calls = {"count": 0}

    def flaky(self: ConfigFiles, source: str, target: str) -> None:
        calls["count"] += 1
        if calls["count"] == 4:  # after moving the current entries aside, while moving in
            raise OSError(28, "No space left on device")
        original(self, source, target)

    monkeypatch.setattr(ConfigFiles, "move", flaky)
    with pytest.raises(AdapterError) as raised:
        volumes.restore()(name)
    monkeypatch.undo()
    assert raised.value.message_key == "restore_failed"
    assert (volumes.config / "new.txt").read_text(encoding="utf-8") == "x"
    assert volumes.notes() == ["kept"]
    assert not [p for p in volumes.config.iterdir() if p.name.startswith(".restore-")]


def test_an_entry_that_vanishes_before_it_is_moved_aside_is_no_failure(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SQLite removes the -shm of a database when its last connection closes, also mid-switch."""
    name = volumes.create().name
    side = volumes.config / "core.sqlite-shm"
    listed, moved = LocalData._entries, ConfigFiles.move
    seen: list[str] = []

    def opened_meanwhile(self: LocalData) -> list[Path]:
        side.write_bytes(b"")  # another thread of the process has the database open
        return listed(self)

    def closed_meanwhile(self: ConfigFiles, source: str, target: str) -> None:
        side.unlink(missing_ok=True)  # and closes it while the switch moves the first entry
        seen.append(source)
        moved(self, source, target)

    restore = volumes.restore()
    monkeypatch.setattr(LocalData, "_entries", opened_meanwhile)
    monkeypatch.setattr(ConfigFiles, "move", closed_meanwhile)
    restore(name)
    monkeypatch.undo()
    assert "core.sqlite-shm" in seen  # listed, gone by the time it was moved aside
    assert volumes.notes() == ["kept"]
    assert not [p for p in volumes.config.iterdir() if p.name.startswith(".restore-")]


def test_what_a_restore_removes_from_the_inbox_during_its_clean_up_is_no_failure(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    inbox = volumes.config / "inbox"
    inbox.mkdir(exist_ok=True)
    for name in ("gone.tar.gz", "old.tar.gz"):
        (inbox / name).write_bytes(b"x")
        os.utime(inbox / name, (0, 0))
    listed = Path.glob

    def one_goes(self: Path, pattern: str) -> list[Path]:
        found = list(listed(self, pattern))
        if self == inbox:
            (inbox / "gone.tar.gz").unlink()
        return found

    monkeypatch.setattr(Path, "glob", one_goes)
    assert volumes.archives.tidy_inbox(volumes.clock()) == 1
    assert list(inbox.iterdir()) == []


def _opened_while_moving_aside(monkeypatch: pytest.MonkeyPatch, volumes: Volumes) -> bytes:
    """Another process begins to read the core database while its entries go aside.

    Its new -wal comes after the listing, beside the database's place; returns its content.
    """
    late = b"pages of the database that went aside"
    moved = ConfigFiles.move

    def opened_meanwhile(self: ConfigFiles, source: str, target: str) -> None:
        moved(self, source, target)
        if source == "core.sqlite":
            (volumes.config / "core.sqlite-wal").write_bytes(late)

    monkeypatch.setattr(ConfigFiles, "move", opened_meanwhile)
    return late


def test_a_wal_made_during_the_switch_goes_aside_with_its_database(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A -wal beside the restored database would hand it the pages of the old one."""
    name = volumes.create().name
    for companion in ("core.sqlite-wal", "core.sqlite-shm"):
        (volumes.config / companion).unlink(missing_ok=True)
    late = _opened_while_moving_aside(monkeypatch, volumes)
    volumes.restore()(name)
    monkeypatch.undo()
    wal = volumes.config / "core.sqlite-wal"
    assert not wal.exists() or wal.read_bytes() != late
    assert volumes.notes() == ["kept"]
    assert not [p for p in volumes.config.iterdir() if p.name.startswith(".restore-")]


def test_a_wal_made_during_a_failing_switch_comes_back_with_its_database(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = volumes.create().name
    for companion in ("core.sqlite-wal", "core.sqlite-shm"):
        (volumes.config / companion).unlink(missing_ok=True)
    late = _opened_while_moving_aside(monkeypatch, volumes)
    moved = ConfigFiles.move

    def full_when_moving_in(self: ConfigFiles, source: str, target: str) -> None:
        moving_in = source.startswith(".restore-") and not source.startswith(".restore-old-")
        if moving_in and not target.startswith(".restore-"):
            raise OSError(28, "No space left on device")
        moved(self, source, target)

    monkeypatch.setattr(ConfigFiles, "move", full_when_moving_in)
    with pytest.raises(AdapterError):
        volumes.restore()(name)
    monkeypatch.undo()
    assert (volumes.config / "core.sqlite-wal").read_bytes() == late
    assert not [p for p in volumes.config.iterdir() if p.name.startswith(".restore-")]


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
        "waiting": False,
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
        ("core.sqlite", "settings/notes.xml"),
    )
    volumes.jobs = Jobs(3, 5)
    with pytest.raises(BlockedError) as raised:
        volumes.restore()(name)
    assert (raised.value.message_key, raised.value.params) == (
        "restore_jobs_running",
        {"jobs": "3, 5"},
    )


@pytest.mark.parametrize(
    "name", ["", ".", "..", "a/b.tar.gz", "../x.tar.gz", "/data/backups/x.tar.gz"]
)
def test_only_file_names_in_the_backup_folder_are_accepted(volumes: Volumes, name: str) -> None:
    with pytest.raises(BackupNotFoundError) as raised:
        VerifyBackup(volumes.archives, volumes.key)(name)
    assert (raised.value.message_key, raised.value.params) == ("backup_not_found", {"name": name})


def test_a_list_names_its_folder_and_a_sound_report_succeeds(volumes: Volumes) -> None:
    name = volumes.create().name
    assert ListBackups(volumes.archives, "/data/backups")().folder == "/data/backups"
    assert VerifyBackup(volumes.archives, volumes.key)(name).exit_status() == 0


def test_an_encrypted_backup_is_named_so(volumes: Volumes) -> None:
    create = CreateBackup(
        volumes.source, volumes.archives, PROGRAM, 2, volumes.clock, encrypted=True
    )
    assert create(dry_run=True).name.endswith(".tar.gz.enc")


def test_the_snapshot_is_consistent_while_another_connection_writes(volumes: Volumes) -> None:
    ready, done = threading.Event(), threading.Event()

    def writer() -> None:  # through the engine, as every writer of the program (DAT-11)
        connection = sqlite3.connect(
            uri(volumes.database, created=True), uri=True, isolation_level=None
        )
        try:
            connection.execute("BEGIN")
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
            copy = snapshot.folder / "core.sqlite"
            with closing(sqlite3.connect(copy)) as connection:
                assert connection.execute("SELECT text FROM note").fetchall() == [("kept",)]
                assert connection.execute("PRAGMA journal_mode").fetchone() == ("delete",)
            assert snapshot.schemas["core.sqlite"] == 2
    finally:
        done.set()
        thread.join()


def test_a_restore_never_removes_the_archive_it_restores(tmp_path: Path) -> None:
    """BAK-04: three backups, the oldest restored; its safety backup would push it out."""
    volumes = Volumes(tmp_path, keep=3)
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
        locks.held(volumes.config / "locks" / locks.DATA, shared=True),
        pytest.raises(BlockedError) as raised,
    ):
        volumes.restore()(name)
    assert raised.value.message_key == "restore_jobs_running"
    assert volumes.notes() == ["kept"]


def test_a_flag_left_by_a_killed_restore_does_not_block_the_web(volumes: Volumes) -> None:
    folder = volumes.config / "locks"
    flag = MaintenanceFlag(ConfigFiles(volumes.config).below("locks"))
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
    original = ConfigFiles.writing

    def full(self: ConfigFiles, relative: str, **kwargs: Any) -> Any:
        if kwargs.get("exclusive"):  # a file of the archive, never anything else
            raise OSError(28, "No space left on device")
        return original(self, relative, **kwargs)

    monkeypatch.setattr(ConfigFiles, "writing", full)
    with pytest.raises(AdapterError) as raised:
        volumes.restore()(name)
    monkeypatch.undo()
    assert raised.value.message_key == "restore_failed"
    assert volumes.notes() == ["kept"]
    assert not [p for p in volumes.config.iterdir() if p.name.startswith(".restore-")]


def test_the_switch_holds_the_writers_locks_only_while_the_databases_are_closed(
    tmp_path: Path,
) -> None:
    """BAK-04: the writers of the documents hold `held` shared while they write; the switch takes
    it once the databases are closed, so that no write lands between its moves."""
    lock = tmp_path / "locks" / "documents.lock"
    lock.parent.mkdir()
    switching = RestoreSwitching(
        tmp_path,
        tmp_path / "run",
        lock.parent / ".instance.lock",
        (tmp_path / "core.sqlite",),
        close=lambda: None,
        encode=_encoded,
        decode=_decoded,
        held=(lock,),
    )
    assert not locks.is_held(lock)
    with switching.closed():
        assert locks.is_held(lock)
        with locks.held(lock, wait=False, shared=True) as taken:
            assert not taken  # a writer waits
    assert not locks.is_held(lock)


def test_a_switch_a_killed_process_left_is_rolled_back(volumes: Volumes) -> None:
    """BAK-04: the journal names every step; the next start puts the old data back."""
    name = volumes.create().name
    folder = volumes.source.staging()  # stays for the switch, as a killed one left it
    volumes.archives.extract(name, folder)
    (volumes.config / "new.txt").write_text("after the backup", encoding="utf-8")
    aside = volumes.config / ".restore-old-test"
    aside.mkdir()
    journal = {
        "aside": aside.name,
        "staging": folder.name,
        "old": ["new.txt", "settings", "core.sqlite"],
        "new": ["settings", "core.sqlite"],
    }
    (volumes.config / ".restore-journal").write_text(json.dumps(journal), encoding="utf-8")
    # killed after moving two entries aside and one new entry in
    (volumes.config / "core.sqlite").rename(aside / "core.sqlite")
    (volumes.config / "settings").rename(aside / "settings")
    (folder / "settings").rename(volumes.config / "settings")
    volumes.source.recover()
    assert volumes.notes() == ["kept"]
    assert (volumes.config / "new.txt").exists()
    assert sorted(p.name for p in volumes.config.iterdir()) == [
        "core.sqlite",
        "inbox",  # where a restore fetched the archive to; never backed up
        "keys",  # the signing key stays, it never was in the backup
        "locks",
        "logs",
        "new.txt",
        "outbox",  # the backups on their way to /data and the local copy; never backed up
        "settings",
    ]


def test_recovery_waits_while_the_data_is_in_use(volumes: Volumes) -> None:
    leftover = volumes.config / ".restore-abcd"
    leftover.mkdir()
    with locks.held(volumes.config / "locks" / locks.DATA, shared=True):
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
        rename={"config/settings/notes.xml": "config/../escaped"},
    )
    with pytest.raises(BackupDamagedError):
        volumes.archives.extract(name, volumes.config / "target")
    assert not (volumes.config / "escaped").exists()


def test_an_archive_with_a_link_is_refused(volumes: Volumes) -> None:
    name = volumes.create().name
    path = volumes.backups / name
    with tarfile.open(path) as tar:
        members = [(m, tar.extractfile(m).read()) for m in tar.getmembers()]  # type: ignore[union-attr]  # a regular file of the archive
    with tarfile.open(path, "w:gz") as tar:
        for member, data in members:
            tar.addfile(member, io.BytesIO(data))
        link = tarfile.TarInfo("config/link")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        tar.addfile(link)
    with pytest.raises(BackupDamagedError):
        volumes.archives.extract(name, volumes.config / "target")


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


# --- Signature (BAK-03) -------------------------------------------------------------------------


def _new_installation(volumes: Volumes) -> None:
    """/config lost: the next use makes a new key, which signed none of the backups."""
    (volumes.config / KEY_FILE).unlink()
    volumes.key = SigningKey(lambda: None, ConfigFiles(volumes.config))
    volumes.archives = _store(volumes.config, volumes.backups, signer=volumes.key)
    volumes.create = CreateBackup(volumes.source, volumes.archives, PROGRAM, 10, volumes.clock)


def test_verify_names_the_key_that_signed(volumes: Volumes) -> None:
    name = volumes.create().name
    own = volumes.key.fingerprint()
    report = VerifyBackup(volumes.archives, volumes.key)(name)
    assert (report.problems, report.signer, report.own_key) == ((), own, True)
    _new_installation(volumes)
    report = VerifyBackup(volumes.archives, volumes.key)(name)
    assert (report.problems, report.signer, report.own_key) == ((), own, False)
    assert report.exit_status() == 0  # sound; whose key it is, the restore asks


@pytest.mark.parametrize(
    "change",
    [
        lambda member, data: bytes(64) if member == "SHA256SUMS.sig" else data,
        lambda member, data: None if member == "SHA256SUMS.sig" else data,
        lambda member, data: None if member == "backup_signing.pub" else data,
        lambda member, data: (
            data.replace(b'"manual"', b'"update"') if member == "manifest.json" else data
        ),
    ],
    ids=["wrong signature", "no signature", "no public key", "changed manifest"],
)
def test_a_broken_signature_is_a_damaged_backup(volumes: Volumes, change: object) -> None:
    """Exit code 5, as a damaged archive: nothing is replaced."""
    name = volumes.create().name
    _rewrite(volumes.backups / name, change)
    assert VerifyBackup(volumes.archives, volumes.key)(name).exit_status() == 5
    with pytest.raises(BackupDamagedError) as raised:
        volumes.restore()(name)
    assert raised.value.exit_code == 5
    assert volumes.notes() == ["kept"]


def test_strict_does_not_trust_a_backup_signed_again_by_another_key(
    volumes: Volumes, tmp_path: Path
) -> None:
    """Someone who can write to the NAS changes a backup and signs it with their own key."""
    name = volumes.create().name
    forger = _other_key(tmp_path / "forger")
    signature, public = forger.sign(_member(volumes.backups / name, "SHA256SUMS"))
    _rewrite(volumes.backups / name, _signed_by(signature, public))
    with pytest.raises(BackupOtherKeyError) as raised:
        volumes.restore(strict=True)(name)
    assert raised.value.exit_code == 5
    assert raised.value.params["fingerprint"] == forger.fingerprint()
    assert volumes.notes() == ["kept"]
    assert len(list(volumes.backups.iterdir())) == 1  # not even a safety backup


def test_strict_restores_another_keys_backup_once_its_fingerprint_is_confirmed(
    volumes: Volumes,
) -> None:
    """After the loss of /config: the preview shows the old key; a yes or --signed-by confirms."""
    old = volumes.key.fingerprint()
    name = volumes.create().name
    with closing(sqlite3.connect(volumes.database)) as connection, connection:
        connection.execute("DELETE FROM note")
    _new_installation(volumes)
    preview = volumes.restore(strict=True)(name, dry_run=True)
    assert (preview.signer, preview.other_key, preview.confirm_key) == (old, True, True)
    assert preview.confirmed() == {"signed_by": old}
    with pytest.raises(BackupOtherKeyError) as raised:
        volumes.restore(strict=True)(name)  # --yes alone never confirms a key
    assert raised.value.params["confirm"] == old.replace(" ", "")
    with pytest.raises(BackupOtherKeyError):
        volumes.restore(strict=True)(name, signed_by="0000 1111")  # another fingerprint
    report = volumes.restore(strict=True)(name, signed_by=old.replace(" ", ":").upper())
    assert report.restored
    assert volumes.notes() == ["kept"]
    # the new key stays and signs from now on
    assert volumes.key.fingerprint() != old
    assert volumes.restore(strict=True)(name, dry_run=True, signed_by=old).other_key is False


@pytest.mark.parametrize("strict", [False, True])
def test_an_own_backup_needs_no_confirmation(volumes: Volumes, strict: bool) -> None:
    name = volumes.create().name
    preview = volumes.restore(strict=strict)(name, dry_run=True)
    assert (preview.other_key, preview.confirmed()) == (False, {})
    assert volumes.restore(strict=strict)(name).restored


def test_soft_restores_another_keys_backup_without_a_question_and_warns(
    volumes: Volumes, events: pytest.LogCaptureFixture
) -> None:
    """The default: setting up anew never meets a question; a changed backup is told."""
    old = volumes.key.fingerprint()
    name = volumes.create().name
    with closing(sqlite3.connect(volumes.database)) as connection, connection:
        connection.execute("DELETE FROM note")
    _new_installation(volumes)
    preview = volumes.restore()(name, dry_run=True)
    assert (preview.other_key, preview.confirm_key, preview.confirmed()) == (True, False, {})
    report = volumes.restore()(name)  # as --yes
    assert (report.restored, report.other_key, report.signer) == (True, True, old)
    assert volumes.notes() == ["kept"]
    warned = [r for r in events.records if r.msg is Event.BACKUP_OTHER_KEY]
    assert [(vars(r)["backup"], vars(r)["fingerprint"]) for r in warned] == [(name, old)]
    assert warned[0].levelname == "WARNING"


def test_the_list_tells_another_keys_backup_once_checked(volumes: Volumes) -> None:
    checks = results_in(volumes.config)
    name = volumes.create().name
    _new_installation(volumes)
    archives = _store(
        volumes.config, volumes.backups, signer=volumes.key, checks=checks, now=volumes.clock
    )
    VerifyBackup(archives, volumes.key)(name)
    checked = archives.list()[0].checked
    assert checked is not None
    assert (checked.sound, checked.other_key) == (True, True)
    volumes.create()  # signed by this installation's key
    VerifyBackup(archives, volumes.key)(archives.list()[0].name)
    assert archives.list()[0].checked == BackupCheck(volumes.clock.now, True, 2, 0)


def test_strict_with_the_docker_secret_refuses_another_key_at_once(
    volumes: Volumes,
) -> None:
    """Strict with the secret: no question, the preview refuses, only --signed-by restores."""
    name = volumes.create().name
    old = volumes.key.fingerprint()
    _other_key(volumes.backups.parent / "elsewhere").sign(b"")  # made
    pem = (volumes.backups.parent / "elsewhere" / KEY_FILE).read_text(encoding="utf-8")
    volumes.key = SigningKey(lambda: pem, ConfigFiles(volumes.config))
    with pytest.raises(BackupOtherKeyError):
        volumes.restore(strict=True)(name, dry_run=True)
    assert volumes.restore(strict=True)(name, dry_run=True, signed_by=old).other_key is False
    assert volumes.restore(strict=True)(name, signed_by=old).restored


def test_an_archive_replaced_after_its_check_is_refused(volumes: Volumes, tmp_path: Path) -> None:
    """The restore reads the archive twice; the key of the second reading counts."""
    name = volumes.create().name
    forged = tmp_path / "forged.tar.gz"
    forged.write_bytes((volumes.backups / name).read_bytes())
    forger = _other_key(tmp_path / "forger")
    signature, public = forger.sign(_member(forged, "SHA256SUMS"))
    _rewrite(forged, _signed_by(signature, public))
    archives = volumes.archives
    extract = archives.extract

    def swapped(archive: str, folder: Path, external: Path | None = None) -> object:
        (volumes.backups / archive).write_bytes(forged.read_bytes())
        return extract(archive, folder, external)

    archives.extract = swapped  # type: ignore[method-assign,assignment]  # the test replaces the method
    with pytest.raises(BackupOtherKeyError):
        volumes.restore(strict=True)(name)
    assert volumes.notes() == ["kept"]
    # soft: restored, but the key of the archive as extracted is the one it warns about
    report = volumes.restore()(name)
    assert (report.other_key, report.signer) == (True, forger.fingerprint())


@pytest.mark.skipif(shutil.which("openssl") is None, reason="needs openssl")
def test_an_archive_is_checked_without_the_program(volumes: Volumes, tmp_path: Path) -> None:
    """docs/backup.md: tar, openssl and sha256sum check an archive, and the key's fingerprint."""
    name = volumes.create().name
    out = tmp_path / "out"
    out.mkdir()
    with tarfile.open(volumes.backups / name) as tar:
        tar.extractall(out, filter="data")
    verified = _run(
        out, "openssl", "pkeyutl", "-verify", "-pubin", "-inkey", "backup_signing.pub", "-rawin",
        "-in", "SHA256SUMS", "-sigfile", "SHA256SUMS.sig",
    )  # fmt: skip
    assert b"Signature Verified Successfully" in verified
    _run(out, "sha256sum", "--quiet", "-c", "SHA256SUMS")
    der = _run(out, "openssl", "pkey", "-pubin", "-in", "backup_signing.pub", "-outform", "DER")
    assert hashlib.sha256(der).hexdigest() == volumes.key.fingerprint().replace(" ", "")


def _run(folder: Path, *command: str) -> bytes:
    return subprocess.run(command, cwd=folder, capture_output=True, check=True).stdout  # noqa: S603 - a fixed command line of the test


def _signed_by(signature: bytes, public: bytes) -> Callable[[str, bytes], bytes]:
    """Replaces an archive's signature and public key, as a forger would."""

    def change(member: str, data: bytes) -> bytes:
        return {"SHA256SUMS.sig": signature, "backup_signing.pub": public}.get(member, data)

    return change


def _other_key(folder: Path) -> SigningKey:
    folder.mkdir()
    return SigningKey(lambda: None, ConfigFiles(folder))


def _member(archive: Path, name: str) -> bytes:
    with tarfile.open(archive) as tar:
        return tar.extractfile(name).read()  # type: ignore[union-attr]  # a regular file of the archive


def _store(
    config: Path,
    backups: Path,
    *,
    signer: SigningKey,
    checks: KeptResults | None = None,
    now: Callable[[], datetime] | None = None,
) -> TarArchiveStore:
    """The archives as the program wires them: made in the outbox, delivered to `backups`."""
    files = ConfigFiles(config)
    shelf = LocalArea("data", backups.parent, own=True, writable=True).below(backups.name)
    return TarArchiveStore(
        Outbox(files, "backups", shelf, keep_sent=1),
        files,
        PROGRAM.name,
        signer=signer,
        checks=checks,
        now=now,
        shown=backups,
    )


def test_an_archive_coming_to_config_keeps_its_reserve_free(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DAT-05: fetched from /data for a restore, or received from a stream of unknown size."""
    report = volumes.create()
    assert (volumes.backups / report.name).is_file()
    content = (volumes.backups / report.name).read_bytes()
    # A fixed free space: tests in parallel free and fill the same disk, more than half an archive.
    free = 1 << 40
    monkeypatch.setattr(ConfigFiles, "free", lambda _: free)
    files = ConfigFiles(volumes.config, reserve=free - len(content) // 2)
    shelf = LocalArea("data", volumes.backups.parent, own=True, writable=True).below("backups")
    full = TarArchiveStore(
        Outbox(files, "backups", shelf, keep_sent=1),
        files,
        PROGRAM.name,
        signer=volumes.key,
        shown=volumes.backups,
    )
    for attempt in (
        lambda: full.extract(report.name, volumes.config.parent / "restored"),
        lambda: full.receive(io.BytesIO(content)),
    ):
        with pytest.raises(AdapterError) as raised:
            attempt()
        assert raised.value.message_key == "config_volume_full"
        assert [p for p in (volumes.config / "inbox").rglob("*") if p.is_file()] == []


def test_an_archive_of_another_program_is_refused_when_it_comes_in(volumes: Volumes) -> None:
    report = volumes.create()
    content = (volumes.backups / report.name).read_bytes()
    files = ConfigFiles(volumes.config)
    shelf = LocalArea("data", volumes.backups.parent, own=True, writable=True).below("backups")
    other = TarArchiveStore(
        Outbox(files, "backups", shelf, keep_sent=1),
        files,
        "otherprog",
        signer=volumes.key,
        shown=volumes.backups,
    )
    with pytest.raises(DomainError) as raised:
        other.receive(io.BytesIO(content))
    assert (raised.value.message_key, raised.value.params) == (
        "backup_other_program",
        {"program": PROGRAM.name},
    )
    assert [p for p in (volumes.config / "inbox").rglob("*") if p.is_file()] == []


def test_without_encrypted_backups_a_file_that_is_no_tar_gz_is_damaged(volumes: Volumes) -> None:
    """BAK-07: a program without the block backup-encryption reads plain archives only; anything
    else is no backup it can read, not a missing password."""
    with pytest.raises(BackupDamagedError) as raised:
        volumes.archives.receive(io.BytesIO(b"hello"), 5)
    assert raised.value.params == {"detail": "not a tar.gz archive"}
    assert [p for p in (volumes.config / "inbox").rglob("*") if p.is_file()] == []


def test_a_backup_made_while_the_data_volume_is_away_waits_and_is_delivered_later(
    volumes: Volumes,
) -> None:
    """The outbox: the backup is made on /config; the worker delivers it later."""
    volumes.backups.chmod(0o500)  # mounted, but the share refuses writes
    try:
        report = volumes.create()
    finally:
        volumes.backups.chmod(0o700)
    assert (report.created, report.waiting) == (True, True)
    assert not (volumes.backups / report.name).exists()
    assert [(b.name, b.waiting) for b in volumes.archives.list()] == [(report.name, True)]
    assert volumes.archives.manifest(report.name).reason == "manual"  # readable on /config
    assert DeliverBackups(volumes.archives, 10, volumes.clock)() == (report.name,)
    assert (volumes.backups / report.name).is_file()
    assert [(b.name, b.waiting) for b in volumes.archives.list()] == [(report.name, False)]
    assert DeliverBackups(volumes.archives, 10, volumes.clock)() == ()


def test_the_old_backups_stay_while_a_new_one_waits_and_go_once_it_is_delivered(
    tmp_path: Path,
) -> None:
    volumes = Volumes(tmp_path, keep=2)
    first = volumes.create().name
    volumes.clock.now += timedelta(seconds=1)
    second = volumes.create().name
    volumes.clock.now += timedelta(seconds=1)
    volumes.backups.chmod(0o500)
    try:
        third = volumes.create()
    finally:
        volumes.backups.chmod(0o700)
    assert (third.waiting, third.removed) == (True, ())
    assert sorted(p.name for p in volumes.backups.iterdir()) == sorted([first, second])
    DeliverBackups(volumes.archives, 2, volumes.clock)()
    assert sorted(p.name for p in volumes.backups.iterdir()) == sorted([second, third.name])


def _waiting(volumes: Volumes) -> list[str]:
    return sorted(backup.name for backup in volumes.archives.list() if backup.waiting)


def test_the_waiting_backups_are_bounded_by_backup_keep_and_the_oldest_go_first(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    """BAK-05: while /data stays away, /config never fills up with backups that cannot leave."""
    volumes = Volumes(tmp_path, keep=3)
    delivered = volumes.create().name
    volumes.backups.chmod(0o500)  # mounted, but the share refuses writes
    try:
        reports = []
        for _ in range(5):
            volumes.clock.now += timedelta(seconds=1)
            reports.append(volumes.create())
        names = [report.name for report in reports]
        assert [report.waiting for report in reports] == [True] * 5
        assert [report.removed for report in reports] == [(), (), (), (names[0],), (names[1],)]
        assert _waiting(volumes) == sorted(names[2:])
        outbox = volumes.config / "outbox" / "backups"
        assert sorted(p.name for p in outbox.iterdir() if p.is_file()) == sorted(names[2:])
        # The backups on the data volume are neither counted nor touched, nor the local copy.
        assert [p.name for p in volumes.backups.iterdir()] == [delivered]
        assert [p.name for p in (outbox / "sent").iterdir()] == [delivered]
    finally:
        volumes.backups.chmod(0o700)
    dropped = [r for r in events.records if r.msg == Event.BACKUP_DROPPED]
    assert [(r.levelname, r.backup, r.keep) for r in dropped] == [  # type: ignore[attr-defined]  # a field the log event adds
        ("WARNING", names[0], 3),
        ("WARNING", names[1], 3),
    ]
    assert DeliverBackups(volumes.archives, 3, volumes.clock)() == tuple(names[2:])
    assert sorted(p.name for p in volumes.backups.iterdir()) == sorted(names[2:])


def test_the_worker_bounds_the_waiting_backups_too_and_never_fewer_than_two_stay(
    tmp_path: Path,
) -> None:
    volumes = Volumes(tmp_path, keep=10)
    volumes.backups.chmod(0o500)
    try:
        names = []
        for _ in range(4):
            volumes.clock.now += timedelta(seconds=1)
            names.append(volumes.create().name)
        assert _waiting(volumes) == sorted(names)
        # `backup.keep` was lowered meanwhile: the next round of the worker follows it.
        assert DeliverBackups(volumes.archives, 1, volumes.clock)() == ()
        assert _waiting(volumes) == sorted(names[2:])
    finally:
        volumes.backups.chmod(0o700)


def test_a_protected_waiting_backup_stays_beyond_the_bound(tmp_path: Path) -> None:
    volumes = Volumes(tmp_path, keep=2)
    volumes.backups.chmod(0o500)
    try:
        names = []
        for _ in range(2):
            volumes.clock.now += timedelta(seconds=1)
            names.append(volumes.create().name)
        volumes.clock.now += timedelta(seconds=1)
        third = volumes.create(protect=[names[0]])  # the one a restore is about to take
        assert third.removed == ()  # the oldest is protected, the other two are the newest
        assert _waiting(volumes) == sorted([*names, third.name])
        volumes.clock.now += timedelta(seconds=1)
        fourth = volumes.create()
        assert fourth.removed == (names[0], names[1])
        assert _waiting(volumes) == sorted([third.name, fourth.name])
    finally:
        volumes.backups.chmod(0o700)


def test_dropping_a_waiting_backup_leaves_a_delivered_one_alone(volumes: Volumes) -> None:
    delivered = volumes.create().name
    volumes.archives.drop_waiting(delivered)
    assert (volumes.backups / delivered).is_file()
    assert (volumes.config / "outbox" / "backups" / "sent" / delivered).is_file()


def test_a_restore_without_the_data_volume_takes_the_local_copy(volumes: Volumes) -> None:
    name = volumes.create().name
    (volumes.backups / name).unlink()  # the share is away, or lost the archive
    (volumes.config / "new.txt").write_text("after the backup", encoding="utf-8")
    volumes.clock.now += timedelta(seconds=1)
    report = volumes.restore()(name)
    assert report.files
    assert not (volumes.config / "new.txt").exists()
    assert volumes.notes() == ["kept"]


def test_a_restore_reads_the_archive_on_the_data_volume_not_the_local_copy(
    volumes: Volumes,
) -> None:
    """The archive on /data counts: a damaged one there is found, though /config has a copy."""
    name = volumes.create().name
    _rewrite(
        volumes.backups / name,
        lambda member, data: b"<x/>" if member.endswith("notes.xml") else data,
    )
    assert VerifyBackup(volumes.archives, volumes.key)(name).problems
    with pytest.raises(BackupDamagedError):
        volumes.restore()(name, verify=False)


def test_a_backup_that_does_not_fit_on_the_config_volume_is_refused_before_any_copy(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ConfigFiles, "free", lambda _self: 0)
    with pytest.raises(AdapterError) as raised:
        volumes.create()
    assert raised.value.message_key == "config_volume_full"
    assert [p for p in (volumes.config / "outbox").rglob("*") if p.is_file()] == []
    assert list(volumes.backups.iterdir()) == []


class ExternalTables:
    """The program's own external database as a fake: tables of rows, exported as JSON files.

    The restore is kept only when its block ends without an error, as the gateway does it.
    """

    def __init__(self, staging: Path, *, revisions: tuple[str, ...] = ("0001",)) -> None:
        self.staging = staging
        self.tables: dict[str, list[str]] = {"run": ["first", "second"], "note": []}
        self.revisions = revisions
        self.known = {"0001"}
        self.present = True
        self.shown = "aquarium on db:5432"
        self.failing: Exception | None = None
        self.commit_failing: Exception | None = None
        self.restores: list[str] = []  # "committed", "rolled back" or "commit failed"
        self.safeties: list[str] = []  # the backup of the state before, by restore
        self.format = 1
        self.halfway: str | None = None  # the backup with its state, once a restore ended halfway

    def interrupted(self) -> str | None:
        return self.halfway

    def size(self) -> int:
        if self.failing is not None:
            raise self.failing
        return 100

    @contextmanager
    def export(self) -> Iterator[ExternalSnapshot]:
        folder = self.staging / f".staging-fake-{len(list(self.staging.glob('*')))}"
        folder.mkdir(parents=True)
        names = []
        for table, rows in self.tables.items():
            (folder / f"{table}.jsonl").write_text(json.dumps(rows), encoding="utf-8")
            names.append(f"{table}.jsonl")
        (folder / "database.json").write_text(json.dumps(self.revisions), encoding="utf-8")
        files = tuple(
            ManifestFile(n, (folder / n).stat().st_size, _digest(folder / n))
            for n in (*names, "database.json")
        )
        try:
            yield ExternalSnapshot(folder, ExternalPart(self.revisions, files, self.format))
        finally:
            shutil.rmtree(folder)

    def check(self, part: ExternalPart) -> None:
        if part.format != 1:
            raise UnsupportedVersionError("external_backup_format", database=self.shown)
        unknown = [r for r in part.revisions if r not in self.known]
        if unknown:
            raise UnsupportedVersionError(
                "database_too_new", file=self.shown, migrations=", ".join(unknown)
            )

    @contextmanager
    def restore(self, folder: Path, part: ExternalPart, *, safety: str) -> Iterator[None]:
        self.safeties.append(safety)
        loaded = {
            table: json.loads((folder / f"{table}.jsonl").read_text(encoding="utf-8"))
            for table in part.tables
        }
        try:
            yield
        except BaseException:
            self.restores.append("rolled back")
            raise
        if self.commit_failing is not None:
            self.restores.append("commit failed")
            raise self.commit_failing
        self.tables = loaded
        self.halfway = None
        self.restores.append("committed")


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def external(volumes: Volumes) -> ExternalTables:
    return volumes.with_external(ExternalTables(volumes.config / "outbox"))


@pytest.mark.usefixtures("external")
def test_a_backup_holds_the_external_database_as_its_second_part(
    volumes: Volumes, events: pytest.LogCaptureFixture
) -> None:
    """BAK-02: after the files of /config, signed and checked like them."""
    report = volumes.create()
    assert report.external_tables == 2
    manifest = volumes.archives.manifest(report.name)
    assert manifest.external is not None
    assert manifest.external.revisions == ("0001",)
    assert manifest.external.tables == ("run", "note")
    with tarfile.open(volumes.backups / report.name) as tar:
        names = tar.getnames()
        sums = tar.extractfile("SHA256SUMS").read().decode()  # type: ignore[union-attr]  # a regular file of the archive
    assert names[4:] == [
        "config/core.sqlite",
        "config/settings/notes.xml",
        "external/run.jsonl",
        "external/note.jsonl",
        "external/database.json",
    ]
    assert "  external/run.jsonl\n" in sums
    assert VerifyBackup(volumes.archives, volumes.key)(report.name).files == 5
    assert logged(events, Event.BACKUP_CREATED)["external_tables"] == 2
    assert [p.name for p in (volumes.config / "outbox").glob(".staging-*")] == []


def test_without_the_external_database_set_up_a_backup_has_no_second_part(
    volumes: Volumes, external: ExternalTables, events: pytest.LogCaptureFixture
) -> None:
    external.present = False
    report = volumes.create()
    assert report.external_tables is None
    assert volumes.archives.manifest(report.name).external is None
    assert "external_tables" not in logged(events, Event.BACKUP_CREATED)


def test_an_external_database_that_fails_fails_the_backup(
    volumes: Volumes, external: ExternalTables, events: pytest.LogCaptureFixture
) -> None:
    """The backup before an update too: it waits for the database rather than leave it out."""
    external.failing = AdapterError("backup_unreadable", path="aquarium on db:5432")
    with pytest.raises(AdapterError):
        volumes.create(reason="update", version="1.3.0")
    assert logged(events, Event.BACKUP_FAILED)["error"] == "backup_unreadable"
    assert list(volumes.backups.iterdir()) == []
    with pytest.raises(AdapterError):
        volumes.create(dry_run=True)


def test_a_restore_brings_back_both_parts_and_commits_once_config_is_switched(
    volumes: Volumes, external: ExternalTables, events: pytest.LogCaptureFixture
) -> None:
    name = volumes.create().name
    external.tables = {"run": ["later"], "note": ["x"]}
    preview = volumes.restore()(name, dry_run=True)
    assert (preview.external, preview.external_database) == (True, "aquarium on db:5432")
    assert preview.external_tables == ("run", "note")
    assert external.restores == []
    report = volumes.restore()(name)
    assert external.tables == {"run": ["first", "second"], "note": []}
    assert external.restores == ["committed"]
    assert external.safeties == [report.safety_backup]  # named where the old state is lost
    assert report.external_database == "aquarium on db:5432"
    safety = volumes.archives.manifest(report.safety_backup or "").external
    assert safety is not None  # the state before, with the database
    assert safety.tables == ("run", "note")
    assert logged(events, Event.BACKUP_RESTORED)["external_tables"] == 2


def test_internal_only_leaves_the_external_database_as_it_is(
    volumes: Volumes, external: ExternalTables
) -> None:
    name = volumes.create().name
    with closing(sqlite3.connect(volumes.database)) as connection, connection:
        connection.execute("INSERT INTO note VALUES ('later')")
    external.tables = {"run": ["later"]}
    external.failing = AdapterError("backup_unreadable", path="aquarium on db:5432")
    preview = volumes.restore()(name, dry_run=True, internal_only=True)
    assert (preview.external, preview.external_database, preview.external_tables) == (
        True,
        None,
        (),
    )
    report = volumes.restore()(name, internal_only=True)
    assert volumes.notes() == ["kept"]
    assert external.tables == {"run": ["later"]}
    assert external.restores == []
    # The safety backup leaves the database out too: it may be away, and it stays as it is.
    assert volumes.archives.manifest(report.safety_backup or "").external is None


def test_a_backup_with_the_external_database_needs_one_to_restore_it(
    volumes: Volumes, external: ExternalTables
) -> None:
    name = volumes.create().name
    external.present = False
    with pytest.raises(ConfigError) as raised:
        volumes.restore()(name)
    assert raised.value.message_key == "backup_external_missing"
    assert raised.value.params == {"name": name}
    assert len(list(volumes.backups.iterdir())) == 1  # no safety backup either
    volumes.external = None  # a program without the relational database gateway
    with pytest.raises(ConfigError):
        volumes.restore()(name)
    assert volumes.restore()(name, internal_only=True).restored


def test_the_preview_says_that_only_config_comes_back_where_no_database_is_set_up(
    volumes: Volumes, external: ExternalTables
) -> None:
    """BAK-04: the preview does not refuse; a yes to it restores only /config."""
    name = volumes.create().name
    with closing(sqlite3.connect(volumes.database)) as connection, connection:
        connection.execute("INSERT INTO note VALUES ('later')")
    external.present = False
    preview = volumes.restore()(name, dry_run=True)
    assert (preview.external, preview.external_missing) == (True, True)
    assert (preview.external_database, preview.external_tables) == (None, ())
    assert preview.confirmed() == {"internal_only": True}
    report = volumes.restore()(name, internal_only=True)  # what the yes confirmed
    assert (report.restored, report.external, report.external_missing) == (True, True, False)
    assert volumes.notes() == ["kept"]
    assert external.restores == []
    volumes.external = None  # a program without the relational database gateway
    assert volumes.restore()(name, dry_run=True).external_missing


def test_the_preview_misses_no_database_that_is_there_or_not_asked_for(
    volumes: Volumes, external: ExternalTables
) -> None:
    name = volumes.create().name
    preview = volumes.restore()(name, dry_run=True)
    assert (preview.external_missing, preview.confirmed()) == (False, {})
    external.present = False
    assert not volumes.restore()(name, dry_run=True, internal_only=True).external_missing
    volumes.external = None
    plain = volumes.create().name  # a backup without the database
    preview = volumes.restore()(plain, dry_run=True)
    assert (preview.external, preview.external_missing) == (False, False)


def test_a_yes_confirms_the_fingerprint_and_the_restore_of_config_alone_together() -> None:
    preview = RestoreReport(
        "aquarium-backup.tar.gz",
        "1.0.0",
        datetime(2026, 10, 19, tzinfo=UTC),
        (),
        (),
        None,
        False,
        signer="ab12",
        other_key=True,
        confirm_key=True,
        external=True,
        external_missing=True,
    )
    assert preview.confirmed() == {"signed_by": "ab12", "internal_only": True}


def test_a_backup_from_a_newer_external_database_is_refused_before_anything_changes(
    volumes: Volumes, external: ExternalTables
) -> None:
    external.revisions = ("0002",)
    name = volumes.create().name
    with pytest.raises(UnsupportedVersionError) as raised:
        volumes.restore()(name, dry_run=True)
    assert raised.value.message_key == "database_too_new"
    with pytest.raises(UnsupportedVersionError):
        volumes.restore()(name)
    assert len(list(volumes.backups.iterdir())) == 1  # no safety backup either
    assert volumes.restore()(name, internal_only=True).restored


def test_a_backup_with_the_database_in_another_form_is_refused_before_anything_changes(
    volumes: Volumes, external: ExternalTables
) -> None:
    external.format = 0
    name = volumes.create().name
    for dry_run in (True, False):
        with pytest.raises(UnsupportedVersionError) as raised:
            volumes.restore()(name, dry_run=dry_run)
        assert raised.value.message_key == "external_backup_format"
    assert len(list(volumes.backups.iterdir())) == 1  # no safety backup either
    assert volumes.restore()(name, internal_only=True).restored


def test_a_database_left_halfway_is_restored_without_a_backup_of_its_half(tmp_path: Path) -> None:
    """The backup before the first restore holds its state; one of the half would replace it."""
    volumes = Volumes(tmp_path, keep=1)
    external = volumes.with_external(ExternalTables(volumes.config / "outbox"))
    before = volumes.create().name
    chosen = volumes.create(protect=(before,)).name
    external.halfway = before
    external.tables = {"run": ["half"]}
    external.failing = AdapterError("backup_unreadable", path="the half")  # no backup of it
    report = volumes.restore()(chosen)
    assert external.tables == {"run": ["first", "second"], "note": []}
    assert volumes.archives.manifest(report.safety_backup or "").external is None
    # Never removed for the new one: nothing else holds the old state of the database.
    assert (volumes.backups / before).exists()


def test_the_backup_a_halfway_database_names_outlives_a_restore_of_config_alone(
    tmp_path: Path,
) -> None:
    """Nothing else holds the old state of the database, whatever is restored meanwhile."""
    volumes = Volumes(tmp_path, keep=2)
    external = volumes.with_external(ExternalTables(volumes.config / "outbox"))
    before, chosen = volumes.create().name, volumes.create().name
    external.halfway = before
    for _ in range(3):
        volumes.clock.now += timedelta(seconds=1)
        assert volumes.restore()(chosen, internal_only=True).restored
    assert (volumes.backups / before).exists()
    assert external.interrupted() == before


@pytest.mark.parametrize("away", [False, True])
def test_the_worker_never_removes_the_backup_a_halfway_database_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, away: bool
) -> None:
    """Delivered or waiting; while the database does not answer, every old backup stays."""
    volumes = Volumes(tmp_path, keep=2)
    external = ExternalTables(volumes.config / "outbox")
    names: list[str] = []
    for _ in range(3):
        volumes.clock.now += timedelta(seconds=1)
        names.append(volumes.create(protect=names).name)
    external.halfway = names[0]
    if away:
        monkeypatch.setattr(external, "interrupted", _raise_unreachable)
    volumes.backups.chmod(0o500)
    try:
        for _ in range(3):
            volumes.clock.now += timedelta(seconds=1)
            names.append(volumes.create(protect=names).name)
        external.halfway = names[3]
        deliver = DeliverBackups(volumes.archives, 2, volumes.clock, external)
        assert deliver() == ()
        assert _waiting(volumes) == sorted(names[3:])
        external.halfway = names[0]
    finally:
        volumes.backups.chmod(0o700)
    assert deliver() == tuple(names[3:])
    left = {path.name for path in volumes.backups.iterdir()}
    assert left == ({*names} if away else {names[0], *names[3:]})


def _raise_unreachable() -> str | None:
    raise AdapterError("backup_unreadable", path="the database")


def test_a_failing_switch_of_config_rolls_the_external_database_back(
    volumes: Volumes, external: ExternalTables, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = volumes.create().name
    external.tables = {"run": ["later"]}

    def broken(*_args: object, **_kwargs: object) -> None:
        raise AdapterError("restore_failed", detail="disk full")

    monkeypatch.setattr(LocalData, "replace", broken)
    with pytest.raises(AdapterError):
        volumes.restore()(name)
    assert external.tables == {"run": ["later"]}
    assert external.restores == ["rolled back"]


def test_a_failing_external_restore_leaves_config_as_it_was(
    volumes: Volumes, external: ExternalTables, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = volumes.create().name
    with closing(sqlite3.connect(volumes.database)) as connection, connection:
        connection.execute("INSERT INTO note VALUES ('later')")

    @contextmanager
    def refused(*_args: object, **_named: object) -> Iterator[None]:
        if external.present:  # the database refuses the export
            raise AdapterError("external_restore_failed", database="aquarium", detail="DataError")
        yield  # pragma: no cover

    monkeypatch.setattr(external, "restore", refused)
    with pytest.raises(AdapterError):
        volumes.restore()(name)
    assert volumes.notes() == ["kept", "later"]
    assert volumes.migrated == []


@pytest.mark.parametrize("internal_only", [False, True])
def test_a_changed_export_is_refused_also_when_it_is_left_out(
    volumes: Volumes, external: ExternalTables, internal_only: bool
) -> None:
    name = volumes.create().name
    _rewrite(
        volumes.backups / name,
        lambda member, data: b'["forged"]' if member == "external/run.jsonl" else data,
    )
    report = VerifyBackup(volumes.archives, volumes.key)(name)
    assert [p.split(":")[0] for p in report.problems] == ["external/run.jsonl"]
    with pytest.raises(BackupDamagedError):
        volumes.restore()(name, internal_only=internal_only)
    assert external.restores == []


def test_every_archive_is_packed_with_the_highest_gzip_level(
    volumes: Volumes, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Always level 9, set by the program, not left to tarfile's default (BAK-03)."""
    levels: list[int] = []
    real = zlib.compressobj

    def recording(level: int = -1, *args: Any, **kwargs: Any) -> Any:
        levels.append(level)
        return real(level, *args, **kwargs)

    monkeypatch.setattr(zlib, "compressobj", recording)
    volumes.create()
    assert levels == [9]
    assert tar_archives.GZIP_LEVEL == 9


def test_a_failing_commit_of_the_external_database_puts_config_back(
    volumes: Volumes, external: ExternalTables
) -> None:
    """The commit follows the switch of /config: if it fails, /config returns to its state."""
    name = volumes.create().name
    with closing(sqlite3.connect(volumes.database)) as connection, connection:
        connection.execute("INSERT INTO note VALUES ('later')")
    before = volumes.notes()
    external.tables = {"run": ["later"]}
    external.commit_failing = AdapterError("external_restore_failed", detail="connection lost")
    with pytest.raises(AdapterError) as raised:
        volumes.restore()(name)
    assert raised.value.message_key == "external_restore_failed"
    assert external.restores == ["commit failed"]
    assert external.tables == {"run": ["later"]}
    assert volumes.notes() == before
    assert [p.name for p in volumes.config.glob(".restore-*")] == []


def test_the_checks_compare_data_once_restored_and_name_what_does_not_match(
    volumes: Volumes, events: pytest.LogCaptureFixture
) -> None:
    """BAK-08: /data is backed up on its own; after a restore the report names what differs."""
    name = volumes.create().name
    paths = tuple(f"/data/files/{n}.txt" for n in range(7))
    differs = Check("example", Compared(5, missing=1, changed=2, unrecorded=4, examples=paths))
    matches = Check("other", Compared(3))
    preview = volumes.restore(checks=(differs, matches))(name, dry_run=True)
    assert preview.checks == ()
    assert differs.runs == 0  # a preview changes and checks nothing
    report = volumes.restore(checks=(differs, matches))(name)
    assert report.restored
    assert report.checks == (
        RestoreFinding("example", 5, 1, 2, 4, paths[:5], "check photo"),
        RestoreFinding("other", 3, command="check photo"),
    )
    assert not report.checks[0].matches
    assert report.checks[1].matches
    records = [r for r in events.records if r.msg is Event.RESTORE_CHECKED]
    assert [(r.levelname, r.check) for r in records] == [  # type: ignore[attr-defined]  # the event's fields
        ("WARNING", "example"),
        ("INFO", "other"),
    ]
    assert records[0].missing == 1  # type: ignore[attr-defined]  # the event's fields
    assert records[0].unrecorded == 4  # type: ignore[attr-defined]  # the event's fields


def test_a_check_that_fails_is_named_and_the_restore_stands(
    volumes: Volumes, events: pytest.LogCaptureFixture
) -> None:
    name = volumes.create().name
    failing, after = Check("example", None), Check("other", Compared())
    report = volumes.restore(checks=(failing, after))(name)
    assert report.restored
    assert volumes.notes() == ["kept"]
    (found, other) = report.checks
    assert found.check == "example"
    assert found.error_id is not None
    assert not found.matches
    assert other.matches
    assert after.runs == 1  # the next check runs all the same
    (record,) = [
        r for r in events.records if r.msg is Event.RESTORE_CHECKED and r.levelname == "ERROR"
    ]
    assert record.error_id == found.error_id  # type: ignore[attr-defined]  # the event's fields
    assert record.exc_info is not None


def test_the_checks_have_their_time_together_and_one_past_it_is_named(
    volumes: Volumes, events: pytest.LogCaptureFixture
) -> None:
    """BAK-08: the program waits for the checks, so they end in time; the restore stands."""
    name = volumes.create().name
    slow = Check("example", Compared(3), takes=50.0)
    late = Check("other", Compared(2), takes=20.0)
    never = Check("third", Compared(1))
    report = volumes.restore(checks=(slow, late, never), check_seconds=60.0)(name)
    assert report.restored
    assert [(f.check, f.error_id is None) for f in report.checks] == [
        ("example", True),
        ("other", False),  # 70 of 60 seconds
        ("third", False),  # the time was up before it began
    ]
    assert slow.until == late.until  # one time for all of them
    assert never.runs == 0  # once the time is up, no check begins
    errors = [
        r for r in events.records if r.msg is Event.RESTORE_CHECKED and r.levelname == "ERROR"
    ]
    assert [r.check for r in errors] == ["other", "third"]  # type: ignore[attr-defined]  # the event's fields


def test_a_switched_restore_adds_the_checks_to_its_job_result_only_when_asked(
    volumes: Volumes,
) -> None:
    """BAK-04: the switch enters the job again first; the checks come after (`checked_result`)."""
    name = volumes.create().name
    report = volumes.restore()(name, dry_run=True)
    _code, result = _encoded(report)
    found = Check("example", Compared(2, missing=1, examples=("/data/files/a.txt",)))
    restore = volumes.restore(checks=(found,))
    switched = PendingRestore(name, volumes.config, None, None, 1, "safety", result)
    assert found.runs == 0
    checked = restore.checked_result(switched)
    assert checked is not None
    assert _decoded(checked).checks == (
        RestoreFinding(
            "example", 2, missing=1, examples=("/data/files/a.txt",), command="check photo"
        ),
    )
    assert volumes.restore().checked_result(switched) is None  # no check: the result stays
    assert restore.checked_result(dataclasses.replace(switched, result=None)) is None
    assert restore.checked_result(object()) is None


def test_a_handed_over_restore_gives_its_job_the_result_with_what_the_checks_found(
    volumes: Volumes,
) -> None:
    """BAK-04: the job's result is written before the switch; the switch adds the checks."""
    name = volumes.create().name
    report = volumes.restore()(name, dry_run=True)
    switching = RestoreSwitching(
        volumes.config,
        volumes.config.parent / "run",
        volumes.config / "locks" / ".instance.lock",
        (volumes.database,),
        close=lambda: None,
        encode=_encoded,
        decode=_decoded,
    )
    _code, result = _encoded(report)
    found = (RestoreFinding("example", 2, missing=1, examples=("/data/files/a.txt",)),)
    assert _decoded(switching.checked(result, found)) == dataclasses.replace(report, checks=found)
    run = volumes.config.parent / "run"
    run.mkdir(exist_ok=True)
    folder = volumes.source.staging()
    restore_handover.write(
        run,
        Handover(CALLER, os.getpid(), 4, name, folder.name, None, None, 2, "safety", 0, result, ""),
    )
    taken = switching.taken(CALLER)
    assert taken is not None
    assert taken.result == result
