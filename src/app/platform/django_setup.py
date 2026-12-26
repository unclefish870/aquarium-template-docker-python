"""Django in every process that opens the program's databases (DAT-03, DAT-11, DAT-14).

The CLI, the shell, the worker process, every job process, the item pool, `serve`'s preparing
child and the web workers set Django up once: its database, its apps, the password rules. The web
part (middleware, templates, static files, the secret key) only the web adds, with `extend`
(entrypoints/web/settings.py). `serve` itself (PID 1), `--help`, `--version` and `health` load no
Django.

The values hold nothing of their own: bootstrap.py builds them from the paths and the settings
(FMT-11). Django is imported only inside the functions, so that importing this module costs
nothing.

Two databases: the core database (alias `default`, `/config/core.sqlite`) and the program
database (alias `program`, `/config/program.sqlite`); platform/routers.py sends each app to its
own. The migrations of every app run at the start of every process that prepares the data, the
core database first, after a backup when the data exists, one process at a time (DAT-04). Whether
the data is up to date or newer than this version is told from the migration files and the table
`django_migrations` of each file alone, without Django: `serve` asks that too.
"""

import contextlib
import functools
import logging
import os
import re
import sqlite3
import sys

# Any (QUA-02): Django's migration plan and inner parts are not in the stubs.
import typing
import zoneinfo
from collections.abc import Callable, Mapping, Sequence
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from app.kernel import threads
from app.kernel.errors import UnsupportedVersionError
from app.kernel.events import Event
from app.kernel.paths import rack_cache_for  # aquarium:part rack-cache
from app.platform import change_connections, locks, versions
from app.platform.database import reading
from app.platform.meter import Meter
from app.platform.routers import CORE, PROGRAM

logger = logging.getLogger(__name__)

# What the cache `default` of a process may take when it is this process's own.
SESSIONS_BYTES = 8 * 1024 * 1024
# Django's password rules (SEC-09).
PASSWORD_MINIMUM = 8
_VALIDATION = "django.contrib.auth.password_validation"
_PACKAGE = __package__ or "app.platform"
BACKEND = f"{_PACKAGE}.sqlite_backend"
ROUTER = f"{_PACKAGE}.routers.DatabaseRouter"


def core_settings(  # noqa: PLR0913 - one per part the program decides
    database: Path,
    *,
    program: Path,
    apps: Sequence[str],
    user_model: str,
    tasks_backend: str,
    language: str,
    languages: Sequence[str],
    waits: Meter | None,
    more_databases: Mapping[str, Mapping[str, object]] | None = None,
    rack_cache: Path | None = None,  # aquarium:part rack-cache
) -> dict[str, object]:
    """Django's settings every process needs, the web left out.

    Args:
        database: The core database file.
        program: The program database file.
        apps: The installed apps: Django's, the program's per module and per building block.
        user_model: The account model, `<app label>.<model>`.
        tasks_backend: The backend of Django Tasks, the program's queue.
        language: The language of Django's own messages, such as the password rules'.
        languages: The languages the program offers.
        waits: Counts the write transactions and their lost tries, and what waits for the cache
            (LOG-13); `None` counts nothing.
        more_databases: Further database aliases, such as the read-only `reference`.
        # aquarium:begin part rack-cache
        rack_cache: The folder of the cache every process of the container shares; by
            default the one of the database's folder.
        # aquarium:end part rack-cache

    Returns:
        The settings, as `django.conf.settings.configure()` takes them.
    """
    caches: dict[str, object] = {
        # The sessions and the counts of the API calls (platform/counting.py): of this process,
        # unless every process of the container shares them.
        "default": {
            "BACKEND": f"{_PACKAGE}.cache_blade.BladeCache",
            "LOCATION": "default",
            "TIMEOUT": None,
            "OPTIONS": {"MAX_BYTES": SESSIONS_BYTES},
        },
        # What every request needs, per version (platform/versions.py), as JSON, bounded in bytes
        # (platform/cache_blade.py).
        versions.BLADE: {
            "BACKEND": f"{_PACKAGE}.cache_blade.BladeCache",
            "LOCATION": "blade",
            "TIMEOUT": None,
        },
    }
    # aquarium:begin part rack-cache
    # Shared by every process of the container (DAT-18).
    caches["default"] = {
        "BACKEND": f"{_PACKAGE}.cache_backend.RackCache",
        "LOCATION": str(rack_cache or rack_cache_for(database.parent)),
        "TIMEOUT": None,
        "OPTIONS": {"meter": waits},
    }
    # aquarium:end part rack-cache
    return {
        "DEBUG": False,
        "INSTALLED_APPS": list(apps),
        "DATABASES": {
            CORE: _sqlite(database, waits),
            PROGRAM: _sqlite(program, waits),
            **(more_databases or {}),
        },
        "DATABASE_ROUTERS": [ROUTER],
        "CACHES": caches,
        "AUTH_USER_MODEL": user_model,
        # Django's sessions, read from the cache `default` (platform/sessions.py).
        "SESSION_ENGINE": f"{_PACKAGE}.sessions",
        "AUTH_PASSWORD_VALIDATORS": [
            {"NAME": f"{_VALIDATION}.UserAttributeSimilarityValidator"},
            {
                "NAME": f"{_VALIDATION}.MinimumLengthValidator",
                "OPTIONS": {"min_length": PASSWORD_MINIMUM},
            },
            {"NAME": f"{_VALIDATION}.CommonPasswordValidator"},
            {"NAME": f"{_VALIDATION}.NumericPasswordValidator"},
        ],
        # scrypt first; PBKDF2 still checks passwords hashed with Django's default.
        "PASSWORD_HASHERS": [
            "django.contrib.auth.hashers.ScryptPasswordHasher",
            "django.contrib.auth.hashers.PBKDF2PasswordHasher",
        ],
        # Django Tasks run as jobs of the program's queue.
        "TASKS": {"default": {"BACKEND": tasks_backend, "QUEUES": []}},
        "USE_I18N": True,
        "LANGUAGE_CODE": language,
        "LANGUAGES": [(code, code) for code in languages],
        "USE_TZ": True,
        "TIME_ZONE": time_zone(),
        # The program's logging stays as logging.yaml sets it (LOG-02).
        "LOGGING_CONFIG": None,
    }


def _sqlite(path: Path, waits: Meter | None) -> dict[str, object]:
    """A database of the program, with the program's backend (DAT-11, DAT-14)."""
    return {
        "ENGINE": BACKEND,
        "NAME": str(path),
        "CONN_MAX_AGE": None,  # one warm connection per thread (DAT-14)
        "OPTIONS": {"waits": waits},
    }


def setup(values: Mapping[str, object]) -> None:
    """Hands the settings to Django and sets it up, once per process.

    A second program in the same process, as the tests build one per test, keeps Django's apps
    and takes the new values; its databases replace the old ones.

    Args:
        values: The settings of `core_settings()`.
    """
    import django  # noqa: PLC0415 - Django only when it is set up
    from django.conf import settings  # noqa: PLC0415 - Django only when it is set up
    from django.db import close_old_connections  # noqa: PLC0415 - Django only when it is set up

    if not settings.configured:
        settings.configure(**values)
        django.setup()
        threads.install(close_old_connections, _close_all)
        versions.connect()
        return
    _close_all()
    extend(values)
    _new_caches()
    # A request of the program before whose response nobody closed would keep its database's
    # counters in this thread; they never count for the new one.
    versions.request_finished()


def _new_caches() -> None:
    """The caches of the program before go; the next use opens those of the new settings."""
    from django.core.cache import caches  # noqa: PLC0415 - Django is set up

    caches[versions.BLADE].clear()
    handler: Any = caches  # Any (QUA-02): its inner parts are not in the stubs
    handler.__dict__.pop("settings", None)  # Django keeps them from their first use
    handler._settings = None
    handler._connections = type(handler)()._connections


def close_connections() -> None:
    """Closes this process's connections to the databases, before a restore switches them.

    This thread's, and the idle ones of every other thread (`release_everywhere`), which connect
    anew at their next use. Without Django set up, there are none.

    Returns:
        Nothing; a connection inside a transaction stays open, and the caller tries again.
    """
    if not _apps_ready():
        return
    from app.platform.sqlite_backend.base import release_everywhere  # noqa: PLC0415 - imports Django's database backend

    _close_all()
    release_everywhere()


def _close_all() -> None:
    """Closes this thread's connections: Django's and those for changes (change_connections.py)."""
    from django.db import connections  # noqa: PLC0415 - Django is set up

    connections.close_all()
    change_connections.close()


def extend(values: Mapping[str, object]) -> None:
    """Adds or replaces settings of a Django that is set up, such as the web's part.

    Before the first request or command that reads them: middleware is read when the WSGI
    handler is built, templates at the first page.
    """
    from django.conf import settings  # noqa: PLC0415 - Django only when it is set up
    from django.db import router  # noqa: PLC0415 - Django only when it is set up

    for name, value in values.items():
        if name == "DATABASES":
            _databases(typing.cast("dict[str, dict[str, object]]", value))
        else:
            setattr(settings, name, value)
    if "DATABASE_ROUTERS" in values:
        router.__dict__.pop("routers", None)  # Django keeps them from their first use


def _databases(databases: Mapping[str, Mapping[str, object]]) -> None:
    """The connections share these dictionaries; they open the new files from now on."""
    from django.conf import settings  # noqa: PLC0415 - Django is set up
    from django.db import connections  # noqa: PLC0415 - Django is set up

    for alias, database in databases.items():
        if alias not in settings.DATABASES:  # a new one, with Django's other keys
            new = {**settings.DATABASES["default"], "OPTIONS": {}, **database}
            settings.DATABASES[alias] = new
            connections.settings[alias] = new
        settings.DATABASES[alias].update(database)


def is_set_up(database: Path) -> bool:
    """Whether Django is set up in this process for this database."""
    if "django.conf" not in sys.modules:
        return False
    from django.conf import settings  # noqa: PLC0415 - loaded already

    return bool(settings.configured) and settings.DATABASES["default"]["NAME"] == str(database)


def time_zone() -> str:
    """The container's time zone (`TZ`), in which Django shows times; `TZ` sets the process's."""
    zone = os.environ.get("TZ", "")
    return zone if zone in zoneinfo.available_timezones() else "UTC"


# The program's apps lie below this folder, each with `apps.py` beside its `migrations` folder.
APP_ROOT = Path(__file__).resolve().parents[1]
# Django's own apps with migrations in INSTALLED_APPS.
_CONTRIB = ("auth", "contenttypes", "sessions")
_LABEL = re.compile(r"""^\s*label\s*=\s*["'](\w+)["']""", re.MULTILINE)
_NAME = re.compile(r"\d{4}_\w+")
_REPLACES = re.compile(r"replaces\s*=\s*\[(.*?)\]", re.DOTALL)
_PAIR = re.compile(r"\(\s*['\"](\w+)['\"]\s*,\s*['\"](\w+)['\"]\s*\)")
type Migration = tuple[str, str]
"""An app label and a migration's name, as `django_migrations` keeps them."""


def own_migrations(root: Path = APP_ROOT) -> dict[str, Path]:
    """The migration folders of the program's apps below `root`, by app label."""
    found = {}
    for folder in root.rglob("migrations"):
        config = folder.parent / "apps.py"
        match = _LABEL.search(config.read_text(encoding="utf-8")) if config.is_file() else None
        if match is not None:
            found[match[1]] = folder
    return found


@functools.cache
def migration_files(root: Path = APP_ROOT) -> tuple[frozenset[Migration], frozenset[Migration]]:
    """The migrations this version brings, read from the files without Django.

    Returns:
        The migration files, and every migration they stand for: also the ones a squashed
        migration replaces.
    """
    folders = own_migrations(root)
    spec = find_spec("django")
    if spec is not None and spec.submodule_search_locations:
        django = Path(next(iter(spec.submodule_search_locations)))
        folders |= {app: django / "contrib" / app / "migrations" for app in _CONTRIB}
    # aquarium:begin block external-access
    toolkit = find_spec("oauth2_provider")  # django-oauth-toolkit's tables (DAT-03, UI-18)
    if toolkit is not None and toolkit.submodule_search_locations:
        folders["oauth2_provider"] = (
            Path(next(iter(toolkit.submodule_search_locations))) / "migrations"
        )
    # aquarium:end block external-access
    files: set[Migration] = set()
    known: set[Migration] = set()
    for app, folder in folders.items():
        for path in folder.glob("*.py"):
            if not _NAME.fullmatch(path.stem):
                continue
            files.add((app, path.stem))
            for listed in _REPLACES.findall(path.read_text(encoding="utf-8")):
                known.update(_PAIR.findall(listed))
    return frozenset(files), frozenset(files | known)


def applied_migrations(database: Path) -> frozenset[Migration]:
    """The migrations recorded in the database, read without Django; none for a new one."""
    if not database.is_file():
        return frozenset()
    with contextlib.closing(reading(database)) as connection:
        try:
            rows = connection.execute("SELECT app, name FROM django_migrations").fetchall()
        except sqlite3.OperationalError:  # no migration ran yet
            return frozenset()
    return frozenset((str(app), str(name)) for app, name in rows)


def known_migrations(root: Path | None = None) -> tuple[frozenset[Migration], frozenset[Migration]]:
    """The migrations of this version: Django's graph once it is set up, else the files.

    Returns:
        The migrations, and every migration they stand for: also the ones a squashed one
        replaces.
    """
    if root is None and _apps_ready():
        from django.db.migrations.loader import MigrationLoader  # noqa: PLC0415 - set up

        loader = MigrationLoader(None, ignore_no_migrations=True)
        nodes = set(loader.graph.nodes)
        known = set(nodes)
        for migration in loader.replacements.values():
            known.update(migration.replaces)
        return frozenset(nodes), frozenset(known)
    return migration_files(root or APP_ROOT)


def _apps_ready() -> bool:
    if "django.apps" not in sys.modules:
        return False
    from django.apps import apps  # noqa: PLC0415 - loaded already

    return bool(apps.ready)


def unknown_migrations(database: Path, root: Path | None = None) -> str:
    """The applied migrations this version does not know, as text; empty when there are none.

    A database with such migrations comes from a newer version (DAT-04). Django records every
    migration in every database it migrates, so each file tells it on its own.
    """
    _, known = known_migrations(root)
    applied = applied_migrations(database)
    return ", ".join(sorted(f"{app}.{name}" for app, name in applied - known))


def up_to_date(*databases: Path) -> bool:
    """Whether in each database every migration of this version is applied and none is unknown."""
    files, _ = known_migrations()
    return all(
        files <= applied_migrations(database) and not unknown_migrations(database)
        for database in databases
    )


def migrate(lock: Path, before: Callable[[], object] | None) -> tuple[str, ...]:
    """Applies this version's migrations to both databases, one process at a time.

    Django must be set up. The core database comes first, then the program database; a program
    database that is missing is created. Data from a newer version is refused; nothing is
    changed then. There is no transaction across the two files: a failed migration of an update
    is put back from the update's copies (platform/update.py).

    Args:
        lock: The lock file the migrations hold, so that two processes never migrate at once.
        before: Makes the backup first, when migrations are pending and a database holds data
            (DAT-04).

    Returns:
        The migrations applied, as `<app>.<name>`, each in the database that holds its app.

    Raises:
        UnsupportedVersionError: The data comes from a newer version.
    """
    from django.conf import settings  # noqa: PLC0415 - Django is set up
    from django.db import connections  # noqa: PLC0415 - Django is set up
    from django.db.migrations.executor import MigrationExecutor  # noqa: PLC0415 - Django is set up

    files = {alias: Path(settings.DATABASES[alias]["NAME"]) for alias in (CORE, PROGRAM)}
    if up_to_date(*files.values()):  # the quick way, without loading every migration
        return ()
    lock.parent.mkdir(parents=True, exist_ok=True)
    with locks.held(lock):
        for database in files.values():
            unknown = unknown_migrations(database)
            if unknown:
                raise UnsupportedVersionError(
                    "database_too_new", file=database.name, migrations=unknown
                )
        executors = {alias: MigrationExecutor(connections[alias]) for alias in files}
        plans = {
            alias: executor.migration_plan(executor.loader.graph.leaf_nodes())
            for alias, executor in executors.items()
        }
        if not any(plans.values()):
            return ()
        if before is not None and any(e.loader.applied_migrations for e in executors.values()):
            before()
        applied = [_apply(alias, plan, files[alias]) for alias, plan in plans.items() if plan]
    return tuple(name for names in applied for name in names)


def _apply(alias: str, plan: Sequence[tuple[Any, bool]], database: Path) -> list[str]:
    """Runs Django's migrations of one database; returns those of its own apps, logged."""
    from django.core.management import call_command  # noqa: PLC0415 - Django is set up
    from django.db import router  # noqa: PLC0415 - Django is set up

    call_command("migrate", database=alias, interactive=False, verbosity=0)
    applied = []
    # Django records every migration here, also those of the other database's apps.
    for migration, _ in plan:
        if router.allow_migrate(alias, migration.app_label):
            name = f"{migration.app_label}.{migration.name}"
            applied.append(name)
            logger.info(
                Event.MIGRATION_APPLIED, extra={"database": database.name, "migration": name}
            )
    return applied


def migrate_restored(lock: Path) -> tuple[str, ...]:
    """Migrates the databases a restore just put in place, without a further backup (BAK-04).

    This thread's connections to the replaced files are closed first; the other threads open the
    restored files at their next use (the backend's identity guard). A backup made before the
    first start holds no database: the migration creates them anew, the one time this process
    may.
    """
    from django.conf import settings  # noqa: PLC0415 - Django is set up

    from app.platform.sqlite_backend.base import forget  # noqa: PLC0415 - imports Django's database backend

    _close_all()
    for alias in (CORE, PROGRAM):
        forget(Path(settings.DATABASES[alias]["NAME"]))
    return migrate(lock, None)
