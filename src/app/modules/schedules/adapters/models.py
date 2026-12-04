"""The schedules module's model (DAT-16)."""

from datetime import datetime

from django.db import models
from django.db.models.functions import Length

from app.platform.constraints import between, one_of

NAME_MOST = 64


class Schedule(models.Model):
    """A command line that runs at its times, as its owner may (DAT-16)."""

    name: models.CharField[str, str] = models.CharField(primary_key=True, max_length=NAME_MOST)
    cron: models.TextField[str, str] = models.TextField()  # five fields
    # the command line as given, for example "verify <backup name>"
    line: models.TextField[str, str] = models.TextField()
    command: models.TextField[str, str] = models.TextField()  # the catalog key it names
    arguments: models.JSONField[object, object] = models.JSONField()  # the use case's arguments
    # the account; NULL for the terminal and the entries the program presets
    owner: models.TextField[str | None, str | None] = models.TextField(null=True)
    held: models.BooleanField[bool, bool] = models.BooleanField()
    # an entry the program presets in a migration, such as `backup`
    preset: models.BooleanField[bool, bool] = models.BooleanField(db_default=False)
    version: models.IntegerField[int, int] = models.IntegerField(db_default=1)
    # the next time, NULL while it is off
    due: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(null=True)
    # the job of its last run
    last_job: models.IntegerField[int | None, int | None] = models.IntegerField(null=True)
    # the last run whose outcome the clock saw
    reported_job: models.IntegerField[int | None, int | None] = models.IntegerField(null=True)
    created: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    updated: models.DateTimeField[datetime, datetime] = models.DateTimeField()

    class Meta:
        """The table, its index and limits."""

        db_table = "schedule"
        indexes = (
            models.Index(fields=("due",), name="schedule_due", condition=models.Q(held=False)),
        )
        constraints = (
            models.CheckConstraint(
                condition=models.lookups.GreaterThanOrEqual(Length("name"), 1)
                & models.lookups.LessThanOrEqual(Length("name"), NAME_MOST),
                name="schedule_name",
            ),
            one_of("schedule", "held", (False, True)),
            one_of("schedule", "preset", (False, True)),
            between("schedule", "version", 1, None),
            between("schedule", "last_job", 1, None),
            between("schedule", "reported_job", 1, None),
        )
