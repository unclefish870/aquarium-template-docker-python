"""The undo log (DAT-12), building block `data-protection`.

Every file a job is about to change, with the copy of the original; `undo job` puts them back.
"""

from datetime import datetime

from django.db import models


class UndoChange(models.Model):
    """One file a job changed."""

    job_id: int  # the job, the column `job_id`

    id: models.AutoField[int, int] = models.AutoField(primary_key=True)
    job: models.ForeignKey[models.Model, models.Model] = models.ForeignKey(
        "jobs.Job", on_delete=models.DB_CASCADE, db_index=False
    )
    path: models.TextField[str, str] = models.TextField()
    # the copy; NULL if the file did not exist
    original: models.TextField[str | None, str | None] = models.TextField(null=True)
    # SHA-256 of what the change left
    result: models.TextField[str | None, str | None] = models.TextField(null=True)
    created: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    # when it was undone
    undone: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(null=True)

    class Meta:
        """The table and its index."""

        db_table = "undo_change"
        indexes = (models.Index(fields=("job", "id"), name="undo_change_job"),)
