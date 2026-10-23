"""Human output of `edit password` (building block `web-flask`)."""

from app.modules.access import PasswordReport
from app.platform.i18n import Translator


def render_password(report: PasswordReport, t: Translator) -> list[str]:
    """`edit password`: stored, or acceptable in a dry run.

    Args:
        report: The result of `edit password`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    return [t.text("access.saved" if report.changed else "access.acceptable")]
