"""One container at a time on the databases of a config volume (DAT-11, CTR-13)."""

import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from app.kernel.errors import BlockedError
from app.platform import database_owner, locks

# reads the texts of the repository, or starts a program that may (QUA-14)
pytestmark = pytest.mark.texts


def _container(tmp_path: Path, name: str) -> Path:
    """The `/dev/shm` folder of a container: one mark per folder."""
    folder = tmp_path / name
    folder.mkdir(exist_ok=True)
    return folder


# A process of a container that works with the databases until its standard input ends.
_USER = """
import sys
from pathlib import Path
from app.platform import database_owner
database_owner.claim(Path(sys.argv[1]), Path(sys.argv[2]))
print("claimed", flush=True)
sys.stdin.read()
"""


@contextmanager
def _user(lock_folder: Path, folder: Path) -> Iterator[None]:
    process = subprocess.Popen(  # noqa: S603 - this interpreter with the code above
        [sys.executable, "-c", _USER, str(lock_folder), str(folder)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert process.stdout is not None
    assert process.stdin is not None
    try:
        assert process.stdout.readline().strip() == "claimed"
        yield
    finally:
        process.stdin.close()
        process.wait(10)
        process.stdout.close()


def test_the_mark_of_a_container_is_made_once_and_read_by_every_process(tmp_path: Path) -> None:
    folder = _container(tmp_path, "shm")
    assert database_owner.read_mark(folder) is None
    first = database_owner.mark(folder)
    assert database_owner.mark(folder) == first
    assert database_owner.read_mark(folder) == first
    assert [p.name for p in folder.iterdir()] == [database_owner.MARK]  # no temporary file left
    assert database_owner.mark(_container(tmp_path, "other")) != first


def test_the_first_user_writes_its_container_s_mark_and_holds_the_users_lock(
    tmp_path: Path,
) -> None:
    lock_folder, folder = tmp_path / "config" / "locks", _container(tmp_path, "shm")
    database_owner.claim(lock_folder, folder)
    database_owner.claim(lock_folder, folder)  # once per process
    assert locks.is_held(lock_folder / database_owner.USERS)
    owner = (lock_folder / database_owner.OWNER).read_text(encoding="utf-8")
    assert owner == database_owner.read_mark(folder)
    assert not database_owner.foreign(lock_folder, folder)
    database_owner.release_all()
    assert not locks.is_held(lock_folder / database_owner.USERS)


def test_processes_of_the_same_container_work_together(tmp_path: Path) -> None:
    lock_folder, folder = tmp_path / "locks", _container(tmp_path, "shm")
    with _user(lock_folder, folder):
        assert not database_owner.foreign(lock_folder, folder)
        database_owner.claim(lock_folder, folder)


def test_a_second_container_is_refused_until_the_first_one_s_users_ended(tmp_path: Path) -> None:
    lock_folder = tmp_path / "config" / "locks"
    first, second = _container(tmp_path, "first"), _container(tmp_path, "second")
    with _user(lock_folder, first):
        assert database_owner.foreign(lock_folder, second)
        with pytest.raises(BlockedError) as refused:
            database_owner.claim(lock_folder, second)
        assert refused.value.message_key == "database_other_container"
        assert refused.value.params["folder"] == str(tmp_path / "config")
    # The lock ended with its process: the second container takes over and writes its mark.
    assert not database_owner.foreign(lock_folder, second)
    database_owner.claim(lock_folder, second)
    owner = (lock_folder / database_owner.OWNER).read_text(encoding="utf-8")
    assert owner == database_owner.read_mark(second)


def test_a_container_whose_processes_never_made_a_mark_is_foreign_to_the_users(
    tmp_path: Path,
) -> None:
    lock_folder = tmp_path / "locks"
    with _user(lock_folder, _container(tmp_path, "first")):
        assert database_owner.foreign(lock_folder, tmp_path / "missing")


def test_nobody_on_the_databases_is_no_other_container(tmp_path: Path) -> None:
    assert not database_owner.foreign(tmp_path / "locks", _container(tmp_path, "shm"))
