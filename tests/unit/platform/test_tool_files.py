"""Files of a remote area for external programs: where the copy lies, its limits, its clean-up.

What holds for every area is in the contract (tests/contract/test_file_area_contract.py, SEC-02).
"""

import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

import pytest

from app.kernel.errors import AdapterError
from app.kernel.files import FileArea
from app.kernel.scratch import ScratchFullError
from app.platform import scratch
from app.platform.gateways.file_gateway import StagedToolFiles
from app.platform.gateways.file_gateway.remote import RemoteArea, remote_capabilities
from app.platform.scratch import Place, remove_unheld
from fakes.folder_store import FolderStore

MIB = 1 << 20
CAPABILITIES = remote_capabilities(range_reads=True, free_space=True, set_times=True)


@pytest.fixture
def served(tmp_path: Path) -> Path:
    folder = tmp_path / "served"
    folder.mkdir()
    return folder


@pytest.fixture
def area(served: Path) -> FileArea:
    store = FolderStore(served)
    return RemoteArea("external:scans", lambda: store, CAPABILITIES, writable=True)


def _places(tmp_path: Path) -> list[Place]:
    return [Place(tmp_path / name, keep_bytes=0, keep_share=0.0) for name in ("tmp", "config")]


def test_the_copy_lies_in_the_first_place_with_room(
    tmp_path: Path, served: Path, area: FileArea, monkeypatch: pytest.MonkeyPatch
) -> None:
    (served / "a.bin").write_bytes(b"x" * 2 * MIB)
    places = _places(tmp_path)
    rooms = {places[0]: MIB, places[1]: 9 * MIB}
    monkeypatch.setattr(scratch, "room", lambda place, _usage: rooms[place])
    with StagedToolFiles(places).source(area, "a.bin") as file:
        assert file.is_relative_to(places[1].folder)
        assert file.stat().st_size == 2 * MIB
    rooms[places[1]] = 0
    with (
        pytest.raises(ScratchFullError) as raised,
        StagedToolFiles(places).source(area, "a.bin"),
    ):
        pytest.fail("no place has room")
    assert raised.value.params == {"needed": "2.1 MB", "free": "1.0 MB"}
    with (
        pytest.raises(ScratchFullError),
        StagedToolFiles(places).result(area, "b.bin", size=2 * MIB),
    ):
        pytest.fail("no place has room")


def test_a_place_others_fill_meanwhile_is_left_for_the_next(
    tmp_path: Path, served: Path, area: FileArea, monkeypatch: pytest.MonkeyPatch
) -> None:
    (served / "a.bin").write_bytes(b"x" * 3 * MIB)
    first, second = places = _places(tmp_path)
    asked: list[Place] = []

    def room(place: Place, _usage: object) -> int:
        asked.append(place)
        return 9 * MIB if place == second or asked.count(first) < 3 else 0

    monkeypatch.setattr(scratch, "room", room)
    with StagedToolFiles(places).source(area, "a.bin") as file:
        assert file.is_relative_to(second.folder)
        assert file.read_bytes() == (served / "a.bin").read_bytes()
        assert list(first.folder.iterdir()) == []


@pytest.mark.parametrize(
    ("name", "staged"),
    [("-rf.jpg", "-rf.jpg"), ("a:b.jpg", "file.jpg"), ("con", "file"), ("x.a?b", "file")],
)
def test_the_copy_keeps_the_name_or_its_ending(
    tmp_path: Path, served: Path, area: FileArea, name: str, staged: str
) -> None:
    (served / name).write_bytes(b"x")
    with StagedToolFiles(_places(tmp_path)).source(area, name) as file:
        assert (file.name, file.is_absolute()) == (staged, True)


def test_the_copy_is_gone_after_an_error_of_the_caller(
    tmp_path: Path, served: Path, area: FileArea
) -> None:
    (served / "a").write_bytes(b"x")
    places = _places(tmp_path)
    with pytest.raises(KeyboardInterrupt), StagedToolFiles(places).source(area, "a") as file:
        (file.parent / "beside").mkdir()  # what the tool left beside it goes too
        raise KeyboardInterrupt
    assert list(places[0].folder.iterdir()) == []


def test_a_server_that_fails_meanwhile_leaves_nothing(tmp_path: Path, served: Path) -> None:
    class Failing(FolderStore):
        def open(self, path: str, start: int) -> BinaryIO:
            raise ConnectionError(path, start)

    (served / "a").write_bytes(b"x")
    store = Failing(served)
    area = RemoteArea("external:scans", lambda: store, CAPABILITIES, writable=True)
    places = _places(tmp_path)
    with pytest.raises(AdapterError) as raised, StagedToolFiles(places).source(area, "a"):
        pytest.fail("no copy")
    assert raised.value.message_key == "file_unreadable"
    assert list(places[0].folder.iterdir()) == []


@pytest.mark.texts
def test_the_upkeep_removes_the_copies_of_a_killed_process(tmp_path: Path) -> None:
    place = _places(tmp_path)[0]
    code = (
        "import sys, os, signal\n"
        "from pathlib import Path\n"
        "from app.platform.scratch import Place, held_folder\n"
        "with held_folder(Place(Path(sys.argv[1]))) as folder:\n"
        "    (folder / 'secret.pdf').write_bytes(b'x')\n"
        "    os.kill(os.getpid(), signal.SIGKILL)\n"
    )
    command = [sys.executable, "-c", code, str(place.folder)]
    subprocess.run(command, check=False)  # noqa: S603 - fixed arguments
    [lock] = place.folder.glob("*.lock")
    assert remove_unheld([place]) == 0  # young: its process may be about to hold it
    old = time.time() - 3600
    os.utime(lock, (old, old))
    with scratch.held_folder(place) as mine:
        assert remove_unheld([place]) == 1
        assert [entry for entry in place.folder.iterdir() if entry.suffix == ".files"] == [mine]
    alone = place.folder / "1-abc.files"  # its lock file went, the folder did not
    alone.mkdir()
    assert remove_unheld([place]) == 1
    assert list(place.folder.iterdir()) == []


def test_the_copy_has_the_time_of_the_file(tmp_path: Path, served: Path, area: FileArea) -> None:
    moment = datetime(2026, 12, 1, tzinfo=UTC)
    area.write("a", b"x", modified=moment)
    with StagedToolFiles(_places(tmp_path)).source(area, "a") as file:
        assert file.stat().st_mtime == moment.timestamp()
    assert (served / "a").exists()
