"""Use cases of the tool directory (DAT-07): the record of the start, and the check before a job."""

import logging
from collections.abc import Sequence

from app.kernel.errors import AppError
from app.kernel.events import Event
from app.modules.system.application.ports.tool_directory import DirectoryProbe, DirectoryStore
from app.modules.system.domain.tool_directory import ToolDirectory, ToolState, require

logger = logging.getLogger(__name__)


class RecordToolDirectory:
    """Describes the tools and the system at the start and records what changed.

    The start is the one way that writes the record (DAT-07). It writes only when something
    differs from the record, so that most starts leave the file alone.

    Args:
        probe: Measures the tools and the system.
        store: Keeps the record.
    """

    def __init__(self, probe: DirectoryProbe, store: DirectoryStore) -> None:
        self._probe = probe
        self._store = store

    def __call__(self) -> ToolDirectory:
        """Measures, and replaces the record when it differs.

        The start that replaces the record logs every tool that is missing, failed or does not
        fit (`tool_unusable`); later starts find the same and stay quiet, `status` keeps showing it.

        Returns:
            The tools and the system as they are now.

        Raises:
            AppError: The record cannot be written.
        """
        found = self._probe.measure()
        try:
            before = self._store.recorded()
        except AppError:  # a record that cannot be read is replaced, or the write names the problem
            before = None
        if found == before:
            return found
        self._store.record(found)
        logger.info(Event.TOOLS_RECORDED, extra={"tools": len(found.tools)})
        for entry in found.tools:
            if entry.state is not ToolState.OK:
                logger.warning(
                    Event.TOOL_UNUSABLE,
                    extra={"tool": entry.name, "path": str(entry.path), "state": entry.state.value},
                )
        return found


class RequireTools:
    """What a job checks before it starts: its tools are there and fit.

    bootstrap.py builds one per task, with the names of the tools whose wrappers the task got,
    and hands it to the jobs module; the task itself never knows that a tool exists (SEC-02).

    Args:
        store: The record of the start.
        tools: The names of the tools.
    """

    def __init__(self, store: DirectoryStore, tools: Sequence[str]) -> None:
        self._store = store
        self._tools = tuple(tools)

    def __call__(self) -> None:
        """Reads the record and checks every tool.

        Raises:
            ToolNotFoundError: A tool is missing from the image.
            ToolUnusableError: A tool failed at the start, does not fit, or is not recorded.
            AppError: The record cannot be read.
        """
        require(self._store.recorded(), self._tools)
