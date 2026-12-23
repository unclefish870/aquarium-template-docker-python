"""A job that waits for an approval."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("jobs", "0002_job_access"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="job",
            name="job_status",
        ),
        migrations.AddField(
            model_name="job",
            name="approved",
            field=models.BooleanField(db_default=False),
        ),
        migrations.AddField(
            model_name="job",
            name="approved_by",
            field=models.TextField(null=True),
        ),
        migrations.AddField(
            model_name="job",
            name="expires",
            field=models.DateTimeField(null=True),
        ),
        migrations.AddField(
            model_name="job",
            name="needs_input",
            field=models.BooleanField(db_default=False),
        ),
        migrations.AddField(
            model_name="job",
            name="question",
            field=models.TextField(null=True),
        ),
        migrations.AddField(
            model_name="job",
            name="question_params",
            field=models.JSONField(null=True),
        ),
        migrations.AddField(
            model_name="job",
            name="request",
            field=models.TextField(null=True),
        ),
        migrations.AddField(
            model_name="job",
            name="sealed_input",
            field=models.BinaryField(null=True),
        ),
        migrations.AddConstraint(
            model_name="job",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["queued", "waiting", "running", "stopped", "finished"])
                ),
                name="job_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="job",
            constraint=models.CheckConstraint(
                condition=models.Q(("needs_input__in", [False, True])), name="job_needs_input"
            ),
        ),
        migrations.AddConstraint(
            model_name="job",
            constraint=models.CheckConstraint(
                condition=models.Q(("approved__in", [False, True])), name="job_approved"
            ),
        ),
        migrations.AddConstraint(
            model_name="job",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "waiting"), _negated=True),
                    models.Q(
                        ("expires__isnull", False),
                        ("question__isnull", False),
                        ("request__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="job_waiting_question",
            ),
        ),
    ]
