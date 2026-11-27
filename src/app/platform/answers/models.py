"""The tables of the platform in the program database (DAT-11, LOG-14).

The answers of requests, as the core database has them, and the audit entries of changes of the
program database on their way into the core database's `audit`.
"""

from datetime import datetime

from django.db import models

from app.platform.constraints import between
from app.platform.models import AnswerRow


class ProgramAnswer(AnswerRow):
    """The answers of requests whose change lies in the program database."""

    class Meta:
        """The table and its limits; Django wants names of their own in each database."""

        db_table = "program_answer"
        constraints = (
            between("program_answer", "key", 1, 2**63 - 1),
            between("program_answer", "status", 0, 999),
        )


class StagedAudit(models.Model):
    """The audit entry of a change of the program database, on its way into `audit` (LOG-14).

    Written in the transaction of the change, so that the entry is there exactly when the change
    is; moved into the core database right after the commit, or later by any process that finds
    it (platform/audit.py). Its random key becomes the entry's `origin` there, so that it arrives
    once, whoever moves it. Like the answers, the key is SQLite's row ID.
    """

    key: models.IntegerField[int, int] = models.IntegerField(primary_key=True)
    at: models.DateTimeField[datetime, datetime] = models.DateTimeField()  # when it was written
    entry: models.TextField[str, str] = models.TextField()  # JSON: the whole entry

    class Meta:
        """The table and its limits."""

        db_table = "program_audit"
        constraints = (between("program_audit", "key", 1, 2**63 - 1),)
