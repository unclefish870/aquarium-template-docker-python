"""Granian's logging, given with `--log-config granian_log.json` (CTR-16).

Granian warns at every start that a web worker restarted for its memory may reset connections
waiting at it, unless the kernel hands them over (`net.ipv4.tcp_migrate_req`). The program keeps
the limit and leaves the setting to the deployment, because it stops containers on kernels older
than 5.14 (docs/operations.md). So the warning would only be noise; `web_started` tells the state of
the setting instead.

Granian also warns at every start of a web worker when its threads are more than twice the
machine's CPUs: on every machine with fewer than 16, most of the ones the program runs on. The
program gives each worker `THREADS` on purpose: most of them wait, for a download, a stream of
events or a service outside, and the steward sends a worker at most `SHORT_REQUESTS` short requests
at once, which run Python (platform/capacity.py). So this warning would be noise as well.

Granian also warns "Killing worker-1 after it refused to gracefully stop" when its `join` of a
worker returns before the end of the time it gives the worker. In Granian 2.8.5 that happens
without any refusal: a thread of Granian waits for each worker all the time, and when the worker
ends, both that thread and the one that stops the workers wait for the same process. The thread
that comes second finds the process already collected, `multiprocessing` takes that for "still
running", and Granian "kills" a worker that ended on its own (seen on ARM64 at `docker stop`,
worker ended after 0.3 s of the 2 s). A worker that really refuses is still there when the warning
is written. So the warning is left out only when no child of Granian other than the resource
tracker is alive; a web worker or MCP's that runs on past `--workers-kill-timeout` (a stream it
still serves) is reported as before.

granian_log.json replaces Granian's handlers (Granian merges only the top level of the file into
its own configuration) and adds the filter to its console handler; its formatters stay.
"""

import logging
import os
import re
from pathlib import Path

CONFIG = Path(__file__).with_name("granian_log.json")
# The beginnings of Granian's two warnings (granian/server/common.py, granian/server/mp.py), the
# second with a part further on, as it names the number of threads; a test checks they are still
# there.
RESPAWN_WARNING = "Workers respawn is configured, but the net.ipv4.tcp_migrate_req sysctl"
THREADS_WARNING = "Configuration allows spawning up to"
THREADS_WARNING_REASON = "which seems quite high compared to the number of CPU cores available"
# The warning of a worker that outlives its time to end (granian/server/common.py, in two places:
# `Killing worker-N` and, for a worker replaced at its memory limit, `Killing old worker-N`).
KILL_WARNING_REASON = "after it refused to gracefully stop"
KILL_WARNING = re.compile(rf"Killing (?:old )?worker-\d+ {KILL_WARNING_REASON}")
PROC = Path("/proc")
# The child process of `multiprocessing` that only tracks shared resources; it is no worker.
_TRACKER = b"resource_tracker"


def worker_running(parent: int, proc: Path = PROC) -> bool:
    """Whether a child of `parent` other than the resource tracker is alive.

    A zombie is not alive: it has ended and only waits for its parent to collect it. Where the
    processes cannot be read, the answer is yes, so that no warning is left out for a reason
    that cannot be checked.

    Args:
        parent: The process ID whose children are looked at: Granian's main process.
        proc: The folder of the processes, `/proc`.
    """
    try:
        entries = [entry for entry in proc.iterdir() if entry.name.isdigit()]
    except OSError:
        return True
    for entry in entries:
        try:
            # The name may hold spaces and brackets, so the fields start after the last bracket.
            fields = (entry / "stat").read_text(encoding="ascii", errors="replace").rpartition(")")
            state, parent_id = fields[2].split()[:2]
            if int(parent_id) != parent or state in {"Z", "X"}:
                continue
            if _TRACKER not in (entry / "cmdline").read_bytes():
                return True
        except OSError, ValueError:  # the process ended meanwhile
            continue
    return False


class LeaveOutKnownWarnings(logging.Filter):
    """Lets every record through except Granian's warnings that are noise.

    These are the warnings about `tcp_migrate_req` and threads, and the one about a worker that
    refused to end when no worker is left that could have refused.
    """

    def __init__(self, proc: Path = PROC) -> None:
        """Takes the folder of the processes, so that a test can give another."""
        super().__init__()
        self._proc = proc

    def filter(self, record: logging.LogRecord) -> bool:
        """False for a warning that is noise, True for anything else."""
        text = str(record.msg)
        if KILL_WARNING.fullmatch(text):
            return worker_running(os.getpid(), self._proc)
        threads = text.startswith(THREADS_WARNING) and THREADS_WARNING_REASON in text
        return not (text.startswith(RESPAWN_WARNING) or threads)
