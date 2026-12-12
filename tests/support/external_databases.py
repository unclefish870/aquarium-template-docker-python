"""Databases of every kind behind the relational database gateway, for its tests (DAT-13).

A SQLite file always; a server when its variable holds the address of a user who may create
databases called `contract_...`: `AQUARIUM_TEST_POSTGRES`, `AQUARIUM_TEST_MARIADB`,
`AQUARIUM_TEST_MYSQL` (the end-to-end script tests/e2e/database sets them).
"""

import os
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import create_engine, make_url

from app.kernel.settings import ExternalDbSettings
from app.platform.gateways.relational_gateway.connection import ExternalDatabase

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
SETTINGS = ExternalDbSettings(
    host="",
    port=0,
    name="",
    user="",
    dialect="sqlite",
    migrate="start",
    pool_size=2,
    max_overflow=1,
)

type Gateways = Callable[[], ExternalDatabase]


def server_url(kind: str) -> str:
    """The address of the test server of this kind; skips the test without one."""
    url = os.environ.get(VARIABLES[kind], "")
    if not url:
        pytest.skip(f"needs a server: {VARIABLES[kind]}")
    return url


@contextmanager
def new_database(kind: str, folder: Path) -> Iterator[tuple[ExternalDbSettings, str | None]]:
    """The settings and the password of a new database of this kind, dropped afterward."""
    if kind == "sqlite":
        yield replace(SETTINGS, name=str(folder / f"{secrets.token_hex(4)}.sqlite")), None
        return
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


@contextmanager
def empty_database(kind: str, folder: Path) -> Iterator[Gateways]:
    """A new database of this kind, dropped afterward; each call gives a gateway of its own on it.

    The gateways are made from settings, as the program makes them, and closed at the end.
    """
    made: list[ExternalDatabase] = []

    def gateway(settings: ExternalDbSettings, password: str | None) -> ExternalDatabase:
        made.append(ExternalDatabase(settings, lambda: password))
        return made[-1]

    with new_database(kind, folder) as (settings, password):
        try:
            yield lambda: gateway(settings, password)
        finally:
            for database in made:
                database.close()


def variables(settings: ExternalDbSettings, password: str | None) -> dict[str, str]:
    """The database as the environment of the program names it."""
    named = {"DB_DIALECT": settings.dialect, "DB_NAME": settings.name}
    if settings.dialect == "sqlite":
        return named
    return named | {
        "DB_HOST": settings.host,
        "DB_PORT": str(settings.port),
        "DB_USER": settings.user,
        "DB_PASSWORD": password or "",
    }
