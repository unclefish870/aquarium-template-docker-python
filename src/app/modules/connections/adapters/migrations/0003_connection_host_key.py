# Adds the pinned host key of an SFTP server and the ways SFTP signs in (UI-20).

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("connections", "0002_connection_need"),
    ]

    operations = [
        migrations.AddField(
            model_name="connection",
            name="host_key",
            field=models.TextField(null=True),
        ),
        migrations.RemoveConstraint(model_name="connection", name="connection_auth"),
        migrations.AddConstraint(
            model_name="connection",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("auth__in", ["none", "bearer", "header", "basic", "password", "key"])
                ),
                name="connection_auth",
            ),
        ),
    ]
