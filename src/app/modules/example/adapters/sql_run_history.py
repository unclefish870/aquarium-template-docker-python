"""Adapter: the kept runs of `run checksum` in the external database, through SQLAlchemy (DAT-13).

The reference for an adapter of the relational database gateway: every method is one unit of work in
`transaction()`, which commits at its end and rolls back on an error. SQLAlchemy and the models
are imported inside the methods, so that a program without an external database never loads
them. Without one, `record` keeps nothing and the job goes on as before; `page` fails with
`external_db_missing`, which tells the administrator what is missing.
"""

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from app.modules.example.domain.checksum_run import ChecksumRun
from app.platform.gateways.relational_gateway.connection import ExternalDatabase

if TYPE_CHECKING:
    from app.modules.example.adapters.sql_models import ChecksumRunRow

# SQLAlchemy is imported inside the methods, only once there is a database.
# ruff: noqa: PLC0415


class SqlRunHistory:
    """The runs in the table `checksum_run`.

    Args:
        database: The program's own external database.
    """

    def __init__(self, database: ExternalDatabase) -> None:
        self._database = database

    def record(self, run: ChecksumRun) -> ChecksumRun:
        """Keeps a run; without an external database nothing, and the run is returned as given."""
        if not self._database.configured:
            return run
        from app.modules.example.adapters.sql_models import ChecksumRunRow

        with self._database.transaction() as session:
            row = ChecksumRunRow(
                job=run.job,
                folder=run.folder,
                files=run.files,
                changed=run.changed,
                failed=run.failed,
                started=run.started.astimezone(UTC),
                ended=run.ended.astimezone(UTC),
                account=run.account,
            )
            session.add(row)
            session.flush()  # the database gives the number
            return _run(row)

    def page(self, limit: int | None, before: int | None = None) -> tuple[ChecksumRun, ...]:
        """The runs, newest first, those older than `before` only, at most `limit`."""
        from sqlalchemy import select

        from app.modules.example.adapters.sql_models import ChecksumRunRow

        query = select(ChecksumRunRow).order_by(ChecksumRunRow.id.desc())
        if before is not None:
            query = query.where(ChecksumRunRow.id < before)
        if limit is not None:
            query = query.limit(limit)
        with self._database.transaction() as session:
            return tuple(map(_run, session.scalars(query)))

    def forget_account(self, account: str) -> int:
        """Clears `account` on every kept run of a deleted account; 0 without a database."""
        if not self._database.configured:
            return 0
        from sqlalchemy import update

        from app.modules.example.adapters.sql_models import ChecksumRunRow

        statement = (
            update(ChecksumRunRow).where(ChecksumRunRow.account == account).values(account=None)
        )
        with self._database.transaction() as session:
            result = session.execute(statement)
            return int(getattr(result, "rowcount", 0) or 0)


def _run(row: ChecksumRunRow) -> ChecksumRun:
    return ChecksumRun(
        id=row.id,
        job=row.job,
        folder=row.folder,
        files=row.files,
        changed=row.changed,
        failed=row.failed,
        started=_utc(row.started),
        ended=_utc(row.ended),
        account=row.account,
    )


def _utc(moment: datetime) -> datetime:
    """SQLite gives a time back without its zone, PostgreSQL in the session's zone; both UTC."""
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)
