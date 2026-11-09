"""Alembic's environment: the revisions run on the connection the program hands over (DAT-13).

The program never lets Alembic connect by itself. `migration.py` opens the connection, begins the
one transaction of every pending revision and takes the lock, then hands the connection over as
`connection`; Alembic joins that transaction and leaves its end to the program. `metadata` holds
the models' tables, which only a new revision made by autogenerate compares.
"""

from alembic import context

config = context.config
connection = config.attributes["connection"]
context.configure(
    connection=connection,
    target_metadata=config.attributes.get("metadata"),
    transaction_per_migration=False,
    # SQLite changes a table by copying it; the tests and autogenerate run on SQLite.
    render_as_batch=connection.dialect.name == "sqlite",
    compare_type=True,
)
with context.begin_transaction():
    context.run_migrations()
