# Adds the need column and its index to connection (UI-20).

# Any (QUA-02): the app registry and schema editor Django hands a migration.
from typing import Any

from django.db import migrations, models


def _copy_name(apps: Any, _schema_editor: Any) -> None:
    """Backfills `need` from `name` for rows created before `need` existed."""
    connection = apps.get_model("connections", "Connection")
    for row in connection.objects.all():
        row.need = row.name
        row.save(update_fields=["need"])


class Migration(migrations.Migration):
    dependencies = [
        ("connections", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="connection",
            name="need",
            field=models.TextField(default=""),
            preserve_default=False,
        ),
        migrations.RunPython(_copy_name, migrations.RunPython.noop),
        migrations.AddIndex(
            model_name="connection",
            index=models.Index(fields=["need"], name="connection_need"),
        ),
    ]
