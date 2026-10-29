"""The Django models (UI-04): accounts, the sign-in throttle and the second factors.

The ORM serves only accounts, sessions and sign-in protection, in /data/web.sqlite. The
accounts are a model of the program's own from the start, as Django recommends: fields a program
needs per account (D3, FMT-13) are added here with a migration. The program's other tables stay in
the program database with their SQL migrations.
"""

from django.contrib.auth.models import AbstractUser
from django.db import models


class Account(AbstractUser):
    """A person who signs in; `is_staff` is the administrator role (D2).

    Administrators change the settings, make and restore backups, continue and stop jobs and
    manage the accounts with the user commands; there is no Django admin (UI-04). Everyone
    else sees the status page and changes their own password and preferences (UI-08).
    """

    # light, dark or system (Theme in the accounts module); the app and the pages follow it
    theme: models.CharField[str, str] = models.CharField(max_length=16, default="system")


class SignInThrottle(models.Model):
    """Failed attempts per client address (SEC-09): sign-in, password confirmation, code.

    Times are seconds since 1970, so that every process and every restart sees the same waits.
    """

    address: models.CharField[str, str] = models.CharField(max_length=64, primary_key=True)
    failures: models.PositiveIntegerField[int, int] = models.PositiveIntegerField(default=0)
    until: models.FloatField[float, float] = models.FloatField(
        default=0.0
    )  # the next attempt is refused unchecked before this
    last: models.FloatField[float, float] = models.FloatField(default=0.0)  # the last failure
    checking: models.FloatField[float, float] = models.FloatField(
        default=0.0
    )  # an attempt is being checked until this


# aquarium:begin block two-factor
class TwoFactor(models.Model):
    """An account's second factor (SEC-09, block `two-factor`).

    The secret is encrypted with a key derived from the secret key; the recovery codes are
    stored only as their SHA-256.
    """

    account: models.OneToOneField[Account, Account] = models.OneToOneField(
        Account, on_delete=models.CASCADE, primary_key=True, related_name="two_factor"
    )
    secret: models.BinaryField[bytes, bytes | memoryview] = models.BinaryField()
    enabled: models.BooleanField[bool, bool] = models.BooleanField(default=False)
    last_step: models.BigIntegerField[int, int] = models.BigIntegerField(
        default=0
    )  # the step of the last accepted code
    recovery: models.JSONField[list[str], list[str]] = models.JSONField(
        default=list
    )  # the recovery codes not used yet


# aquarium:end block two-factor
