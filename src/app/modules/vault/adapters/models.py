"""The table of the users' secrets (SEC-05, building block `user-secrets`).

The secret is kept only encrypted (`sealed`): AES-GCM under a key derived from the program's secret
key, bound to the entry's name and its user.
"""

from datetime import datetime

from django.conf import settings
from django.db import models


class UserSecret(models.Model):
    """What one user signs in with at one service."""

    id: models.BigAutoField[int, int] = models.BigAutoField(primary_key=True)
    user: models.ForeignKey[models.Model, models.Model] = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="user_secrets"
    )
    name: models.TextField[str, str] = models.TextField()
    login: models.TextField[str | None, str | None] = models.TextField(null=True)
    sealed_secret: models.BinaryField[bytes, bytes | memoryview] = models.BinaryField()
    changed: models.DateTimeField[datetime, datetime] = models.DateTimeField()

    class Meta:
        """The table: one entry per user and name."""

        db_table = "user_secret"
        constraints = (
            models.UniqueConstraint(fields=("user", "name"), name="user_secret_user_name"),
        )
