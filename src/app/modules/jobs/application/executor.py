"""The job executor: takes jobs from the queue and runs each in a process of its own (DAT-10).

The worker process of `serve` runs it until SIGTERM (CTR-15); a CLI without `serve` runs its own
job with it. Each job process has its own process group. A stop, a time limit or the shutdown sends
SIGTERM to the job process, which ends its own work; after the grace period, or once it ended, its
whole group is killed, so that nothing the job started outlives it.

Which job starts next, and whether there is room for it, the slots decide: the
waiting jobs in fair order, and the next one only when its learned demand fits what the container
offers now. There is no setting for the number of jobs at a time.
"""

import logging
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

from app.kernel.events import Event
from app.kernel.threads import unit
from app.modules.jobs.application.ports.capacity import Capacity
from app.modules.jobs.application.ports.processes import JobProcess, JobProcesses
from app.modules.jobs.application.ports.queue_store import QueueStore, Taken
from app.modules.jobs.application.slots import Demand, Load, admit, fair_order
from app.modules.jobs.domain.job import (
    JobFailure,
    JobRunningError,
    JobState,
    Policy,
    QueuedJob,
    Usage,
)

logger = logging.getLogger(__name__)

TICK_SECONDS = 0.5
# How often a running job's stop request is read from the database.
STOP_POLL_SECONDS = 1.0
# How long a job process may take to end after SIGKILL before the executor stops waiting.
KILL_WAIT_SECONDS = 5.0
# How often what a running job uses now is measured and stored, for the job and status pages.
LOAD_SECONDS = 5.0
# How often the executor looks for questions nobody answered in time.
EXPIRE_SECONDS = 60.0


@dataclass(slots=True)
class _Running:
    """A job process the executor watches.

    Attributes:
        job: The job.
        process: Its process.
        started: When it started, in monotonic seconds.
        reason: Why the executor ends it: `stop`, `time_limit` or `shutdown`; `None` while it
            runs on its own.
        signaled: When SIGTERM went out.
        killed: Whether SIGKILL went out.
        asked: When the stop request was read last.
        measured: When what it uses was measured last.
        restored: The job's number in the restored data, after its restore was switched here.
    """

    job: QueuedJob
    process: JobProcess
    started: float
    reason: str | None = None
    signaled: float | None = None
    killed: bool = False
    asked: float = 0.0
    measured: float = 0.0
    restored: int | None = None


class JobExecutor:
    """Runs the jobs of the queue, as many at a time as the container has room for.

    Args:
        queue: The queue.
        processes: Starts the job processes.
        policies: Retries, exclusive and repeatable of each command, by key; a job of another
            command (a Django task) has the default policy.
        grace: Seconds a job may take to end after SIGTERM (`jobs.shutdown_grace`).
        capacity: What the container offers now, with the stage of the emergency mode.
        paused: Tells whether a restore runs; meanwhile no job starts (BAK-04).
        finished: Runs once a job's process ended by itself: a restore the job handed over to
            this process, the job's caller, is switched there (BAK-04); returns the job's
            number in the restored data, `None` when there was no switch.
        now: The current time, with time zone.
        clock: Monotonic seconds.
        sleep: Waits during the shutdown and for a retry.
    """

    def __init__(  # noqa: PLR0913 - the parts tests replace
        self,
        queue: QueueStore,
        processes: JobProcesses,
        *,
        policies: Mapping[str, Policy],
        grace: float,
        capacity: Capacity,
        paused: Callable[[], bool],
        now: Callable[[], datetime],
        finished: Callable[[int], int | None] = lambda _job: None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._queue = queue
        self._processes = processes
        self._policies = dict(policies)
        self._grace = grace
        self._capacity = capacity
        self._paused = paused
        self._finished = finished
        self._now = now
        self._clock = clock
        self._sleep = sleep
        self._running: list[_Running] = []
        self._demands: dict[str, Demand] = {}
        self._expired: float | None = None
        self.waiting: tuple[int, str] | None = None
        """The job next in line and why it waits, `None` when nothing waits for room."""

    @property
    def running(self) -> tuple[int, ...]:
        """The jobs whose process runs now."""
        return tuple(entry.job.id for entry in self._running)

    def run(self, stop: threading.Event, tick: float = TICK_SECONDS) -> None:
        """Runs jobs until `stop` is set, then shuts down (CTR-15).

        An error in a round, for example a database that stays locked, is logged and the next
        round tries again, so that the jobs never stop running unnoticed.
        """
        try:
            self._failsafe(self.end_left_behind)
            self._failsafe(self.requeue_interrupted)
            while not stop.is_set():
                unit()
                self._failsafe(self.round)
                stop.wait(tick)
        finally:
            self.shutdown()

    def end_left_behind(self) -> tuple[int, ...]:
        """Ends the job processes an earlier worker process left, as at a shutdown (DAT-10).

        After a crash of the worker process its jobs ran on without a time limit, a stop or
        room counted for them. They are interrupted now; repeatable ones are queued again next.
        """
        ended = []
        for job, pid, parent in self._queue.left_behind():
            if self._processes.end_left(pid, parent, self._grace):
                self._queue.interrupt(job.id)
                logger.info(Event.JOB_INTERRUPTED, extra={"job": job.id, "exit_code": ""})
                ended.append(job.id)
        return tuple(ended)

    def requeue_interrupted(self) -> tuple[int, ...]:
        """Queues the interrupted jobs of repeatable commands again; returns them (DAT-10)."""
        requeued = []
        for job in self._queue.interrupted():
            if self._requeue_interrupted(job):
                requeued.append(job.id)
        return tuple(requeued)

    def _requeue_interrupted(self, job: QueuedJob) -> bool:
        """Queues an interrupted repeatable job again; `False` if not repeatable or taken."""
        if not self._policy(job).repeatable:
            return False
        try:
            self._queue.requeue(job.id, retry=False)
        except JobRunningError:
            return False
        logger.info(Event.JOB_REQUEUED, extra={"job": job.id, "command": job.command})
        return True

    def round(self) -> None:
        """Watches the running jobs and starts the next ones while there is room.

        The jobs start strictly in fair order: when the next one does not fit, no later one
        passes it, so that a large job is never starved by small ones.
        """
        self._watch()
        if self._paused():
            return
        self._expire()
        while True:
            now = self._now()
            heads = self._queue.heads(now)
            if not heads:
                self.waiting = None
                return
            running = [entry.job for entry in self._running]
            job = fair_order(heads, running, now)[0]
            loads = [self._load(other) for other in running]
            reason = admit(self._load(job), loads, self._capacity.supply())
            if reason is not None:
                if self.waiting != (job.id, reason):
                    logger.debug("job %s waits for room: %s", job.id, reason)
                self.waiting = (job.id, reason)
                return
            taken = self._queue.take(job.id)
            if taken is None:  # its lock is held elsewhere, for example by `undo job`
                return
            self.waiting = None
            self._start(taken)

    def _expire(self) -> None:
        """Stops the jobs that waited for an approval until their time was over (DAT-10)."""
        now = self._clock()
        if self._expired is not None and now - self._expired < EXPIRE_SECONDS:
            return
        self._expired = now
        for job in self._queue.expire():
            logger.warning(Event.JOB_DECIDED, extra={"job": job, "decision": "expired"})

    def run_one(
        self,
        job: int,
        stop: Callable[[], bool],
        tick: float = TICK_SECONDS,
        *,
        restarted: bool = False,
    ) -> int | None:
        """Takes this job and watches it until it ends, for a CLI without `serve`.

        A job that fails with exit code 4 and may be retried waits for its next attempt here,
        as it would in the queue; `stop` meanwhile takes it out of the queue. When a restarted
        CLI meets its repeatable job interrupted before its process started, it queues it again
        once and runs it (DAT-10, DAT-11).

        Args:
            job: The job.
            stop: Tells whether the caller wants the job stopped, for example after Ctrl+C.
            tick: Seconds between two looks.
            restarted: Whether this call is a restart of an interrupted CLI command.

        Returns:
            The job's number once this executor ran it: a restore's job has a new one when the
            restored data held its own (BAK-04); `None` if another took it first.
        """
        ran: _Running | None = None
        requeued = False
        while True:
            taken = self._queue.take(job)
            if taken is None:
                waiting = self._queue.get(job)
                if (
                    restarted
                    and ran is None
                    and not requeued
                    and waiting is not None
                    and waiting.state is JobState.INTERRUPTED
                    and self._requeue_interrupted(waiting)
                ):
                    requeued = True
                    continue
                queued = waiting is not None and waiting.state is JobState.QUEUED
                if ran is None or waiting is None or not queued or waiting.approval is not None:
                    return _number(ran)  # it ended, or a person has to approve it first
                if stop():
                    self._queue.cancel(job)
                    return _number(ran)
                self._sleep(tick)
                continue
            ran = entry = self._start(taken)
            while entry in self._running:
                if stop() and entry.reason is None:
                    self._end(entry, "stop")
                self._watch()
                if entry in self._running:
                    self._sleep(tick)

    def shutdown(self) -> None:
        """Sends SIGTERM to every job, SIGKILL after the grace period; they count as interrupted."""
        for entry in self._running:
            if entry.signaled is None:  # a job being stopped already stays stopped
                self._end(entry, "shutdown")
        deadline = self._clock() + self._grace
        while self._running:
            self._collect()
            now = self._clock()
            if self._running and now >= deadline:
                for entry in self._running:
                    self._kill(entry)
            if self._running and now >= deadline + KILL_WAIT_SECONDS:
                self._give_up()
            if self._running:
                self._sleep(0.1)

    @staticmethod
    def _failsafe(step: Callable[[], object]) -> None:
        try:
            step()
        except Exception:
            logger.exception(Event.EXECUTOR_FAILED)

    def _policy(self, job: QueuedJob) -> Policy:
        return self._policies.get(job.command, Policy())

    def _load(self, job: QueuedJob) -> Load:
        if job.command not in self._demands:
            self._demands.update(self._queue.demands([job.command]))
        return Load(self._demands.get(job.command, Demand()), self._policy(job).exclusive)

    def _give_up(self) -> None:
        """Forgets job processes that did not end even after SIGKILL."""
        for entry in self._running:
            fields = {"job": entry.job.id, "exit_code": "", "reason": "kill"}
            logger.error(Event.JOB_PROCESS_FAILED, extra=fields)
        self._running.clear()

    def _start(self, taken: Taken) -> _Running:
        process = self._processes.start(taken.job.id, taken.lock)
        entry = _Running(taken.job, process, self._clock())
        self._running.append(entry)
        self._queue.started(taken.job.id, process.pid, process.parent)
        return entry

    def _watch(self) -> None:
        self._collect()
        now = self._clock()
        for entry in self._running:
            if entry.signaled is not None:
                if now - entry.signaled >= self._grace:
                    self._kill(entry)
                continue
            limit = entry.job.time_limit
            if limit is not None and now - entry.started >= limit:
                logger.warning(Event.JOB_TIME_LIMIT, extra={"job": entry.job.id, "seconds": limit})
                self._end(entry, "time_limit")
            elif now - entry.asked >= STOP_POLL_SECONDS and not self._paused():
                entry.asked = now
                if self._queue.stop_requested(entry.job.id):
                    self._end(entry, "stop")
            if now - entry.measured >= LOAD_SECONDS and not self._paused():
                entry.measured = now
                self._measure(entry)

    def _measure(self, entry: _Running) -> None:
        """Stores what the job uses now; the first measurement only starts counting."""
        load = entry.process.load()
        if load is not None:
            self._queue.record_load(entry.job.id, *load)

    def _collect(self) -> None:
        for entry in list(self._running):
            code = entry.process.poll()
            if code is not None:
                self._ended(entry, code)

    def _end(self, entry: _Running, reason: str) -> None:
        entry.reason = reason
        entry.signaled = self._clock()
        entry.process.terminate()

    def _kill(self, entry: _Running) -> None:
        if not entry.killed:
            entry.killed = True
            entry.process.kill()

    def _ended(self, entry: _Running, code: int) -> None:
        self._running.remove(entry)
        job = entry.job.id
        if entry.reason is None:  # it ended by itself: what it handed over comes first
            entry.restored = self._finished(job)
            if entry.restored is not None:  # the job table is the backup's, the job entered again
                return
        self._learn(entry)
        if entry.reason == "shutdown":
            self._queue.interrupt(job)
            logger.info(Event.JOB_INTERRUPTED, extra={"job": job, "exit_code": code})
        elif entry.reason == "stop":
            self._queue.stopped(job)
        elif entry.reason == "time_limit":
            minutes = (entry.job.time_limit or 0) // 60
            self._queue.stopped(job, JobFailure("job_time_limit", {"minutes": minutes}, 130))
        else:
            ended = self._queue.get(job)
            if ended is not None and ended.state is JobState.INTERRUPTED:
                logger.error(Event.JOB_PROCESS_FAILED, extra={"job": job, "exit_code": code})

    def _learn(self, entry: _Running) -> None:
        """Stores what the job used, so that the next of its command fits better."""
        used = entry.process.usage()
        if used is None:
            return
        stored = self._queue.get(entry.job.id)
        if stored is None or stored.command != entry.job.command:
            return  # a restore put the backup's jobs in place; this number is another job now
        if stored.approval is not None:
            return  # it only asked for an approval: the work itself needs more
        cpu_seconds, max_rss = used
        seconds = max(0.0, self._clock() - entry.started)
        self._queue.record_usage(entry.job.id, Usage(cpu_seconds, max_rss, seconds))
        self._demands.pop(entry.job.command, None)


def _number(ran: _Running | None) -> int | None:
    """The number of the job `run_one` ran, as the job table knows it now; `None` if none."""
    if ran is None:
        return None
    return ran.job.id if ran.restored is None else ran.restored
