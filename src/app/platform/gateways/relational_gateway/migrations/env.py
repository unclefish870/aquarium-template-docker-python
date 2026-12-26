"""Alembic's environment: the revisions run on the connection the program hands over (DAT-13).

The program never lets Alembic connect by itself. `migration.py` opens the connection, begins the
one transaction of every pending revision and takes the lock, then hands the connection over as
`connection`; Alembic joins that transaction and leaves its end to the program. Without one, on a
database that commits every change of a table at once, Alembic commits after each revision.
`metadata` holds the models' tables, which only a new revision made by autogenerate compares. The
gateway's types are loaded for every revision: they tell SQLAlchemy what a SQLite file holds.
"""

from alembic import context

from app.platform.gateways.relational_gateway import types  # noqa: F401 - see above
from app.platform.gateways.relational_gateway.dialects import capabilities_of

config = context.config
connection = config.attributes["connection"]
context.configure(
    connection=connection,
    target_metadata=config.attributes.get("metadata"),
    transaction_per_migration=False,
    # A database that cannot change a column in place (SQLite) gets a copy of the table.
    render_as_batch=not capabilities_of(connection.dialect.name).alter_in_place,
    compare_type=True,
    # A revision names the gateway's types as `types.UtcMoment()` (script.py.mako imports them).
    user_module_prefix="types.",
)
with context.begin_transaction():
    context.run_migrations()
