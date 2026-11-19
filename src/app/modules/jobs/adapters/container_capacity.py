"""Adapter: what the container offers the jobs, measured from its cgroup (CTR-16).

The cores, memory and pressure come from `platform.capacity`, which reads the container's own
cgroup (v2, or v1 on older hosts). The capacity regulator in the watcher, another process, decides
the stage of the memory emergency mode, the cores the web leaves the jobs and whether the web comes
first (platform/regulator.py); `serve` passes them on in its state file, which the worker process
reads. What the caches hold above their least counts as free: the memory regulator takes it back
from them once a job needs it (platform/memory_regulator.py).
"""

import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from app.modules.jobs.application.slots import MAX_JOBS, Supply
from app.platform import capacity
from app.platform.serve_state import read_state

# How long one measurement is used before the next.
MEASURE_SECONDS = 5.0


class ContainerCapacity:
    """Measures the offer at most every `MEASURE_SECONDS`.

    Args:
        state_file: Where `serve` writes its state, with what the regulator decided.
        clock: Monotonic seconds.
        cores: The usable cores and the quota read.
        memory: The memory reading.
        pressure: The PSI of a resource, `cpu` or `io`.
        most_jobs: The most jobs at a time, less than `MAX_JOBS` with `JOBS_MAX_PARALLEL`.
    """

    def __init__(  # noqa: PLR0913 - the parts tests replace, and the cap
        self,
        state_file: Path,
        *,
        clock: Callable[[], float] = time.monotonic,
        cores: Callable[[], tuple[int, str | None]] = capacity.measured_cores,
        memory: Callable[[], capacity.Memory | None] = capacity.read_memory,
        pressure: Callable[[str], float] = capacity.read_pressure,
        most_jobs: int = MAX_JOBS,
    ) -> None:
        self._state_file = state_file
        self._most_jobs = most_jobs
        self._clock = clock
        self._cores = cores
        self._memory = memory
        self._pressure = pressure
        self._measured: tuple[float, Supply] | None = None

    def supply(self) -> Supply:
        """The offer now; the regulator's part is read every time, the rest every few seconds."""
        now = self._clock()
        if self._measured is None or now - self._measured[0] >= MEASURE_SECONDS:
            memory = self._memory()
            measured = Supply(
                cores=self._cores()[0],
                memory_used=None if memory is None else memory.used,
                memory_limit=None if memory is None else memory.limit,
                cpu_pressure=self._pressure("cpu"),
                io_pressure=self._pressure("io"),
                most_jobs=self._most_jobs,
            )
            self._measured = (now, measured)
        measured = self._measured[1]
        try:
            state = read_state(self._state_file)
        except OSError, ValueError:
            state = None
        if state is None:  # without `serve`: the container's cores, no regulator
            return measured
        used = measured.memory_used
        if used is not None:
            used = max(0, used - state.memory_reclaimable)
        return replace(
            measured,
            memory_used=used,
            cores=min(measured.cores, state.job_cores) if state.job_cores else measured.cores,
            stage=state.stage,
            web_first=state.web_first,
        )
