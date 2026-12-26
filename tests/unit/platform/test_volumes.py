"""The config volume must be local and writable (CTR-13, DAT-05)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.kernel.errors import ConfigError
from app.platform import volumes
from app.platform.volumes import check_config_volume, file_system, is_network, self_test

MOUNTS = """\
overlay / overlay rw 0 0
/dev/sda1 /config ext4 rw 0 0
nas:/share /config/nfs nfs4 rw 0 0
//nas/share /mnt/smb\\040share cifs rw 0 0
"""


def _mounts(tmp_path: Path, text: str = MOUNTS) -> Path:
    path = tmp_path / "mounts"
    path.write_text(text, encoding="utf-8")
    return path


def test_the_deepest_mount_decides_the_file_system(tmp_path: Path) -> None:
    mounts = _mounts(tmp_path)
    assert file_system(Path("/config"), mounts) == "ext4"
    assert file_system(Path("/config/nfs/x"), mounts) == "nfs4"
    assert file_system(Path("/datax"), mounts) == "overlay"
    assert file_system(Path("/mnt/smb share"), mounts) == "cifs"
    assert file_system(Path("/config"), tmp_path / "none") is None


@pytest.mark.parametrize(
    ("kind", "network"),
    [("ext4", False), ("tmpfs", False), ("overlay", False), ("nfs", True), ("nfs4", True),
     ("cifs", True), ("smb3", True), ("9p", True), ("drvfs", True), ("fuse.sshfs", True),
     ("fuse", True), (None, False)],
)  # fmt: skip
def test_network_and_fuse_file_systems_are_recognized(kind: str | None, network: bool) -> None:
    assert is_network(kind) is network


@pytest.mark.texts
def test_a_local_writable_volume_passes_the_self_test(tmp_path: Path) -> None:
    check_config_volume(tmp_path, _mounts(tmp_path, f"/dev/sda1 {tmp_path} ext4 rw 0 0\n"))
    assert self_test(tmp_path)
    assert not list(tmp_path.glob(volumes.PROBE_PREFIX + "*"))


@pytest.mark.texts
def test_checks_running_at_the_same_time_do_not_disturb_each_other(tmp_path: Path) -> None:
    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(self_test, [tmp_path] * 16))
    assert not list(tmp_path.glob(volumes.PROBE_PREFIX + "*"))


def test_a_network_volume_is_refused_before_anything_else(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as refused:
        check_config_volume(tmp_path, _mounts(tmp_path, f"nas:/x {tmp_path} nfs4 rw 0 0\n"))
    assert refused.value.message_key == "config_volume_network"
    assert refused.value.params["type"] == "nfs4"


def test_a_fuse_volume_gets_its_own_message(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as refused:
        check_config_volume(tmp_path, _mounts(tmp_path, f"shfs {tmp_path} fuse.shfs rw 0 0\n"))
    assert refused.value.message_key == "config_volume_fuse"


def test_an_unwritable_volume_names_the_user_and_the_owner(tmp_path: Path) -> None:
    folder = tmp_path / "config"
    folder.mkdir()
    folder.chmod(0o500)
    try:
        with pytest.raises(ConfigError) as refused:
            check_config_volume(folder, _mounts(tmp_path, ""))
    finally:
        folder.chmod(0o700)
    assert refused.value.message_key == "config_volume_not_writable"
    assert ":" in str(refused.value.params["user"])
    assert ":" in str(refused.value.params["owner"])


def test_a_failing_self_test_refuses_the_volume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(volumes, "self_test", lambda _folder: False)
    with pytest.raises(ConfigError) as refused:
        check_config_volume(tmp_path, _mounts(tmp_path, ""))
    assert refused.value.message_key == "config_volume_unsafe"


def test_locks_that_do_not_exclude_fail_the_self_test(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(volumes, "_locks_exclude", lambda _first, _second: False)
    assert not self_test(tmp_path)
