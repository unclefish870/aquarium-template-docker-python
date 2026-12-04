"""A mark for the entries the program presets, so that the app tells them from the schedules made at the terminal."""

from django.apps.registry import Apps
from django.db import migrations, models
from django.db.backends.base.schema import BaseDatabaseSchemaEditor


def _mark(apps: Apps, _schema: BaseDatabaseSchemaEditor) -> None:
    apps.get_model("schedules", "Schedule").objects.filter(name="backup", owner=None).update(
        preset=True
    )


class Migration(migrations.Migration):
    dependencies = [("schedules", "0002_backup_schedule")]

    operations = [
        migrations.AddField(
            model_name="schedule", name="preset", field=models.BooleanField(db_default=False)
        ),
        migrations.AddConstraint(
            model_name="schedule",
            constraint=models.CheckConstraint(
                condition=models.Q(("preset__in", [False, True])), name="schedule_preset"
            ),
        ),
        migrations.RunPython(_mark, migrations.RunPython.noop),
    ]
