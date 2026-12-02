"""Port to the job processes (DAT-10): every job runs as a child process in its own group."""

from typing import Protocol


class JobProcess(Protocol):
    """One running job process with its process group."""

    @property
    def pid(self) -> int:
        """The process, which leads its group; stored with the job for a later worker process."""
        ...

    @property
    def parent(self) -> int:
        """The process that started it, this one."""
        ...

    def poll(self) -> int | None:
        """Returns the exit code once the process ended, else `None`.

        Whatever the job left behind in its group is killed before the process is collected,
        while the group's number cannot belong to anyone else yet (DAT-10).
        """
        ...

    def terminate(self) -> None:
        """Sends SIGTERM to the job process alone: it ends its own work.

        An item job finishes its current items first; its parallel workers and the tools they run
        are not signaled, so that they finish them too. What is left once the job process ended
        is killed with its group.
        """
        ...

    def kill(self) -> None:
        """Sends SIGKILL to the whole group, grandchildren included; harmless once it is gone."""
        ...

    def usage(self) -> tuple[float, int] | None:
        """CPU seconds and peak bytes of the ended process and its children.

        `None` while it runs, or when the kernel's figures were not available.
        """
        ...

    def load(self) -> tuple[float, int] | None:
        """What the process and its children use now: percentage of one core and bytes in memory.

        The percentage counts from the call before; the first call only starts counting and, like
        a call on an ended process, returns `None`.
        """
        ...


class JobProcesses(Protocol):
    """Starts job processes, and ends those a former worker process left behind."""

    def end_left(self, pid: int, parent: int, grace: float) -> bool:
        """Ends a job process its starting process left behind, with its group (DAT-10).

        A process whose parent is no longer `parent` was handed to another when its starter
        ended. It gets SIGTERM, as at the shutdown, and its group SIGKILL after `grace` seconds,
        or at once when the job process is gone already.

        Returns:
            Whether it was left behind and is ended now; `False` while its starter still has it.
        """
        ...

    def start(self, job: int, lock: int) -> JobProcess:
        """Starts the process that runs one job.

        Args:
            job: The job, taken from the queue.
            lock: The descriptor of the job's lock; the process keeps it, the caller's copy is
                closed.
        """
        ...
