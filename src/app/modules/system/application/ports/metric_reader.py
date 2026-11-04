"""Port to the counted series of `/metrics` (LOG-13)."""

from collections.abc import Sequence
from typing import Protocol

from app.modules.system.domain.metrics import MetricSeries


class MetricReader(Protocol):
    """The series every process added to the program database."""

    def series(self) -> Sequence[MetricSeries]:
        """Returns every series of a known name."""
        ...
