"""When the built-in scheduler backs up: every day at a local time (BAK-06)."""

from datetime import datetime, time, timedelta


def parse_time(text: str) -> time:
    """Reads `backup.schedule.time`, for example `03:00`.

    Raises:
        ValueError: The text is no time of day as HH:MM.
    """
    hours, minutes = text.split(":")
    if len(hours) != 2 or len(minutes) != 2:  # noqa: PLR2004
        raise ValueError(text)
    return time(int(hours), int(minutes))


def next_run(now: datetime, at: time) -> datetime:
    """Returns the next moment after `now` with the time of day `at`, in `now`'s time zone.

    Args:
        now: The current time, with time zone.
        at: The time of day.

    Returns:
        Today at `at` if that is still ahead, otherwise tomorrow.
    """
    today = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
    return today if today > now else today + timedelta(days=1)
