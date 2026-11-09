"""Port to a media catalogue in a database that another system owns (DAT-13).

The program only reads it: no migration, no backup, no write. The template wires no use case to
it; a program that reads a foreign database copies this port and its adapter.
"""

from typing import Protocol

from app.modules.example.domain.catalog_entry import CatalogEntry


class ForeignCatalog(Protocol):
    """The media of the foreign catalogue, by path; every method reads in one transaction."""

    def entries(self, limit: int | None, after: str | None = None) -> tuple[CatalogEntry, ...]:
        """The entries by path, those after `after` only, at most `limit`.

        Raises:
            ForeignTableInvalidError: The table lacks a column the adapter reads.
            AppError: The database cannot be reached.
        """
        ...
