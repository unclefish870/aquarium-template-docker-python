"""The example's table in the external database (DAT-13): what its revision builds.

The reference for a module's models: each derives from `Base`, and `EXTERNAL_MODELS` in
wiring.py names this file, so that a new revision compares it with the database
(scripts/external_migration.py). Its columns have the types that behave the same on every database
(types.py of the gateway). Only the adapters `sql_*.py` import it, inside their methods: it
loads SQLAlchemy.
"""

from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column

from app.platform.gateways.relational_gateway.model import Base
from app.platform.gateways.relational_gateway.types import LongText, ShortText, UtcMoment

ACCOUNT_MOST = 150  # the longest account name


class ChecksumRunRow(Base):
    """One run of `run checksum`; the account only by name, as no relation leaves the database."""

    __tablename__ = "checksum_run"

    id: Mapped[int] = mapped_column(primary_key=True)
    job: Mapped[int]
    folder: Mapped[str] = mapped_column(LongText())
    files: Mapped[int]
    changed: Mapped[int]
    failed: Mapped[int]
    started: Mapped[datetime] = mapped_column(UtcMoment())
    ended: Mapped[datetime] = mapped_column(UtcMoment())
    account: Mapped[str | None] = mapped_column(ShortText(ACCOUNT_MOST))
