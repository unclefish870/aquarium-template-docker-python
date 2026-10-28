"""The program's own information, mirrored from the files in Git into the program database (DAT-15).

The files stay the source: the catalog in catalog/commands.py, the texts in config/frontend/i18n/.
At start each mirror is compared by its checksum and reloaded in one transaction only when it
changed, so that the processes starting together never load it twice and never see half of it.
The code then reads the texts from the database; the catalog tables are for lookups and references
(the audit, schedules), while commands still run through the catalog in Python.
"""

import hashlib
import json
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime

from app.platform import locks
from app.platform.database import Database


@dataclass(frozen=True, slots=True)
class CommandRow:
    """One command of the catalog as the table `command` holds it.

    Attributes:
        key: For example `dir_job`.
        name: As it is typed, for example `dir job`.
        level: Who may run it.
        changes_data: It changes data.
        deletes_data: It deletes data.
        arguments: Name and kind of each argument, in the catalog's order.
    """

    key: str
    name: str
    level: str
    changes_data: bool
    deletes_data: bool
    arguments: tuple[tuple[str, str], ...]


def mirror_catalog(database: Database, rows: Sequence[CommandRow], now: datetime) -> bool:
    """Loads the catalog into `command` and `command_argument` if it changed.

    A command that left the catalog is kept with `current = 0`, so that rows referring to it stay
    valid.

    Returns:
        Whether it was loaded now.
    """
    digest = _digest([asdict(row) for row in rows])

    def fill(connection: sqlite3.Connection) -> None:
        connection.execute("UPDATE command SET current = 0")
        connection.execute("DELETE FROM command_argument")
        for row in rows:
            connection.execute(
                "INSERT INTO command (key, name, level, changes_data, deletes_data, current) "
                "VALUES (?, ?, ?, ?, ?, 1) ON CONFLICT (key) DO UPDATE SET name = excluded.name, "
                "level = excluded.level, changes_data = excluded.changes_data, "
                "deletes_data = excluded.deletes_data, current = 1",
                (row.key, row.name, row.level, row.changes_data, row.deletes_data),
            )
            connection.executemany(
                "INSERT INTO command_argument (command, position, name, kind) VALUES (?, ?, ?, ?)",
                [(row.key, n, name, kind) for n, (name, kind) in enumerate(row.arguments)],
            )

    return _load(database, "catalog", digest, fill, now)


def mirror_texts(database: Database, texts: Mapping[str, Mapping[str, str]], now: datetime) -> bool:
    """Loads the texts into `text` if they changed.

    Args:
        database: The program database.
        texts: Per language code, the texts by dotted key, as `load_texts` reads them.
        now: The time of the load.

    Returns:
        Whether they were loaded now.
    """
    digest = _digest(texts)

    def fill(connection: sqlite3.Connection) -> None:
        connection.execute("DELETE FROM text")
        connection.executemany(
            "INSERT INTO text (language, key, value) VALUES (?, ?, ?)",
            [(lang, key, value) for lang, keyed in texts.items() for key, value in keyed.items()],
        )

    return _load(database, "texts", digest, fill, now)


def read_texts(database: Database) -> dict[str, dict[str, str]]:
    """Returns the texts as the code uses them, per language code by dotted key."""
    texts: dict[str, dict[str, str]] = {}
    with database.connect() as connection:
        for language, key, value in connection.execute(
            "SELECT language, key, value FROM text ORDER BY language, key"
        ):
            texts.setdefault(language, {})[key] = value
    return texts


def _load(
    database: Database,
    name: str,
    digest: str,
    fill: Callable[[sqlite3.Connection], None],
    now: datetime,
) -> bool:
    if _loaded_digest(database, name) == digest:
        return False
    # The migration lock, so that a start never loads while another one migrates.
    with locks.held(database.migration_lock), database.transaction() as connection:
        row = connection.execute("SELECT digest FROM shipped WHERE name = ?", (name,)).fetchone()
        if row is not None and row[0] == digest:
            return False  # another process loaded it meanwhile
        fill(connection)
        connection.execute(
            "INSERT INTO shipped (name, digest, loaded) VALUES (?, ?, ?) ON CONFLICT (name) "
            "DO UPDATE SET digest = excluded.digest, loaded = excluded.loaded",
            (name, digest, now.isoformat()),
        )
    return True


def _loaded_digest(database: Database, name: str) -> str | None:
    with database.connect() as connection:
        row = connection.execute("SELECT digest FROM shipped WHERE name = ?", (name,)).fetchone()
    return None if row is None else str(row[0])


def _digest(value: object) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
