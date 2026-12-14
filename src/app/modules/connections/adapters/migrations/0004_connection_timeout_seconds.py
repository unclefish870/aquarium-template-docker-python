# Lets a connection wait up to ten minutes for its answer: a companion service such as a language
# model may compute that long (UI-20).

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("connections", "0003_connection_host_key"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="connection",
            name="connection_timeout_seconds",
        ),
        migrations.AddConstraint(
            model_name="connection",
            constraint=models.CheckConstraint(
                condition=models.Q(("timeout_seconds__gte", 1), ("timeout_seconds__lte", 600)),
                name="connection_timeout_seconds",
            ),
        ),
    ]
