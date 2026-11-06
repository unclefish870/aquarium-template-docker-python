"""The second factors (SEC-09, building block `two-factor`)."""

from django.conf import settings
from django.db import models

from app.platform.constraints import between, one_of


class TwoFactor(models.Model):
    """An account's second factor.

    The secret is encrypted with a key derived from the secret key; the recovery codes are
    stored only as their SHA-256.
    """

    account: models.OneToOneField[models.Model, models.Model] = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="two_factor",
    )
    secret: models.BinaryField[bytes, bytes | memoryview] = models.BinaryField()
    enabled: models.BooleanField[bool, bool] = models.BooleanField(default=False)
    last_step: models.BigIntegerField[int, int] = models.BigIntegerField(
        default=0
    )  # the step of the last accepted code
    recovery: models.JSONField[list[str], list[str]] = models.JSONField(
        default=list
    )  # the recovery codes not used yet

    class Meta:
        """The table keeps its name (DAT-03), and its limits."""

        db_table = "web_twofactor"
        constraints = (
            one_of("web_twofactor", "enabled", (False, True)),
            between("web_twofactor", "last_step", 0, None),
        )
