"""Human output of the schedule commands (DAT-16)."""

from app.entrypoints.cli.units import time_text
from app.modules.schedules import ScheduleList, ScheduleReport, ScheduleSummary
from app.platform.i18n import Translator


def render_schedule_list(schedules: ScheduleList, t: Translator) -> list[str]:
    """`dir schedule`: one line per schedule, with its next time and its last run.

    Args:
        schedules: The result of `dir schedule`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not schedules.schedules:
        return [t.text("schedules.none")]
    width = max(len(s.name) for s in schedules.schedules)
    return [f"{s.name.ljust(width)}  {_line(s, t)}" for s in schedules.schedules]


def render_schedule(report: ScheduleReport, t: Translator, action: str) -> list[str]:
    """`new`, `edit`, `del` and `run schedule`: what was done, or would be, and the preview.

    Args:
        report: The result.
        t: The texts.
        action: `created`, `changed`, `deleted` or `queued`.

    Returns:
        The lines for stdout.
    """
    schedule = report.schedule
    if action == "queued":
        lines = [t.text("schedules.queued", schedule=schedule.name, job=report.job)]
    else:
        key = action if report.changed else f"would_{action}"
        lines = [t.text(f"schedules.{key}", schedule=schedule.name)]
    lines.append(f"  {_line(schedule, t)}")
    if report.preview:
        lines.append(t.text("schedules.preview"))
        lines += [f"  {line}" for line in report.preview]
    return lines


def _line(schedule: ScheduleSummary, t: Translator) -> str:
    """The time, the command, the next time and the last run of a schedule."""
    parts = [f"{schedule.when:<15}", schedule.line]
    if schedule.next_run is None:
        parts.append(t.text("schedules.off"))
    else:
        parts.append(t.text("schedules.next", time=time_text(schedule.next_run)))
    last = schedule.last_run
    if last is not None:
        state = t.text(f"jobs.state.{last.state}")
        parts.append(t.text("schedules.last", job=last.job, state=state))
    return "  ".join(parts)
