"""`serve` for tests in the dev container: `python tests/support/serving.py <port>`.

The program itself never takes its paths from the environment (app/processes.py); this script
builds it with the paths in `AQUARIUM_PATHS`, as `serve` hands them to its children, and with the
test's ports; with the block `external-access` a second one for MCP: `<port> [<mcp port>]`.
"""

import os
import socket  # aquarium:block external-access
import sys

from app.bootstrap import Bootstrap, paths_from
from app.entrypoints.cli.run import main


# aquarium:begin block external-access
def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


# aquarium:end block external-access
if __name__ == "__main__":
    os.umask(0o007)  # as __main__.py (CTR-13)
    bootstrap = Bootstrap(
        paths_from(os.environ),
        port=int(sys.argv[1]),
        # aquarium:begin block external-access
        # Without an MCP port a free one, so that tests in parallel never meet on 8081.
        mcp_port=int(sys.argv[2]) if len(sys.argv) > 2 else _free_port(),
        # aquarium:end block external-access
    )
    sys.exit(main(["serve"], bootstrap))
