"""Port to what the container offers the jobs now: cores, memory, pressure (CTR-16)."""

from typing import Protocol

from app.modules.jobs.application.slots import Supply


class Capacity(Protocol):
    """Measures the container's cores, memory and pressure, and reads the emergency stage."""

    def supply(self) -> Supply:
        """The offer now; measured again at most every few seconds."""
        ...
