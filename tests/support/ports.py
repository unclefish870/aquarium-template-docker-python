"""Free ports for the servers tests start (`serve`, its MCP listener, a test's own proxy).

A port the kernel hands out for a bind to port 0 lies in its ephemeral range, the same range every
outgoing connection takes its local port from. Between the probe and the server's own bind,
`serve` applies its migrations for seconds; a connection opened then (a browser's kept-alive
socket, one in TIME_WAIT) can hold the port, and the server never gets it. So the ports here lie
below that range, where the kernel hands out none by itself. Each pytest-xdist worker has its own
slice of them, and a process never hands out a port twice while it has others left, so neither
two workers nor two servers of one test meet on a port.
"""

import os
import random
import re
import socket
from pathlib import Path

# Above the ports of known services and above 10080, the highest port browsers refuse to open.
_LOWEST = 10100
_SLICE = 400  # ports per worker


def _ephemeral_start() -> int:
    """The lowest port of the kernel's ephemeral range (Linux's default without the file)."""
    try:
        return int(
            Path("/proc/sys/net/ipv4/ip_local_port_range").read_text(encoding="utf-8").split()[0]
        )
    except OSError, ValueError, IndexError:
        return 32768


def _slice() -> range:
    """This worker's ports: `gw3` is the fourth slice, a run without workers the first."""
    worker = int(re.sub(r"\D", "", os.environ.get("PYTEST_XDIST_WORKER", "")) or 0)
    slices = max(1, (_ephemeral_start() - _LOWEST) // _SLICE)
    start = _LOWEST + (worker % slices) * _SLICE
    return range(start, start + _SLICE)


_ports = _slice()
_next = random.randrange(len(_ports))  # noqa: S311 - a starting point, no secret
_given: set[int] = set()


def _listens(port: int) -> bool:
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return True
    return False


def free_port() -> int:
    """A port no program listens on now and that this process has not handed out yet."""
    global _next  # noqa: PLW0603 - the process's place in its slice
    if len(_given) >= len(_ports):
        _given.clear()  # all handed out once: the earliest servers have long ended
    for _ in range(len(_ports)):
        port = _ports[_next]
        _next = (_next + 1) % len(_ports)
        if port not in _given and not _listens(port):
            _given.add(port)
            return port
    raise OSError(f"no free port in {_ports.start}-{_ports.stop - 1}")
