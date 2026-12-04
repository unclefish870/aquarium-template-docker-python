"""Use cases `dir`, `new`, `edit`, `hold`, `unhold`, `del` and `run schedule` (DAT-16).

An account schedules only commands it may run itself, and changes only its own schedules;
administrators and the terminal change every schedule. A schedule of a command that deletes
data shows that command's dry run first: the dry run of `new` and `edit schedule` carries it,
and the CLI and the API ask before they store.
"""

import logging
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta

from app.kernel.errors import InvocationError, NotAllowedError
from app.kernel.events import Event
from app.kernel.paging import cut, position
from app.kernel.requester import Requester
from app.modules.schedules.application.ports.command_lines import CommandLines, Planned
from app.modules.schedules.application.ports.cron import Cron
from app.modules.schedules.application.ports.runs import Runs
from app.modules.schedules.application.ports.schedule_store import ScheduleStore
from app.modules.schedules.domain.schedule import (
    UPCOMING_DAYS,
    UPCOMING_MOST,
    Schedule,
    ScheduleList,
    ScheduleNotFoundError,
    ScheduleReport,
    ScheduleSummary,
    timing,
)

logger = logging.getLogger(__name__)

_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


class ListSchedules:
    """`dir schedule`: every schedule by name, with its next times and its last run.

    Args:
        store: The schedules.
        runs: The jobs of their runs.
        cron: Finds the times after the next.
        now: The current time, with time zone.
    """

    def __init__(
        self, store: ScheduleStore, runs: Runs, cron: Cron, now: Callable[[], datetime]
    ) -> None:
        self._store = store
        self._runs = runs
        self._cron = cron
        self._now = now

    def __call__(self, *, limit: int | None = None, after: str | None = None) -> ScheduleList:
        """Runs `dir schedule`."""
        start = position(after, str)
        found = self._store.page(
            None if limit is None else limit + 1, None if start is None else str(start[0])
        )
        page, following = cut(found, limit, lambda schedule: (schedule.name,))
        schedules = tuple(replace(summary(s, self._runs), upcoming=self._upcoming(s)) for s in page)
        return ScheduleList(schedules, following)

    def _upcoming(self, schedule: Schedule) -> tuple[datetime, ...]:
        if schedule.held or schedule.due is None:
            return ()
        until = self._now() + timedelta(days=UPCOMING_DAYS)
        found = [schedule.due]
        while len(found) < UPCOMING_MOST:
            following = self._cron.next_after(schedule.when, found[-1])
            if following > until:
                break
            found.append(following)
        return tuple(at for at in found if at <= until)


class CreateSchedule:
    """`new schedule <name> <when> <command>`; it runs from its next time on.

    Args:
        store: The schedules.
        cron: Reads the time.
        lines: Reads the command line.
        runs: The jobs of the runs.
        now: The current time, with time zone.
    """

    def __init__(
        self,
        store: ScheduleStore,
        cron: Cron,
        lines: CommandLines,
        runs: Runs,
        now: Callable[[], datetime],
    ) -> None:
        self._store = store
        self._cron = cron
        self._lines = lines
        self._runs = runs
        self._now = now

    def __call__(
        self,
        name: str,
        when: str,
        command: str,
        *,
        requester: Requester,
        dry_run: bool = False,
    ) -> ScheduleReport:
        """Runs `new schedule`.

        Raises:
            InvocationError: The name, the time or the command line is not valid (exit code 2).
            NotAllowedError: The account may not run the command itself.
            ScheduleExistsError: The name is taken.
        """
        if not _NAME.fullmatch(name):
            raise InvocationError("schedule_name_invalid", name=name)
        cron = self._cron.normalize(when)
        planned = self._lines.parse(command)
        _may_run(planned, requester)
        due = self._cron.next_after(cron, self._now())
        schedule = Schedule(
            name, cron, planned.line, planned.command, dict(planned.arguments),
            requester.account, held=False, due=due,
        )  # fmt: skip
        if dry_run:
            preview = self._lines.preview(planned) if planned.deletes_data else ()
            return ScheduleReport(summary(schedule, self._runs), preview=preview)
        stored = self._store.add(schedule)
        logger.info(Event.SCHEDULE_CHANGED, extra={"schedule": name, "change": "new"})
        return ScheduleReport(summary(stored, self._runs), changed=True)


class ChangeSchedule:
    """`edit schedule <name> [--when] [--command]`, with the version read.

    Args:
        store: The schedules.
        cron: Reads the time.
        lines: Reads the command line.
        runs: The jobs of the runs.
        now: The current time, with time zone.
    """

    def __init__(
        self,
        store: ScheduleStore,
        cron: Cron,
        lines: CommandLines,
        runs: Runs,
        now: Callable[[], datetime],
    ) -> None:
        self._store = store
        self._cron = cron
        self._lines = lines
        self._runs = runs
        self._now = now

    def __call__(  # noqa: PLR0913 - one value per argument of the command
        self,
        name: str,
        *,
        requester: Requester,
        when: str | None = None,
        command: str | None = None,
        version: int | None = None,
        dry_run: bool = False,
    ) -> ScheduleReport:
        """Runs `edit schedule`; the owner stays who made the schedule.

        Raises:
            ScheduleNotFoundError: There is none of this name.
            NotAllowedError: It belongs to another account, or the account may not run the new
                command itself.
            ChangedMeanwhileError: It changed since the caller read `version`.
        """
        current = _existing(self._store, name)
        _may_change(current, requester)
        cron = current.when if when is None else self._cron.normalize(when)
        planned = Planned(current.line, current.command, current.arguments)
        if command is not None:
            planned = self._lines.parse(command)
            _may_run(planned, requester)
        due = current.due
        if cron != current.when and not current.held:
            due = self._cron.next_after(cron, self._now())
        changed = replace(
            current, when=cron, line=planned.line, command=planned.command,
            arguments=dict(planned.arguments), due=due,
        )  # fmt: skip
        if dry_run:
            preview = self._lines.preview(planned) if planned.deletes_data else ()
            return ScheduleReport(summary(changed, self._runs), preview=preview)
        stored = self._store.replace(changed, version=version)
        logger.info(Event.SCHEDULE_CHANGED, extra={"schedule": name, "change": "edit"})
        before = summary(current, self._runs)
        return ScheduleReport(summary(stored, self._runs), changed=True, before=before)


class HoldSchedule:
    """`hold schedule <name>` and `unhold schedule <name>`, with the version read.

    A held schedule keeps its time and command line, and the clock does not run it; `run
    schedule` still runs it once. Unheld, it runs from its next time after now on: the times it
    missed while held are not made up.

    Args:
        store: The schedules.
        cron: Finds the next time.
        runs: The jobs of the runs.
        now: The current time, with time zone.
        held: `True` for `hold schedule`, `False` for `unhold schedule`.
    """

    def __init__(
        self,
        store: ScheduleStore,
        cron: Cron,
        runs: Runs,
        now: Callable[[], datetime],
        *,
        held: bool,
    ) -> None:
        self._store = store
        self._cron = cron
        self._runs = runs
        self._now = now
        self._held = held

    def __call__(
        self,
        name: str,
        *,
        requester: Requester,
        version: int | None = None,
        dry_run: bool = False,
    ) -> ScheduleReport:
        """Runs `hold schedule` or `unhold schedule`; one already in that state stays as it is.

        Raises:
            ScheduleNotFoundError: There is none of this name.
            NotAllowedError: It belongs to another account.
            ChangedMeanwhileError: It changed since the caller read `version`.
        """
        current = _existing(self._store, name)
        _may_change(current, requester)
        due = current.due
        if self._held != current.held:
            due = None if self._held else self._cron.next_after(current.when, self._now())
        changed = replace(current, held=self._held, due=due)
        if dry_run:
            return ScheduleReport(summary(changed, self._runs))
        stored = self._store.replace(changed, version=version)
        change = "hold" if self._held else "unhold"
        logger.info(Event.SCHEDULE_CHANGED, extra={"schedule": name, "change": change})
        before = summary(current, self._runs)
        return ScheduleReport(summary(stored, self._runs), changed=True, before=before)


class DeleteSchedule:
    """`del schedule <name>`, with the version read.

    Args:
        store: The schedules.
        runs: The jobs of the runs; the jobs stay.
    """

    def __init__(self, store: ScheduleStore, runs: Runs) -> None:
        self._store = store
        self._runs = runs

    def __call__(
        self,
        name: str,
        *,
        requester: Requester,
        version: int | None = None,
        dry_run: bool = False,
    ) -> ScheduleReport:
        """Runs `del schedule`.

        Raises:
            ScheduleNotFoundError: There is none of this name.
            NotAllowedError: It belongs to another account.
            ChangedMeanwhileError: It changed since the caller read `version`.
        """
        current = _existing(self._store, name)
        _may_change(current, requester)
        if dry_run:
            return ScheduleReport(summary(current, self._runs))
        self._store.remove(name, version=version)
        logger.info(Event.SCHEDULE_CHANGED, extra={"schedule": name, "change": "del"})
        return ScheduleReport(summary(current, self._runs), changed=True, removed=True)


class RunSchedule:
    """`run schedule <name>`: one run now, for the account that asks, as interactive work.

    Args:
        store: The schedules.
        lines: Reads the command line again, against the catalog of this version.
        runs: Queues the run.
    """

    def __init__(self, store: ScheduleStore, lines: CommandLines, runs: Runs) -> None:
        self._store = store
        self._lines = lines
        self._runs = runs

    def __call__(self, name: str, *, requester: Requester, dry_run: bool = False) -> ScheduleReport:
        """Runs `run schedule`; the dry run shows the schedule and its command's dry run.

        Raises:
            ScheduleNotFoundError: There is none of this name.
            NotAllowedError: It belongs to another account, or the account may not run its
                command.
        """
        current = _existing(self._store, name)
        _may_change(current, requester)
        planned = self._lines.parse(current.line)
        _may_run(planned, requester)
        if dry_run:
            preview = self._lines.preview(planned) if planned.deletes_data else ()
            return ScheduleReport(summary(current, self._runs), preview=preview)
        way = _way(requester)
        job = self._runs.submit(name, planned, actor=requester.account, way=way)
        self._store.ran(name, job)
        logger.info(Event.SCHEDULE_QUEUED, extra={"schedule": name, "job": job, "manual": True})
        found = self._store.get(name) or current
        return ScheduleReport(summary(found, self._runs), changed=True, job=job)


def summary(schedule: Schedule, runs: Runs) -> ScheduleSummary:
    """A schedule as the commands show it, with its last run."""
    last = None if schedule.last_job is None else runs.last(schedule.last_job)
    return ScheduleSummary(
        schedule.name, schedule.when, timing(schedule.when), schedule.line, schedule.owner,
        schedule.held, schedule.version, None if schedule.held else schedule.due, last,
        preset=schedule.preset,
    )  # fmt: skip


def _existing(store: ScheduleStore, name: str) -> Schedule:
    found = store.get(name)
    if found is None:
        raise ScheduleNotFoundError("schedule_not_found", schedule=name)
    return found


def _way(requester: Requester) -> str:
    """How a manual run reached the program: an agent, an access, the terminal or the web."""
    if requester.agent:
        return "mcp"
    if requester.access is not None:
        return "api"
    return "cli" if requester.terminal else "web"


def _may_change(schedule: Schedule, requester: Requester) -> None:
    """Accounts change their own schedules; administrators and the terminal every one."""
    if not requester.admin and schedule.owner != requester.account:
        raise NotAllowedError("not_allowed")


def _may_run(planned: Planned, requester: Requester) -> None:
    """An account schedules only what its role lets it run itself (UI-04)."""
    if not requester.may(planned.command):
        raise NotAllowedError("command_not_granted", command=planned.line)
