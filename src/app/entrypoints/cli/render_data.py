"""Human output of `export <object>`: every list as a CSV file (DAT-06), and a list's footer."""

from collections.abc import Callable

# Any (QUA-02): a footer reads the list of any result by its name.
from typing import Any

from app.modules.transfer import ExportReport
from app.platform.i18n import Translator


def render_list_export(report: ExportReport, t: Translator) -> list[str]:
    """`export <object>`: how many rows; the file itself goes to stdout (cli/run.py)."""
    key = "export.planned" if report.file is None else "export.written"
    return [t.text(key, rows=report.rows, list=report.list, file=report.file or "")]


def counted(key: str, items: str) -> Callable[[Any, Translator], str | None]:
    """A footer that counts the entries of a list result: `3 job(s)`; none for an empty list."""

    def footer(result: Any, t: Translator) -> str | None:
        count = len(getattr(result, items))
        return t.text(key, count=count) if count else None

    return footer
