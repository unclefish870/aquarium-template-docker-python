"""The system module's models: the activity of each minute (UI-13) and the settings (FMT-07)."""

from datetime import datetime

from django.db import models

from app.platform.constraints import between, one_of


class Activity(models.Model):
    """What one minute looked like, for the status page's chart (UI-13)."""

    # the start of the minute
    at: models.DateTimeField[datetime, datetime] = models.DateTimeField(primary_key=True)
    # bytes; NULL when they could not be read
    memory_used: models.BigIntegerField[int | None, int | None] = models.BigIntegerField(null=True)
    # the container's limit or the machine's
    memory_limit: models.BigIntegerField[int | None, int | None] = models.BigIntegerField(null=True)
    # percentage of the minute tasks waited
    memory_pressure: models.FloatField[float | None, float | None] = models.FloatField(null=True)
    # the stage of the emergency mode; NULL without serve
    stage: models.IntegerField[int | None, int | None] = models.IntegerField(null=True)
    jobs_running: models.PositiveIntegerField[int, int] = models.PositiveIntegerField()
    jobs_waiting: models.PositiveIntegerField[int, int] = models.PositiveIntegerField()
    # the requests of /metrics so far
    requests_total: models.PositiveBigIntegerField[int, int] = models.PositiveBigIntegerField()
    # in this minute; NULL without the last
    requests: models.PositiveBigIntegerField[int | None, int | None] = (
        models.PositiveBigIntegerField(null=True)
    )

    class Meta:
        """The table and its limits."""

        db_table = "activity"
        constraints = (
            between("activity", "memory_used", 0, None),
            between("activity", "memory_limit", 0, None),
            between("activity", "memory_pressure", 0, 100),
            between("activity", "stage", 0, None),
        )


class Setting(models.Model):
    """One stored value of a setting, for the system, a role or an account (FMT-07)."""

    pk = models.CompositePrimaryKey("scope", "subject", "key")
    scope: models.TextField[str, str] = models.TextField()
    # '' for system, the role for role, the account name for user
    subject: models.TextField[str, str] = models.TextField()
    key: models.TextField[str, str] = models.TextField()  # the dotted key, for example log.level
    # the value in text form, as `set` shows it
    value: models.TextField[str, str] = models.TextField()

    class Meta:
        """The table and its limits."""

        db_table = "setting"
        constraints = (
            one_of("setting", "scope", ("system", "role", "user")),
            models.CheckConstraint(
                condition=models.Q(scope="system", subject="")
                | (~models.Q(scope="system") & ~models.Q(subject="")),
                name="setting_subject",
            ),
        )
