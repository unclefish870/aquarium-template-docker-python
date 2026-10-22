"""Human output of `undo job` (building block `data-protection`)."""

from app.modules.protection import UndoReport
from app.platform.i18n import Translator


def render_undo(report: UndoReport, t: Translator) -> list[str]:
    """`undo job`: every file restored or removed, or what would be.

    Args:
        report: The result of `undo job`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not (report.restored or report.removed or report.skipped):
        return [t.text("undo.nothing", job=report.job)]
    kind = "" if report.undone else "would_"
    return (
        [t.text(f"undo.{kind}restore", path=path) for path in report.restored]
        + [t.text(f"undo.{kind}remove", path=path) for path in report.removed]
        + [t.text(f"undo.{kind}skip", path=path) for path in report.skipped]
    )
