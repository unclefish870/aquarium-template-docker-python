"""The fake and the SQLite fingerprint store behave the same (QUA-09, BAK-08)."""

from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.modules.example import FileFingerprint, FingerprintStore
from app.modules.example.adapters import django_fingerprints
from app.modules.example.adapters.django_fingerprints import DjangoFingerprintStore
from databases import core_database, live, program_beside
from fakes.fingerprints import InMemoryFingerprintStore

NOW = datetime(2026, 11, 27, 12, tzinfo=UTC)
DIGEST = "a" * 64


@pytest.fixture(params=["fake", "real"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> FingerprintStore:
    if request.param == "fake":
        return InMemoryFingerprintStore()
    core_database(tmp_path / "core.sqlite", tmp_path)
    return DjangoFingerprintStore()


def _fingerprint(path: str = "/data/files/a.txt", digest: str = DIGEST) -> FileFingerprint:
    return FileFingerprint(path, digest, 5, NOW)


def test_a_recorded_file_is_found_as_recorded(store: FingerprintStore) -> None:
    assert store.get("/data/files/a.txt") is None
    store.put(_fingerprint())
    assert store.get("/data/files/a.txt") == _fingerprint()
    assert store.get("/data/files/b.txt") is None


def test_recording_a_path_again_replaces_the_record(store: FingerprintStore) -> None:
    store.put(_fingerprint())
    store.put(_fingerprint(digest="b" * 64))
    store.put(_fingerprint("/data/files/b.txt"))
    assert store.get("/data/files/a.txt") == _fingerprint(digest="b" * 64)
    assert store.get("/data/files/b.txt") == _fingerprint("/data/files/b.txt")


def test_every_record_is_listed_by_path(store: FingerprintStore) -> None:
    """BAK-08: the check after a restore walks every record, sorted, a few at a time."""
    assert list(store.recorded()) == []
    for name in ("c", "a", "b"):
        store.put(_fingerprint(f"/data/files/{name}.txt"))
    assert [f.path for f in store.recorded()] == [f"/data/files/{n}.txt" for n in "abc"]
    assert next(iter(store.recorded())) == _fingerprint("/data/files/a.txt")


def test_the_recorded_ones_among_paths_are_known(store: FingerprintStore) -> None:
    """BAK-08: the check after a restore asks which of the files on /data are recorded."""
    assert store.known([]) == frozenset()
    for name in ("a", "b"):
        store.put(_fingerprint(f"/data/files/{name}.txt"))
    asked = ["/data/files/b.txt", "/data/files/c.txt", "/data/files/a.txt"]
    assert store.known(asked) == frozenset({"/data/files/a.txt", "/data/files/b.txt"})


def test_the_records_are_read_a_chunk_at_a_time_without_losing_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each chunk is a query of its own after the last path; a full last chunk ends too."""
    core_database(tmp_path / "core.sqlite", tmp_path)
    monkeypatch.setattr(django_fingerprints, "_CHUNK", 2)
    store = DjangoFingerprintStore()
    for n in range(4):  # two full chunks: the last one is followed by an empty query
        store.put(_fingerprint(f"/data/files/{n}.txt"))
    assert [f.path for f in store.recorded()] == [f"/data/files/{n}.txt" for n in range(4)]
    store.put(_fingerprint("/data/files/4.txt"))  # a third chunk with one row
    assert [f.path for f in store.recorded()] == [f"/data/files/{n}.txt" for n in range(5)]
    asked = [f"/data/files/{n}.txt" for n in range(7)]  # four queries of two paths at most
    assert store.known(asked) == frozenset(asked[:5])


def test_the_rows_lie_in_the_program_database(tmp_path: Path) -> None:
    """DAT-03: a program app's table is in `program.sqlite`, never in the core database."""
    core = tmp_path / "core.sqlite"
    core_database(core, tmp_path)
    DjangoFingerprintStore().put(_fingerprint())
    with closing(live(program_beside(core))) as program:
        assert program.execute("SELECT path, sha256, size FROM file_fingerprint").fetchall() == [
            ("/data/files/a.txt", DIGEST, 5)
        ]
    with closing(live(core)) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    assert "file_fingerprint" not in tables


def test_a_record_follows_its_file(store: FingerprintStore) -> None:
    store.put(_fingerprint())
    store.put(_fingerprint("/data/files/archive/a.txt", digest="b" * 64))
    store.move("/data/files/a.txt", "/data/files/archive/a.txt")
    assert store.get("/data/files/a.txt") is None
    assert store.get("/data/files/archive/a.txt") == _fingerprint("/data/files/archive/a.txt")
    store.move("/data/files/none.txt", "/data/files/archive/a.txt")  # nothing to move
    assert store.get("/data/files/archive/a.txt") == _fingerprint("/data/files/archive/a.txt")
