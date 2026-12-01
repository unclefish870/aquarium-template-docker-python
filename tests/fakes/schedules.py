"""Fakes of the schedules ports (QUA-09); the contract test keeps the store honest."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

from app.kernel.errors import AppError, ChangedMeanwhileError, InvocationError
from app.kernel.requester import Requester
from app.modules.schedules import (
    LastRun,
    Planned,
    Schedule,
    ScheduleExistsError,
    ScheduleNotFoundError,
)

MOMENT = datetime(2026, 10, 28, 12, 0, tzinfo=UTC)


class InMemoryScheduleStore:
    """Schedules in memory, with `reported` jobs as the table holds them."""

    def __init__(self) -> None:
        self._schedules: dict[str, Schedule] = {}
        self._reported: dict[str, int] = {}

    def page(self, limit: int | None, after: str | None = None) -> tuple[Schedule, ...]:
        found = [self._schedules[n] for n in sorted(self._schedules) if n > (after or "")]
        return tuple(found if limit is None else found[:limit])

    def get(self, name: str) -> Schedule | None:
        return self._schedules.get(name)

    def add(self, schedule: Schedule) -> Schedule:
        if schedule.name in self._schedules:
            raise ScheduleExistsError("schedule_exists", schedule=schedule.name)
        self._schedules[schedule.name] = replace(schedule, version=1, last_job=None)
        return self._schedules[schedule.name]

    def replace(self, schedule: Schedule, *, version: int | None) -> Schedule:
        current = self._current(schedule.name, version)
        timing = (schedule.when, schedule.held) != (current.when, current.held)
        self._schedules[schedule.name] = replace(
            schedule,
            version=current.version + 1,
            last_job=current.last_job,
            due=schedule.due if timing else current.due,
        )
        return self._schedules[schedule.name]

    def remove(self, name: str, *, version: int | None) -> None:
        self._current(name, version)
        del self._schedules[name]
        self._reported.pop(name, None)

    def due(self, now: datetime) -> tuple[Schedule, ...]:
        found = [
            s for s in self._schedules.values() if not s.held and s.due is not None and s.due <= now
        ]
        return tuple(sorted(found, key=lambda s: (s.due or now, s.name)))

    def planned(self, name: str, *, due: datetime | None, last_job: int | None) -> None:
        if name in self._schedules:
            self._schedules[name] = replace(self._schedules[name], due=due, last_job=last_job)

    def ran(self, name: str, job: int) -> None:
        if name in self._schedules:
            self._schedules[name] = replace(self._schedules[name], last_job=job)

    def unreported(self) -> tuple[Schedule, ...]:
        return tuple(
            self._schedules[n]
            for n in sorted(self._schedules)
            if self._schedules[n].last_job is not None
            and self._schedules[n].last_job != self._reported.get(n)
        )

    def reported(self, name: str, job: int) -> None:
        self._reported[name] = job

    def _current(self, name: str, version: int | None) -> Schedule:
        current = self._schedules.get(name)
        if current is None:
            raise ScheduleNotFoundError("schedule_not_found", schedule=name)
        if version is not None and current.version != version:
            raise ChangedMeanwhileError(
                "changed_meanwhile", version=version, current=current.version
            )
        return current


class FakeCron:
    """`@daily` is midnight, `@hourly` the full hour, any other text one hour later."""

    def normalize(self, text: str) -> str:
        if text in {"@daily", "@hourly"}:
            return {"@daily": "0 0 * * *", "@hourly": "0 * * * *"}[text]
        if text.startswith("bad"):
            raise InvocationError("schedule_when_invalid", when=text)
        return text

    def next_after(self, cron: str, after: datetime) -> datetime:
        if cron == "0 0 * * *":
            return (after + timedelta(days=1)).replace(hour=0, minute=0, second=0)
        return (after + timedelta(hours=1)).replace(minute=0, second=0)


@dataclass(frozen=True, slots=True)
class _Line:
    command: str
    deletes_data: bool = False


# The command lines the fake knows: `dump`, `backup` (which the test roles leave to
# administrators) and `clean <path>`, which deletes data.
_KNOWN = {
    "dump": _Line("dump"),
    "backup": _Line("backup"),
    "clean": _Line("clean", deletes_data=True),
}


class FakeLines:
    """Reads the command lines of `_KNOWN`; `previews` counts the dry runs shown."""

    def __init__(self) -> None:
        self.previews = 0
        self.gone: set[str] = set()

    def parse(self, line: str) -> Planned:
        words = line.split()
        known = _KNOWN.get(words[0]) if words else None
        if known is None or words[0] in self.gone:
            raise InvocationError("schedule_command_invalid", command=line, detail="")
        arguments: Mapping[str, str | int | bool | None] = {"path": words[1]} if words[1:] else {}
        return Planned(" ".join(words), known.command, arguments, known.deletes_data)

    def preview(self, planned: Planned) -> tuple[str, ...]:
        self.previews += 1
        return (f"would delete below {planned.arguments.get('path')}",)


class FakeRuns:
    """Queues runs as numbered jobs; `states` decides what `last` reports."""

    def __init__(self) -> None:
        self.submitted: list[tuple[str, str, str | None, str]] = []
        self.states: dict[int, LastRun] = {}
        self.refusing: dict[str, AppError] = {}
        self.now = MOMENT

    def submit(self, schedule: str, planned: Planned, *, actor: str | None, way: str) -> int:
        refusal = self.refusing.get(schedule)
        if refusal is not None:
            raise refusal
        self.submitted.append((schedule, planned.command, actor, way))
        job = len(self.submitted)
        self.states[job] = LastRun(job, "queued", self.now)
        return job

    def last(self, job: int) -> LastRun | None:
        return self.states.get(job)

    def newest(self, schedule: str) -> LastRun | None:
        jobs = [n for n, (name, *_rest) in enumerate(self.submitted, 1) if name == schedule]
        return self.states.get(jobs[-1]) if jobs else None

    def end(self, job: int, state: str, **fields: object) -> None:
        """The job's run ended in this state."""
        self.states[job] = replace(self.states[job], state=state, **fields)  # type: ignore[arg-type]  # keyword arguments from a dict


# What the test role of accounts that are no administrators grants: not `backup`.
MEMBER = frozenset({"dump", "clean"})


class FakeOwners:
    """Users by name: `True` for administrators, the others with the role of `MEMBER`."""

    def __init__(self, accounts: Mapping[str, bool] | None = None) -> None:
        self.accounts = dict(accounts or {})

    def requester(self, account: str) -> Requester | None:
        admin = self.accounts.get(account)
        if admin is None:
            return None
        return Requester(account, "admin") if admin else Requester(account, "operate", MEMBER)
