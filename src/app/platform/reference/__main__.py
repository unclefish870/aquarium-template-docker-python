"""`python3 -m app.platform.reference /app`: builds reference/reference.sqlite (DAT-09)."""

import sys

from app.platform.reference import main

sys.exit(main(sys.argv[1:]))
