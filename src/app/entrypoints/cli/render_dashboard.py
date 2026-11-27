"""Human output of the layout commands (block `dashboard`)."""

from app.modules.dashboard import LayoutReport
from app.platform.i18n import Translator


def render_layout(report: LayoutReport, t: Translator) -> list[str]:
    """`type layout`, `edit layout`, `del layout`: each dashboard with its tiles' places.

    A place reads `jobs 0,0 6x2`: the tile, its column and row, its width and height.

    Args:
        report: The result.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    lines = [t.text("dashboard.layouts", user=report.account, version=report.version)]
    if not report.dashboards:
        lines.append("  " + t.text("dashboard.none"))
    for dashboard in report.dashboards:
        lines.append(f"  {dashboard.name}")
        lines += [f"    {p.id} {p.x},{p.y} {p.w}x{p.h}" for p in dashboard.places]
    if report.changed:
        lines.append(t.text("dashboard.changed"))
    return lines
