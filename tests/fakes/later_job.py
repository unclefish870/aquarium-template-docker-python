"""A job process of the next version: the program with one more Django app (DAT-04).

`python later_job.py <app> <job> [--console-level <n>]`; the tests that install an app of the
next version start their job processes with it, so that those see the same migrations.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # tests/, for fakes.<app>

from app import bootstrap, processes

bootstrap.DJANGO_APPS = (*bootstrap.DJANGO_APPS, sys.argv[1])
sys.exit(processes.job(sys.argv[2:]))
