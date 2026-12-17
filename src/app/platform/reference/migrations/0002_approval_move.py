"""The table of the moves of the example's requests (DAT-15), filled from its seed."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("reference", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="ApprovalMoveRow",
            fields=[
                ("move", models.TextField(primary_key=True, serialize=False)),
                ("from_state", models.TextField()),
                ("to_state", models.TextField()),
            ],
            options={
                "db_table": "approval_move",
                "ordering": ("move",),
            },
        ),
    ]
