"""The reference database: built from Django's migrations and CSV seeds, never committed (DAT-09).

The image build creates it once:

    python3 -m app.platform.reference /app

In the dev container the program builds it on its own when it is missing or older than its
sources. A process that sets up no Django of the program, such as `health`, `serve` or the deputy
of a command line, builds it in a process of its own: Django is set up once per process, and one
set up with the app `reference` alone would refuse the program's models to every later start in
the same process. At runtime it is the read-only database alias `reference`
(platform/routers.py); `dump --reference` writes it back to the seeds after it was changed
directly (DAT-06).

A build writes a new file through a database alias of its own, `reference_build`: Django's
migrations of the app `reference`, then one `<table>.csv` per table (its header names the
columns, an empty field is NULL), then it switches the file in with one rename. Django is imported
only inside the functions, so that importing this module costs nothing.
"""

import json
import logging
import secrets
import subprocess
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from app.kernel.errors import ConfigError
from app.kernel.events import Event
from app.platform.database import DatabaseError
from app.platform.files import parse_json, read_csv
from app.platform.orm import translated
from app.platform.routers import REFERENCE, REFERENCE_BUILD

logger = logging.getLogger(__name__)

MIGRATIONS = Path(__file__).parent / "migrations"
ROUTERS = ("app.platform.routers.DatabaseRouter",)
# The app, and the alias it is read through; a build writes it through BUILD.
LABEL = ALIAS = REFERENCE
BUILD = REFERENCE_BUILD
# `python3 -m app.platform.reference --apart SEED TARGET`: the build of a process without Django.
APART = "--apart"
APP = "app.platform.reference.apps.ReferenceConfig"
_BACKEND = "app.platform.sqlite_backend"

# Django is imported inside the functions.
# ruff: noqa: PLC0415


def database_settings(path: Path) -> dict[str, dict[str, object]]:
    """The alias `reference` of Django's settings: the file, read only."""
    return {
        ALIAS: {
            "ENGINE": _BACKEND,
            "NAME": str(path),
            "CONN_MAX_AGE": None,
            "OPTIONS": {"read_only": True},
        }
    }


def build(seed: Path, target: Path) -> int:
    """Builds the reference database and replaces `target` with it in one step.

    Args:
        seed: The seed folder, reference/seed.
        target: The database file to create or replace.

    Returns:
        The number of rows loaded.

    Raises:
        ConfigError: A seed has no table, names an unknown column, or is not valid CSV.
        DatabaseError: A migration or a row fails.
    """
    temporary = target.with_name(f".{target.name}.{secrets.token_hex(4)}.tmp")
    try:
        with _building(temporary):
            count = _migrate_and_load(seed)
        temporary.chmod(0o644)
        temporary.replace(target)
        mark_built(target, seed)
    finally:
        for leftover in (temporary, *temporary.parent.glob(f"{temporary.name}-*")):
            leftover.unlink(missing_ok=True)
    logger.info(Event.REFERENCE_BUILT, extra={"file": str(target), "rows": count})
    return count


@contextmanager
def _building(temporary: Path) -> Iterator[None]:
    """The alias `reference_build` for the new file while the block runs."""
    from django.conf import settings
    from django.db import connections

    _set_up_django()
    base = settings.DATABASES["default"]
    # Plain SQLite: the build alone writes the new file, which ends without a write-ahead log.
    alias = {**base, "ENGINE": _BACKEND, "NAME": str(temporary), "OPTIONS": {"plain": True}}
    alias["CONN_MAX_AGE"] = 0
    settings.DATABASES[BUILD] = alias
    connections.settings[BUILD] = alias  # the same mapping, or Django's copy of it
    try:
        yield
    finally:
        connections[BUILD].close()
        del connections[BUILD]
        settings.DATABASES.pop(BUILD, None)
        connections.settings.pop(BUILD, None)


def _set_up_django() -> None:
    """A Django of its own for the image build; the program's, where it is set up already."""
    from django.conf import settings

    if settings.configured:
        return
    import django

    settings.configure(
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        INSTALLED_APPS=[APP],
        DATABASE_ROUTERS=list(ROUTERS),
        USE_TZ=True,
        LOGGING_CONFIG=None,
    )
    django.setup()


def _migrate_and_load(seed: Path) -> int:
    from django.core.management import call_command
    from django.db import connections

    with translated():
        call_command("migrate", LABEL, database=BUILD, interactive=False, verbosity=0)
        count = _load_seeds(seed)
        with connections[BUILD].cursor() as cursor:
            # Read only at runtime: no write-ahead log, the file alone is the database.
            cursor.execute("PRAGMA journal_mode = DELETE")
            cursor.execute("VACUUM")
    return count


def _load_seeds(seed: Path) -> int:
    from django.apps import apps
    from django.db import transaction

    models = {model._meta.db_table: model for model in apps.get_app_config(LABEL).get_models()}
    count = 0
    with transaction.atomic(using=BUILD):
        for csv_file in sorted(seed.glob("*.csv")):
            model = models.get(csv_file.stem)
            if model is None:
                raise ConfigError("config_invalid", file=str(csv_file), detail="no such table")
            rows = read_csv(csv_file)
            fields = {field.column: field for field in model._meta.concrete_fields}
            header = next(rows)
            unknown = [name for name in header if name not in fields]
            if unknown:
                detail = f"no column {unknown[0]}"
                raise ConfigError("config_invalid", file=str(csv_file), detail=detail)
            names = [fields[str(name)].attname for name in header]
            try:
                loaded = model.objects.using(BUILD).bulk_create(
                    model(**dict(zip(names, row, strict=True))) for row in rows
                )
            except (ValueError, TypeError) as error:
                raise ConfigError(
                    "config_invalid", file=str(csv_file), detail=str(error)
                ) from error
            count += len(loaded)
    return count


def refresh(seed: Path, target: Path, *, apart: bool = False) -> None:
    """Builds the reference database in the dev container when it is missing or out of date.

    A database changed directly since its last build is kept, also when a seed changed, for
    example after `git pull`: rebuilding it would lose the changes. The program then warns
    (`reference_kept`); `dump --reference` writes the changes to the seeds, or deleting the file
    builds it anew.

    Args:
        seed: The seed folder.
        target: The database file.
        apart: Build in a process of its own: this one has no Django of the program set up.
    """
    if not target.exists():
        _build(seed, target, apart=apart)
        return
    marker = _marker_values(target)
    if marker is not None and _newest(seed) == marker[1]:
        return
    if marker is None or target.stat().st_mtime_ns != marker[0]:
        logger.warning(Event.REFERENCE_KEPT, extra={"file": str(target)})
        return
    _build(seed, target, apart=apart)


def _build(seed: Path, target: Path, *, apart: bool) -> None:
    if not apart:
        build(seed, target)
        return
    command = [sys.executable, "-m", "app.platform.reference", APART, str(seed), str(target)]
    # The program's own interpreter and module, as the image build runs it (SEC-02).
    done = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603
    try:
        answer = parse_json(done.stdout)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        detail = (done.stderr or done.stdout).strip()[-500:]
        raise DatabaseError("database_failed", file=str(target), detail=detail)
    if "rows" not in answer:
        kind = ConfigError if answer.get("error") == "config" else DatabaseError
        raise kind(str(answer.get("key")), **dict(answer.get("params") or {}))
    logger.info(Event.REFERENCE_BUILT, extra={"file": str(target), "rows": answer["rows"]})


def mark_built(target: Path, seed: Path) -> None:
    """Records that the database and its seeds agree now, after a build or `dump --reference`.

    Args:
        target: The database file.
        seed: The seed folder.
    """
    values = f"{target.stat().st_mtime_ns} {_newest(seed)}\n"
    _marker(target).write_text(values, encoding="ascii")


def _newest(seed: Path) -> int:
    sources = [*MIGRATIONS.glob("[0-9]*.py"), *seed.glob("*.csv")]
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


def main(argv: Sequence[str]) -> int:
    """Builds reference/reference.sqlite below the program folder given as the only argument.

    With `--apart SEED TARGET` it builds for a program that leaves the build to it (`refresh`)
    and answers in JSON: the rows loaded, or the error with its key and values.
    """
    if argv[:1] == [APART]:
        return _apart(Path(argv[1]), Path(argv[2]))
    folder = Path(argv[0]) / "reference"
    try:
        build(folder / "seed", folder / "reference.sqlite")
    except (ConfigError, DatabaseError) as error:
        sys.stderr.write(f"reference database: {error.message_key} {error.params}\n")
        return 1
    return 0


def _apart(seed: Path, target: Path) -> int:
    try:
        rows = build(seed, target)
    except (ConfigError, DatabaseError) as error:
        kind = "config" if isinstance(error, ConfigError) else "database"
        params = {name: str(value) for name, value in error.params.items()}
        if kind == "database":
            params["file"] = str(target)  # not the database of its Django of its own, in memory
        answer: dict[str, object] = {"error": kind, "key": error.message_key, "params": params}
        sys.stdout.write(json.dumps(answer) + "\n")
        return 1
    sys.stdout.write(json.dumps({"rows": rows}) + "\n")
    return 0
