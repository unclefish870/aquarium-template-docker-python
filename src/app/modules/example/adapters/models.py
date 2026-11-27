"""The example module's model, in the program database (DAT-03)."""

from datetime import datetime

from django.db import models
from django.db.models.functions import Length

from app.modules.example.domain.exclusion import NAME_MOST, PATTERN_MOST
from app.modules.example.domain.file_check import SHA256_LENGTH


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


class RecordedFile(models.Model):
    """The SHA-256 of a file that came in, recorded when it was written.

    The reference for state that fits together with `/data` (BAK-08): the file is never
    replaced, and this row says what it was. `path` is the file's absolute path, no relation to
    anything else: the file lives on the data volume.
    """

    path: models.TextField[str, str] = models.TextField(primary_key=True)
    sha256: models.CharField[str, str] = models.CharField(max_length=SHA256_LENGTH)
    size: models.BigIntegerField[int, int] = models.BigIntegerField()
    recorded: models.DateTimeField[datetime, datetime] = models.DateTimeField()

    class Meta:
        """The table and its limits."""

        db_table = "file_fingerprint"
        constraints = (
            models.CheckConstraint(
                condition=models.lookups.GreaterThanOrEqual(Length("sha256"), SHA256_LENGTH)
                & models.lookups.LessThanOrEqual(Length("sha256"), SHA256_LENGTH),
                name="file_fingerprint_sha256",
            ),
            models.CheckConstraint(
                condition=models.Q(size__gte=0),
                name="file_fingerprint_size",
            ),
        )


class ApprovalRow(models.Model):
    """A request that waits for a decision (DAT-10): the reference for one only one call decides.

    `state` changes only by one conditional `UPDATE` (adapters/django_approvals.py).
    """

    id: models.CharField[str, str] = models.CharField(primary_key=True, max_length=32)
    subject: models.TextField[str, str] = models.TextField()
    created: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    expires: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    state: models.CharField[str, str] = models.CharField(max_length=10)

    class Meta:
        """The table and its states."""

        db_table = "pending_approval"
        constraints = (
            models.CheckConstraint(
                condition=models.Q(
                    state__in=("waiting", "sending", "sent", "failed", "rejected", "expired")
                ),
                name="pending_approval_state",
            ),
        )
