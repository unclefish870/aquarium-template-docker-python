"""Adapter: Django's sign-in backend, with the signed-in account from the process's cache (DAT-18).

Every request of a signed-in browser asks for its account. Django's `ModelBackend` reads it
anew each time; this one keeps it per version of the accounts (platform/versions.py), which every
change of an account raises, so that a new password, a new role or a deleted account counts at
the next request in every process. The cache keeps the account's row, never the object
(platform/cache_local.py). Signing in still checks the password against the database.
"""

from typing import Any

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from app.platform.cache_local import model_from_row, model_row
from app.platform.versions import ACCOUNTS, cached


class CachedAccountBackend(ModelBackend):
    """`ModelBackend`, whose `get_user` comes from the cache."""

    def get_user(self, user_id: Any) -> Any:  # Any (QUA-02): Django's own signature
        """The account of a session, or `None` when there is none or it may not sign in."""
        model = get_user_model()
        return cached(
            ACCOUNTS,
            f"account:{user_id}",
            lambda: model_row(ModelBackend.get_user(self, user_id)),
            lambda row: model_from_row(model, row),
        )
