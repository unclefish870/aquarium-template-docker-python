"""The databases in a restore (BAK-04, DAT-04): refused when newer.

Django records its migrations in a table, not in the manifest, so the manifest cannot tell the
version. A restore checks the extracted core and program database against the migrations this
version brings. This module imports no Django; the check reads the files
(platform/django_setup.py).
"""

from pathlib import Path

from app.kernel.errors import UnsupportedVersionError
from app.platform import django_setup

# The databases of a backup, as they lie on /config (kernel/paths.py).
DATABASES = ("core.sqlite", "program.sqlite")


def check_restored(folder: Path) -> None:
    """Refuses a backup whose databases come from a newer version.

    A database the backup does not hold is created by the migration after the restore.

    Args:
        folder: Where the backup was extracted.

    Raises:
        UnsupportedVersionError: The data is newer than this version knows (exit code 6).
    """
    for name in DATABASES:
        unknown = django_setup.unknown_migrations(folder / name)
        if unknown:
            raise UnsupportedVersionError("database_too_new", file=name, migrations=unknown)
