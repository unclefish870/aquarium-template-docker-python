"""The probe of the external database for `health` (CTR-10).

The program's health does not depend on it: a database that is away fails the commands that need
it, but a restart of the container would not bring it back. `health` names it as not reachable.
"""

from app.platform.gateways.relational_gateway.connection import ExternalDatabase

NAME = "external_db"


class ExternalDatabaseProbe:
    """Tells whether the external database answers."""

    def __init__(self, database: ExternalDatabase) -> None:
        self._database = database

    @property
    def name(self) -> str:
        """The name `health` shows."""
        return NAME

    def healthy(self) -> bool:
        """Connects once and asks for an answer; never raises."""
        return self._database.check().reachable
