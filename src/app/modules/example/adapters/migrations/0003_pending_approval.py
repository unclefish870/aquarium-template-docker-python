"""The requests that wait for a decision (DAT-10), in the program database."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("example", "0002_recorded_files"),
    ]

    operations = [
        migrations.CreateModel(
            name="ApprovalRow",
            fields=[
                ("id", models.CharField(max_length=32, primary_key=True, serialize=False)),
                ("subject", models.TextField()),
                ("created", models.DateTimeField()),
                ("expires", models.DateTimeField()),
                ("state", models.CharField(max_length=10)),
            ],
            options={
                "db_table": "pending_approval",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "state__in",
                                ("waiting", "sending", "sent", "failed", "rejected", "expired"),
                            )
                        ),
                        name="pending_approval_state",
                    )
                ],
            },
        ),
    ]
