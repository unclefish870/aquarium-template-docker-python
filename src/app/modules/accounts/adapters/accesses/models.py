"""The accesses from outside (UI-18, SEC-09, building block `external-access`).

django-oauth-toolkit keeps the tokens and the OAuth clients, each only as its hash; this table
adds what the program needs of them: the name, the role, the expiry and when the access was used
last. Each access points at its personal token or its client, and goes with it. An MCP connection
points at the client a user allowed (MCP-05): one client may be connected by many users, each
once.
"""

from datetime import datetime

from django.conf import settings
from django.db import models
from oauth2_provider.settings import oauth2_settings

from app.platform.constraints import one_of

KINDS = ("token", "client", "connection")


class Access(models.Model):
    """One access: a personal access token or an OAuth client of a user."""

    id: models.BigAutoField[int, int] = models.BigAutoField(primary_key=True)
    name: models.TextField[str, str] = models.TextField()
    user: models.ForeignKey[models.Model, models.Model] = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="accesses"
    )
    kind: models.TextField[str, str] = models.TextField()
    role: models.TextField[str, str] = models.TextField()
    created: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    # NULL: the access never expires
    expires: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True
    )
    last_used: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True
    )
    # the personal token; NULL for a client
    token: models.OneToOneField[models.Model | None, models.Model | None] = models.OneToOneField(
        oauth2_settings.ACCESS_TOKEN_MODEL,
        on_delete=models.CASCADE,
        null=True,
        related_name="aquarium_access",
    )
    # the OAuth client of a client or a connection; NULL for a personal token
    application: models.ForeignKey[models.Model | None, models.Model | None] = models.ForeignKey(
        oauth2_settings.APPLICATION_MODEL,
        on_delete=models.CASCADE,
        null=True,
        related_name="aquarium_accesses",
    )

    class Meta:
        """The table and its limits: one name per user, a token or a client, one per client."""

        db_table = "access"
        constraints = (
            models.UniqueConstraint(fields=("user", "name"), name="access_user_name"),
            one_of("access", "kind", KINDS),
            models.CheckConstraint(
                condition=(
                    models.Q(kind="token", token__isnull=False, application__isnull=True)
                    | models.Q(
                        kind__in=("client", "connection"),
                        token__isnull=True,
                        application__isnull=False,
                    )
                ),
                name="access_token_or_client",
            ),
            # a client with client credentials is one user's access
            models.UniqueConstraint(
                fields=("application",), condition=models.Q(kind="client"), name="access_client"
            ),
            # each user connects an MCP client once; consenting again replaces it
            models.UniqueConstraint(
                fields=("user", "application"),
                condition=models.Q(kind="connection"),
                name="access_connection",
            ),
        )
