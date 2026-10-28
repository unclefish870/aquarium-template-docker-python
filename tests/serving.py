"""`serve` for tests in the dev container: `python tests/serving.py <port>`.

The program itself never takes its paths from the environment (app/processes.py); this script
builds it with the paths in `AQUARIUM_PATHS`, as `serve` hands them to its children, and with the
test's port.
"""

import os
import sys

from app.bootstrap import Bootstrap, paths_from
from app.entrypoints.cli.run import main

if __name__ == "__main__":
    os.umask(0o007)  # as __main__.py (CTR-13)
    sys.exit(main(["serve"], Bootstrap(paths_from(os.environ), port=int(sys.argv[1]))))
