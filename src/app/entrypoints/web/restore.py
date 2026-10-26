"""Django's database in a restore (BAK-04, DAT-04): refused when newer, migrated afterwards.

Django records its migrations in a table, not in `user_version`, so the manifest cannot tell its
version. A restore checks the extracted file against the migrations this version brings. This
module imports no Django, because a restore from the command line must not load it.
"""

import contextlib
import re
import sqlite3
import sys
from importlib.util import find_spec
from pathlib import Path

from app.kernel.errors import UnsupportedVersionError

# The apps with migrations: the program's own, and Django's contrib apps in INSTALLED_APPS.
_OWN = Path(__file__).parent / "migrations"
_CONTRIB = ("auth", "contenttypes", "sessions")
# Apps an earlier version had and this one dropped, with their tables: their migrations count as
# known, and the next start removes the tables (Django's admin, until M6).
RETIRED = {"admin": ("django_admin_log",)}
_NAME = re.compile(r"\d{4}_\w+")
_REPLACES = re.compile(r"replaces\s*=\s*\[(.*?)\]", re.DOTALL)
_PAIR = re.compile(r"\(\s*['\"](\w+)['\"]\s*,\s*['\"](\w+)['\"]\s*\)")


def check_restored(folder: Path) -> None:
    """Refuses a backup whose Django database holds migrations this version does not know.

    Args:
        folder: Where the backup was extracted.

    Raises:
        UnsupportedVersionError: The database comes from a newer program version (exit code 6).
    """
    staged = folder / "web.sqlite"
    if not staged.is_file():
        return
    known = known_migrations()
    applied = [(app, name) for app, name in _applied(staged) if app not in RETIRED]
    unknown = sorted(f"{app}.{name}" for app, name in applied if (app, name) not in known)
    if unknown:
        raise UnsupportedVersionError(
            "web_database_too_new", file="web.sqlite", migrations=", ".join(unknown)
        )


def after_restore() -> None:
    """Brings the restored database into use in `serve`; elsewhere the next start migrates it.

    `serve` keeps a connection to the replaced file: it is closed, and the restored database is
    migrated at once, without a further backup (the restore made one).
    """
    if "django.conf" not in sys.modules:  # this process never loaded Django
        return
    from app.entrypoints.web import startup  # noqa: PLC0415 - Django is loaded already

    startup.migrate_restored()


def known_migrations() -> frozenset[tuple[str, str]]:
    """Every migration this version brings, with the ones its squashed migrations replace."""
    folders = {"web": _OWN}
    spec = find_spec("django")
    if spec is not None and spec.submodule_search_locations:
        django = Path(next(iter(spec.submodule_search_locations)))
        folders |= {app: django / "contrib" / app / "migrations" for app in _CONTRIB}
    known: set[tuple[str, str]] = set()
    for app, folder in folders.items():
        for path in folder.glob("*.py"):
            if not _NAME.fullmatch(path.stem):
                continue
            known.add((app, path.stem))
            for listed in _REPLACES.findall(path.read_text(encoding="utf-8")):
                known.update(_PAIR.findall(listed))
    return frozenset(known)


def _applied(database: Path) -> list[tuple[str, str]]:
    uri = f"{database.as_uri()}?mode=ro"
    with contextlib.closing(sqlite3.connect(uri, uri=True)) as connection:
        try:
            rows = connection.execute("SELECT app, name FROM django_migrations").fetchall()
        except sqlite3.OperationalError:  # no migration ran yet
            return []
    return [(str(app), str(name)) for app, name in rows]
