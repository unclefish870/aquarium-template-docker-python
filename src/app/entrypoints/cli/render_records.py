"""Human output of what the program recorded about itself: the audit log and the metrics."""

from app.entrypoints.cli.units import time_text
from app.modules.system import AuditList, AuditRecord, MetricList, MetricSeries
from app.platform.i18n import Translator


def render_audit_list(audit: AuditList, t: Translator) -> list[str]:
    """`dir audit`: one line per entry, then each changed value, before and after.

    Args:
        audit: The result of `dir audit`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not audit.entries:
        return [t.text("audit.none")]
    lines: list[str] = []
    for entry in audit.entries:
        lines.append(_entry_line(entry, t))
        lines += [
            "    "
            + t.text(
                "audit.change",
                subject=change.subject,
                before=t.text("audit.nothing") if change.before is None else change.before,
                after=t.text("audit.nothing") if change.after is None else change.after,
            )
            for change in entry.changes
        ]
    return lines


def render_metric_list(metrics: MetricList, t: Translator) -> list[str]:
    """`dir metric`: one line per series, with its count, average and largest value.

    Args:
        metrics: The result of `dir metric`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not metrics.series:
        return [t.text("metrics.none")]
    return [_series_line(series, t) for series in metrics.series]


def command_words(key: str) -> str:
    """A command key in the words of the command line, for example `del_user` → `del user`."""
    return key.replace("_", " ", 1)


def _entry_line(entry: AuditRecord, t: Translator) -> str:
    who = entry.actor or t.text("audit.terminal")
    if entry.access is not None:  # an access from outside, beside its user (LOG-14)
        who = f"{who} ({entry.access})"
    result = (
        t.text("audit.ok")
        if entry.exit_code == 0
        else t.text("audit.failed", code=entry.exit_code, error=entry.error or "")
    )
    arguments = " ".join(
        f"{name}={value}" for name, value in entry.arguments.items() if value not in {None, False}
    )
    words = f"{command_words(entry.command)} {arguments}".rstrip()
    return f"{time_text(entry.at)}  {who}  {entry.way}  {words}  {result}"


def _series_line(series: MetricSeries, t: Translator) -> str:
    labels = " ".join(f"{name}={value}" for name, value in series.labels.items())
    score = series.name == "web_vital" and series.labels.get("name") == "CLS"
    average = series.total / series.count if series.count else 0.0
    return t.text(
        "metrics.line",
        name=series.name,
        labels=labels,
        count=series.count,
        average=_value(average, score=score),
        largest=_value(series.largest, score=score),
    )


def _value(value: float, *, score: bool) -> str:
    """Milliseconds with their unit; a layout shift score as it is."""
    return f"{value:.3f}" if score else f"{value:.1f} ms"
