"""The recorded checksums of the files that came in (BAK-08), in the program database."""

import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("example", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="RecordedFile",
            fields=[
                ("path", models.TextField(primary_key=True, serialize=False)),
                ("sha256", models.CharField(max_length=64)),
                ("size", models.BigIntegerField()),
                ("recorded", models.DateTimeField()),
            ],
            options={
                "db_table": "file_fingerprint",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            django.db.models.lookups.GreaterThanOrEqual(
                                django.db.models.functions.text.Length("sha256"), 64
                            ),
                            django.db.models.lookups.LessThanOrEqual(
                                django.db.models.functions.text.Length("sha256"), 64
                            ),
                        ),
                        name="file_fingerprint_sha256",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("size__gte", 0)), name="file_fingerprint_size"
                    ),
                ],
            },
        ),
    ]
