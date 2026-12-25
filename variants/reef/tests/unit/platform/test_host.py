"""What the program needs of the host: a kernel with pidfd, room in /dev/shm (CTR-15, DAT-11)."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.kernel.errors import ConfigError
from app.platform import database_engine, host
from app.platform.database import uri

MIB = 1024 * 1024


@pytest.mark.parametrize(
    ("release", "found"),
    [
        ("6.8.0-45-generic", (6, 8)),
        ("6.18.33.2-microsoft-standard-WSL2", (6, 18)),
        ("5.3", (5, 3)),
        ("4.19.0-27-amd64", (4, 19)),
        ("6", (6, 0)),
        ("unknown", (0, 0)),
    ],
)
def test_the_kernel_s_version_comes_from_its_release(release: str, found: tuple[int, int]) -> None:
    assert host.kernel(release) == found


def test_a_kernel_older_than_5_3_is_refused() -> None:
    host.check_kernel("5.3.0-1-generic")
    host.check_kernel("6.1.0")
    with pytest.raises(ConfigError) as refused:
        host.check_kernel("5.2.21")
    assert refused.value.message_key == "kernel_too_old"
    assert refused.value.params == {"found": "5.2.21", "needed": "5.3"}
    host.check_kernel()  # the kernel of these tests


def _statvfs(size: int, free: int) -> object:
    return SimpleNamespace(f_frsize=4096, f_blocks=size // 4096, f_bavail=free // 4096)


def test_dev_shm_must_hold_the_files_of_three_databases_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "aquarium"
    folder.mkdir()
    monkeypatch.setattr(os, "statvfs", lambda _: _statvfs(1024 * MIB, 1000 * MIB))
    host.check_shared_memory(tmp_path, folder)
    monkeypatch.setattr(os, "statvfs", lambda _: _statvfs(64 * MIB, 62 * MIB))
    with pytest.raises(ConfigError) as refused:
        host.check_shared_memory(tmp_path, folder)
    assert refused.value.message_key == "shm_too_small"
    assert refused.value.params == {
        "folder": str(tmp_path),
        "size": "64 MiB",
        "free": "62 MiB",
        "needed": "626 MiB",
    }


def test_what_the_container_s_files_take_counts_as_room(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A restart of a process with the sidecars of its databases in use is not refused."""
    folder = tmp_path / "aquarium"
    folder.mkdir()
    (folder / "mw-1-mwidx").write_bytes(b"x" * (2 * MIB))
    found = host.shared_memory(tmp_path, folder)
    assert found.ours >= 2 * MIB
    needed = host.SHM_NEEDED
    monkeypatch.setattr(os, "statvfs", lambda _: _statvfs(needed, needed - found.ours))
    host.check_shared_memory(tmp_path, folder)


def test_an_unmeasurable_dev_shm_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as refused:
        host.check_shared_memory(tmp_path / "missing", tmp_path)
    assert refused.value.message_key == "shm_unusable"


def test_the_index_multiwriter_maps_has_the_size_the_check_counts(tmp_path: Path) -> None:
    """Another version of multiwriter may size its files otherwise: then `SHM_NEEDED` changes."""
    database_engine.load()
    path = tmp_path / "probe.sqlite"
    with closing(sqlite3.connect(uri(path, created=False), uri=True)) as connection:
        connection.execute("CREATE TABLE t (x)")
        connection.commit()
        index = database_engine.sidecar(path, "mwidx").stat()
        lock = database_engine.sidecar(path, "mwlock").stat()
        assert (index.st_size, lock.st_size) == (host.INDEX_BYTES, host.LOCK_BYTES)
        assert index.st_blocks * 512 < host.INDEX_BYTES // 10  # sparse: it fills as it is used
    assert os.statvfs(host.SHM).f_blocks * os.statvfs(host.SHM).f_frsize >= host.SHM_NEEDED
