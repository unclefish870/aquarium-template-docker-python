"""Retired account names (SEC-09) and the cleanups still due for them (DAT-03).

A deleted user name is kept here and never given again; the module cleanups that have not run yet
for it wait in `web_account_cleanup`.
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_roles"),
    ]

    operations = [
        migrations.CreateModel(
            name="RetiredAccount",
            fields=[
                (
                    "username",
                    models.CharField(max_length=150, primary_key=True, serialize=False),
                ),
                ("retired_at", models.DateTimeField()),
            ],
            options={
                "db_table": "web_retired_account",
            },
        ),
        migrations.CreateModel(
            name="AccountCleanupDue",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("username", models.CharField(max_length=150)),
                ("cleanup", models.CharField(max_length=100)),
            ],
            options={
                "db_table": "web_account_cleanup",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("username", "cleanup"), name="web_account_cleanup_once"
                    )
                ],
            },
        ),
    ]
