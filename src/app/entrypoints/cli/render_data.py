"""Human output of `export <object>`: every list as a CSV file (DAT-06)."""

from app.modules.transfer import ExportReport
from app.platform.i18n import Translator


def render_list_export(report: ExportReport, t: Translator) -> list[str]:
    """`export <object>`: how many rows; the file itself goes to stdout (cli/run.py)."""
    key = "export.planned" if report.file is None else "export.written"
    return [t.text(key, rows=report.rows, list=report.list, file=report.file or "")]
