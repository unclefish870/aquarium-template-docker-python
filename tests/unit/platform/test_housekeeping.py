"""The clean-up of the program's own leftovers and the sizes of /config (DAT-17)."""

import os
from pathlib import Path

from app.platform.config_files import ConfigFiles
from app.platform.housekeeping import LEFTOVER_SECONDS, leftover, remove_leftovers
from app.platform.system import part_sizes
from app.platform.volumes import PROBE_PREFIX

NOW = 1_800_000_000.0


def _file(path: Path, age: float, content: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    os.utime(path, (NOW - age, NOW - age))
    return path


def test_only_the_programs_own_temporary_names_are_leftovers() -> None:
    assert leftover(".notes.xml.abc123.tmp")
    assert leftover(f"{PROBE_PREFIX}x1y2")
    assert not leftover("notes.tmp")  # not hidden: not one of ours
    assert not leftover(".app.log.lock")
    assert not leftover("core.sqlite-wal")


def test_old_leftovers_go_and_everything_else_stays(tmp_path: Path) -> None:
    old = _file(tmp_path / "settings" / ".notes.xml.k3.tmp", LEFTOVER_SECONDS + 60)
    probe = _file(tmp_path / f"{PROBE_PREFIX}ab", LEFTOVER_SECONDS * 2)
    young = _file(tmp_path / "web" / ".secret_key.z9.tmp", 60)  # a write that may still run
    kept = [
        _file(tmp_path / "core.sqlite", LEFTOVER_SECONDS * 10),
        _file(tmp_path / "logs" / ".app.log.lock", LEFTOVER_SECONDS * 10),
        _file(tmp_path / "cache" / "x" / "notes.tmp", LEFTOVER_SECONDS * 10),
    ]
    assert remove_leftovers(ConfigFiles(tmp_path), clock=lambda: NOW) == 2
    assert not old.exists()
    assert not probe.exists()
    assert young.exists()
    assert all(path.exists() for path in kept)


def test_the_parts_of_data_count_a_database_with_its_log_and_a_folder_with_its_content(
    tmp_path: Path,
) -> None:
    _file(tmp_path / "core.sqlite", 0, b"a" * 100)
    _file(tmp_path / "core.sqlite-wal", 0, b"b" * 50)
    _file(tmp_path / "core.sqlite-shm", 0, b"c" * 10)
    _file(tmp_path / "logs" / "app.log", 0, b"d" * 300)
    _file(tmp_path / "logs" / "old" / "app.log.1", 0, b"e" * 20)
    _file(tmp_path / ".instance.lock", 0, b"")
    assert part_sizes(tmp_path) == {"logs": 320, "core.sqlite": 160, ".instance.lock": 0}
    assert part_sizes(tmp_path / "missing") == {}
