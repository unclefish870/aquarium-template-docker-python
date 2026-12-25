"""The table of the uploads (DAT-05)."""

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Upload",
            fields=[
                ("id", models.TextField(primary_key=True, serialize=False)),
                ("purpose", models.TextField()),
                ("name", models.TextField()),
                ("length", models.BigIntegerField()),
                ("owner", models.TextField()),
                ("created", models.DateTimeField()),
                ("result", models.JSONField(null=True)),
                ("changed", models.DateTimeField()),
            ],
            options={
                "db_table": "upload",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("length__gte", 0)), name="upload_length"
                    )
                ],
            },
        ),
    ]
