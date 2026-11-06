"""The program's database in a restore: refused when newer or too old, without Django (BAK-04)."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.entrypoints.web import restore
from app.kernel.errors import UnsupportedVersionError
from app.platform import django_setup


def _staged(folder: Path, *migrations: tuple[str, str]) -> Path:
    with closing(sqlite3.connect(folder / "program.sqlite")) as connection, connection:
        connection.execute("CREATE TABLE django_migrations (app TEXT, name TEXT, applied TEXT)")
        connection.executemany("INSERT INTO django_migrations VALUES (?, ?, '')", list(migrations))
    return folder


def test_the_known_migrations_are_the_programs_and_djangos_own() -> None:
    files, known = django_setup.migration_files()
    for migration in (
        ("accounts", "0001_initial"),
        ("platform", "0001_initial"),
        ("jobs", "0001_initial"),
        ("schedules", "0002_backup_schedule"),
        ("auth", "0001_initial"),
        ("sessions", "0001_initial"),
    ):
        assert migration in files
        assert migration in known


def test_a_database_with_known_migrations_or_none_is_restored(tmp_path: Path) -> None:
    restore.check_restored(tmp_path)  # a backup without the program's database
    restore.check_restored(
        _staged(tmp_path, ("accounts", "0001_initial"), ("auth", "0001_initial"))
    )


def test_a_database_from_a_newer_version_is_refused(tmp_path: Path) -> None:
    _staged(
        tmp_path,
        ("accounts", "0001_initial"),
        ("web", "9999_later"),
        ("other", "0001_initial"),
    )
    with pytest.raises(UnsupportedVersionError) as refused:
        restore.check_restored(tmp_path)
    assert refused.value.message_key == "database_too_new"
    assert refused.value.params["migrations"] == "other.0001_initial, web.9999_later"


@pytest.mark.parametrize("old", ["web.sqlite", "program.sqlite"])
def test_a_backup_from_before_the_move_into_django_is_refused(tmp_path: Path, old: str) -> None:
    with closing(sqlite3.connect(tmp_path / old)) as connection, connection:
        connection.execute("PRAGMA user_version = 16")
    with pytest.raises(UnsupportedVersionError) as refused:
        restore.check_restored(tmp_path)
    assert refused.value.message_key == "backup_too_old"


def test_the_migrations_of_a_retired_app_count_as_known(tmp_path: Path) -> None:
    restore.check_restored(_staged(tmp_path, ("accounts", "0001_initial"), ("admin", "0003_more")))


def test_a_migration_a_squashed_one_replaces_counts_as_known(tmp_path: Path) -> None:
    own = tmp_path / "src" / "migrations"
    own.mkdir(parents=True)
    (own.parent / "apps.py").write_text('    label = "web"\n', encoding="utf-8")
    (own / "0001_squashed_0004.py").write_text(
        'replaces = [("web", "0001_initial"), ("web", "0002_more")]\n', encoding="utf-8"
    )
    files, known = django_setup.migration_files(own.parent)
    assert ("web", "0001_squashed_0004") in files
    assert ("web", "0002_more") in known - files
    staged = _staged(tmp_path, ("web", "0002_more"))
    assert django_setup.unknown_migrations(staged / "program.sqlite", own.parent) == ""
