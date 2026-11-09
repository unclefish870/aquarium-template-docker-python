"""The example module's model, in the program database (DAT-03)."""

from datetime import datetime

from django.db import models
from django.db.models.functions import Length

from app.modules.example.domain.exclusion import NAME_MOST, PATTERN_MOST


class ExcludePattern(models.Model):
    """A glob pattern of files that `run checksum` leaves out.

    `owner` is the name of an account, no `ForeignKey`: the accounts live in the core database,
    and no relation crosses the two (DAT-03).
    """

    name: models.CharField[str, str] = models.CharField(primary_key=True, max_length=NAME_MOST)
    pattern: models.TextField[str, str] = models.TextField()
    # the account that made it; NULL for the terminal
    owner: models.TextField[str | None, str | None] = models.TextField(null=True)
    created: models.DateTimeField[datetime, datetime] = models.DateTimeField()

    class Meta:
        """The table, its index and limits."""

        db_table = "exclude_pattern"
        indexes = (models.Index(fields=("owner",), name="exclude_pattern_owner"),)
        constraints = (
            models.CheckConstraint(
                condition=models.lookups.GreaterThanOrEqual(Length("name"), 1)
                & models.lookups.LessThanOrEqual(Length("name"), NAME_MOST),
                name="exclude_pattern_name",
            ),
            models.CheckConstraint(
                condition=models.lookups.GreaterThanOrEqual(Length("pattern"), 1)
                & models.lookups.LessThanOrEqual(Length("pattern"), PATTERN_MOST),
                name="exclude_pattern_pattern",
            ),
        )
