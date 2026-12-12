"""Adapter: a media catalog in a database another system owns, through SQLAlchemy Core (DAT-13).

The reference for reading a foreign database. The other system owns its tables, so there is no
model and no revision: the adapter reads the table's columns from the database (reflection) once
per process, checks that the columns it needs are there, and maps them to the module's values. It
only reads, on a server in a read-only transaction; the program never migrates this database and
never backs it up. Its connection is an `ExternalDatabase` of its own, with settings of its own
(`foreign_db.*`) and its own secret, and without the check of revisions (`ready`).
"""

from typing import TYPE_CHECKING

from app.modules.example.domain.catalog_entry import CatalogEntry, ForeignTableInvalidError
from app.platform.gateways.relational_gateway.connection import ExternalDatabase

if TYPE_CHECKING:
    from sqlalchemy import Connection, Table

# SQLAlchemy is imported inside the methods, only once there is a database.
# ruff: noqa: PLC0415


class SqlForeignCatalog:
    """The media of another system's table, by path.

    Args:
        database: The connection to the foreign database.
        table: The other system's table.
        path: Its column with the file's path, each one once as that database compares texts.
        title: Its column with the title.
    """

    def __init__(
        self,
        database: ExternalDatabase,
        *,
        table: str = "media",
        path: str = "file_path",
        title: str = "caption",
    ) -> None:
        self._database = database
        self._name = table
        self._path = path
        self._title = title
        self._table: Table | None = None

    def entries(self, limit: int | None, after: str | None = None) -> tuple[CatalogEntry, ...]:
        """The entries by path, those after `after` only, at most `limit`."""
        from sqlalchemy import select

        with self._database.connection() as connection, connection.begin():
            if connection.dialect.name != "sqlite":  # a write would fail, not change it
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            table = self._reflected(connection)
            path, title = table.c[self._path], table.c[self._title]
            query = select(path, title).order_by(path)
            if after is not None:
                query = query.where(path > after)
            if limit is not None:
                query = query.limit(limit)
            return tuple(
                CatalogEntry(str(found), None if named is None else str(named))
                for found, named in connection.execute(query)
            )

    def _reflected(self, connection: Connection) -> Table:
        """The table as the database describes it, read once per process.

        Raises:
            ForeignTableInvalidError: The table or a column the adapter reads is missing.
        """
        if self._table is None:
            from sqlalchemy import MetaData, Table
            from sqlalchemy.exc import NoSuchTableError

            try:
                table = Table(self._name, MetaData(), autoload_with=connection)
            except NoSuchTableError:
                raise ForeignTableInvalidError(
                    "foreign_table_invalid", table=self._name, missing=self._name
                ) from None
            missing = [name for name in (self._path, self._title) if name not in table.c]
            if missing:
                raise ForeignTableInvalidError(
                    "foreign_table_invalid", table=self._name, missing=", ".join(missing)
                )
            self._table = table
        return self._table
