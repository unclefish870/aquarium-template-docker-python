"""Human output of the job commands (building block `jobs`)."""

from app.entrypoints.cli.styled import Styled
from app.entrypoints.cli.units import time_text
from app.modules.jobs import (
    ApprovalRequest,
    Counts,
    ItemFailure,
    JobDetails,
    JobList,
    JobOutput,
    JobReport,
    JobState,
    JobSummary,
)
from app.platform.i18n import Translator


def render_job_list(jobs: JobList, t: Translator) -> list[str]:
    """`dir job`: one line per job.

    Args:
        jobs: The result of `dir job`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if not jobs.jobs:
        return [t.text("jobs.none")]
    width = max(len(str(job.id)) for job in jobs.jobs)
    return [
        f"{str(job.id).rjust(width)}  {time_text(job.created)}  {_what(job)}  "
        f"{t.text(f'jobs.state.{job.shown_state}')}"
        + (f"  {_counts(job.counts, t)}" if job.task is not None else "")
        for job in jobs.jobs
    ]


def render_job(details: JobDetails, t: Translator) -> list[str]:
    """`type job`: the job, its arguments and its failed items.

    Args:
        details: The result of `type job`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    job = details.job
    lines = [
        t.text("jobs.title", job=job.id, task=_what(job)),
        t.text("jobs.state_line", state=t.text(f"jobs.state.{job.shown_state}")),
        t.text("jobs.created", time=time_text(job.created)),
        t.text("jobs.updated", time=time_text(job.updated)),
    ]
    if job.task is not None:
        lines.append(_counts(job.counts, t))
    lines += _load(job, t)
    lines += _question(job, t)
    if details.arguments:
        lines.append(t.text("jobs.arguments"))
        lines += [f"  {name}: {value}" for name, value in sorted(details.arguments.items())]
    if details.failures:
        lines.append(t.text("jobs.failures"))
        lines += [f"  {line}" for line in _failure_lines(details.failures, t)]
    if details.error is not None:
        error = details.error
        message = t.text(f"error.{error.key}", **error.params)
        if error.error_id is not None:
            message += f" ({t.text('error.id', error_id=error.error_id)})"
        lines.append(t.text("jobs.error", message=message))
    if details.attempts:
        lines.append(t.text("jobs.attempts"))
        for attempt in details.attempts:
            failure = attempt.failure
            message = t.text(f"error.{failure.key}", **failure.params)
            if failure.error_id is not None:
                message += f" ({t.text('error.id', error_id=failure.error_id)})"
            lines.append(
                "  "
                + t.text(
                    "jobs.attempt",
                    attempt=attempt.attempt,
                    time=time_text(attempt.ended),
                    message=message,
                )
            )
    if details.output is not None:
        lines += _output_lines(details.output, t)
    return lines


def _output_lines(output: JobOutput, t: Translator) -> list[str]:
    """What the job's process wrote, as far as it is kept; control characters are escaped later."""
    lines = [t.text("jobs.output")]
    if output.removed:
        return [*lines, "  " + t.text("jobs.output_removed")]
    if output.dropped:
        lines.append("  " + t.text("jobs.output_dropped", count=output.dropped))
    if not output.lines:
        return [*lines, "  " + t.text("jobs.output_none")]
    return lines + [f"  {line.text}" for line in output.lines]


def question_text(approval: ApprovalRequest, t: Translator) -> str:
    """The question of a job that waits for a person's approval, with its values (DAT-10)."""
    return t.text(f"approval.{approval.question}", **approval.params)


def render_approval(job: int, approval: ApprovalRequest, t: Translator) -> list[str]:
    """How long the job's question waits, and the commands that answer it.

    Args:
        job: The job that waits.
        approval: Its question.
        t: The texts.

    Returns:
        The lines below the question.
    """
    approve = "jobs.approve_input" if approval.needs_input else "jobs.approve"
    return [
        t.text("jobs.waits_until", time=time_text(approval.expires)),
        "  " + t.text(approve, job=job, request=approval.id),
        "  " + t.text("jobs.reject", job=job),
    ]


def _question(job: JobSummary, t: Translator) -> list[str]:
    if job.approval is None:
        return []
    return [question_text(job.approval, t), *render_approval(job.id, job.approval, t)]


def render_approved(job: JobSummary, t: Translator) -> list[str]:
    """`approve job`: the job is in the queue again, or ended already when no `serve` runs.

    A dry run shows the question, and so does a job that asked again, for example since the input
    was wrong.
    """
    if job.approval is not None:
        return _question(job, t)
    if job.state in {JobState.QUEUED, JobState.RUNNING}:  # the worker process may be quicker
        return [t.text("jobs.approved", job=job.id)]
    return [t.text(f"cli.job_{job.state}", job=job.id)]


def render_rejected(job: JobSummary, t: Translator) -> list[str]:
    """`reject job`: the job is stopped; its question in a dry run."""
    if job.approval is not None:
        return [question_text(job.approval, t)]
    return [t.text("jobs.rejected", job=job.id)]


def render_stop(job: JobSummary, t: Translator) -> list[str]:
    """`stop job`: what happens next.

    Args:
        job: The result of `stop job`.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    return [t.text(f"jobs.stop.{job.shown_state}", job=job.id)]


def render_job_report(report: JobReport, t: Translator) -> list[str]:
    """`run`, `cont job`, `retry job`: counts, failed items and how to go on.

    Args:
        report: The result.
        t: The texts.

    Returns:
        The lines for stdout.
    """
    if report.job is None:
        lines = [t.text("jobs.preview", task=report.task), _counts(report.counts, t)]
        lines += [f"  {item}" for item in report.changes]
        more = report.counts.done - len(report.changes)
        if more > 0:
            lines.append("  " + t.text("jobs.more", count=more))
    else:
        state = t.text(f"jobs.state.{report.state}")
        lines = [t.text("jobs.report", job=report.job, task=report.task, state=state)]
        lines.append(_counts(report.counts, t))
    lines += _failure_lines(report.failures, t)
    if report.job is not None:
        lines += _next_steps(report, t)
    lines += [t.text("jobs.hint_interrupted", job=job) for job in report.interrupted]
    return lines


def _next_steps(report: JobReport, t: Translator) -> list[str]:
    """After a job that did not go through: `cont`, `retry` and `undo` as hint lines (CLI-12)."""
    steps = []
    if report.counts.pending:
        steps.append("jobs.hint_cont")
    if report.counts.failed:
        steps.append("jobs.hint_retry")
    if steps and report.counts.done:  # something changed already, which can be taken back
        steps.append("jobs.hint_undo")
    prefix = t.text("cli.hint_prefix")
    return [Styled(("dim", prefix), " ", t.text(step, job=report.job)) for step in steps]


def _what(job: JobSummary) -> str:
    """The task of an item job, else the command, for example `backup` or `dir job`."""
    return job.task or job.command.replace("_", " ", 1)


def _load(job: JobSummary, t: Translator) -> list[str]:
    """What the job uses now while it runs, or used on average and at the peak once it ended."""
    if job.cpu is None or job.memory is None:
        return []
    load = "jobs.load_now" if job.state is JobState.RUNNING else "jobs.load_ended"
    return [t.text(load, cpu=f"{job.cpu:.0f}", memory=f"{job.memory / 1e6:.1f}")]


def _counts(counts: Counts, t: Translator) -> str:
    return t.text(
        "jobs.counts",
        done=counts.done,
        skipped=counts.skipped,
        failed=counts.failed,
        pending=counts.pending,
    )


def _failure_lines(failures: tuple[ItemFailure, ...], t: Translator) -> list[str]:
    return [
        t.text(
            "jobs.failure",
            item=failure.item,
            message=t.text(f"error.{failure.error}", **failure.params, error_id=failure.error_id),
        )
        for failure in failures
    ]
