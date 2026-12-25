"""The SQLite extension and SQLite are the tested pair, or the program does not start (DAT-11)."""

import contextlib
import os
import re
import sqlite3
import stat
import subprocess
import sys
import time
from collections.abc import Callable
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


def _wait_until(true: Callable[[], bool], seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while not true():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def _waits_for_a_lock(process: subprocess.Popen[bytes]) -> bool:
    """Whether the process waits for a lock that another one holds (`->` in proc_locks(5))."""
    locks = [line.split() for line in Path("/proc/locks").read_text("ascii").splitlines()]
    return any(lock[1] == "->" and lock[5] == str(process.pid) for lock in locks)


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


def test_a_process_that_waited_for_the_last_one_reads_the_file_as_it_is_now(
    tmp_path: Path,
) -> None:
    """STK-08, DAT-11: the last process of a database folds its log into the file while it holds the
    lock. The original extension let the next one, which waited for this lock, go on with the size
    of before. It then reported a malformed database (docs/build.md, "Self-provided packages").
    """
    multiwriter.load()
    path = _database(tmp_path)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
    code = (
        "import sqlite3, sys; sys.path.insert(0, 'src');"
        "from app.platform import multiwriter; multiwriter.load();"
        "print('opens', flush=True);"
        "c = sqlite3.connect(sys.argv[1], uri=True);"
        "print(c.execute('SELECT count(*) FROM t').fetchone()[0])"
    )
    command = [sys.executable, "-c", code, uri_of(path)]
    with multiwriter.exclusive([path], wait=1):
        opener = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE)  # noqa: S603 - fixed
        assert opener.stdout is not None
        assert opener.stdout.readline() == b"opens\n"
        assert _wait_until(lambda: _waits_for_a_lock(opener), 30)
        with closing(sqlite3.connect(path)) as connection, connection:  # as the last one folds
            connection.executemany("INSERT INTO t VALUES (?)", [("x" * 3000,)] * 50)
    out, _ = opener.communicate(timeout=30)
    assert out == b"51\n"


@pytest.mark.parametrize("left", [b"", bytes(63), bytes(2**20)], ids=["empty", "short", "zeros"])
def test_a_log_that_was_never_begun_does_not_lock_the_database_out(
    tmp_path: Path, left: bytes
) -> None:
    """STK-08, DAT-11: a process that is killed while it opens a database, or a power failure then,
    can leave the first file of the log without a header. The original extension refused the
    database from then on (docs/build.md, "Self-provided packages"); no commit can be in that file.
    """
    multiwriter.load()
    path = _database(tmp_path, 3)
    log = path.with_name(path.name + "-mw.1")
    log.write_bytes(left)
    with closing(_open(path)) as connection, connection:
        connection.execute("INSERT INTO t VALUES (3)")
    assert not log.exists()  # the last one removed the log it had begun anew
    with closing(_open(path)) as connection:
        assert connection.execute("SELECT count(*) FROM t").fetchone() == (4,)


def test_a_log_with_a_damaged_header_is_still_refused(tmp_path: Path) -> None:
    """STK-08, DAT-11: commits can be in such a file, so it is neither begun anew nor removed."""
    multiwriter.load()
    path = _database(tmp_path)
    log = path.with_name(path.name + "-mw.1")
    damaged = b"MWLOG002" + bytes(2**20)
    log.write_bytes(damaged)
    with pytest.raises(sqlite3.DatabaseError, match="malformed"):
        _open(path)
    assert log.read_bytes() == damaged


def test_exclusive_creates_a_missing_sidecar_folder(tmp_path: Path) -> None:
    """DAT-11: an update rollback may run before `load()` created the sidecar folder."""
    path = _database(tmp_path)
    missing = tmp_path / "sidecars"
    with multiwriter.exclusive([path], wait=1, folder=missing):
        assert stat.S_IMODE(missing.stat().st_mode) == 0o770
        assert multiwriter.sidecar(path, "mwlock", missing).exists()
    assert not multiwriter.sidecar(path, "mwlock", missing).exists()


def test_a_change_taken_back_in_a_large_transaction_is_not_committed(tmp_path: Path) -> None:
    """STK-08, DAT-11: when its cache is full, SQLite writes a page into the log in the middle of a
    transaction, and once more at the same place when the page changes again. The extension takes
    the end of a transaction from these writes, and SQLite changed their order in 3.55.0.
    """
    multiwriter.load()
    path = _database(tmp_path)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript("CREATE TABLE u (x); INSERT INTO u VALUES ('before');")
        connection.execute("CREATE TABLE full (x)")
        connection.executemany("INSERT INTO full VALUES (?)", [("x" * 3000,)] * 20)
        connection.commit()
    with closing(_open(path)) as writer, closing(_open(path)) as reader:
        writer.isolation_level = None
        writer.execute("PRAGMA cache_size = 1")

        def fill_the_cache() -> None:
            writer.execute("SELECT sum(length(x)) FROM full").fetchone()

        for last in ("before", "after"):
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("UPDATE t SET x = ?", (last,))
            fill_the_cache()
            writer.execute("SAVEPOINT s")
            for change in ("taken back", "taken back too"):
                writer.execute("UPDATE u SET x = ?", (change,))
                fill_the_cache()
            writer.execute("ROLLBACK TO s")
            if last == "after":
                writer.execute("UPDATE u SET x = ?", (last,))
            writer.execute("COMMIT")
            assert reader.execute("SELECT t.x, u.x FROM t, u").fetchall() == [(last, last)]


# A process that has the database open in one of four ways, until its standard input ends. Only
# `folds` folds the log: the others have no timer for it, and their log may grow without a limit.
_HOLDER = """
import sqlite3, sys, threading, time
from pathlib import Path
sys.path.insert(0, "src")
from app.platform import multiwriter
from app.platform.database import uri

role, path = sys.argv[1], Path(sys.argv[2])
multiwriter.load()
often = "&mw_compact_ms=100" if role == "folds" else "&mw_compact_ms=0&mw_log_max_mb=4000"
db = sqlite3.connect(uri(path, created=True) + often, uri=True, timeout=30, isolation_level=None)
db.execute("SELECT count(*) FROM t").fetchone()
over = threading.Event()
threading.Thread(target=lambda: (sys.stdin.read(), over.set()), daemon=True).start()
print("open", flush=True)
idle_after = time.monotonic() + (1.5 if role == "reads, then rests" else 3600)
while not over.wait(0.01):
    if role == "writes":  # about five segments of 1 MB a second
        db.execute("UPDATE t SET x = randomblob(50000) WHERE rowid = 1")
    elif role.startswith("reads") and time.monotonic() < idle_after:
        db.execute("SELECT length(x), hex(substr(x, 40000, 9)) FROM t").fetchall()
db.close()
"""
_ROLES = ("folds", "writes", "reads", "reads, then rests")
_FOLDED = re.compile(r"-mw\.(\d+) \(deleted\)$")


def _kept(pid: int) -> dict[int, int]:
    """The deleted segments of the log a process still has open or mapped: number and bytes."""
    kept: dict[int, int] = {}
    for entry in Path(f"/proc/{pid}/fd").iterdir():
        with contextlib.suppress(FileNotFoundError):  # closed meanwhile
            if found := _FOLDED.search(str(entry.readlink())):
                kept[int(found[1])] = entry.stat().st_blocks * 512
    for line in Path(f"/proc/{pid}/maps").read_text(encoding="utf-8").splitlines():
        if found := _FOLDED.search(line):
            kept.setdefault(int(found[1]), 0)
    return kept


# A process that says after each step what it wrote in it: the bytes and the calls. As `first` it
# commits a row, then more until the log's next segment is there, and is killed. A commit itself
# goes into the log through a mapping and is no such call.
_FILLER = """
import os, signal, sqlite3, sys
from pathlib import Path
sys.path.insert(0, "src")
from app.platform import multiwriter
from app.platform.database import uri

def wrote():
    lines = Path("/proc/self/io").read_text().splitlines()
    return [int(line.split()[1]) for line in lines if line.startswith(("wchar", "syscw"))]

def say():
    global before
    print(*(now - then for now, then in zip(wrote(), before)), flush=True)
    before = wrote()

path = Path(sys.argv[2])
multiwriter.load()
before = wrote()
db = sqlite3.connect(uri(path, created=True), uri=True, isolation_level=None)
if sys.argv[1] == "first":
    db.execute("INSERT INTO t VALUES (2)")
    say()
    while not path.with_name(path.name + "-mw.2").exists():
        db.execute("UPDATE t SET x = randomblob(50000) WHERE rowid = 1")
    say()
    os.kill(os.getpid(), signal.SIGKILL)
db.execute("SELECT count(*) FROM t").fetchone()
say()
db.close()
"""


def test_the_segments_of_the_log_are_filled_in_small_pieces(tmp_path: Path) -> None:
    """STK-08: Linux keeps what one write brings as one piece in its page cache, and a commit that
    changes a few pages of it sends the whole piece to the disk. The original extension filled a
    segment in writes of 1 MB, so a commit of one row sent 300 KB (docs/build.md, "Self-provided
    packages"). It did so at three places: the first segment, the next one while the log goes on,
    and what a crash left of the last one. The patch writes 16 KB at a time.
    """
    multiwriter.load()
    path = _database(tmp_path)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
    said = [
        subprocess.run(  # noqa: S603 - the test's own code
            [sys.executable, "-c", _FILLER, role, str(path)],
            cwd=ROOT,
            env={**os.environ, "MW_SEG_MB": "1"},
            capture_output=True,
            text=True,
            check=role == "again",
        ).stdout
        for role in ("first", "again")
    ]
    steps = [tuple(map(int, line.split())) for line in "".join(said).splitlines()]
    assert len(steps) == 3
    for (size, calls), least in zip(steps, (2**20, 2**20, 2**18), strict=True):
        assert size >= least
        assert size / calls < 32 * 1024


def test_no_process_keeps_the_segments_that_another_one_folded(tmp_path: Path) -> None:
    """STK-08: a folded segment is deleted, and its disk space is free once no process has it.

    One process folds every time. The original extension let go of the segments only there; every
    other process kept up to 128 of 16 MB for each database (docs/build.md, "Self-provided
    packages").
    """
    multiwriter.load()
    path = _database(tmp_path)
    with closing(sqlite3.connect(path)) as connection:  # as the program's databases are
        connection.execute("PRAGMA journal_mode = WAL")
    environ = {**os.environ, "MW_SEG_MB": "1"}
    holders: dict[str, subprocess.Popen[bytes]] = {}
    try:
        for role in _ROLES:
            holders[role] = subprocess.Popen(  # noqa: S603 - the test's own code
                [sys.executable, "-c", _HOLDER, role, str(path)],
                cwd=ROOT,
                env=environ,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            )
        for holder in holders.values():
            assert holder.stdout is not None
            assert holder.stdout.readline() == b"open\n"

        def oldest() -> int:
            return min(int(p.suffix[1:]) for p in tmp_path.glob("*-mw.*") if p.suffix != ".new")

        def early() -> dict[str, dict[int, int]]:
            found = {role: _kept(holder.pid) for role, holder in holders.items()}
            return {
                role: early
                for role, kept in found.items()
                if (early := {n: size for n, size in kept.items() if n <= folded})
            }

        # Under load: what was folded so far is let go of, while the log goes on.
        assert _wait_until(lambda: oldest() > 12, 60)
        folded = oldest() - 1
        assert _wait_until(lambda: not early(), 10), early()
        assert holders["writes"].poll() is None
    finally:
        for holder in holders.values():
            holder.communicate(timeout=30)
    assert [holder.returncode for holder in holders.values()] == [0] * len(_ROLES)
    with closing(_open(path)) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
