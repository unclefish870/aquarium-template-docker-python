"""The external database as a connection of the status (DAT-13, CLI-04, UI-13)."""

from app.modules.system.domain.status import ConnectionStatus
from app.platform.gateways.relational_gateway.connection import ExternalDatabase
from app.platform.gateways.relational_gateway.health import NAME
from app.platform.gateways.relational_gateway.migration import ExternalMigrations


class ExternalDatabaseConnection:
    """Where the external database is, whether it answers and whether its tables are current.

    With what it can do; "None set up" without one.

    Args:
        database: The connection of this process.
        migrations: Its migrations, which tell whether the tables belong to this version.
    """

    def __init__(self, database: ExternalDatabase, migrations: ExternalMigrations) -> None:
        self._database = database
        self._migrations = migrations

    def status(self) -> ConnectionStatus:
        """Connects once, without trying again; never raises."""
        if not self._database.configured:
            return ConnectionStatus(NAME, None, configured=False, reachable=None, seconds=None)
        check = self._database.check()
        state = self._migrations.state() if check.reachable else None
        return ConnectionStatus(
            NAME,
            self._database.shown,
            configured=True,
            reachable=check.reachable,
            seconds=check.seconds,
            migrations=None if state == "interrupted" else state,
            capabilities=self._database.capabilities,
            restore_interrupted=state == "interrupted",
        )
