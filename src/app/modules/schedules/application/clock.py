"""The clock loop of the worker process: queues what is due, every 30 seconds (DAT-16).

- A due schedule whose last run still waits or runs is skipped and logged; it never overlaps
  itself.
- Times missed while the program was down run once: the next time is counted from now.
- Before it queues, the clock reads the command line again against the catalog of this version
  and checks that the owner may still run it; otherwise it logs why and runs nothing.
- When a run ended badly, the clock reports it once (`schedule_failed`), which notifies when
  `notifications.events` names it (UI-16).
"""

import logging
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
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
            following = self._cron.next_after(schedule.when, now)
            with self._announce("schedule"):
                job = self._start(schedule)
                self._store.planned(
                    schedule.name, due=following, last_job=schedule.last_job if job is None else job
                )
            if job is not None:
                queued.append(job)
        self._report()
        return tuple(queued)

    def _start(self, schedule: Schedule) -> int | None:
        """Queues one run; `None` when it is skipped or refused."""
        if schedule.last_job is not None:
            last = self._runs.last(schedule.last_job)
            if last is not None and last.state not in _ENDED:
                fields = {"schedule": schedule.name, "job": schedule.last_job}
                logger.warning(Event.SCHEDULE_SKIPPED, extra=fields)
                return None
        try:
            planned = self._lines.parse(schedule.line)
        except AppError as error:
            self._refused(schedule, error.message_key)
            return None
        reason = self._unauthorized(schedule, planned)
        if reason is not None:
            self._refused(schedule, reason)
            return None
        job = self._runs.submit(schedule.name, planned, actor=schedule.owner, way=WAY)
        logger.info(Event.SCHEDULE_QUEUED, extra={"schedule": schedule.name, "job": job})
        return job

    def _unauthorized(self, schedule: Schedule, planned: Planned) -> str | None:
        """Why the owner may no longer run the command, `None` if it may."""
        if schedule.owner is None:
            return None
        owner = self._owners.requester(schedule.owner)
        if owner is None:
            return "schedule_owner_missing"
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
