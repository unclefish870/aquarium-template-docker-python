"""Kept runs of the checksum.

Revision 0001, the first; made 2026-11-09.
Read and adapt it before it is committed: widen first, remove later (DAT-13).
"""

import sqlalchemy as sa
from alembic import op

from app.platform.gateways.relational_gateway import types

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Adds the table of the kept runs of `run checksum`."""
    op.create_table(
        "checksum_run",
        sa.Column("id", types.BigNumber(), nullable=False),
        sa.Column("job", types.BigNumber(), nullable=False),
        sa.Column("folder", types.LongText(), nullable=False),
        sa.Column("files", types.BigNumber(), nullable=False),
        sa.Column("changed", types.BigNumber(), nullable=False),
        sa.Column("failed", types.BigNumber(), nullable=False),
        sa.Column("started", types.UtcMoment(), nullable=False),
        sa.Column("ended", types.UtcMoment(), nullable=False),
        sa.Column("account", types.ShortText(150), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_checksum_run")),
    )
