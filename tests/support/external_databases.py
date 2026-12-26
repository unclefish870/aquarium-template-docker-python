"""Databases of every kind behind the relational database gateway, for its tests (DAT-13).

A SQLite file always.

# aquarium:begin part database-servers
A server when its variable holds the address of a user who may create databases called
`contract_...`: `AQUARIUM_TEST_POSTGRES`, `AQUARIUM_TEST_MARIADB`, `AQUARIUM_TEST_MYSQL` (the
end-to-end script tests/e2e/database sets them).
# aquarium:end part database-servers
"""

import os  # aquarium:part database-servers
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest  # aquarium:part database-servers
from sqlalchemy import create_engine, make_url  # aquarium:part database-servers

from app.kernel.settings import ExternalDbSettings
from app.platform.gateways.relational_gateway.connection import ExternalDatabase

# aquarium:begin part database-servers
VARIABLES = {
    "postgresql": "AQUARIUM_TEST_POSTGRES",
    "mariadb": "AQUARIUM_TEST_MARIADB",
    "mysql": "AQUARIUM_TEST_MYSQL",
}
DRIVERS = {
    "postgresql": "postgresql+psycopg",
    "mariadb": "mariadb+pymysql",
    "mysql": "mysql+pymysql",
}
KINDS = ("sqlite", *VARIABLES)
# aquarium:end part database-servers
# aquarium:without database-servers KINDS = ("sqlite",)
SETTINGS = ExternalDbSettings(
    host="",  # aquarium:part database-servers
    port=0,  # aquarium:part database-servers
    name="",
    user="",  # aquarium:part database-servers
    dialect="sqlite",  # aquarium:part database-servers
    migrate="start",
    pool_size=2,
    max_overflow=1,
)

type Gateways = Callable[[], ExternalDatabase]


# aquarium:begin part database-servers
def server_url(kind: str) -> str:
    """The address of the test server of this kind; skips the test without one."""
    url = os.environ.get(VARIABLES[kind], "")
    if not url:
        pytest.skip(f"needs a server: {VARIABLES[kind]}")
    return url


# aquarium:end part database-servers
@contextmanager
def new_database(kind: str, folder: Path) -> Iterator[tuple[ExternalDbSettings, str | None]]:
    """The settings and the password of a new database of this kind, dropped afterward."""
    if kind == "sqlite":
        yield replace(SETTINGS, name=str(folder / f"{secrets.token_hex(4)}.sqlite")), None
        return
    # aquarium:begin part database-servers
    url = make_url(server_url(kind))
    name = f"contract_{secrets.token_hex(4)}"
    server = create_engine(url, isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.exec_driver_sql(f"CREATE DATABASE {name}")
    settings = replace(
        SETTINGS,
        host=url.host or "",
        port=url.port or 0,
        name=name,
        user=url.username or "",
        dialect=DRIVERS[kind],  # type: ignore[arg-type]  # one of the setting's choices
    )
    try:
        yield settings, url.password
    finally:
        force = " WITH (FORCE)" if kind == "postgresql" else ""
        with server.connect() as connection:
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {name}{force}")
        server.dispose()
    # aquarium:end part database-servers
    # aquarium:without database-servers raise ValueError(f"no database of this program: {kind}")


@contextmanager
def empty_database(kind: str, folder: Path) -> Iterator[Gateways]:
    """A new database of this kind, dropped afterward; each call gives a gateway of its own on it.

    The gateways are made from settings, as the program makes them, and closed at the end.
    """
    made: list[ExternalDatabase] = []

    def gateway() -> ExternalDatabase:
        made.append(
            ExternalDatabase(
                settings,
                lambda: password,  # aquarium:part database-servers
            )
        )
        return made[-1]

    with new_database(kind, folder) as (settings, password):
        # aquarium:without database-servers assert password is None  # a file has none
        try:
            yield gateway
        finally:
            for database in made:
                database.close()


def variables(settings: ExternalDbSettings, password: str | None) -> dict[str, str]:
    """The database as the environment of the program names it."""
    # aquarium:without database-servers assert password is None  # a file has none
    # aquarium:without database-servers return {"DB_NAME": settings.name}
    # aquarium:begin part database-servers
    named = {"DB_DIALECT": settings.dialect, "DB_NAME": settings.name}
    if settings.dialect == "sqlite":
        return named
    return named | {
        "DB_HOST": settings.host,
        "DB_PORT": str(settings.port),
        "DB_USER": settings.user,
        "DB_PASSWORD": password or "",
    }
    # aquarium:end part database-servers
