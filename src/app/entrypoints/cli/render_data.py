"""Human output of `dump` (building block `program-db`)."""

from app.modules.system import DumpReport
from app.platform.i18n import Translator


def render_dump(report: DumpReport, t: Translator) -> list[str]:
    """`dump`: the folder, then one line per CSV file with its row count.

    Args:
        report: The result of `dump`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not report.tables:
        return [t.text("dump.nothing", folder=report.folder)]
    key = "dump.written" if report.written else "dump.planned"
    lines = [t.text(key, folder=report.folder)]
    lines += [
        "  " + t.text("dump.table", file=table.file.relative_to(report.folder), rows=table.rows)
        for table in report.tables
    ]
    return lines
