"""Granian's logging, given with `--log-config granian_log.json` (CTR-16).

Granian warns at every start that a web worker restarted for its memory may reset connections
waiting at it, unless the kernel hands them over (`net.ipv4.tcp_migrate_req`). The program keeps
the limit and leaves the setting to the deployment, because it stops containers on kernels older
than 5.14 (docs/operations.md). So the warning would only be noise; `web_started` tells the state of
the setting instead.

granian_log.json replaces Granian's handlers (Granian merges only the top level of the file into
its own configuration) and adds the filter to its console handler; its formatters stay.
"""

import logging
from pathlib import Path

CONFIG = Path(__file__).with_name("granian_log.json")
# The beginning of Granian's warning (granian/server/common.py); a test checks it is still there.
RESPAWN_WARNING = "Workers respawn is configured, but the net.ipv4.tcp_migrate_req sysctl"


class LeaveOutRespawnWarning(logging.Filter):
    """Lets every record through except Granian's warning about `tcp_migrate_req`."""

    def filter(self, record: logging.LogRecord) -> bool:
        """False for the warning, True for anything else."""
        return not str(record.msg).startswith(RESPAWN_WARNING)
