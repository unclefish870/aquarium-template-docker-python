"""`python -m app`: the program's command line, as the image's entry point runs it."""

import os
import sys

from app.bootstrap import Bootstrap
from app.entrypoints.cli.run import main

# What the program creates on the volumes belongs to group 0 as well, so that any user ID in that
# group can work with it (CTR-13, SEC-10): folders 0770, files 0660.
os.umask(0o007)
sys.exit(main(sys.argv[1:], Bootstrap()))
