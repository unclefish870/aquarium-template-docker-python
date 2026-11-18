#!/usr/bin/env python3
"""The reference data of the repository (DAT-09).

    scripts/dev scripts/reference.py dump     write reference/reference.sqlite back to the seeds

In the dev container the program builds reference/reference.sqlite from the CSV seeds in
reference/seed/ whenever they are newer. After the database was changed directly, for example with
a SQL tool, `dump` writes every table back as `<table>.csv`, sorted by primary key (FMT-08), so
that the change can be reviewed and committed; the program then knows that database and seeds
agree again. It works on the repository only, never in the image: the seeds are no part of a
running program.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from app.platform.config_files import ConfigFiles
from app.platform.database import Database, DatabaseError, dump_tables
from app.platform.reference import mark_built

ROOT = Path(__file__).resolve().parents[1]
# Django's record of the applied migrations: the build writes it, no seed holds it.
MIGRATIONS_TABLE = frozenset({"django_migrations"})


def dump(folder: Path) -> dict[str, int]:
    """Writes every table of the reference database below `folder` to `folder/seed`.

    Args:
        folder: The folder `reference/` of the repository.

    Returns:
        The number of rows per table.

    Raises:
        FileNotFoundError: There is no reference database to write back.
    """
    target, seed = folder / "reference.sqlite", folder / "seed"
    if not target.is_file():
        raise FileNotFoundError(target)
    database = Database(target, folder, plain=True)
    counts = dump_tables(database, [("main", ConfigFiles(seed))], MIGRATIONS_TABLE)
    mark_built(target, seed)
    return {table: rows for (_, table), rows in counts.items()}


def main(argv: Sequence[str], root: Path = ROOT) -> int:
    """Runs one command of this script; returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["dump"])
    parser.parse_args(argv)
    try:
        counts = dump(root / "reference")
    except FileNotFoundError as error:
        sys.stderr.write(f"no reference database at {error.args[0]}: start the program once\n")
        return 1
    except DatabaseError as error:
        sys.stderr.write(f"reference database: {error.message_key} {error.params}\n")
        return 1
    for table, rows in sorted(counts.items()):
        sys.stdout.write(f"reference/seed/{table}.csv: {rows} rows\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
