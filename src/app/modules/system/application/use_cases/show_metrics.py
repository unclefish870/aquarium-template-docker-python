"""Use case `dir metric`: the counted series of `/metrics` (LOG-13)."""

from app.kernel.paging import Key, behind, cut, position
from app.modules.system.application.ports.metric_reader import MetricReader
from app.modules.system.domain.metrics import MetricList, MetricSeries


class ShowMetrics:
    """`dir metric`: requests, SQLite commits and retries, web vitals, as the metrics page shows.

    Args:
        reader: The counted series.
    """

    def __init__(self, reader: MetricReader) -> None:
        self._reader = reader

    def __call__(
        self, *, name: str | None = None, limit: int | None = None, after: str | None = None
    ) -> MetricList:
        """Returns one page of series.

        Args:
            name: Only the series of this name, a choice of the catalog.
            limit: At most this many.
            after: The cursor of the page before.

        Raises:
            InvocationError: The cursor is not valid.
        """
        found = sorted(
            (s for s in self._reader.series() if name is None or s.name == name), key=_key
        )
        start = position(after, str, str)
        page, following = cut(behind(found, _key, start, descending=False), limit, _key)
        return MetricList(page, following)


def _key(series: MetricSeries) -> Key:
    return series.name, ",".join(f"{label}={value}" for label, value in series.labels.items())
