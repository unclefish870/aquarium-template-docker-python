"""The schedules' view of the catalog and of the queue (DAT-16).

A schedule's command is a command line: it is read with the CLI's parser against the
catalog, so that a schedule takes exactly what the CLI takes. Its runs are jobs of the one queue,
with the time limit of their command and the schedule's name.
"""

import argparse
import shlex
from collections.abc import Callable
from typing import Protocol

from app.catalog.model import Kind
from app.entrypoints.application import Application, call_command
from app.entrypoints.cli.parser import UsageError, build_parser, global_options
from app.entrypoints.cli.render import RENDERERS
from app.kernel.errors import InvocationError
from app.kernel.requester import Requester
from app.modules.jobs import JobStore, QueueStore, SubmitJob
from app.modules.schedules import LastRun, Planned
from app.platform.audit import Way


class CatalogLines:
    """Reads a schedule's command line like the CLI, and shows its dry run.

    Args:
        app: The wired program, once it is built.
    """

    def __init__(self, app: Callable[[], Application]) -> None:
        self._app = app

    def parse(self, line: str) -> Planned:
        """The command and arguments of the line.

        Raises:
            InvocationError: The line does not fit the catalog, sets options of the program, or
                names a command no schedule may run (exit code 2).
        """
        app = self._app()
        try:
            words = shlex.split(line)
            namespace = build_parser(app.program.name, app.commands).parse_args(words)
        except (ValueError, UsageError, argparse.ArgumentError) as error:
            detail = str(error)
            raise InvocationError(
                "schedule_command_invalid", command=line, detail=detail
            ) from error
        options = global_options(namespace)
        if any((options.json, options.yes, options.dry_run, options.verbose, options.quiet)):
            raise InvocationError("schedule_command_options", command=line)
        command = app.command(namespace.verb, getattr(namespace, "object", None))
        if command is None:
            raise InvocationError("schedule_command_invalid", command=line, detail="")
        if not command.schedulable:
            raise InvocationError("schedule_not_schedulable", command=command.name)
        arguments = {
            a.parameter: getattr(namespace, a.parameter)
            for a in command.arguments
            if a.kind not in {Kind.SECRET, Kind.REST}
        }
        return Planned(
            shlex.join(words),
            command.key,
            {name: _plain(value) for name, value in arguments.items()},
            deletes_data=command.deletes_data,
        )

    def preview(self, planned: Planned) -> tuple[str, ...]:
        """The command's dry run, in the CLI's words."""
        app = self._app()
        command = app.command_by_key(planned.command)
        if not command.dry_run:
            return ()
        arguments = {**planned.arguments, "dry_run": True}
        result = call_command(app, command.key, kwargs=arguments, way=Way.SCHEDULE)
        return tuple(RENDERERS[command.key](result, app.translator))


def _plain(value: object) -> str | int | bool | None:
    """A value a schedule stores as JSON: a path as text."""
    return value if value is None or isinstance(value, bool | int | str) else str(value)


class _Queue(QueueStore, JobStore, Protocol):
    """The queue with its job table: one store serves both."""


class QueueRuns:
    """Queues a schedule's runs and reads their jobs.

    Args:
        submit: Queues a command (`SubmitJob`).
        queue: The queue, which keeps each job's outcome.
        app: The wired program, once it is built, for the commands' time limits.
    """

    def __init__(self, submit: SubmitJob, queue: _Queue, app: Callable[[], Application]) -> None:
        self._submit = submit
        self._queue = queue
        self._app = app

    def submit(self, schedule: str, planned: Planned, *, actor: str | None, way: str) -> int:
        """Queues one run; an identical run of the same share that still waits takes it."""
        command = self._app().command_by_key(planned.command)
        limit = None if command.time_limit is None else command.time_limit * 60
        return self._submit(
            planned.command,
            planned.arguments,
            actor=actor,
            way=way,
            time_limit=limit,
            schedule=schedule,
        )

    def newest(self, schedule: str) -> LastRun | None:
        """The schedule's newest job, `None` if it has none."""
        found = self._queue.jobs(None, 1, schedule=schedule)
        return self.last(found[0].id) if found else None

    def last(self, job: int) -> LastRun | None:
        """The run's job, `None` if it no longer exists."""
        found = self._queue.get(job)
        if found is None or found.created is None:
            return None
        failure = found.error
        return LastRun(
            job,
            found.state.value,
            found.created,
            found.exit_code,
            None if failure is None else failure.key,
            None if failure is None else failure.error_id,
        )


class AccountOwners:
    """Who a schedule's owner is now, from the accounts.

    Args:
        get: The account with what its role grants now; `None` if it no longer exists.
    """

    def __init__(self, get: Callable[[str], Requester | None]) -> None:
        self._get = get

    def requester(self, account: str) -> Requester | None:
        """The account with what its role grants now; `None` if it no longer exists."""
        return self._get(account)
