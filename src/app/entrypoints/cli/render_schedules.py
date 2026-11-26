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
    """`new`, `edit`, `hold`, `unhold`, `del` and `run schedule`: what was done, or would be.

    Args:
        report: The result.
        t: The texts.
        action: `created`, `changed`, `held`, `unheld`, `deleted` or `queued`.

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


def timing_text(schedule: ScheduleSummary, t: Translator) -> str:
    """When a schedule runs, in words, as the Vue app says it too (DAT-16)."""
    timing = schedule.timing
    time = f"{timing.hour or 0:02d}:{timing.minute or 0:02d}"
    weekday = t.text(f"schedules.weekday.{timing.weekday}") if timing.weekday is not None else ""
    key: str = timing.every
    if key in {"minutes", "hours"} and timing.count == 1:
        key = key.removesuffix("s")
    return t.text(
        f"schedules.timing.{key}",
        count=timing.count or 0,
        minute=timing.minute or 0,
        time=time,
        weekday=weekday,
        day=timing.day or 0,
        cron=schedule.when,
    )


def _line(schedule: ScheduleSummary, t: Translator) -> str:
    """The time, the command, the next time or `held`, and the last run of a schedule."""
    parts = [timing_text(schedule, t), schedule.line]
    if schedule.held:
        parts.append(t.text("schedules.state_held"))
    elif schedule.next_run is not None:
        parts.append(t.text("schedules.next", time=time_text(schedule.next_run)))
    last = schedule.last_run
    if last is not None:
        state = t.text(f"jobs.state.{last.state}")
        parts.append(t.text("schedules.last", job=last.job, state=state))
    return "  ".join(parts)
