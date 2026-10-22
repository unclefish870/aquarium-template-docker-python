"""The reference database: built from SQL migrations and CSV seeds, never committed (DAT-09).

Building block `reference-db`. The image build creates it once:

    python3 -m app.platform.reference /app

In the dev container the program builds it on its own when it is missing or older than its seeds.
`dump --reference` writes it back to the seeds after it was changed directly (DAT-06).
"""

import logging
import secrets
import sqlite3
import sys
from collections.abc import Sequence
from pathlib import Path

from app.kernel.errors import ConfigError
from app.kernel.events import Event
from app.platform.database import Database, DatabaseError
from app.platform.files import read_csv

logger = logging.getLogger(__name__)


def build(migrations: Path, seed: Path, target: Path) -> int:
    """Builds the reference database and replaces `target` with it in one step.

    Every `<table>.csv` in the seed folder fills the table of that name; its header names the
    columns. An empty field is NULL.

    Args:
        migrations: The reference migrations, data/migrations/reference.
        seed: The seed folder, data/seed.
        target: The database file to create or replace.

    Returns:
        The number of rows loaded.

    Raises:
        ConfigError: A seed has no table, names an unknown column, or is not valid CSV.
        DatabaseError: A migration or a row fails.
    """
    temporary = target.with_name(f".{target.name}.{secrets.token_hex(4)}.tmp")
    lock = temporary.with_name(f"{temporary.name}.migrate.lock")
    try:
        database = Database(temporary, migrations, temporary.parent, wal=False)
        database.migrate()
        count = _load_seeds(database, seed)
        with database.connect() as connection:
            connection.execute("VACUUM")
        temporary.chmod(0o644)
        temporary.replace(target)
        mark_built(target, migrations, seed)
    finally:
        temporary.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)
    logger.info(Event.REFERENCE_BUILT, extra={"file": str(target), "rows": count})
    return count


def _load_seeds(database: Database, seed: Path) -> int:
    tables = set(database.tables())
    count = 0
    with database.transaction() as connection:
        for csv_file in sorted(seed.glob("*.csv")):
            if csv_file.stem not in tables:
                raise ConfigError("config_invalid", file=str(csv_file), detail="no such table")
            rows = read_csv(csv_file)
            statement = _insert(connection, csv_file.stem, next(rows), csv_file)
            for row in rows:
                connection.execute(statement, row)
                count += 1
    return count


def refresh(migrations: Path, seed: Path, target: Path) -> None:
    """Builds the reference database in the dev container when it is missing or out of date.

    A database changed directly since its last build is kept, also when a seed changed, for
    example after `git pull`: rebuilding it would lose the changes. The program then warns
    (`reference_kept`); `dump --reference` writes the changes to the seeds, or deleting the file
    builds it anew.

    Args:
        migrations: The reference migrations.
        seed: The seed folder.
        target: The database file.
    """
    if not target.exists():
        build(migrations, seed, target)
        return
    marker = _marker_values(target)
    if marker is not None and _newest(migrations, seed) == marker[1]:
        return
    if marker is None or target.stat().st_mtime_ns != marker[0]:
        logger.warning(Event.REFERENCE_KEPT, extra={"file": str(target)})
        return
    build(migrations, seed, target)


def mark_built(target: Path, migrations: Path, seed: Path) -> None:
    """Records that the database and its seeds agree now, after a build or `dump --reference`.

    Args:
        target: The database file.
        migrations: The reference migrations.
        seed: The seed folder.
    """
    values = f"{target.stat().st_mtime_ns} {_newest(migrations, seed)}\n"
    _marker(target).write_text(values, encoding="ascii")


def _newest(migrations: Path, seed: Path) -> int:
    sources = [*migrations.glob("*.sql"), *seed.glob("*.csv")]
    return max((source.stat().st_mtime_ns for source in sources), default=0)


def _marker_values(target: Path) -> tuple[int, int] | None:
    """The database's and the newest source's time at the last build, `None` without one."""
    try:
        database, sources = _marker(target).read_text(encoding="ascii").split()
        return int(database), int(sources)
    except OSError, ValueError:
        return None


def _marker(target: Path) -> Path:
    return target.with_name(f"{target.name}.built")


def _insert(
    connection: sqlite3.Connection, table: str, header: Sequence[str | None], csv_file: Path
) -> str:
    columns = {row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')}
    unknown = [name for name in header if name not in columns]
    if unknown:
        raise ConfigError("config_invalid", file=str(csv_file), detail=f"no column {unknown[0]}")
    names = ", ".join(f'"{name}"' for name in header)
    marks = ", ".join("?" for _ in header)
    return f'INSERT INTO "{table}" ({names}) VALUES ({marks})'  # noqa: S608 - checked names


def main(argv: Sequence[str]) -> int:
    """Builds data/reference.sqlite below the program folder given as the only argument."""
    program = Path(argv[0])
    data = program / "data"
    try:
        build(data / "migrations" / "reference", data / "seed", data / "reference.sqlite")
    except (ConfigError, DatabaseError) as error:
        sys.stderr.write(f"reference database: {error.message_key} {error.params}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
