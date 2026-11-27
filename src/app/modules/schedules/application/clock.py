"""The clock loop of the worker process: queues what is due, every 30 seconds (DAT-16).

- A due schedule whose last run still waits or runs is skipped and logged; it never overlaps
  itself.
- Times missed while the program was down run once: the next time is counted from now.
- Before it queues, the clock reads the command line again against the catalog of this version
  and checks that the owner may still run it; otherwise it logs why and runs nothing. A schedule
  whose owner no longer exists is held: a deleted user name never comes back (DAT-03).
- A due schedule that fails, also with an error nobody expected, is logged with its name and
  moves on to its next time; it never keeps the other schedules from running.
- A run queued just before the process ended, before its schedule recorded it, is recorded on
  the next round instead of being queued a second time.
- When a run ended badly, the clock reports it once (`schedule_failed`), which notifies when
  `notifications.events` names it (UI-16).
"""

import logging
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext, suppress
from dataclasses import replace
from datetime import datetime

from app.kernel.errors import AppError
from app.kernel.events import Event
from app.kernel.threads import unit
from app.modules.schedules.application.ports.command_lines import CommandLines, Planned
from app.modules.schedules.application.ports.cron import Cron
from app.modules.schedules.application.ports.owners import Owners
from app.modules.schedules.application.ports.runs import Runs
from app.modules.schedules.application.ports.schedule_store import ScheduleStore
from app.modules.schedules.domain.schedule import WAY, LastRun, Schedule

logger = logging.getLogger(__name__)

TICK_SECONDS = 30.0
# The states of a job that ran to its end, and those of them that count as failed.
_ENDED = frozenset({"finished", "failed", "stopped", "interrupted"})
_FAILED = frozenset({"failed", "interrupted"})
_OWNER_MISSING = "schedule_owner_missing"


class ScheduleClock:
    """Queues the runs of due schedules and reports runs that failed.

    Args:
        store: The schedules.
        cron: Finds the next time.
        lines: Reads the command lines.
        runs: Queues the runs and reads their jobs.
        owners: Who the owners are now.
        now: The current time, with time zone.
        clock: Monotonic seconds, for the loop.
        paused: Tells whether a restore runs; meanwhile the loop leaves the database alone
            (BAK-04).
        announce: Announces the queuing of a run for the length of a block, as every call of
            the program is announced to its steward (DAT-11).
    """

    def __init__(  # noqa: PLR0913 - the ports it needs
        self,
        store: ScheduleStore,
        cron: Cron,
        lines: CommandLines,
        runs: Runs,
        *,
        owners: Owners,
        now: Callable[[], datetime],
        clock: Callable[[], float] = time.monotonic,
        paused: Callable[[], bool] = lambda: False,
        announce: Callable[[str], AbstractContextManager[object]] = lambda _what: nullcontext(),
    ) -> None:
        self._store = store
        self._cron = cron
        self._lines = lines
        self._runs = runs
        self._owners = owners
        self._now = now
        self._clock = clock
        self._paused = paused
        self._announce = announce

    def run(self, stop: threading.Event, tick: float = TICK_SECONDS) -> None:
        """Ticks until `stop` is set; meant for a thread of the worker process."""
        while not stop.is_set():
            unit()
            started = self._clock()
            try:
                if not self._paused():
                    self.tick()
            except Exception:
                logger.exception(Event.SCHEDULE_REFUSED, extra={"schedule": "", "reason": "clock"})
            stop.wait(max(0.0, tick - (self._clock() - started)))

    def tick(self) -> tuple[int, ...]:
        """One round: queues what is due and reports what failed; returns the jobs queued."""
        now = self._now()
        queued = []
        for schedule in self._store.due(now):
            try:
                job = self._due(schedule, now)
            except Exception:
                logger.exception(
                    Event.SCHEDULE_REFUSED, extra={"schedule": schedule.name, "reason": "clock"}
                )
                self._moved_on(schedule, now)
                continue
            if job is not None:
                queued.append(job)
        self._report()
        return tuple(queued)

    def _due(self, schedule: Schedule, now: datetime) -> int | None:
        """Queues one due schedule and moves it to its next time; returns the job queued."""
        following = self._cron.next_after(schedule.when, now)
        with self._announce("schedule"):
            job, keeps = self._start(schedule)
            if keeps:
                self._store.planned(
                    schedule.name, due=following, last_job=schedule.last_job if job is None else job
                )
        return job

    def _moved_on(self, schedule: Schedule, now: datetime) -> None:
        """Moves a schedule that failed to its next time, so that it never blocks the others."""
        with suppress(Exception):  # the database refuses: the next round tries again
            following = self._cron.next_after(schedule.when, now)
            self._store.planned(schedule.name, due=following, last_job=schedule.last_job)

    def _start(self, schedule: Schedule) -> tuple[int | None, bool]:
        """Queues one run: the job, `None` when skipped or refused; and whether the time moves.

        The time stays only for a schedule that is held now, because its owner is gone.
        """
        recorded = self._unrecorded(schedule)
        if recorded is not None:
            return recorded, True
        if self._overlaps(schedule):
            return None, True
        planned, reason = self._checked(schedule)
        if planned is None:
            self._refused(schedule, reason)
            if reason != _OWNER_MISSING:
                return None, True
            self._store.replace(replace(schedule, held=True, due=None), version=schedule.version)
            return None, False
        try:
            job = self._runs.submit(schedule.name, planned, actor=schedule.owner, way=WAY)
        except AppError as error:  # what the run needs does not hold, such as its folder
            self._refused(schedule, error.message_key)
            return None, True
        logger.info(Event.SCHEDULE_QUEUED, extra={"schedule": schedule.name, "job": job})
        return job, True

    def _overlaps(self, schedule: Schedule) -> bool:
        """Whether its last run still waits or runs; then this one is skipped and logged."""
        if schedule.last_job is None:
            return False
        last = self._runs.last(schedule.last_job)
        if last is None or last.state in _ENDED:
            return False
        logger.warning(Event.SCHEDULE_SKIPPED, extra={"schedule": schedule.name, "job": last.job})
        return True

    def _checked(self, schedule: Schedule) -> tuple[Planned | None, str]:
        """The run to queue, or `None` and why it is refused."""
        try:
            planned = self._lines.parse(schedule.line)
        except AppError as error:
            return None, error.message_key
        reason = self._unauthorized(schedule, planned)
        return (planned, "") if reason is None else (None, reason)

    def _unrecorded(self, schedule: Schedule) -> int | None:
        """The run queued for this time already, which the schedule did not record; or `None`.

        The process can end between queuing a run and recording it.
        """
        if schedule.due is None:
            return None
        newest = self._runs.newest(schedule.name)
        if newest is None or newest.job == schedule.last_job or newest.started < schedule.due:
            return None
        return newest.job

    def _unauthorized(self, schedule: Schedule, planned: Planned) -> str | None:
        """Why the owner may no longer run the command, `None` if it may."""
        if schedule.owner is None:
            return None
        owner = self._owners.requester(schedule.owner)
        if owner is None:
            return _OWNER_MISSING
        if not owner.may(planned.command):
            return "schedule_not_granted"
        return None

    def _refused(self, schedule: Schedule, reason: str) -> None:
        logger.error(Event.SCHEDULE_REFUSED, extra={"schedule": schedule.name, "reason": reason})

    def _report(self) -> None:
        """Reports each run that ended badly once; runs that ended well are just marked."""
        for schedule in self._store.unreported():
            job = schedule.last_job
            if job is None:
                continue
            last = self._runs.last(job)
            if last is not None and last.state not in _ENDED:
                continue
            if last is not None and _failed(last):
                fields = {
                    "schedule": schedule.name,
                    "job": job,
                    "state": last.state,
                    "exit_code": "" if last.exit_code is None else last.exit_code,
                    "error_id": last.error_id or "",
                }
                logger.error(Event.SCHEDULE_FAILED, extra=fields)
            self._store.reported(schedule.name, job)


def _failed(last: LastRun) -> bool:
    return last.state in _FAILED or last.error is not None
