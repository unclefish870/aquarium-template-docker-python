"""Adapter: the counted series in the table `metric` (LOG-13)."""

from collections.abc import Sequence
from typing import cast, get_args

from app.modules.system.domain.metrics import MetricName, MetricSeries
from app.platform.meter import parsed_labels
from app.platform.metrics import MetricStore

_NAMES = get_args(MetricName.__value__)


class SqliteMetricReader:
    """The series of the program's own `MetricStore`.

    Args:
        store: The table `metric` every process adds to.
    """

    def __init__(self, store: MetricStore) -> None:
        self._store = store

    def series(self) -> Sequence[MetricSeries]:
        """Returns every series of a known name."""
        return [
            MetricSeries(
                cast("MetricName", name),
                parsed_labels(series_labels),
                tally.count,
                tally.total_ms,
                tally.max_ms,
            )
            for (name, series_labels), tally in self._store.read()
            if name in _NAMES
        ]
