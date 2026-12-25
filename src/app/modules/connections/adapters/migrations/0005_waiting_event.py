# The events a webhook may get wait in a table for the worker, instead of one file each (UI-20).

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("connections", "0004_connection_timeout_seconds"),
    ]

    operations = [
        migrations.CreateModel(
            name="WaitingEvent",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("at", models.DateTimeField()),
                ("event", models.TextField()),
                ("fields", models.JSONField()),
            ],
            options={
                "db_table": "webhook_event",
            },
        ),
    ]
