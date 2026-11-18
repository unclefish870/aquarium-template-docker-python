"""Adapter: the measured minutes in the table `activity`, through Django's ORM (UI-13, DAT-17)."""

from datetime import datetime, timedelta

from app.modules.system.domain.activity import DAY, ActivitySample, Measurement
from app.platform.orm import retrying, translated

# Django is imported inside the methods: the module is wired in every process, Django is set up
# where the database is used.
# ruff: noqa: PLC0415

_FIELDS = (
    "memory_used", "memory_limit", "memory_pressure", "stage", "jobs_running", "jobs_waiting",
    "requests",
)  # fmt: skip


class DjangoActivity:
    """Minutes in the table `activity`."""

    def record(self, at: datetime, measurement: Measurement) -> None:
        """Stores the minute `at`, with its requests against the minute before; drops the old."""
        from app.modules.system.adapters.models import Activity

        minute = at.replace(microsecond=0)
        for attempt in retrying():
            with translated(), attempt:
                before = (
                    Activity.objects.filter(at=minute - timedelta(minutes=1))
                    .values_list("requests_total", flat=True)
                    .first()
                )
                total = measurement.requests_total
                # A missing minute or a smaller total (a restore brought older counters) tells
                # nothing.
                requests = total - before if before is not None and total >= before else None
                Activity(
                    at=minute,
                    memory_used=measurement.memory_used,
                    memory_limit=measurement.memory_limit,
                    memory_pressure=measurement.memory_pressure,
                    stage=measurement.stage,
                    jobs_running=measurement.jobs_running,
                    jobs_waiting=measurement.jobs_waiting,
                    requests_total=total,
                    requests=requests,
                ).save()
                Activity.objects.filter(at__lte=minute - DAY).delete()

    def samples(self, after: datetime | None = None) -> tuple[ActivitySample, ...]:
        """Returns the stored minutes after `after`, oldest first."""
        from app.modules.system.adapters.models import Activity

        rows = Activity.objects.order_by("at")
        if after is not None:
            rows = rows.filter(at__gt=after)
        with translated():
            return tuple(
                ActivitySample(at, *values) for at, *values in rows.values_list("at", *_FIELDS)
            )
