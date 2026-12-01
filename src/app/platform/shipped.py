"""The program's own information, mirrored from the files in Git into the core database (DAT-15).

The files stay the source: the catalog in catalog/commands.py, the texts in config/frontend/i18n/.
At start each mirror is compared by its checksum and reloaded in one transaction only when it
changed, so that the processes starting together never load it twice and never see half of it.
The code then reads the texts from the database; the catalog tables are for lookups and references
(the audit, schedules), while commands still run through the catalog in Python.
"""

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from app.platform import locks
from app.platform.orm import retried, translated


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


def mirror_catalog(lock: Path, rows: Sequence[CommandRow], now: datetime) -> bool:
    """Loads the catalog into `command` and `command_argument` if it changed.

    A command that left the catalog is kept with `current` off, so that rows referring to it stay
    valid.

    Args:
        lock: The migration lock; a start never loads while another one migrates.
        rows: The catalog's commands.
        now: The time of the load.

    Returns:
        Whether it was loaded now.
    """
    from app.platform.models import Command, CommandArgument  # noqa: PLC0415 - Django is set up

    digest = _digest([asdict(row) for row in rows])

    def fill() -> None:
        Command.objects.update(current=False)
        CommandArgument.objects.all().delete()
        Command.objects.bulk_create(
            [
                Command(
                    key=row.key,
                    name=row.name,
                    level=row.level,
                    changes_data=row.changes_data,
                    deletes_data=row.deletes_data,
                    current=True,
                )
                for row in rows
            ],
            update_conflicts=True,
            unique_fields=["key"],
            update_fields=["name", "level", "changes_data", "deletes_data", "current"],
        )
        CommandArgument.objects.bulk_create(
            CommandArgument(command_id=row.key, position=n, name=name, kind=kind)
            for row in rows
            for n, (name, kind) in enumerate(row.arguments)
        )

    return _load(lock, "catalog", digest, fill, now)


def mirror_texts(lock: Path, texts: Mapping[str, Mapping[str, str]], now: datetime) -> bool:
    """Loads the texts into `text` if they changed.

    Args:
        lock: The migration lock; a start never loads while another one migrates.
        texts: Per language code, the texts by dotted key, as `load_texts` reads them.
        now: The time of the load.

    Returns:
        Whether they were loaded now.
    """
    from app.platform.models import Text  # noqa: PLC0415 - Django is set up

    digest = _digest(texts)

    def fill() -> None:
        Text.objects.all().delete()
        Text.objects.bulk_create(
            Text(language=language, key=key, value=value)
            for language, keyed in texts.items()
            for key, value in keyed.items()
        )

    return _load(lock, "texts", digest, fill, now)


def read_texts() -> dict[str, dict[str, str]]:
    """Returns the texts as the code uses them, per language code by dotted key."""
    from app.platform.models import Text  # noqa: PLC0415 - Django is set up

    texts: dict[str, dict[str, str]] = {}
    with translated():
        rows = Text.objects.order_by("language", "key").values_list("language", "key", "value")
        for language, key, value in rows:
            texts.setdefault(language, {})[key] = value
    return texts


def _load(lock: Path, name: str, digest: str, fill: Callable[[], None], now: datetime) -> bool:
    from app.platform.models import Shipped  # noqa: PLC0415 - the model needs Django set up

    if _loaded_digest(name) == digest:
        return False
    lock.parent.mkdir(parents=True, exist_ok=True)

    def load() -> bool:  # one transaction, run again after a conflict
        if _loaded_digest(name) == digest:
            return False  # another process loaded it meanwhile
        fill()
        Shipped.objects.update_or_create(name=name, defaults={"digest": digest, "loaded": now})
        return True

    with locks.held(lock), translated():  # one process fills, the others find its digest
        return retried(load)


def _loaded_digest(name: str) -> str | None:
    from app.platform.models import Shipped  # noqa: PLC0415 - Django is set up

    with translated():
        return Shipped.objects.filter(name=name).values_list("digest", flat=True).first()


def _digest(value: object) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
