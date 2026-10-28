# The sign-in throttle in the database and the second factors (block `two-factor`).

import django.db.models.deletion  # aquarium:block two-factor
from django.conf import settings  # aquarium:block two-factor
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("web", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="SignInThrottle",
            fields=[
                ("address", models.CharField(max_length=64, primary_key=True, serialize=False)),
                ("failures", models.PositiveIntegerField(default=0)),
                ("until", models.FloatField(default=0.0)),
                ("last", models.FloatField(default=0.0)),
                ("checking", models.FloatField(default=0.0)),
            ],
        ),
        # aquarium:begin block two-factor
        migrations.CreateModel(
            name="TwoFactor",
            fields=[
                (
                    "account",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        primary_key=True,
                        related_name="two_factor",
                        serialize=False,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                ("secret", models.BinaryField()),
                ("enabled", models.BooleanField(default=False)),
                ("last_step", models.BigIntegerField(default=0)),
                ("recovery", models.JSONField(default=list)),
            ],
        ),
        # aquarium:end block two-factor
    ]
