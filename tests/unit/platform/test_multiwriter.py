"""The SQLite extension and SQLite are the tested pair, or the program does not start (DAT-11)."""

import os
import sqlite3
import stat
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import pytest

from app.kernel.errors import AdapterError, ConfigError
from app.platform import multiwriter
from app.platform.database import Database
from conftest import ROOT

TARGETS = ROOT / "config" / "build" / "targets.toml"


def _targets(tmp_path: Path, version: str, sqlite: str) -> Path:
    path = tmp_path / "targets.toml"
    path.write_text(
        f'[sqlite_multiwriter]\nversion = "{version}"\nsqlite = "{sqlite}"\n', encoding="utf-8"
    )
    return path


def test_the_image_has_the_extension_of_targets_and_its_vfs_opens_a_database(
    tmp_path: Path,
) -> None:
    version, _ = multiwriter.tested_pair(TARGETS)
    multiwriter.check(TARGETS)
    assert multiwriter.load() == version
    name = f"file:{tmp_path / 'probe.sqlite'}?vfs=multiwriter&mw_mp=1"
    with closing(sqlite3.connect(name, uri=True)) as connection:
        connection.execute("CREATE TABLE t (x)")
        connection.execute("INSERT INTO t VALUES (1)")
        connection.commit()
        assert connection.execute("SELECT x FROM t").fetchall() == [(1,)]


def test_another_sqlite_than_the_tested_one_stops_the_start(tmp_path: Path) -> None:
    version, _ = multiwriter.tested_pair(TARGETS)
    with pytest.raises(ConfigError) as refused:
        multiwriter.check(_targets(tmp_path, version, "3.0.0"))
    assert refused.value.message_key == "multiwriter_sqlite_version"
    assert refused.value.params == {"found": sqlite3.sqlite_version, "expected": "3.0.0"}


def test_another_extension_version_than_the_tested_one_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as refused:
        multiwriter.check(_targets(tmp_path, "0.0.1", sqlite3.sqlite_version))
    assert refused.value.message_key == "multiwriter_version"
    assert refused.value.params["expected"] == "0.0.1"
    assert refused.value.params["found"] == multiwriter.load()


def test_a_missing_extension_stops_the_start(tmp_path: Path) -> None:
    missing = tmp_path / "multiwriter.so"
    version, sqlite = multiwriter.tested_pair(TARGETS)
    with pytest.raises(ConfigError) as refused:
        multiwriter.check(_targets(tmp_path, version, sqlite), missing)
    assert refused.value.message_key == "multiwriter_missing"
    assert refused.value.params == {"file": str(missing)}


def test_a_file_that_is_no_extension_stops_the_start(tmp_path: Path) -> None:
    damaged = tmp_path / "multiwriter.so"
    damaged.write_bytes(b"not a shared library")
    with pytest.raises(ConfigError) as refused:
        multiwriter.load(damaged)
    assert refused.value.message_key == "multiwriter_not_loaded"
    assert refused.value.params["file"] == str(damaged)


def test_a_process_loads_the_extension_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    version = multiwriter.load()

    def connect(*_: object, **__: object) -> None:
        raise AssertionError("loaded a second time")

    monkeypatch.setattr(sqlite3, "connect", connect)
    assert multiwriter.load() == version


def test_the_sidecars_live_in_a_folder_of_the_group_not_in_the_sticky_dev_shm(
    tmp_path: Path,
) -> None:
    """In `/dev/shm` itself the kernel lets no other user ID open them (`fs.protected_regular`);
    in a folder of their own every user ID of the group does (CTR-13)."""
    multiwriter.load()
    assert os.environ["MW_SIDECAR_DIR"] == str(multiwriter.SIDECARS)
    assert stat.S_IMODE(multiwriter.SIDECARS.stat().st_mode) == 0o770
    database = Database(tmp_path / "probe.sqlite", tmp_path / "locks")
    with database.connect() as connection:
        connection.execute("CREATE TABLE probe (id INTEGER PRIMARY KEY)")
        assert list(multiwriter.SIDECARS.glob("mw-*"))  # this database's, among other tests'
        assert not list(Path("/dev/shm").glob(f"mw-*{os.getpid()}*"))  # noqa: S108 - the default


def test_a_folder_of_the_sidecars_of_another_user_and_group_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "sidecars"
    multiwriter._check_sidecars(folder)
    info = folder.stat()
    monkeypatch.setattr(os, "geteuid", lambda: info.st_uid + 1)
    monkeypatch.setattr(os, "getegid", lambda: info.st_gid + 1)
    monkeypatch.setattr(os, "getgroups", lambda: [info.st_gid + 1])
    with pytest.raises(ConfigError) as refused:
        multiwriter._check_sidecars(folder)
    assert refused.value.message_key == "multiwriter_folder_foreign"
    monkeypatch.setattr(os, "getgroups", lambda: [info.st_gid])
    multiwriter._check_sidecars(folder)  # another user ID of the group


def _database(folder: Path, rows: int = 1) -> Path:
    """A plain database with `rows` rows, as a backup's copy is."""
    path = folder / "core.sqlite"
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE t (x)")
        connection.executemany("INSERT INTO t VALUES (?)", [(n,) for n in range(rows)])
    return path


def _open(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(uri_of(path), uri=True, check_same_thread=False)
    connection.execute("SELECT count(*) FROM t").fetchone()
    return connection


def uri_of(path: Path) -> str:
    return f"{path.as_uri()}?vfs=multiwriter&mw_mp=1&mode=rw"


def test_the_sidecars_are_named_as_the_extension_names_them(tmp_path: Path) -> None:
    """BAK-04: the lock of the switch is the extension's own; any other file would lock nothing."""
    multiwriter.load()
    path = _database(tmp_path)
    with closing(_open(path)):
        assert multiwriter.sidecar(path, "mwlock").exists()
        assert multiwriter.sidecar(path, "mwidx").exists()
    assert not multiwriter.sidecar(path, "mwlock").exists()  # the last one removed them


def test_the_switch_waits_for_every_connection_also_of_another_thread(tmp_path: Path) -> None:
    """BAK-04, DAT-11: an open connection anywhere in the process holds the database."""
    multiwriter.load()
    path = _database(tmp_path)
    connection = _open(path)
    with pytest.raises(AdapterError) as refused, multiwriter.exclusive([path], wait=0.2):
        pass
    assert refused.value.message_key == "database_in_use"
    closed: list[bool] = []

    def close_it() -> None:  # as the switch closes the idle connections of other threads
        connection.close()
        closed.append(True)

    with multiwriter.exclusive([path], wait=5, again=close_it):
        assert closed == [True]
        assert multiwriter.sidecar(path, "mwlock").exists()  # held: an opener waits
    assert not multiwriter.sidecar(path, "mwlock").exists()


def test_a_process_that_opens_during_the_switch_reads_the_file_now_in_place(
    tmp_path: Path,
) -> None:
    """BAK-04: it waits for the lock, then begins on new sidecars, those of the new file."""
    multiwriter.load()
    path = _database(tmp_path)
    (tmp_path / "staged").mkdir()
    switched = _database(tmp_path / "staged", 5)
    code = (
        "import sqlite3, sys; sys.path.insert(0, 'src');"
        "from app.platform import multiwriter; multiwriter.load();"
        "c = sqlite3.connect(sys.argv[1], uri=True);"
        "print(c.execute('SELECT count(*) FROM t').fetchone()[0])"
    )
    command = [sys.executable, "-c", code, uri_of(path)]
    with multiwriter.exclusive([path], wait=1):
        switched.replace(path)  # before the opener begins: it opens the new file
        opener = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE)  # noqa: S603 - fixed
        time.sleep(0.5)
        assert opener.poll() is None  # it waits for the lock
    out, _ = opener.communicate(timeout=30)
    assert out.decode().strip() == "5"


def test_exclusive_creates_a_missing_sidecar_folder(tmp_path: Path) -> None:
    """DAT-11: an update rollback may run before `load()` created the sidecar folder."""
    path = _database(tmp_path)
    missing = tmp_path / "sidecars"
    with multiwriter.exclusive([path], wait=1, folder=missing):
        assert stat.S_IMODE(missing.stat().st_mode) == 0o770
        assert multiwriter.sidecar(path, "mwlock", missing).exists()
    assert not multiwriter.sidecar(path, "mwlock", missing).exists()
