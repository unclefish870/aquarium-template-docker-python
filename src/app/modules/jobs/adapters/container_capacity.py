"""Adapter: what the container offers the jobs, measured from its cgroup (CTR-16).

The cores, memory and pressure come from `platform.capacity`, which reads the container's own
cgroup (v2, or v1 on older hosts). The stage of the memory emergency mode is decided by `serve`,
in another process; the worker process reads it from the state file `serve` writes.
"""

import time
from collections.abc import Callable
from pathlib import Path

from app.modules.jobs.application.slots import Supply
from app.platform import capacity
from app.platform.serve_state import read_state

# How long one measurement is used before the next.
MEASURE_SECONDS = 5.0


class ContainerCapacity:
    """Measures the offer at most every `MEASURE_SECONDS`.

    Args:
        state_file: Where `serve` writes its state, with the emergency stage.
        clock: Monotonic seconds.
        cores: The usable cores and the quota read.
        memory: The memory reading.
        pressure: The PSI of a resource, `cpu` or `io`.
    """

    def __init__(
        self,
        state_file: Path,
        *,
        clock: Callable[[], float] = time.monotonic,
        cores: Callable[[], tuple[int, str | None]] = capacity.measured_cores,
        memory: Callable[[], capacity.Memory | None] = capacity.read_memory,
        pressure: Callable[[str], float] = capacity.read_pressure,
    ) -> None:
        self._state_file = state_file
        self._clock = clock
        self._cores = cores
        self._memory = memory
        self._pressure = pressure
        self._measured: tuple[float, Supply] | None = None

    def supply(self) -> Supply:
        """The offer now; the stage is read every time, the rest every few seconds."""
        now = self._clock()
        if self._measured is None or now - self._measured[0] >= MEASURE_SECONDS:
            memory = self._memory()
            measured = Supply(
                cores=self._cores()[0],
                memory_used=None if memory is None else memory.used,
                memory_limit=None if memory is None else memory.limit,
                cpu_pressure=self._pressure("cpu"),
                io_pressure=self._pressure("io"),
            )
            self._measured = (now, measured)
        measured = self._measured[1]
        return Supply(
            measured.cores,
            measured.memory_used,
            measured.memory_limit,
            measured.cpu_pressure,
            measured.io_pressure,
            self._stage(),
        )

    def _stage(self) -> int:
        """The emergency stage `serve` decided; 0 without `serve` or without its state."""
        try:
            state = read_state(self._state_file)
        except OSError, ValueError:
            return 0
        return 0 if state is None else state.stage
