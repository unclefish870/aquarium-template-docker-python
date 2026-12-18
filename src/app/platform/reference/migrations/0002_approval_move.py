"""The table of the moves of the example's requests (DAT-15), filled from its seed."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("reference", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="ApprovalMoveRow",
            fields=[
                (
                    "pk",
                    models.CompositePrimaryKey(
                        "move",
                        "from_state",
                        blank=True,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("move", models.TextField()),
                ("from_state", models.TextField()),
                ("to_state", models.TextField()),
            ],
            options={
                "db_table": "approval_move",
                "ordering": ("move", "from_state"),
            },
        ),
    ]
