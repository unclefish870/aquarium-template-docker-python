"""Human output of `migrate external` (building block `external-db`)."""

from app.modules.system import ExternalMigrationReport
from app.platform.i18n import Translator


def render_migrate_external(report: ExternalMigrationReport, t: Translator) -> list[str]:
    """`migrate external`: the database, then one line per revision, oldest first.

    Args:
        report: The result of `migrate external`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not report.revisions:
        return [t.text("migrate_external.current", database=report.database)]
    key = "migrate_external.applied" if report.applied else "migrate_external.planned"
    lines = [t.text(key, database=report.database)]
    lines += [
        "  " + t.text("migrate_external.revision", revision=step.revision, message=step.message)
        for step in report.revisions
    ]
    return lines
