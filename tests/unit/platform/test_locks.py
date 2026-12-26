"""Lock files: held, seen and released; shared and exclusive; asking takes nothing (DAT-10)."""

import fcntl
import multiprocessing
import time
from pathlib import Path

from app.platform import locks


def test_the_ofd_commands_match_the_kernel() -> None:
    # Where Python knows the constants (not in the x86-64 toolchain build), they must agree.
    expected = {"F_OFD_GETLK": 36, "F_OFD_SETLK": 37, "F_OFD_SETLKW": 38}
    for name, number in expected.items():
        assert getattr(fcntl, name, number) == number
    assert (locks.OFD_GETLK, locks.OFD_SETLK, locks.OFD_SETLKW) == (36, 37, 38)


def test_a_lock_is_seen_by_others_and_released_with_its_holder(tmp_path: Path) -> None:
    path = tmp_path / "locks" / "job-1.lock"
    assert not locks.is_held(path)
    with locks.held(path) as holding:
        assert holding
        assert locks.is_held(path)
        with locks.held(path, wait=False) as second:
            assert not second
    assert not locks.is_held(path)


def test_shared_locks_exclude_only_an_exclusive_one(tmp_path: Path) -> None:
    path = tmp_path / locks.DATA
    with (
        locks.held(path, shared=True) as first,
        locks.held(path, shared=True, wait=False) as second,
    ):
        assert (first, second) == (True, True)
        assert locks.is_held(path)
        with locks.held(path, wait=False) as exclusive:
            assert not exclusive
    with locks.held(path) as exclusive, locks.held(path, shared=True, wait=False) as shared:
        assert (exclusive, shared) == (True, False)


def _ask(path: str, stop: float) -> None:
    while time.monotonic() < stop:
        locks.is_held(Path(path))


def test_asking_never_takes_the_lock_from_a_process_that_wants_it(tmp_path: Path) -> None:
    """Asking must not take the lock, not even briefly: a job could start without its lock."""
    path = tmp_path / "job-1.lock"
    path.touch()
    context = multiprocessing.get_context("forkserver")
    asker = context.Process(target=_ask, args=(str(path), time.monotonic() + 1.0))
    asker.start()
    try:
        for _ in range(2000):
            with locks.held(path, wait=False) as holding:
                assert holding
    finally:
        asker.join()


# aquarium:begin part rack-cache
def test_a_key_s_lock_excludes_the_same_key_only_also_within_one_process(tmp_path: Path) -> None:
    """One byte per key in one file; each call opens the file anew, so threads exclude too."""
    path = tmp_path / "cache" / "compute.lock"
    with locks.key_held(path, "a") as first:
        assert first
        with locks.key_held(path, "a") as again, locks.key_held(path, "b") as other:
            assert (again, other) == (False, True)
    with locks.key_held(path, "a") as after:
        assert after
    assert path.stat().st_size == 0  # one file for every key, holding nothing


# aquarium:end part rack-cache
