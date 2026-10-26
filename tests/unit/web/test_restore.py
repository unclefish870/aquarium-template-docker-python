"""Django's database in a restore: refused when newer, without loading Django (BAK-04)."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.entrypoints.web import restore
from app.kernel.errors import UnsupportedVersionError


def _staged(folder: Path, *migrations: tuple[str, str]) -> Path:
    with closing(sqlite3.connect(folder / "web.sqlite")) as connection, connection:
        connection.execute("CREATE TABLE django_migrations (app TEXT, name TEXT, applied TEXT)")
        connection.executemany("INSERT INTO django_migrations VALUES (?, ?, '')", list(migrations))
    return folder


def test_the_known_migrations_are_the_programs_and_djangos_own() -> None:
    known = restore.known_migrations()
    assert ("web", "0001_initial") in known
    assert ("auth", "0001_initial") in known
    assert ("sessions", "0001_initial") in known


def test_a_database_with_known_migrations_or_none_is_restored(tmp_path: Path) -> None:
    restore.check_restored(tmp_path)  # a backup without Django's database
    restore.check_restored(_staged(tmp_path, ("web", "0001_initial"), ("auth", "0001_initial")))


def test_a_database_from_a_newer_version_is_refused(tmp_path: Path) -> None:
    _staged(tmp_path, ("web", "0001_initial"), ("web", "9999_later"), ("other", "0001_initial"))
    with pytest.raises(UnsupportedVersionError) as refused:
        restore.check_restored(tmp_path)
    assert refused.value.params["migrations"] == "other.0001_initial, web.9999_later"


def test_the_migrations_of_a_retired_app_count_as_known(tmp_path: Path) -> None:
    restore.check_restored(_staged(tmp_path, ("web", "0001_initial"), ("admin", "0003_more")))


def test_a_migration_a_squashed_one_replaces_counts_as_known(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    own = tmp_path / "migrations"
    own.mkdir()
    (own / "0001_squashed_0004.py").write_text(
        'replaces = [("web", "0001_initial"), ("web", "0002_more")]\n', encoding="utf-8"
    )
    monkeypatch.setattr(restore, "_OWN", own)
    assert ("web", "0002_more") in restore.known_migrations()
    staged = tmp_path / "staged"
    staged.mkdir()
    restore.check_restored(_staged(staged, ("web", "0002_more")))
