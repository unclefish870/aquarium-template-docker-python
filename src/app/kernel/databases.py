"""What the program's own external database can do (DAT-13).

The relational database gateway tells it by the database's dialect, the gateway and its migrations
act on it, and `status` shows it. The contract tests in
`tests/contract/test_relational_gateway_contract.py` hold every supported database to it.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DatabaseCapabilities:
    """What the external database can do; the guarantees of the gateway hold on every one.

    Attributes:
        dialect: SQLAlchemy's name of the database, such as `postgresql`.
        transactional_ddl: A failed migration takes its changes of tables back with it; only then
            does the start migrate by itself.
        migration_lock: The database holds a lock while one process migrates, so that another
            waits and then finds the work done.
        backup: The program's backup exports and restores the database (BAK-02).
        alter_in_place: A column changes in its table; otherwise a migration copies the table.
    """

    dialect: str
    transactional_ddl: bool
    migration_lock: bool
    backup: bool
    alter_in_place: bool
