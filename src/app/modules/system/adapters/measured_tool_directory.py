"""Adapter: the tools and the system as they are now, for the record of the start (DAT-07).

It asks no tool itself: every wrapper describes its own (SEC-02), and `platform/tools.py` keeps
what is expensive to find out in the file cache (DAT-18).
"""

from collections.abc import Callable, Sequence
from pathlib import Path

from app.kernel.program import ProgramInfo
from app.modules.system.domain.tool_directory import (
    SystemProfile,
    ToolDirectory,
    ToolEntry,
    ToolState,
)
from app.platform import capacity, system
from app.platform.tools import FactsCache, ToolWrapper, measure


class MeasuredToolDirectory:
    """Measures every tool a wrapper names, and the container the program runs in.

    Args:
        wrappers: The wrappers of the program's tools; bootstrap.py adds each one it wires, so
            the list may still grow until the start measures.
        cache: The file cache, for the tools' versions and checksums.
        program: Python and the architecture.
        targets: config/build/targets.toml, which names the base image.
        cores: Measures the usable cores and the CPU quota.
        memory: Reads the memory.
        version: Returns the installed version of a Python package.
    """

    def __init__(  # noqa: PLR0913 - one per source of the profile
        self,
        wrappers: Sequence[ToolWrapper],
        cache: FactsCache | None,
        program: ProgramInfo,
        targets: Path,
        *,
        cores: Callable[[], tuple[int, str | None]] = capacity.measured_cores,
        memory: Callable[[], capacity.Memory | None] = capacity.read_memory,
        version: Callable[[str], str] = system.package_version,
    ) -> None:
        self._wrappers = wrappers
        self._cache = cache
        self._program = program
        self._targets = targets
        self._cores = cores
        self._memory = memory
        self._version = version

    def measure(self) -> ToolDirectory:
        """The system profile and one entry per tool, by name.

        Raises:
            ValueError: Two wrappers name the same tool; a tool has exactly one (SEC-02).
        """
        names = [wrapper.name for wrapper in self._wrappers]
        if len(set(names)) != len(names):
            raise ValueError(f"a tool with two wrappers: {sorted(names)}")
        tools = (measure(wrapper, self._cache) for wrapper in self._wrappers)
        entries = (
            ToolEntry(
                tool.name,
                tool.path,
                ToolState(tool.state),
                tool.version,
                tool.sha256,
                tool.capabilities,
            )
            for tool in tools
        )
        return ToolDirectory(self._system(), tuple(sorted(entries, key=lambda e: e.name)))

    def _system(self) -> SystemProfile:
        cores, quota = self._cores()
        memory = self._memory()
        return SystemProfile(
            architecture=self._program.architecture,
            cores=cores,
            cpu_quota=quota,
            memory_limit=None if memory is None else memory.limit,
            python=self._program.python,
            django=self._version("django"),
            granian=self._version("granian"),
            base_image=system.base_image(self._targets, self._program.architecture),
        )
