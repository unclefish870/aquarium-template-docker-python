"""The preset schedule `backup`: every night at three, off until an administrator turns it on (DAT-16)."""

from django.apps.registry import Apps
from django.db import migrations
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.utils import timezone


def _preset(apps: Apps, _schema: BaseDatabaseSchemaEditor) -> None:
    now = timezone.now().replace(microsecond=0)
    apps.get_model("schedules", "Schedule").objects.create(
        name="backup",
        cron="0 3 * * *",
        line="backup",
        command="backup",
        arguments={},
        owner=None,
        enabled=False,
        version=1,
        created=now,
        updated=now,
    )


def _remove(apps: Apps, _schema: BaseDatabaseSchemaEditor) -> None:
    apps.get_model("schedules", "Schedule").objects.filter(name="backup").delete()


class Migration(migrations.Migration):
    dependencies = [("schedules", "0001_initial")]

    operations = [migrations.RunPython(_preset, _remove)]
