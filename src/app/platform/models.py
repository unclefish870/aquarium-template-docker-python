"""The platform's models (DAT-03): the tables every module shares.

The event table and the audit log (LOG-09, LOG-14), the counts of `/metrics` (LOG-13) and of the
API calls (UI-18), the mirrors of the shipped catalog and texts (DAT-15), the sign-in throttle
(SEC-09), the versions of what the processes keep in memory (DAT-18) and the answers of requests
by their request ID (DAT-11). The tables keep their
names; the limits of every status, number and yes/no column are constraints of the database
(DAT-14).
"""

from datetime import datetime

from django.db import models

from app.platform.constraints import COMMAND_LEVELS, LEVELS, WAYS, between, one_of
from app.platform.versions import KINDS, TOKENS


class Event(models.Model):
    """One entry of the event table: warnings and above, and the chosen events (LOG-09).

    The ID is never reused, also after old entries were removed: `after` of the next call.
    """

    id: models.AutoField[int, int] = models.AutoField(primary_key=True)
    at: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    level: models.TextField[str, str] = models.TextField()
    event: models.TextField[str, str] = models.TextField()
    error_id: models.TextField[str | None, str | None] = models.TextField(null=True)
    fields: models.JSONField[object, object] = models.JSONField()  # the event's fields

    class Meta:
        """The table and its limits."""

        db_table = "event"
        indexes = (models.Index(fields=("at",), name="event_at"),)
        constraints = (one_of("event", "level", LEVELS),)


class Command(models.Model):
    """The mirror of one catalog command (DAT-15)."""

    key: models.TextField[str, str] = models.TextField(primary_key=True)  # for example `dir_job`
    name: models.TextField[str, str] = models.TextField()  # as it is typed, for example `dir job`
    level: models.TextField[str, str] = models.TextField()  # who may run it (CLI-07)
    changes_data: models.BooleanField[bool, bool] = models.BooleanField()
    deletes_data: models.BooleanField[bool, bool] = models.BooleanField()
    current: models.BooleanField[bool, bool] = models.BooleanField(db_default=True)

    class Meta:
        """The table and its limits."""

        db_table = "command"
        constraints = (
            one_of("command", "level", COMMAND_LEVELS),
            one_of("command", "changes_data", (False, True)),
            one_of("command", "deletes_data", (False, True)),
            one_of("command", "current", (False, True)),
        )


class CommandArgument(models.Model):
    """One argument of a mirrored command, in the catalog's order."""

    command_id: str  # the command's key, the column `command`

    pk = models.CompositePrimaryKey("command", "position")
    command: models.ForeignKey[Command, Command] = models.ForeignKey(
        Command, on_delete=models.DB_CASCADE, to_field="key", db_column="command", db_index=False
    )
    position: models.IntegerField[int, int] = models.IntegerField()
    name: models.TextField[str, str] = models.TextField()
    kind: models.TextField[str, str] = models.TextField()

    class Meta:
        """The table."""

        db_table = "command_argument"
        constraints = (between("command_argument", "position", 0, None),)


class Text(models.Model):
    """The mirror of one text of the interface (DAT-15)."""

    pk = models.CompositePrimaryKey("language", "key")
    language: models.TextField[str, str] = models.TextField()  # for example `en`
    # dotted, for example `error.path_not_allowed`
    key: models.TextField[str, str] = models.TextField()
    value: models.TextField[str, str] = models.TextField()

    class Meta:
        """The table."""

        db_table = "text"


class Shipped(models.Model):
    """What of the shipped files is mirrored, by its digest (DAT-15)."""

    name: models.TextField[str, str] = models.TextField(primary_key=True)  # `catalog` or `texts`
    digest: models.TextField[str, str] = models.TextField()  # SHA-256 of what was loaded
    loaded: models.DateTimeField[datetime, datetime] = models.DateTimeField()

    class Meta:
        """The table."""

        db_table = "shipped"


class Audit(models.Model):
    """One command that changed or deleted data (LOG-14)."""

    command_id: str  # the command's key, the column `command`

    id: models.AutoField[int, int] = models.AutoField(primary_key=True)
    at: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    # the account; NULL in a terminal
    actor: models.TextField[str | None, str | None] = models.TextField(null=True)
    way: models.TextField[str, str] = models.TextField()
    command: models.ForeignKey[Command, Command] = models.ForeignKey(
        Command, on_delete=models.DO_NOTHING, to_field="key", db_column="command", db_index=False
    )
    # the name of the access from outside the call came through (UI-18); NULL for every other
    access: models.TextField[str | None, str | None] = models.TextField(null=True)
    arguments: models.JSONField[object, object] = models.JSONField()  # secret arguments masked
    exit_code: models.IntegerField[int, int] = models.IntegerField()
    # message key below error. of a failed command
    error: models.TextField[str | None, str | None] = models.TextField(null=True)
    changes: models.JSONField[object, object] = models.JSONField(db_default=models.Value("[]"))
    # the key of the entry in the program database's `program_audit` it came from, so that it
    # arrives once (answers.StagedAudit); NULL for every other
    origin: models.IntegerField[int | None, int | None] = models.IntegerField(null=True)

    class Meta:
        """The table, its indexes and limits."""

        db_table = "audit"
        indexes = (
            models.Index(fields=("actor", "at"), name="audit_actor"),
            models.Index(fields=("command",), name="audit_command"),
            models.Index(fields=("at",), name="audit_at"),
        )
        constraints = (
            one_of("audit", "way", WAYS),
            models.UniqueConstraint(fields=("origin",), name="audit_origin"),
        )


class Metric(models.Model):
    """Count, sum and largest of one series of `/metrics`, over every process (LOG-13)."""

    pk = models.CompositePrimaryKey("name", "labels")
    name: models.TextField[str, str] = models.TextField()  # request, sqlite_commit, ...
    # in the text format of /metrics, for example method="GET"
    labels: models.TextField[str, str] = models.TextField()
    count: models.PositiveBigIntegerField[int, int] = models.PositiveBigIntegerField()
    total_ms: models.FloatField[float, float] = models.FloatField()
    max_ms: models.FloatField[float, float] = models.FloatField()

    class Meta:
        """The table and its limits."""

        db_table = "metric"
        constraints = (
            between("metric", "total_ms", 0, None),
            between("metric", "max_ms", 0, None),
        )


class ApiCall(models.Model):
    """The calls of one account and command in one minute (UI-18)."""

    command_id: str  # the command's key, the column `command`

    pk = models.CompositePrimaryKey("account", "command", "minute")
    account: models.TextField[str, str] = models.TextField()
    command: models.ForeignKey[Command, Command] = models.ForeignKey(
        Command, on_delete=models.DO_NOTHING, to_field="key", db_column="command", db_index=False
    )
    minute: models.BigIntegerField[int, int] = models.BigIntegerField()  # Unix time divided by 60
    calls: models.IntegerField[int, int] = models.IntegerField()

    class Meta:
        """The table and its indexes."""

        db_table = "api_call"
        constraints = (
            between("api_call", "minute", 0, None),
            between("api_call", "calls", 0, None),
        )
        indexes = (
            models.Index(fields=("minute",), name="api_call_minute"),
            models.Index(fields=("command",), name="api_call_command"),
        )


class SignInThrottle(models.Model):
    """Failed attempts per client address (SEC-09): sign-in, password confirmation, code.

    Times are seconds since 1970, so that every process and every restart sees the same waits.
    """

    address: models.CharField[str, str] = models.CharField(max_length=64, primary_key=True)
    failures: models.PositiveIntegerField[int, int] = models.PositiveIntegerField(default=0)
    # the next attempt is refused unchecked before this
    until: models.FloatField[float, float] = models.FloatField(default=0.0)
    last: models.FloatField[float, float] = models.FloatField(default=0.0)  # the last failure
    # an attempt is being checked until this
    checking: models.FloatField[float, float] = models.FloatField(default=0.0)

    class Meta:
        """The table keeps its name (DAT-03), and its limits."""

        db_table = "web_signinthrottle"
        constraints = (
            between("web_signinthrottle", "until", 0, None),
            between("web_signinthrottle", "last", 0, None),
            between("web_signinthrottle", "checking", 0, None),
        )


class Version(models.Model):
    """A counter of what the processes keep in memory, or the token of a record (DAT-18, UI-18).

    A counter stands for one kind of what the processes keep in memory (platform/versions.py), a
    token for one record people change with `If-Match`. Every change of the kind or the record
    raises it in the same transaction; a restore makes it jump.
    """

    name: models.TextField[str, str] = models.TextField(primary_key=True)  # a kind, or a token
    value: models.BigIntegerField[int, int] = models.BigIntegerField()

    class Meta:
        """The table and its limits."""

        db_table = "version"
        constraints = (
            models.CheckConstraint(
                condition=models.Q(name__in=KINDS) | models.Q(name__startswith=TOKENS),
                name="version_name",
            ),
            between("version", "value", 0, None),
        )


class AnswerRow(models.Model):
    """The answer of one request that changed data, by its request ID (DAT-11).

    Stored in the transaction of the change itself: a request sent again with the same ID gets
    this answer and changes nothing twice (platform/request_ids.py). The key is random and is
    SQLite's row ID (`integer`, 64 bits; a `bigint` key would be an index beside row IDs that
    grow at the end), so that requests at the same time add their rows on different pages; there
    is no index on `at`, whose last page every insert would write. The core database and the
    program database each have the table (`request_answer`, and `program_answer` of
    `answers.ProgramAnswer`): the answer lies with the change.
    """

    key: models.IntegerField[int, int] = models.IntegerField(primary_key=True)
    at: models.DateTimeField[datetime, datetime] = models.DateTimeField()  # when it was answered
    status: models.IntegerField[int, int] = models.IntegerField()  # HTTP status or exit code
    headers: models.TextField[str, str] = models.TextField()  # JSON: [[name, value], ...]
    body: models.BinaryField[bytes, bytes] = models.BinaryField()

    class Meta:
        """Only the columns; each database has its own table."""

        abstract = True


class RequestAnswer(AnswerRow):
    """The answers of requests whose change lies in the core database."""

    class Meta:
        """The table and its limits."""

        db_table = "request_answer"
        constraints = (
            between("request_answer", "key", 1, 2**63 - 1),
            between("request_answer", "status", 0, 999),
        )
