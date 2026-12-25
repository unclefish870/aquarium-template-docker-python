"""Cron strings for the schedules (DAT-16): the only module that uses croniter.

The stored form of a schedule is always a five-field cron string. `normalize` also takes the short
forms of the reference database (`@hourly`, `@daily`, `@weekly`, `@monthly`) and `every <n>m` /
`every <n>h` for an n that divides 60 or 24, and refuses everything else with exit code 2.
`next_after` computes the next time in the local time zone with `zoneinfo`:

- On the night the clocks go forward, a time that does not exist runs at the first minute after
  the gap (02:30 runs at 03:00).
- On the night the clocks go back, a schedule with a fixed hour runs once, at the first of the two
  times; one with every hour or minute keeps its real intervals and runs in both.
"""

import os
import re
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import croniter  # type: ignore[import-untyped]  # croniter ships no types

from app.kernel.errors import InvocationError

_EVERY = re.compile(r"every\s+(\d+)\s*([mh])", re.IGNORECASE)
_FIELDS = 5
_LOCALTIME = Path("/etc/localtime")


def normalize(text: str, forms: Mapping[str, str]) -> str:
    """The cron string of a schedule's time, from a cron string or a short form.

    Args:
        text: The time as it was typed.
        forms: The cron string of each named short form, such as `@daily`.

    Raises:
        InvocationError: Neither a valid cron string nor a known short form (exit code 2); an
            interval that does not divide the hour or the day names the cron string that fits.
    """
    given = " ".join(text.split())
    if given.startswith("@") and (cron := forms.get(given.lower())) is not None:
        return cron
    every = _EVERY.fullmatch(given)
    if every is not None:
        return _interval(int(every.group(1)), every.group(2).lower(), given)
    if len(given.split(" ")) != _FIELDS or not croniter.is_valid(given, strict=True):
        raise InvocationError("schedule_when_invalid", when=text)
    return given


def _interval(count: int, unit: str, given: str) -> str:
    whole = 60 if unit == "m" else 24
    if count < 1 or count > whole or whole % count:
        fitting = f"*/{count} * * * *" if unit == "m" else f"0 */{count} * * *"
        raise InvocationError("schedule_interval_uneven", when=given, cron=fitting)
    if unit == "m":
        return "* * * * *" if count == 1 else f"*/{count} * * * *"
    return "0 * * * *" if count == 1 else f"0 */{count} * * *"


def next_after(cron: str, after: datetime, zone: tzinfo) -> datetime:
    """The first time of the schedule after `after`, in `zone`'s local time, returned in UTC."""
    hour_fixed = cron.split(" ")[1] != "*" and not cron.split(" ")[1].startswith("*/")
    moments = croniter(cron, after.astimezone(zone))
    while True:
        found: datetime = moments.get_next(datetime)
        if hour_fixed and _second_of_two(found):
            continue
        return found.astimezone(UTC)


def _second_of_two(moment: datetime) -> bool:
    """Whether a local time is the second of the two that exist when the clocks go back."""
    return moment.utcoffset() != moment.replace(fold=0).utcoffset()


def local_zone(environ: dict[str, str] | None = None, localtime: Path = _LOCALTIME) -> tzinfo:
    """The local time zone: `TZ`, else the system's `/etc/localtime`, else UTC."""
    name = (environ if environ is not None else dict(os.environ)).get("TZ", "").lstrip(":")
    if name:
        try:
            return ZoneInfo(name)
        except ZoneInfoNotFoundError, ValueError:
            pass
    try:
        with localtime.open("rb") as file:
            return ZoneInfo.from_file(file)
    except OSError, ValueError:
        return UTC


class LocalCron:
    """The cron rules in the program's local time zone, for the schedules (port `Cron`).

    Args:
        zone: The local time zone (`local_zone`).
        forms: Reads the named short forms with the cron string of each (the reference database).
    """

    def __init__(self, zone: tzinfo, forms: Callable[[], Mapping[str, str]]) -> None:
        self._zone = zone
        self._forms = forms

    def normalize(self, text: str) -> str:
        """The cron string of a time given as cron string or short form."""
        return normalize(text, self._forms())

    def next_after(self, cron: str, after: datetime) -> datetime:
        """The first time after `after`, in UTC."""
        return next_after(cron, after, self._zone)
