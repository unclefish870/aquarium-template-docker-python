"""Entries of a media catalogue that another system keeps in its own database (DAT-13).

They are the reference for reading a foreign database: the program never migrates it, never backs
it up and only reads it; the adapter (`adapters/sql_foreign_catalog.py`) maps the other system's
table and columns to these values.
"""

from dataclasses import dataclass

from app.kernel.errors import AdapterError


@dataclass(frozen=True, slots=True)
class CatalogEntry:
    """One medium of the foreign catalogue.

    Attributes:
        path: Where the file lies, as the other system writes it.
        title: Its title; `None` when it has none.
    """

    path: str
    title: str | None


class ForeignTableInvalidError(AdapterError):
    """The foreign table lacks a column the adapter reads; its system may have changed it."""
