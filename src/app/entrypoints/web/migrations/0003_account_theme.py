# The theme an account chose (UI-08): light, dark, or as the device is set.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("web", "0002_sign_in_protection"),
    ]

    operations = [
        migrations.AddField(
            model_name="account",
            name="theme",
            field=models.CharField(default="system", max_length=16),
        ),
    ]
