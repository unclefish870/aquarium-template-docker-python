"""Granian's logging, given with `--log-config granian_log.json` (CTR-16).

Granian warns at every start that a web worker restarted for its memory may reset connections
waiting at it, unless the kernel hands them over (`net.ipv4.tcp_migrate_req`). The program keeps
the limit and leaves the setting to the deployment, because it stops containers on kernels older
than 5.14 (docs/operations.md). So the warning would only be noise; `web_started` tells the state of
the setting instead.

Granian also warns at every start of a web worker when its threads are more than twice the
machine's CPUs: on every machine with fewer than 16, most of the ones the program runs on. The
program gives each worker `THREADS` on purpose: most of them wait, for a download, a stream of
events or a service outside, and the broker sends a worker at most `SHORT_REQUESTS` short requests
at once, which run Python (platform/capacity.py). So this warning would be noise as well.

granian_log.json replaces Granian's handlers (Granian merges only the top level of the file into
its own configuration) and adds the filter to its console handler; its formatters stay.
"""

import logging
from pathlib import Path

CONFIG = Path(__file__).with_name("granian_log.json")
# The beginnings of Granian's two warnings (granian/server/common.py, granian/server/mp.py), the
# second with a part further on, as it names the number of threads; a test checks they are still
# there.
RESPAWN_WARNING = "Workers respawn is configured, but the net.ipv4.tcp_migrate_req sysctl"
THREADS_WARNING = "Configuration allows spawning up to"
THREADS_WARNING_REASON = "which seems quite high compared to the number of CPU cores available"


class LeaveOutKnownWarnings(logging.Filter):
    """Lets every record through except Granian's warnings about `tcp_migrate_req` and threads."""

    def filter(self, record: logging.LogRecord) -> bool:
        """False for either warning, True for anything else."""
        text = str(record.msg)
        threads = text.startswith(THREADS_WARNING) and THREADS_WARNING_REASON in text
        return not (text.startswith(RESPAWN_WARNING) or threads)
