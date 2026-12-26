"""The counted series of `/metrics` as `dir metric` shows them (LOG-13)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

# What is counted: answered requests, the write transactions of SQLite with their time to the
# commit, their tries lost against other writers, and what the browsers measured of the Vue app
# (Core Web Vitals).
# aquarium:begin part rack-cache
# Also the operations of the rack cache that waited for a locked shard, and what it refused.
# aquarium:end part rack-cache
type MetricName = Literal[
    "request",
    "sqlite_commit",
    "sqlite_retry",
    "cache_wait",  # aquarium:part rack-cache
    "cache_refused",  # aquarium:part rack-cache
    "web_vital",
]


@dataclass(frozen=True, slots=True)
class MetricSeries:
    """One counted series, summed over every process since the core database began.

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
