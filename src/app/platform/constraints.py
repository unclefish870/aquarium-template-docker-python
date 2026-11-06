"""The limits of a column as a constraint of the database (DAT-14), for the models.

Django's tables are no `STRICT` tables: every status, number and yes/no column states its limits
as a `CheckConstraint`, named `<table>_<column>`, and a structural test checks that none lacks
them. Django is imported only by the models that use these.
"""

from collections.abc import Sequence

from django.db import models

# The words some columns hold.
WAYS = ("cli", "web", "api", "mcp", "schedule")
LEVELS = ("debug", "info", "warning", "error", "critical")
# The catalog's `Level`, which the platform does not import (ARC-05); a test compares them.
COMMAND_LEVELS = ("read", "operate", "admin")


def one_of(table: str, column: str, values: Sequence[object]) -> models.CheckConstraint:
    """The column holds one of the values, or NULL where it may."""
    return models.CheckConstraint(
        condition=models.Q(**{f"{column}__in": list(values)}), name=f"{table}_{column}"
    )


def between(
    table: str, column: str, low: float | None, high: float | None
) -> models.CheckConstraint:
    """The column lies between `low` and `high`, both included; `None` leaves that side open."""
    condition = models.Q()
    if low is not None:
        condition &= models.Q(**{f"{column}__gte": low})
    if high is not None:
        condition &= models.Q(**{f"{column}__lte": high})
    return models.CheckConstraint(condition=condition, name=f"{table}_{column}")
