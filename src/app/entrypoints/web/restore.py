"""The program's database in a restore (BAK-04, DAT-04): refused when newer or too old.

Django records its migrations in a table, not in the manifest, so the manifest cannot tell the
version. A restore checks the extracted file against the migrations this version brings, and
refuses data from before the move into Django (its own SQL migrations and `web.sqlite`). This
module imports no Django; the checks read the files (platform/django_setup.py).
"""

from pathlib import Path

from app.kernel.errors import UnsupportedVersionError
from app.platform import django_setup


def check_restored(folder: Path) -> None:
    """Refuses a backup whose database comes from a newer version, or from before Django's.

    Args:
        folder: Where the backup was extracted.

    Raises:
        UnsupportedVersionError: The data is newer than this version knows, or older than it
            takes over (exit code 6).
    """
    if django_setup.from_before_django(folder):
        raise UnsupportedVersionError("backup_too_old")
    unknown = django_setup.unknown_migrations(folder / "program.sqlite")
    if unknown:
        raise UnsupportedVersionError("database_too_new", file="program.sqlite", migrations=unknown)
