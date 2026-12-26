#!/usr/bin/env python3
"""Makes a new revision of the external database (DAT-13), in the dev container.

    scripts/dev scripts/external_migration.py new "<what it changes>"
    scripts/dev scripts/external_migration.py new "<what it changes>" --url <SQLAlchemy URL>

Alembic compares the models (`EXTERNAL_MODELS` in wiring.py) with a database at the newest
revision: by default a SQLite database in memory that the revisions build first, with `--url` a
real one. Everything runs in one transaction that is rolled back at the end, so that a real
database stays as it was. One revision serves every database, whichever it was compared with
(types.py). It gets the next number (`0001`, `0002`, …) in
src/app/platform/gateways/relational_gateway/migrations/versions/.

Read and adapt every revision before it is committed: Alembic does not see a rename, and a change
that removes or narrows comes in a later revision than the one that widens. Some databases keep a
new table before its indexes; a revision makes only what is not there yet, so that it runs again
after an interruption.

# aquarium:begin part database-servers
`--url postgresql+psycopg://…` compares the types more exactly. MariaDB and MySQL cannot take back
a changed table, so they are refused.
# aquarium:end part database-servers
"""

import argparse
import sqlite3
import subprocess
import sys
from pathlib import Path

from alembic import command
from sqlalchemy import (
    Engine,
    MetaData,
    StaticPool,
    create_engine,
    make_url,  # aquarium:part database-servers
)

from app.bootstrap import EXTERNAL_MODELS
from app.platform.gateways.relational_gateway.dialects import prepare_sqlite
from app.platform.gateways.relational_gateway.migration import (
    VERSIONS,
    alembic_config,
    model_modules,
)

NUMBERED = "[0-9][0-9][0-9][0-9]_*.py"


def next_id(versions: Path) -> str:
    """The number of the next revision: one more than the highest so far."""
    numbers = [int(path.name[:4]) for path in versions.glob(NUMBERED)]
    return f"{max(numbers, default=0) + 1:04d}"


def _in_memory() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    prepare_sqlite(connection)
    return connection


def _engine(url: str | None) -> Engine:
    if url is None:
        return create_engine("sqlite://", creator=_in_memory, poolclass=StaticPool)
    # aquarium:begin part database-servers
    if make_url(url).get_backend_name() != "postgresql":
        raise SystemExit("--url takes a PostgreSQL only; leave it out to compare with SQLite.")
    # aquarium:end part database-servers
    return create_engine(url)


def new(message: str, url: str | None, metadata: MetaData, versions: Path = VERSIONS) -> Path:
    """Writes a revision from the difference between the models and the newest revision.

    Args:
        message: What it changes, the first line of its docstring.
        url: A database to compare with; `None` for SQLite in memory.
        metadata: The models' tables.
        versions: The folder of the revisions.

    Returns:
        The new revision's file.
    """
    engine = _engine(url)
    config = alembic_config(versions, metadata)
    try:
        with engine.connect() as connection, connection.begin() as transaction:
            config.attributes["connection"] = connection
            command.upgrade(config, "heads")
            made = command.revision(
                config, message=message, autogenerate=True, rev_id=next_id(versions)
            )
            transaction.rollback()  # a real database stays as it was
    finally:
        engine.dispose()
    scripts = made if isinstance(made, list) else [made]
    path = Path(scripts[0].path) if scripts and scripts[0] is not None else None
    if path is None:  # pragma: no cover - Alembic always writes one file without branches
        raise SystemExit("Alembic wrote no revision")
    for fix in (["check", "--fix", "--quiet"], ["format", "--quiet"]):
        subprocess.run([sys.executable, "-m", "ruff", *fix, str(path)], check=False)  # noqa: S603 - ruff with fixed options on the new file
    return path


def main() -> int:
    """Runs `new`."""
    parser = argparse.ArgumentParser(description="Revisions of the external database.")
    commands = parser.add_subparsers(dest="command", required=True)
    making = commands.add_parser("new", help="a new revision from the models")
    making.add_argument("message", help="what the revision changes")
    making.add_argument("--url", help="compare with this database instead of SQLite in memory")
    arguments = parser.parse_args()
    path = new(arguments.message, arguments.url, model_modules(EXTERNAL_MODELS))
    print(f"{path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path}")  # noqa: T201 - the script's report
    print("Read it and adapt it before it is committed.")  # noqa: T201 - the script's report
    return 0


if __name__ == "__main__":
    sys.exit(main())
