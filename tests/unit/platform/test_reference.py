"""The reference database: built from migrations and CSV seeds, read-only at runtime (DAT-09)."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.kernel.errors import ConfigError
from app.kernel.events import Event
from app.platform import reference
from app.platform.database import Database, DatabaseError

ROOT = Path(__file__).resolve().parents[3]
SHIPPED = ROOT / "data"


def _folders(tmp_path: Path, seed: dict[str, str]) -> tuple[Path, Path]:
    migrations, seeds = tmp_path / "migrations", tmp_path / "seed"
    migrations.mkdir()
    seeds.mkdir()
    (migrations / "0001_kind.sql").write_text(
        "CREATE TABLE kind (code TEXT PRIMARY KEY, label TEXT, rank INTEGER) STRICT;\n",
        encoding="utf-8",
    )
    for name, content in seed.items():
        (seeds / name).write_text(content, encoding="utf-8-sig")
    return migrations, seeds


def test_the_shipped_seeds_build_a_read_only_database(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    target = tmp_path / "reference.sqlite"
    rows = reference.build(SHIPPED / "migrations" / "reference", SHIPPED / "seed", target)
    assert rows > 0
    assert Event.REFERENCE_BUILT in [record.msg for record in events.records]
    database = Database(target, SHIPPED / "migrations" / "reference", tmp_path, wal=False)
    assert database.version() == database.latest()
    connection = sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)
    try:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    finally:
        connection.close()
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "reference.sqlite",
        "reference.sqlite.built",
    ]


def test_empty_fields_are_null_and_types_follow_the_schema(tmp_path: Path) -> None:
    migrations, seeds = _folders(tmp_path, {"kind.csv": "code,label,rank\nb,,2\na,Ä,1\n"})
    target = tmp_path / "r.sqlite"
    assert reference.build(migrations, seeds, target) == 2
    connection = sqlite3.connect(target)
    try:
        rows = connection.execute("SELECT code, label, rank FROM kind ORDER BY code").fetchall()
    finally:
        connection.close()
    assert rows == [("a", "Ä", 1), ("b", None, 2)]


@pytest.mark.parametrize(
    "seed",
    [
        {"unknown.csv": "code\nx\n"},
        {"kind.csv": "code,colour\nx,red\n"},
        {"kind.csv": "code,rank\nx,not a number\n"},
    ],
)
def test_a_seed_that_does_not_fit_leaves_the_old_database(
    tmp_path: Path, seed: dict[str, str]
) -> None:
    migrations, seeds = _folders(tmp_path, seed)
    target = tmp_path / "r.sqlite"
    target.write_bytes(b"old")
    with pytest.raises((ConfigError, DatabaseError)):
        reference.build(migrations, seeds, target)
    assert target.read_bytes() == b"old"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["migrations", "r.sqlite", "seed"]


def test_it_is_built_when_missing_or_older_than_a_source(tmp_path: Path) -> None:
    migrations, seeds = _folders(tmp_path, {"kind.csv": "code\na\n"})
    target = tmp_path / "r.sqlite"
    reference.refresh(migrations, seeds, target)
    assert _codes(target) == ["a"]
    (seeds / "kind.csv").write_text("code\nb\n", encoding="utf-8")
    _later(seeds / "kind.csv")
    reference.refresh(migrations, seeds, target)
    assert _codes(target) == ["b"]
    built = target.stat().st_mtime_ns
    reference.refresh(migrations, seeds, target)  # up to date: untouched
    assert target.stat().st_mtime_ns == built


def test_a_database_changed_directly_is_kept_and_reported(
    tmp_path: Path, events: pytest.LogCaptureFixture
) -> None:
    migrations, seeds = _folders(tmp_path, {"kind.csv": "code\na\n"})
    target = tmp_path / "r.sqlite"
    reference.refresh(migrations, seeds, target)
    with closing(sqlite3.connect(target)) as connection, connection:
        connection.execute("INSERT INTO kind (code) VALUES ('edited')")
    _later(target)
    _later(seeds / "kind.csv", seconds=20)  # for example after git pull
    reference.refresh(migrations, seeds, target)
    assert "edited" in _codes(target)
    assert Event.REFERENCE_KEPT in [record.msg for record in events.records]
    reference.mark_built(target, migrations, seeds)  # what dump --reference does
    reference.refresh(migrations, seeds, target)
    assert "edited" in _codes(target)  # database and seeds agree
    _later(seeds / "kind.csv", seconds=30)
    reference.refresh(migrations, seeds, target)
    assert _codes(target) == ["a"]


def _codes(target: Path) -> list[str]:
    with closing(sqlite3.connect(target)) as connection:
        return [row[0] for row in connection.execute("SELECT code FROM kind ORDER BY code")]


def _later(path: Path, seconds: int = 10) -> None:
    later = path.stat().st_mtime + seconds
    os.utime(path, (later, later))


def test_main_builds_below_the_program_folder(tmp_path: Path) -> None:
    program = tmp_path / "app"
    migrations, seeds = _folders(tmp_path, {"kind.csv": "code\na\n"})
    (program / "data" / "migrations").mkdir(parents=True)
    migrations.rename(program / "data" / "migrations" / "reference")
    seeds.rename(program / "data" / "seed")
    assert reference.main([str(program)]) == 0
    assert (program / "data" / "reference.sqlite").exists()
    (program / "data" / "seed" / "kind.csv").write_text("code,x\na,b\n", encoding="utf-8")
    assert reference.main([str(program)]) == 1
