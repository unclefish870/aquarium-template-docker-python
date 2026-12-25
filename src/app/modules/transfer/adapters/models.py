"""The table of the uploads, in the core database (DAT-05)."""

from datetime import datetime

from django.db import models

from app.platform.constraints import between


class Upload(models.Model):
    """What was announced for one upload, and the purpose's answer once it is complete.

    How far it came is no column: the size of its part on /config is the offset, so that no second
    record can disagree with it.
    """

    id: models.TextField[str, str] = models.TextField(primary_key=True)
    purpose: models.TextField[str, str] = models.TextField()
    name: models.TextField[str, str] = models.TextField()
    length: models.BigIntegerField[int, int] = models.BigIntegerField()
    # the account that began it, by its name; `setup:` for one of the first setup
    owner: models.TextField[str, str] = models.TextField()
    created: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    # the purpose's answer; NULL while bytes are missing
    result: models.JSONField[dict[str, str] | None, dict[str, str] | None] = models.JSONField(
        null=True
    )
    # when it was announced or finished, whichever came last
    changed: models.DateTimeField[datetime, datetime] = models.DateTimeField()

    class Meta:
        """The table and its limits."""

        db_table = "upload"
        constraints = (between("upload", "length", 0, None),)
