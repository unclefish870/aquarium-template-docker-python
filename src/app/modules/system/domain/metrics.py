"""The counted series of `/metrics` as `dir metric` shows them (LOG-13)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

# What is counted: answered requests, waits for SQLite's write lock, and what the browsers
# measured of the Vue app (Core Web Vitals).
type MetricName = Literal["request", "sqlite_wait", "web_vital"]


@dataclass(frozen=True, slots=True)
class MetricSeries:
    """One counted series, summed over every process since the program database began.

    Attributes:
        name: What it counts.
        labels: What sets it apart: `route`, `method` and `status` of a request; `name` and
            `rating` of a web vital, for example `LCP` and `good`.
        count: How often it was measured.
        total: The measured values together: milliseconds, for the web vital `CLS` its score.
        largest: The largest value.
    """

    name: MetricName
    labels: Mapping[str, str] = field(hash=False)
    count: int
    total: float
    largest: float


@dataclass(frozen=True, slots=True)
class MetricList:
    """The series `dir metric` shows, by name and labels.

    Attributes:
        series: The series of this page.
        next: The cursor of the next page (`--after`), `None` on the last.
    """

    series: tuple[MetricSeries, ...]
    next: str | None = None
