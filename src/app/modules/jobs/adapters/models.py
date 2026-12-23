"""The jobs module's models (DAT-10): the queue, the attempts, the items, the output.

A job's state comes from `status` and whether a process holds its lock file in /config/locks:
`running` without a holder is an interrupted job. The tables keep their names; what goes with a
job is removed with it by the database (`ON DELETE CASCADE`).
"""

from datetime import datetime

from django.db import models

from app.platform.constraints import WAYS, between, one_of


class Job(models.Model):
    """One run of a command, from the queue to its end."""

    id: models.AutoField[int, int] = models.AutoField(primary_key=True)
    # the catalog key, for example backup or dump
    command: models.TextField[str, str] = models.TextField()
    # the task of an item job; NULL for every other command
    task: models.TextField[str | None, str | None] = models.TextField(null=True)
    arguments: models.JSONField[object, object] = models.JSONField()  # the use case's arguments
    # the account; NULL in a terminal
    actor: models.TextField[str | None, str | None] = models.TextField(null=True)
    way: models.TextField[str, str] = models.TextField()
    # the access from outside that queued it (UI-18); NULL for every other way
    access: models.TextField[str | None, str | None] = models.TextField(null=True)
    status: models.TextField[str, str] = models.TextField()
    listed: models.BooleanField[bool, bool] = models.BooleanField(db_default=False)
    stop_requested: models.BooleanField[bool, bool] = models.BooleanField(db_default=False)
    # seconds; NULL without a limit
    time_limit: models.IntegerField[int | None, int | None] = models.IntegerField(null=True)
    created: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    updated: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    # when a job process took it last
    started: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True
    )
    ended: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(null=True)
    # of a finished or stopped job
    exit_code: models.IntegerField[int | None, int | None] = models.IntegerField(null=True)
    # the command's result, as --json writes it
    result: models.TextField[str | None, str | None] = models.TextField(null=True)
    # message key below error. of a failed job
    error: models.TextField[str | None, str | None] = models.TextField(null=True)
    # the message's values
    params: models.JSONField[object | None, object | None] = models.JSONField(null=True)
    error_id: models.TextField[str | None, str | None] = models.TextField(null=True)
    priority: models.IntegerField[int, int] = models.IntegerField(db_default=0)
    attempt: models.IntegerField[int, int] = models.IntegerField(db_default=1)
    # not before; NULL at once
    due: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(null=True)
    cpu_seconds: models.FloatField[float | None, float | None] = models.FloatField(null=True)
    max_rss: models.BigIntegerField[int | None, int | None] = models.BigIntegerField(null=True)
    run_seconds: models.FloatField[float | None, float | None] = models.FloatField(null=True)
    # the schedule whose run it is
    schedule: models.TextField[str | None, str | None] = models.TextField(null=True)
    # the job process, while it runs
    pid: models.IntegerField[int | None, int | None] = models.IntegerField(null=True)
    # the worker process that started it
    parent: models.IntegerField[int | None, int | None] = models.IntegerField(null=True)
    output_dropped: models.PositiveIntegerField[int, int] = models.PositiveIntegerField(
        db_default=0
    )
    output_removed: models.BooleanField[bool, bool] = models.BooleanField(db_default=False)
    cpu_percent: models.FloatField[float | None, float | None] = models.FloatField(null=True)
    rss: models.BigIntegerField[int | None, int | None] = models.BigIntegerField(null=True)
    # The question of a job that waits for an approval: its random ID, the message key below
    # approval., the message's values, whether it needs an input, and until when it waits
    request: models.TextField[str | None, str | None] = models.TextField(null=True)
    question: models.TextField[str | None, str | None] = models.TextField(null=True)
    question_params: models.JSONField[object | None, object | None] = models.JSONField(null=True)
    needs_input: models.BooleanField[bool, bool] = models.BooleanField(db_default=False)
    expires: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True
    )
    # The approval until its run takes it: that there is one, the account (NULL in a terminal),
    # the input, sealed
    approved: models.BooleanField[bool, bool] = models.BooleanField(db_default=False)
    approved_by: models.TextField[str | None, str | None] = models.TextField(null=True)
    sealed_input = models.BinaryField(null=True)

    class Meta:
        """The table, its indexes and limits."""

        db_table = "job"
        indexes = (
            models.Index(fields=("status", "id"), name="job_queue"),
            models.Index(
                fields=("command", "id"),
                name="job_demand",
                condition=models.Q(cpu_seconds__isnull=False),
            ),
            models.Index(
                fields=("schedule", "id"),
                name="job_schedule",
                condition=models.Q(schedule__isnull=False),
            ),
        )
        constraints = (
            one_of("job", "way", WAYS),
            one_of("job", "status", ("queued", "waiting", "running", "stopped", "finished")),
            one_of("job", "listed", (False, True)),
            one_of("job", "stop_requested", (False, True)),
            one_of("job", "output_removed", (False, True)),
            one_of("job", "needs_input", (False, True)),
            one_of("job", "approved", (False, True)),
            models.CheckConstraint(
                condition=~models.Q(status="waiting")
                | models.Q(request__isnull=False, question__isnull=False, expires__isnull=False),
                name="job_waiting_question",
            ),
            between("job", "priority", -100, 100),
            between("job", "attempt", 1, None),
            between("job", "pid", 1, None),
            between("job", "parent", 1, None),
            between("job", "time_limit", 1, None),
            between("job", "cpu_seconds", 0, None),
            between("job", "max_rss", 0, None),
            between("job", "run_seconds", 0, None),
            between("job", "cpu_percent", 0, None),
            between("job", "rss", 0, None),
        )


class JobAttempt(models.Model):
    """One ended attempt of a job; counts from 1 again after `cont job` or `retry job`."""

    id: models.AutoField[int, int] = models.AutoField(primary_key=True)
    job: models.ForeignKey[Job, Job] = models.ForeignKey(
        Job, on_delete=models.DB_CASCADE, db_index=False
    )
    attempt: models.IntegerField[int, int] = models.IntegerField()
    started: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True
    )
    ended: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    exit_code: models.IntegerField[int, int] = models.IntegerField()
    # message key below error.
    error: models.TextField[str | None, str | None] = models.TextField(null=True)
    # the message's values
    params: models.JSONField[object | None, object | None] = models.JSONField(null=True)
    error_id: models.TextField[str | None, str | None] = models.TextField(null=True)

    class Meta:
        """The table, its index and limits."""

        db_table = "job_attempt"
        indexes = (models.Index(fields=("job", "id"), name="job_attempt_job"),)
        constraints = (between("job_attempt", "attempt", 1, None),)


class JobItem(models.Model):
    """One item of an item job; the ID is the order in which the items are processed."""

    id: models.AutoField[int, int] = models.AutoField(primary_key=True)
    job: models.ForeignKey[Job, Job] = models.ForeignKey(
        Job, on_delete=models.DB_CASCADE, db_index=False
    )
    item: models.TextField[str, str] = models.TextField()
    state: models.TextField[str, str] = models.TextField(db_default="pending")
    # message key below error. of a failed item
    error: models.TextField[str | None, str | None] = models.TextField(null=True)
    # the message's values
    params: models.JSONField[object | None, object | None] = models.JSONField(null=True)
    exit_code: models.IntegerField[int | None, int | None] = models.IntegerField(null=True)
    error_id: models.TextField[str | None, str | None] = models.TextField(null=True)

    class Meta:
        """The table, its index and limits."""

        db_table = "job_item"
        indexes = (models.Index(fields=("job", "state", "id"), name="job_item_state"),)
        constraints = (
            models.UniqueConstraint(fields=("job", "item"), name="job_item_unique"),
            one_of("job_item", "state", ("pending", "done", "skipped", "failed")),
        )


class JobOutput(models.Model):
    """One line a job process wrote; the ID runs over all jobs, `after` of the next call."""

    id: models.AutoField[int, int] = models.AutoField(primary_key=True)
    job: models.ForeignKey[Job, Job] = models.ForeignKey(
        Job, on_delete=models.DB_CASCADE, db_index=False
    )
    stream: models.TextField[str, str] = models.TextField()
    # one line without its line break, cut at OUTPUT_LINE_CHARS
    text: models.TextField[str, str] = models.TextField()

    class Meta:
        """The table, its index and limits."""

        db_table = "job_output"
        indexes = (models.Index(fields=("job", "id"), name="job_output_job"),)
        constraints = (one_of("job_output", "stream", ("stdout", "stderr")),)
